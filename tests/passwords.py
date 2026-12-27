"""Synthetic archive answers never use the login Keychain or enter argv."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import zipfile


def check(binary, decoder):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        source = root / "input"
        source.mkdir()
        (root / "test-key").write_bytes(os.urandom(32))
        (source / "file.bin").write_bytes(bytes(range(251)) * 600)
        answer = b"test archive *42"
        subprocess.run([decoder, "a", "-mx0", "-p", "-mhe=on", "-v100k", "Set.7z", "file.bin"],
                       input=(answer + b"\n") * 2, cwd=source, capture_output=True, check=True)
        assert len(list(source.glob("Set.7z.*"))) == 2
        with zipfile.ZipFile(source / "Plain.zip", "w") as archive:
            archive.writestr("note.txt", "plain")
        for stage, count in (("seed", 1), ("reopen", 0)):
            result = subprocess.run([binary, "http://127.0.0.1:1", root, "passwords", decoder, stage],
                                    capture_output=True, timeout=30)
            assert result.returncode == 0, result.stderr
            for raw in [result.stdout, result.stderr, *(p.read_bytes() for p in root.glob("private.db*"))]:
                for secret in [answer, b"wrong-only", b"irrelevant"]:
                    assert secret not in raw
            db = sqlite3.connect(root / "private.db")
            try:
                assert db.execute("SELECT COUNT(*) FROM passwords").fetchone()[0] == count
            finally:
                db.close()
            assert not list(root.glob(".moro-*"))
        outputs = list(root.glob("Set*/file.bin"))
        assert len(outputs) == 4 and all(p.read_bytes() == (source / "file.bin").read_bytes() for p in outputs)
        assert (root / "Plain/note.txt").read_text() == "plain"
    print("Opt-in archive password, plain/failed/aborted attempts, restart and Forget passed")


if __name__ == "__main__":
    check(*sys.argv[1:])
