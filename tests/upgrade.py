"""Cross-build checks. Both executables must be local desk.rig.main test hosts."""
import sys

import archive_restart
import mega


if __name__ == "__main__":
    first, second, decoder = sys.argv[1:]
    mega.process_restart(first, second)
    mega.quota_restart(first, second)
    for case in ["before", "after", "moved"]:
        archive_restart.run(first, decoder, case, second)
    print("Queue upgrade across partial transfer, quota timer and extraction boundaries passed")
