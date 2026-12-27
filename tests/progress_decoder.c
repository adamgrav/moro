// Test-only stand-in. The real sandbox runs this against its snapshot.
// Fill both pipes beyond capacity and try to confuse the two parsers.
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void emit(int fd, const char *s, size_t n) {
    while (n) {
        ssize_t put = write(fd, s, n);
        if (put < 0 && errno == EINTR) continue;
        if (put <= 0) _exit(3);
        s += put;
        n -= (size_t)put;
    }
}

#define SEND(fd, text) emit(fd, text, sizeof(text) - 1)

int main(int argc, char **argv) {
    int fd = open(argv[argc - 1], O_RDONLY);
    char mode;
    if (fd < 0 || read(fd, &mode, 1) != 1) return 1;
    close(fd);
    SEND(1, "  0M Scan hidden-test-entry\b100% 4096 Open\b");
    if (mode == 'e') SEND(2, "Wrong password\n");
    if (mode != 'q') {
        SEND(1, " 4");
        usleep(65000);
        SEND(1, "2% 12 - not enough space hidden-test-entry 99%\b");
        SEND(2, " 97%\r");
        char noise[16384];
        memset(noise, 'x', sizeof noise);
        for (int i = 0; i < (mode == 'c' ? 2048 : 32); i++) {
            emit(1, noise, sizeof noise);
            emit(2, noise, sizeof noise);
        }
        if (mode == 'e') return 2;
        if (mode == 'c') return 4;
        SEND(1, "\r 64% 22");
    }
    fd = open("result.txt", O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) return 1;
    SEND(fd, "fixture");
    close(fd);
    return 0;
}
