"""Exercise ordinary paste across real launches of the private AppKit host."""
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile

from mega import File, SHARE, b64, serve


def exercise(stages, extractor, *, refuse_key=False):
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
        for binary, stage in stages:
            if stage == "upgrade":
                # Add a few non-default settings in the previous format.
                with closing(sqlite3.connect(root / "store")) as db, db:
                    prefs = dict(destination=str(root), parallel=4, per_host=1, automatic=False)
                    db.execute("INSERT OR REPLACE INTO queue(id,payload) VALUES(0,?)", (json.dumps(prefs),))
            mode = "refusal" if refuse_key and stage == "save" else stage
            result = subprocess.run([binary, str(root), base, extractor, f"outline-{mode}"],
                                    capture_output=True, timeout=25)
            assert result.returncode == 0, (stage, result.returncode, result.stderr[-1000:])
            journal = b"".join(p.read_bytes() for p in root.glob("store*"))
            for secret in (link, b64(SHARE), sample.key, "private-post-text",
                           "private-query", "mega.nz/folder/missing-key", "mega.nz/folder/invalid"):
                assert secret.encode() not in journal + result.stdout + result.stderr
            if stage in ("save", "upgrade"):
                if stage == "save":
                    (root / "post").unlink()
                assert [c["a"] for c in calls] == ["f"] and not offsets
                assert not list(root.rglob(".moro-*"))
            else:
                assert [c["a"] for c in calls] == ["f", "g"] and calls[-1]["n"] == "xxxxxxxx"
                assert offsets == [0] and (subdir / "Frames-1.bin").read_bytes() == sample.data
            assert existing.read_bytes() == b"untouched"
            assert not (root / "Vault/Frames.bin").exists() and not (root / "unrequested").exists()


def check(binary, extractor, previous=None):
    if previous:
        # Upgrade once with parked files and once after a collision-safe save.
        exercise([(previous, "save"), (binary, "upgrade"), (binary, "start"), (binary, "done")], extractor)
        exercise([(previous, "save"), (previous, "start"), (binary, "done")], extractor)
        print("Stash upgrade before and after transfer, preferences, opt-in defaults and history passed")
        return
    exercise([(binary, step) for step in ("save", "start", "done")], extractor)
    print("Native Stash, paste and review, failed replacement, draft recovery, three launches, undo and selective download passed")


if __name__ == "__main__":
    check(*sys.argv[1:])
