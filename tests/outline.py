"""Exercise ordinary paste across real launches of the private AppKit host."""
import base64
from contextlib import closing
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile

from mega import File, SHARE, b64, serve


def exercise(stages, extractor, *, refuse_key=False, encoded=False):
    sample = File(450111, "Frames.bin")
    link = "https://mega.nz/folder/zzzzzzzz#" + b64(SHARE)
    with serve(sample) as (base, offsets, calls), tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "test-key").write_bytes(secrets.token_bytes(32))
        once = base64.b64encode(link.encode()).decode()
        twice = base64.urlsafe_b64encode(once.encode()).decode().rstrip("=")
        pasted = twice if encoded else link
        other = f"{base}/unrequested?sig=private-query"
        if encoded:
            other = base64.b64encode(other.encode()).decode()
        (root / "post").write_text(f"private-post-text\n{pasted}\n{pasted}\n{other}\n"
                                   "https://mega.nz/folder/missing-key")
        subdir = root / "Vault/_Shell"
        subdir.mkdir(parents=True)
        existing = subdir / sample.name
        existing.write_bytes(b"untouched")
        had_card = False
        for binary, stage in stages:
            if stage == "upgrade":
                # Add a few non-default settings in the previous format.
                with closing(sqlite3.connect(root / "store")) as db, db:
                    # The 0.5 upgrade stage predates collections. A 0.6
                    # fixture already has a pin. Exercise its unmodified
                    # store separately, and model the older format here.
                    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='library'").fetchone():
                        assert db.execute("SELECT count(*) FROM library").fetchone() == (1,)
                        had_card = True
                        db.execute("DELETE FROM library")
                    prefs = dict(destination=str(root), parallel=4, per_host=1, automatic=False)
                    db.execute("INSERT OR REPLACE INTO queue(id,payload) VALUES(0,?)", (json.dumps(prefs),))
            mode = "refusal" if refuse_key and stage == "save" else stage
            result = subprocess.run([binary, str(root), base, extractor, f"outline-{mode}"],
                                    capture_output=True, timeout=25)
            assert result.returncode == 0, (stage, result.returncode, result.stderr[-1000:])
            journal = b"".join(p.read_bytes() for p in root.glob("store*"))
            for secret in (link, once, twice, other, b64(SHARE), sample.key, "private-post-text",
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
        return had_card


def check(binary, extractor, previous=None):
    if previous:
        legacy = [(previous, "save"), (binary, "upgrade"), (binary, "start"), (binary, "done")]
        if exercise(legacy, extractor):
            # The start stage checks the previously pinned title and collection.
            exercise([(previous, "save"), (binary, "start"), (binary, "done")], extractor)
            print("Unchanged pinned Stash, title and collection survived the build change")
        exercise([(previous, "save"), (previous, "start"), (binary, "done")], extractor)
        print("Stash upgrade before and after transfer, preferences, opt-in defaults and history passed")
        return
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([binary, work, "http://127.0.0.1:0", "", "availability"], check=True, timeout=30)
    print("Automatic checks, ⌘R, menu, retry, offline, wait, return and replacement without transfers passed")
    for encoded in (False, True):
        exercise([(binary, step) for step in ("save", "start", "done")], extractor, encoded=encoded)
    print("Native Stash, paste and review, failed replacement, draft recovery, three launches, undo and selective download passed")


if __name__ == "__main__":
    check(*sys.argv[1:])
