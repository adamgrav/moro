"""Optional macOS integration test. Only fill an isolated 512 MiB sparse image."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

from soak_cases import check_outputs, phase, select_root


def image_tool(*args):
    return subprocess.run(["/usr/bin/hdiutil", *args], stdout=subprocess.PIPE,
                          timeout=60, check=True).stdout


@contextmanager
def mounted(image, target):
    if not image.exists():
        image_tool("create", "-size", "512m", "-fs", "APFS", "-type", "SPARSE",
                   "-volname", "Moro fixture", "-quiet", image)
    data = subprocess.run(["/usr/sbin/diskutil", "image", "attach", "--nobrowse",
                           "--mountPoint", target, "--plist", image],
                          stdout=subprocess.PIPE, timeout=60, check=True).stdout
    try:
        assert os.path.ismount(target)
        assert any(p.get("mount-point") == str(target) for p in plistlib.loads(data)["system-entities"])
        yield
    finally:
        image_tool("detach", target, "-quiet")


def space_pressure(binary, private, mount):
    # The queue and test process run outside the image. Never fill another
    # filesystem, even if an image was detached while running this test.
    phase(binary, private, "space-seed")
    filler = mount / "filler"
    with filler.open("xb", buffering=0) as f:
        dev = os.fstat(f.fileno()).st_dev
        stats = os.fstatvfs(f.fileno())
        if (dev == private.stat().st_dev or dev != mount.stat().st_dev
                or stats.f_frsize * stats.f_blocks > 536870912):
            raise RuntimeError("Not a private bounded volume")
        block = bytes(1024 * 1024)
        for _ in range(513):
            try:
                f.write(block)
            except OSError as exc:
                if exc.errno != errno.ENOSPC:
                    raise
                break
        else:
            raise AssertionError("Expected disk full inside the image")
    phase(binary, private, "space-write")
    filler.unlink()
    phase(binary, private, "space-free")
    print("Real ENOSPC, deferred admission, intact prefix and space recovery passed")


def verify(binary):
    with tempfile.TemporaryDirectory() as tmp:
        private = Path(tmp).resolve()
        first = private / "first.sparseimage"
        second = private / "second.sparseimage"
        mount = private / "mounted"
        folder = mount / "destination"
        with mounted(first, mount):
            folder.mkdir()
            select_root(private, folder)
            phase(binary, private, "volume-seed")
        phase(binary, private, "volume-missing")
        with mounted(second, mount):
            folder.mkdir()
            phase(binary, private, "volume-missing")
            assert not list(folder.iterdir())
        # Keep a different device attached when reconnecting the first image.
        with mounted(second, private / "decoy"), mounted(first, mount):
            phase(binary, private, "volume-restore")
            check_outputs(folder)
            print("Reattachment and substitution of identically named APFS volumes passed")
            space_pressure(binary, private, mount)


if __name__ == "__main__":
    verify(sys.argv[1])
