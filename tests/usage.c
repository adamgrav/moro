// Sample a benchmark process on macOS. Never inspect its arguments or memory.
#include <errno.h>
#include <inttypes.h>
#include <libproc.h>
#include <mach/mach_time.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    const int pid = atoi(argv[1]);
    const int ms = atoi(argv[2]);
    if (pid <= 1 || ms < 10 || ms > 1000) return 2;
    mach_timebase_info_data_t clock;
    if (mach_timebase_info(&clock) != KERN_SUCCESS) return 1;
    const double ns = (double)clock.numer / clock.denom;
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
