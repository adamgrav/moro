// Darwin process glue. Never invoke a shell or inherit app descriptors or
// environment. Secrets travel through an anonymous pipe, never argv.
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/param.h>
#include <sys/wait.h>
#include <unistd.h>

typedef struct {
    pid_t pid;
    int err, progress, input;
    int waited, result, drains;
} Child;

static void reap(Child *c) {
    if (!c->waited && c->pid > 0) {
        kill(c->pid, SIGKILL);
        while (waitpid(c->pid, NULL, 0) < 0 && errno == EINTR) {}
    }
}

void moro_child_free(Child *c) {
    reap(c);
    close(c->err);
    close(c->progress);
    close(c->input);
    free(c);
}

static int chdir_action(posix_spawn_file_actions_t *actions, const char *path) {
#if __MAC_OS_X_VERSION_MAX_ALLOWED >= 260000
    if (__builtin_available(macOS 26.0, *)) return posix_spawn_file_actions_addchdir(actions, path);
#endif
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
    return posix_spawn_file_actions_addchdir_np(actions, path);
#pragma clang diagnostic pop
}

// The decoder holds this lock on its own output directory for its entire
// lifetime. A killed parent must not let the next instance reclaim an
// unfinished tree while the old child can still write to it.
static int lock_output(const char *output) {
    int fd = open(output, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW_ANY);
    if (fd < 0) return -1;
    if (flock(fd, LOCK_EX | LOCK_NB) < 0) {
        int error = errno;
        close(fd);
        errno = error;
        return -1;
    }
    return fd;
}

int moro_output_busy(const char *output) {
    int fd = lock_output(output);
    if (fd < 0) return errno == EWOULDBLOCK ? 1 : -1;
    close(fd);
    return 0;
}

Child *moro_child_open(const char *profile, const char *bin, const char *source,
                       const char *out, const char *first, const uint8_t *input, size_t len, int report) {
    char app[PATH_MAX+12], src[PATH_MAX+12], dst[PATH_MAX+12], output[PATH_MAX+4];
    if (len > 1024 || strlen(bin) >= PATH_MAX || strlen(source) >= PATH_MAX ||
        strlen(out) >= PATH_MAX || strlen(first) >= PATH_MAX) return NULL;
    snprintf(app, sizeof app, "BIN=%s", bin);
    snprintf(src, sizeof src, "SOURCE=%s", source);
    snprintf(dst, sizeof dst, "OUT=%s", out);
    snprintf(output, sizeof output, "-o%s", out);
    char *args[] = {"/usr/bin/sandbox-exec", "-D", app, "-D", src, "-D", dst, "-f",
        (char *)profile, (char *)bin, "x", "-y", "-aou", report ? "-bso1" : "-bso0", "-bsp1",
        "-bse2", "-snl-", "-snh-", "-spd", "-mmt=2", output, "--", (char *)first, NULL};
    char *env[] = {"LANG=en_US.UTF-8", NULL};
    Child *c = calloc(1, sizeof(*c));
    if (!c) return NULL;
    int in[2] = {-1,-1}, err[2] = {-1,-1}, progress[2] = {-1,-1};
    posix_spawn_file_actions_t actions = NULL;
    posix_spawnattr_t attr = NULL;
    int ok = 0, guard = -1;
    if (pipe(in) || pipe(err) || pipe(progress) || (guard = lock_output(out)) < 0 ||
        fcntl(err[0], F_SETFL, O_NONBLOCK) < 0 ||
        fcntl(progress[0], F_SETFL, O_NONBLOCK) < 0 ||
        write(in[1], input, len) != (ssize_t)len ||
        posix_spawnattr_init(&attr) ||
        posix_spawnattr_setflags(&attr, POSIX_SPAWN_CLOEXEC_DEFAULT) ||
        posix_spawn_file_actions_init(&actions) ||
        posix_spawn_file_actions_adddup2(&actions, in[0], STDIN_FILENO) ||
        posix_spawn_file_actions_adddup2(&actions, progress[1], STDOUT_FILENO) ||
        posix_spawn_file_actions_adddup2(&actions, err[1], STDERR_FILENO) ||
        posix_spawn_file_actions_adddup2(&actions, guard, 3) ||
        chdir_action(&actions, out)) goto end;
    ok = posix_spawn(&c->pid, args[0], &actions, &attr, args, env) == 0;
end:
    if (actions) posix_spawn_file_actions_destroy(&actions);
    if (attr) posix_spawnattr_destroy(&attr);
    close(in[1]); close(err[1]); close(progress[1]);
    if (guard >= 0) close(guard);
    if (!ok) {
        close(in[0]);
        close(err[0]);
        close(progress[0]);
        free(c);
        return NULL;
    }
    c->input = in[0];
    c->err = err[0];
    c->progress = progress[0];
    return c;
}

// The -y decoder reads stdin for a password only. Check the unread
// count after exit so an unused answer on a plain archive is never saved.
int moro_child_answered(Child *c) {
    int pending = -1;
    return c->waited && c->result == 0 &&
           ioctl(c->input, FIONREAD, &pending) == 0 && pending == 0;
}

static int read_pipe(int fd, uint8_t *buf, size_t len, size_t *written) {
    ssize_t n;
    do { n = read(fd, buf, len); } while (n < 0 && errno == EINTR);
    *written = n > 0 ? (size_t)n : 0;
    return n < 0 && errno != EAGAIN && errno != EWOULDBLOCK;
}

// Drain both streams once per turn so a full pipe cannot starve the other
// or keep Blood from observing cancellation. Never wait for an inherited
// writer at EOF. After reaping, bound the final drain to four turns.
// >=0 is a final exit status, -1 is running or draining, -2 is an error.
int moro_child_poll(Child *c, uint8_t *err, size_t len, size_t *written,
                    uint8_t *progress, size_t cap, size_t *count) {
    if (!c->waited) {
        int status;
        pid_t got = waitpid(c->pid, &status, WNOHANG);
        if (got > 0 || (got < 0 && errno != EINTR)) {
            c->waited = 1;
            c->result = got > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -2;
        }
    }
    int error = read_pipe(c->err, err, len, written);
    if (read_pipe(c->progress, progress, cap, count) || error) return -2;
    if (!c->waited) return -1;
    if ((*written || *count) && ++c->drains < 4) return -1;
    return c->result;
}
