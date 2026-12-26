// macOS identity for an existing download root. Returning a volume UUID is
// optional. Without one Blood requires the original device number as well.
#include <arm_acle.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/attr.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>
#include <uuid/uuid.h>

uint64_t moro_available(const char *dir) {
    struct statfs f;
    if (statfs(dir, &f) != 0) return 0;
    return f.f_bavail * f.f_bsize;
}

int moro_root(const char *path, uint64_t *dev, uint64_t *inode, uint8_t *token, size_t count) {
    if (count != sizeof(uuid_t) || path[0] != '/') return EINVAL;
    memset(token, 0, count);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW_ANY);
    if (fd < 0) return errno;
    int rc = 0;
    struct stat s;
    struct statfs fs;
    if (fstat(fd, &s) || fstatfs(fd, &fs)) {
        rc = errno;
    } else if (strncmp(path, "/Volumes/", 9) == 0 && strncmp(fs.f_mntonname, "/Volumes/", 9) != 0) {
        // An unmounted volume can leave an ordinary directory on the boot disk.
        rc = ENODEV;
    } else {
        *dev = (uint32_t)s.st_dev;
        *inode = s.st_ino;
        struct attrlist attrs = { .bitmapcount = ATTR_BIT_MAP_COUNT, .volattr = ATTR_VOL_INFO | ATTR_VOL_UUID };
        struct { uint32_t length; uuid_t uuid; } result = {0};
        if (fgetattrlist(fd, &attrs, &result, sizeof(result), 0) == 0 && result.length == sizeof(result))
            memcpy(token, result.uuid, count);
    }
    close(fd);
    return rc;
}

// Preserve recoverable local errors across the Blood worker boundary.
int moro_disk_issue(int code) {
    switch (code) {
        case ENOSPC:
        case EDQUOT:
            return 1;
        case ENODEV:
        case ENXIO:
        case ESTALE:
        case ENOTCONN:
        case ENETDOWN:
        case ENETUNREACH:
        case EHOSTDOWN:
            return 2;
        default:
            return 0;
    }
}

// Standard IEEE CRC-32 over an owned partial. This only detects accidental
// local edits between requests. It has no role in MEGA authentication.
uint32_t moro_crc32(uint32_t value, const uint8_t *bytes, size_t count) {
    value = ~value;
    while (count >= sizeof(uint64_t)) {
        uint64_t word;
        memcpy(&word, bytes, sizeof word);
        value = __crc32d(value, word);
        bytes += sizeof word;
        count -= sizeof word;
    }
    while (count) {
        value = __crc32b(value, *bytes++);
        count--;
    }
    return ~value;
}
