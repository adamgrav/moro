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


if __name__ == "__main__":
    for boundary in ("before", "after", "moved"):
        run(sys.argv[1], sys.argv[2], boundary)
    print("Archive recovery at both sides of rename and after folder replacement passed")
