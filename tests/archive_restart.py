"""Force process exit before and after archive publication in a private folder."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile


def run(binary, extractor, case, resume=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        target = root / "Set"
        with zipfile.ZipFile(root / "input.zip", "w") as archive:
            archive.writestr("file.txt", b"fixture")

        def command(phase):
            return [binary, "http://127.0.0.1:1", str(root), phase + "-archive", extractor]

        proc = subprocess.Popen(command("before" if case == "before" else "after"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            end = time.monotonic() + 10
            while not (root / "checkpoint").exists():
                if proc.poll() is not None:
                    raise AssertionError(proc.communicate())
                assert time.monotonic() < end, case
                time.sleep(.005)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)

        binary = resume or binary
        assert target.exists() == (case != "before")
        assert len(list(root.glob(".moro-*"))) == 1
        if case == "moved":
            target.rename(root / "Kept")
        if case != "after":
            target.mkdir()
            (target / "file.txt").write_bytes(b"foreign")
        original_id = target.stat().st_ino
        for _ in range(2):
            result = subprocess.run(command("moved" if case == "moved" else "recover"), capture_output=True, timeout=10)
            assert result.returncode == 0, (case, result)
            assert target.stat().st_ino == original_id
            assert not list(root.glob(".moro-*"))
            assert (root / "Set.zip").read_bytes() == (root / "input.zip").read_bytes()
            if case == "after":
                assert (target / "file.txt").read_bytes() == b"fixture"
                assert not (root / "Set-1").exists()
            else:
                assert (target / "file.txt").read_bytes() == b"foreign"
                if case == "moved":
                    assert not (root / "Set-1").exists()
                else:
                    assert (root / "Set-1/file.txt").read_bytes() == b"fixture"
                    assert not (root / "Set-2").exists()
            if case == "moved":
                assert (root / "Kept/file.txt").read_bytes() == b"fixture"


def decoder_crash(binary, decoder, slow):
    """Kill only the parent fixture. Its sandboxed helper still has work."""
    import fcntl
    import os

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with zipfile.ZipFile(root / "input.zip", "w") as archive:
            archive.writestr("file.txt", b"fixture")

        def command(phase, tool):
            return [binary, "http://127.0.0.1:1", str(root), phase + "-archive", tool]

        def await_file(pattern, child):
            until = time.monotonic() + 12
            while time.monotonic() < until:
                found = next(root.glob(pattern), None)
                if found is not None:
                    return found
                if child.poll() is not None:
                    raise AssertionError(child.communicate())
                time.sleep(.005)
            raise AssertionError(pattern)

        parent = subprocess.Popen(command("before", slow), stderr=subprocess.PIPE)
        try:
            marker = await_file(".moro-*/output/writer", parent)
        finally:
            if parent.poll() is None:
                parent.kill()
            parent.wait(timeout=5)
        output = marker.parent
        fd = os.open(output, os.O_RDONLY)
        restarted = None
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                raise AssertionError("Orphan decoder did not inherit the directory lock")
            restarted = subprocess.Popen(command("watch", decoder), stderr=subprocess.PIPE)
            await_file("blocked", restarted)
            assert marker.read_bytes() == b"busy"
            assert len(list(root.glob(".moro-*"))) == 1
        finally:
            os.close(fd)
            if output.exists():
                (output / "release").touch()
            if restarted is not None:
                _, errors = restarted.communicate(timeout=14)
                assert restarted.returncode == 0, errors
        assert (root / "Set/file.txt").read_bytes() == b"fixture"
        assert not list(root.rglob("writer")) and not list(root.glob(".moro-*"))
        assert not (root / "Set-1").exists()
        for _ in range(2):
            subprocess.run(command("recover", decoder), check=True, timeout=10)
        print("Parent death during decode, live writer lock and automatic extraction recovery passed")


def pressure_and_passwords(binary, decoder):
    for case in ("database", "mixed", "late"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            with zipfile.ZipFile(root / "input.zip", "w") as archive:
                archive.writestr("file.txt", b"fixture")
            subprocess.run([binary, "http://127.0.0.1:1", root, case + "-archive", decoder],
                           check=True, timeout=15)
            assert not list(root.glob(".moro-*")) and not (root / "Set-1").exists()
            if case == "database":
                assert (root / "Set/file.txt").read_bytes() == b"fixture"
            else:
                for file in root.glob("mixed*"):
                    data = file.read_bytes()
                    assert b"one-use-answer" not in data and b"unused-review" not in data
    print("Queue storage failure after extraction, overlapping prompts and late archive part passed")


if __name__ == "__main__":
    for boundary in ("before", "after", "moved"):
        run(sys.argv[1], sys.argv[2], boundary)
    print("Archive recovery at both sides of rename and after folder replacement passed")
    pressure_and_passwords(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 3:
        decoder_crash(*sys.argv[1:])
