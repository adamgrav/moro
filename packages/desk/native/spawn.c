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
#include <sys/param.h>
#include <sys/wait.h>
#include <unistd.h>

typedef struct {
    pid_t pid;
    int err;
    int waited;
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
                       const char *out, const char *first, const uint8_t *input, size_t len) {
    char app[PATH_MAX+12], src[PATH_MAX+12], dst[PATH_MAX+12], output[PATH_MAX+4];
    if (len > 1024 || strlen(bin) >= PATH_MAX || strlen(source) >= PATH_MAX ||
        strlen(out) >= PATH_MAX || strlen(first) >= PATH_MAX) return NULL;
    snprintf(app, sizeof app, "BIN=%s", bin);
    snprintf(src, sizeof src, "SOURCE=%s", source);
    snprintf(dst, sizeof dst, "OUT=%s", out);
    snprintf(output, sizeof output, "-o%s", out);
    char *args[] = {"/usr/bin/sandbox-exec", "-D", app, "-D", src, "-D", dst, "-f",
        (char *)profile, (char *)bin, "x", "-y", "-aou", "-bso0", "-bsp0",
        "-bse2", "-snl-", "-snh-", "-spd", "-mmt=2", output, "--", (char *)first, NULL};
    char *env[] = {"LANG=en_US.UTF-8", NULL};
    Child *c = calloc(1, sizeof(*c));
    if (!c) return NULL;
    int in[2] = {-1,-1}, err[2] = {-1,-1};
    posix_spawn_file_actions_t actions = NULL;
    posix_spawnattr_t attr = NULL;
    int ok = 0, guard = -1;
    if (pipe(in) || pipe(err) || (guard = lock_output(out)) < 0 ||
        fcntl(err[0], F_SETFL, O_NONBLOCK) < 0 ||
        write(in[1], input, len) != (ssize_t)len ||
        posix_spawnattr_init(&attr) ||
        posix_spawnattr_setflags(&attr, POSIX_SPAWN_CLOEXEC_DEFAULT) ||
        posix_spawn_file_actions_init(&actions) ||
        posix_spawn_file_actions_adddup2(&actions, in[0], STDIN_FILENO) ||
        posix_spawn_file_actions_addopen(&actions, STDOUT_FILENO, "/dev/null", O_WRONLY, 0) ||
        posix_spawn_file_actions_adddup2(&actions, err[1], STDERR_FILENO) ||
        posix_spawn_file_actions_adddup2(&actions, guard, 3) ||
        chdir_action(&actions, out)) goto end;
    ok = posix_spawn(&c->pid, args[0], &actions, &attr, args, env) == 0;
end:
    if (actions) posix_spawn_file_actions_destroy(&actions);
    if (attr) posix_spawnattr_destroy(&attr);
    close(in[0]); close(in[1]); close(err[1]);
    if (guard >= 0) close(guard);
    if (!ok) {
        close(err[0]);
        free(c);
        return NULL;
    }
    c->err = err[0];
    return c;
}

// >=0 is a final exit status, -1 is running, -2 is a process error.
int moro_child_poll(Child *c, uint8_t *buf, size_t len, size_t *written) {
    *written = 0;
    int status;
    pid_t got = waitpid(c->pid, &status, WNOHANG);
    int saved = errno;
    ssize_t n = read(c->err, buf, len);
    if (n > 0) *written = (size_t)n;
    if (!got || (got < 0 && saved == EINTR)) return -1;
    c->waited = 1;
    return got > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -2;
}
