"""Exercise ordinary paste across real launches of the private AppKit host."""
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from mega import File, SHARE, b64, serve


def check(binary, extractor):
    sample = File(450111, "Frames.bin")
    link = "https://mega.nz/folder/zzzzzzzz#" + b64(SHARE)
    with serve(sample) as (base, offsets, calls), tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "test-key").write_bytes(secrets.token_bytes(32))
        (root / "post").write_text(f"private-post-text\n{link}\n{link}\n"
                                   f"{base}/unrequested?sig=private-query\n"
                                   "https://mega.nz/folder/missing-key")
        subdir = root / "Vault/_Shell"
        subdir.mkdir(parents=True)
        existing = subdir / sample.name
        existing.write_bytes(b"untouched")
        for stage in ("save", "start", "done"):
            result = subprocess.run([binary, str(root), base, extractor, f"outline-{stage}"],
                                    capture_output=True, timeout=25)
            assert result.returncode == 0, (stage, result.returncode, result.stderr[-1000:])
            journal = b"".join(p.read_bytes() for p in root.glob("store*"))
            for secret in (link, b64(SHARE), sample.key, "private-post-text",
                           "private-query", "mega.nz/folder/missing-key", "mega.nz/folder/invalid"):
                assert secret.encode() not in journal + result.stdout + result.stderr
            if stage == "save":
                (root / "post").unlink()
                assert [c["a"] for c in calls] == ["f"] and not offsets
                assert not list(root.rglob(".moro-*"))
            else:
                assert [c["a"] for c in calls] == ["f", "g"] and calls[-1]["n"] == "xxxxxxxx"
                assert offsets == [0] and (subdir / "Frames-1.bin").read_bytes() == sample.data
            assert existing.read_bytes() == b"untouched"
            assert not (root / "Vault/Frames.bin").exists() and not (root / "unrequested").exists()
    print("Native Stash, paste and review, failed replacement, draft recovery, three launches, undo and selective download passed")


if __name__ == "__main__":
    check(*sys.argv[1:])
