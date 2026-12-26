// Test-only stand-in for an extractor still active after a parent crash.
// The same sandbox and descriptor rules apply as for the real helper.
#include <fcntl.h>
#include <unistd.h>

int main(void) {
    int marker = open("writer", O_CREAT | O_EXCL | O_WRONLY, 0600);
    if (marker < 0) return 1;
    if (write(marker, "busy", 4) != 4) return 2;
    close(marker);
    // Keep the window deterministic for even slow CI hosts. Never loop
    // forever if the test driver stops before writing the release file.
    for (int i = 0; i < 300; i++) {
        if (access("release", F_OK) == 0) break;
        usleep(50000);
    }
    marker = open("finished", O_CREAT | O_EXCL | O_WRONLY, 0600);
    if (marker < 0) return 3;
    close(marker);
    return 0;
}
