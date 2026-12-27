"""Optional macOS integration test. Only fill an isolated 512 MiB sparse image."""
from contextlib import closing, contextmanager
import errno
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile

from soak_cases import check_outputs, phase, select_root
import web_restart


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


def archive_case(binary, decoder, private, mount, note, state):
    root = private / f"{note}-journal"
    # Keep the original ZIP on the host for custom-output cases.
    custom = note.startswith("custom-")
    output = mount / note
    folder = root / "incoming" if custom else output
    if not root.exists():
        root.mkdir()
        folder.mkdir()
        select_root(root, folder)
        if custom:
            output.mkdir()
            (root / "output").write_text(str(output))
            assert folder.stat().st_dev != output.stat().st_dev
        with zipfile.ZipFile(root / "input.zip", "w") as archive:
            archive.writestr("file.txt", b"fixture")
    run = subprocess.run([binary, "http://127.0.0.1:1", root, f"disk-{state}-archive", decoder],
                         capture_output=True, timeout=16)
    assert run.returncode == 0, (note, state, run.stderr[-1200:])
    if state == "restore":
        assert (output / "Set/file.txt").read_bytes() == b"fixture"
        assert not list(output.glob(".moro-*")) and not (output / "Set-1").exists()
        if custom:
            assert not (folder / "Set").exists() and not list(folder.glob(".moro-*"))
        assert (folder / "Set.zip").read_bytes() == (root / "input.zip").read_bytes()


@contextmanager
def fill_image(private, mount, leave_mib=0):
    # Never fill a different filesystem, even if an image was detached
    # while running the test. Check the descriptor before the first write.
    filler = mount / "filler"
    with filler.open("xb", buffering=0) as f:
        dev = os.fstat(f.fileno()).st_dev
        stats = os.fstatvfs(f.fileno())
        if (dev == private.stat().st_dev or dev != mount.stat().st_dev
                or stats.f_frsize * stats.f_blocks > 536870912):
            raise RuntimeError("Not a private bounded volume")
        block = bytes(1024 * 1024)
        for _ in range(513):
            if leave_mib:
                stats = os.fstatvfs(f.fileno())
                if stats.f_bavail * stats.f_frsize <= leave_mib * len(block):
                    break
            try:
                f.write(block)
            except OSError as exc:
                if exc.errno != errno.ENOSPC:
                    raise
                break
        else:
            raise AssertionError("Expected disk full inside the image")
        if leave_mib:
            os.fsync(f.fileno())
            stats = os.fstatvfs(f.fileno())
            free = stats.f_bavail * stats.f_frsize
            assert 0 < free < 14 * len(block), free
    try:
        yield
    finally:
        filler.unlink()


def journal_pressure(binary, private, mount):
    # Fail the real WAL write, then release the filler and retry on the same connection.
    parent, disk = private / "receipt-retry", mount / "wal"
    parent.mkdir()
    disk.mkdir()
    select_root(parent, disk)
    process = None
    output = parent / "result.bin"
    try:
        with fill_image(private, mount, leave_mib=8):
            process = subprocess.Popen([binary, "http://127.0.0.1:1", parent, "space-journal"],
                                       stderr=subprocess.PIPE)
            deadline = time.monotonic() + 30
            blocked = parent / "blocked"
            while not blocked.exists() or blocked.read_text() != "ready":
                if process.poll() is not None:
                    raise AssertionError(process.communicate()[1][-1200:])
                assert time.monotonic() < deadline, "Expected a blocked history write"
                time.sleep(.025)
            assert output.read_bytes() == b"done" and not list(parent.glob(".moro-*"))
            inode = output.stat().st_ino
        (parent / "retry").touch()
        errors = process.communicate(timeout=30)[1]
        assert process.returncode == 0, errors[-1200:]
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.communicate(timeout=10)
    assert output.stat().st_ino == inode and output.read_bytes() == b"done"
    assert list(parent.glob("result*.bin")) == [output] and not list(parent.glob(".moro-*"))
    with closing(sqlite3.connect(disk / "receipts.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("SELECT COUNT(*) FROM history").fetchone() == (1,)
        assert db.execute("SELECT length(blob) FROM pressure").fetchall() == [(16777216,)]
    print("Real WAL ENOSPC after publication recovered in place with one file and one history receipt")


def space_pressure(binary, decoder, private, mount):
    journal_pressure(binary, private, mount)
    # Reclaiming a 21 MiB partial would cover a 20 MiB replacement but
    # still leave less than the 16 MiB reserve for the rest of the app.
    web_restart.verify(binary, mount, fill_image(private, mount, leave_mib=8))
    phase(binary, private, "space-seed")
    archive_case(binary, decoder, private, mount, "space", "seed")
    with fill_image(private, mount):
        phase(binary, private, "space-write")
        archive_case(binary, decoder, private, mount, "space", "full")
    archive_case(binary, decoder, private, mount, "space", "restore")
    phase(binary, private, "space-free")
    print("Real ENOSPC, deferred admission, intact prefix and space recovery passed")


def verify(binary, decoder):
    with tempfile.TemporaryDirectory() as tmp:
        private = Path(tmp).resolve()
        first = private / "first.sparseimage"
        second = private / "second.sparseimage"
        mount = private / "mounted"
        folder = mount / "destination"
        cases = ("seed", "before", "after", "custom-seed", "custom-before", "custom-after")
        with mounted(first, mount):
            folder.mkdir()
            select_root(private, folder)
            phase(binary, private, "volume-seed")
            returning = private / "returning"
            returning.mkdir()
            (mount / "late").mkdir()
            select_root(returning, mount / "late")
            phase(binary, returning, "space-seed")
            for case in cases:
                archive_case(binary, decoder, private, mount, case, case.removeprefix("custom-"))
            published = (mount / "after/Set").stat().st_ino
            independent = (mount / "custom-after/Set").stat().st_ino
            archive_case(binary, decoder, private, mount, "forget", "before")
            held = next((mount / "forget").glob(".moro-*/output/file.txt"))
            marker = held.stat().st_ino
        archive_case(binary, decoder, private, mount, "forget", "forget")
        for case in cases:
            archive_case(binary, decoder, private, mount, case, "missing")
        phase(binary, private, "volume-missing")
        with mounted(second, mount):
            folder.mkdir()
            phase(binary, private, "volume-missing")
            assert not list(folder.iterdir())
            for case in cases:
                (mount / case).mkdir()
                archive_case(binary, decoder, private, mount, case, "missing")
                assert not list((mount / case).iterdir())
        # Keep a different device attached when reconnecting the first image.
        with mounted(second, private / "decoy"), mounted(first, mount):
            phase(binary, private, "volume-restore")
            check_outputs(folder)
            phase(binary, returning, "space-returned")
            assert not list((mount / "late").iterdir())
            print("Late write error after reattach preserved the prefix and retried once")
            print("Reattachment and substitution of identically named APFS volumes passed")
            for case in cases:
                archive_case(binary, decoder, private, mount, case, "restore")
            assert (mount / "after/Set").stat().st_ino == published
            assert (mount / "custom-after/Set").stat().st_ino == independent
            print("Same- and cross-disk archive recovery before extraction and either side of rename passed")
            assert held.stat().st_ino == marker and held.read_bytes() == b"fixture"
            assert (mount / "forget/Set.zip").read_bytes() == (private / "forget-journal/input.zip").read_bytes()
            assert not (mount / "forget/Set").exists()
            print("Explicitly removing a deferred extraction preserved its original ZIP and temporary folder")
            space_pressure(binary, decoder, private, mount)


if __name__ == "__main__":
    verify(*sys.argv[1:])
