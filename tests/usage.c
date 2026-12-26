// Sample a benchmark process on macOS. Never inspect its arguments or memory.
#include <errno.h>
#include <inttypes.h>
#include <libproc.h>
#include <mach/mach_time.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

// Read the exited child before wait4 releases its PID. This also covers
// short completed transfers that a periodic sampler can miss entirely.
extern char **environ;
static int measure(char **cmd, double ns) {
    pid_t pid;
    if (posix_spawn(&pid, cmd[0], NULL, NULL, cmd, environ)) return 1;
    siginfo_t info = {0};
    int rc;
    do {
        rc = waitid(P_PID, pid, &info, WEXITED | WNOWAIT);
    } while (rc < 0 && errno == EINTR);
    struct rusage_info_v6 r = {0};
    if (!rc) rc = proc_pid_rusage(pid, RUSAGE_INFO_V6, (rusage_info_t *)&r);
    int status;
    struct rusage usage = {0};
    while (wait4(pid, &status, 0, &usage) < 0) {
        if (errno != EINTR) return 1;
    }
    if (!WIFEXITED(status)) return 1;
    if (WEXITSTATUS(status)) return WEXITSTATUS(status);
    if (rc || !r.ri_proc_exit_abstime || usage.ru_maxrss <= 0) return 1;
    fprintf(stderr, "usage %.0f %" PRIu64 " %" PRIu64 " %" PRIu64 " %ld %" PRIu64 " %" PRIu64 "\n",
            (r.ri_user_time + r.ri_system_time) * ns, r.ri_energy_nj,
            r.ri_interrupt_wkups, r.ri_pkg_idle_wkups, usage.ru_maxrss,
            r.ri_lifetime_max_phys_footprint, r.ri_instructions);
    return 0;
}

int main(int argc, char **argv) {
    mach_timebase_info_data_t clock;
    if (mach_timebase_info(&clock) != KERN_SUCCESS) return 1;
    const double ns = (double)clock.numer / clock.denom;
    if (argc >= 3 && !strcmp(argv[1], "--run")) return measure(argv + 2, ns);
    if (argc != 3) return 2;
    const int pid = atoi(argv[1]);
    const int ms = atoi(argv[2]);
    if (pid <= 1 || ms < 10 || ms > 1000) return 2;
    uint64_t start = 0;
    for (;;) {
        struct rusage_info_v6 r = {0};
        if (proc_pid_rusage(pid, RUSAGE_INFO_V6, (rusage_info_t *)&r))
            return start && errno == ESRCH ? 0 : 1;
        if (r.ri_proc_exit_abstime || (start && start != r.ri_proc_start_abstime)) return 0;
        start = r.ri_proc_start_abstime;
        printf("%.0f %.0f %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 " %" PRIu64 "\n",
               mach_absolute_time() * ns, (r.ri_user_time + r.ri_system_time) * ns,
               r.ri_energy_nj, r.ri_interrupt_wkups, r.ri_resident_size, r.ri_phys_footprint,
               r.ri_diskio_byteswritten, r.ri_instructions);
        fflush(stdout);
        usleep((useconds_t)ms * 1000);
    }
}
