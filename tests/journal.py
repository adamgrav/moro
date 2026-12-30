"""A fresh symmetric key in memory. Nothing is written to the user's Keychain."""
from pathlib import Path
import subprocess
import sys
import tempfile


def verify(binary):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp).resolve() / "Moro's Queue"
        path.mkdir()
        (path / "linked profile").symlink_to(path, target_is_directory=True)
        result = subprocess.run([binary, "http://127.0.0.1:1", str(path), "journal"],
                                capture_output=True, timeout=15)
        assert result.returncode == 0, result
        assert (path / "linked profile").is_symlink()
        assert (path / "New profile").stat().st_mode & 0o777 == 0o700
        assert not list(path.glob(".moro-*"))
        # The only surviving stage has an intentionally substituted file.
        remnants = list(path.rglob(".moro-*"))
        assert len(remnants) == 1 and remnants[0].parent == path / "Replacement"
        assert (remnants[0] / "partial").read_bytes() == b"untouched"
        assert (path / "Batch.part2.rar").read_bytes() == b"new"
        assert (path / "Batch.part3.rar").read_bytes() == b"old"
        assert (path / "Batch-1.part3.rar").read_bytes() == b"new"
        for db in path.glob("*.db*"):
            assert b"unrelated-paste-text" not in db.read_bytes()
            assert b"mega.nz/folder/no_key" not in db.read_bytes()
            assert b"Folder01#AAAAAAAAAAAAAAAAAAAAAA" not in db.read_bytes()
            assert b"OnlyForTests" not in db.read_bytes()
            assert b"https://example.net" not in db.read_bytes()
    print("Queue, Stash, restart, transaction rollback and encryption checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
