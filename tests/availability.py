"""Exercise unattended Stash checks on a real AppKit event loop, entirely on loopback."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time

from mega import File, attr
from origin import _Handler, ThreadingHTTPServer


def log(*args):
    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), *args, flush=True)


def verify(binary, extended, full):
    sample = File(111)
    total = 20000 if full else 270
    files = [f"Fil{10000+i}" if full else f"File{1000+i}" for i in range(total)]
    # Reuse 270 encrypted titles in the full fixture, so the 20,000
    # independent imports also exercise bulk renames and repeated names.
    titles = [f"File{1000+i}.dat" for i in range(270)]
    encoded = [attr(name, bytes(range(16))) for name in titles]
    records = {name: {"s": 111, "at": encoded[i % len(titles)]} for i, name in enumerate(files)}
    counts = Counter()
    seen = defaultdict(list)
    calls = []
    errors = []
    # Four bookmarks exercise progressively longer retry schedules.
    delays = [240, 900, 3600, 21600]
    failures = {name: i+1 for i, name in enumerate(files[:4])}

    class Origin(_Handler):
        def do_GET(self):
            errors.append("Unexpected payload")
            self._send(400, {})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not (1 <= len(payload) <= 32 and all(set(e) == {"a", "p"} and e["a"] == "g"
                                                    and e["p"] in records for e in payload)):
                errors.append("Expected only metadata")
                return self._send(400, {})
            batch = [e["p"] for e in payload]
            calls.append(batch)
            answer = []
            now = time.time()
            for name in batch:
                seen[name].append(now)
                counts[name] += 1
                if counts[name] <= failures.get(name, 0):
                    answer.append(-3)
                elif name == files[5] and counts[name] == 1:
                    answer.append(-9)  # unavailable once, then back but no longer checked
                else:
                    answer.append(records[name])
            if not full or len(calls) == 1 or len(calls) % 25 == 0:
                log("request", len(calls), "entries", len(batch), "first", batch[0], "total", counts.total())
            self._send(200, {}, json.dumps(answer).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server, tempfile.TemporaryDirectory() as work:
        thread = threading.Thread(target=server.serve_forever, args=(.05,))
        thread.start()
        folder = Path(work)
        try:
            if full:
                (folder / "full").touch()
            (folder / "test-key").write_bytes(secrets.token_bytes(32))
            (folder / "sample-key").write_text(sample.key)
            url = f"http://127.0.0.1:{server.server_port}"
            proc = subprocess.Popen([binary, folder, url, "", "outline-watch"])
            try:
                start = time.monotonic()
                def wait_for(goal, seconds):
                    while not goal():
                        assert proc.poll() is None and not errors, (proc.returncode, errors)
                        assert time.monotonic() - start < seconds, (len(calls), counts.total())
                        time.sleep(5 if seconds > 600 else .25)
                wait_for(lambda: counts.total() >= total, 210 if full else 90)
                assert [len(c) for c in calls] == [min(32, total-i) for i in range(0, total, 32)]
                assert calls[0][0] == files[-1] and counts == Counter(files)
                log("First pass", len(calls), "metadata requests, visible row first in",
                    round(time.monotonic() - start, 2), "seconds")
                if extended:
                    # Three ordinary six-hour refreshes. The longest transient
                    # case settles at about 7h19m and is checked again at 13h19m.
                    wait_for(lambda: all(counts[f] >= 4 for f in files[4:]), 19 * 3600)
                (folder / "stop").touch()
                assert proc.wait(timeout=30) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
            assert not errors, errors
            with sqlite3.connect(folder / "store") as db:
                assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                assert db.execute("SELECT COUNT(*) FROM queue WHERE id>0").fetchone() == (0,)
                assert db.execute("SELECT COUNT(*) FROM history").fetchone() == (0,)
                items = [json.loads(row[0]) for row in db.execute("SELECT payload FROM stash ORDER BY id")]
            assert len(items) == total
            assert not list(folder.glob(".moro-*")) and not list(folder.glob("*.dat"))
            assert [v["id"] for v in items] == list(range(1, total+1))
            assert len({v["collection"] for v in items}) == total
            assert sample.key.encode() not in (folder / "store").read_bytes()
            if extended:
                for name in files:
                    waits = delays[:failures.get(name, 0)]
                    assert counts[name] >= len(waits) + 2
                    for i, (a, b) in enumerate(zip(seen[name], seen[name][1:])):
                        expected = waits[i] if i < len(waits) else 21600
                        assert expected - 1.1 <= b - a <= expected + 180, (name, i, b - a, expected)
                assert all(not v.get("misses") and v["checked_at"] and not v.get("issue") for v in items)
                for name in files[:6]:
                    log(name, "intervals", [round(b-a, 2) for a, b in zip(seen[name], seen[name][1:])])
            else:
                assert [v["misses"] for v in items[:4]] == [1, 1, 1, 1]
                assert items[5]["issue"] and all(v["checked_at"] for v in items[4:])
                for i, item in enumerate(items):
                    if i >= 4 and i != 5:
                        assert item["name"] == titles[i % len(titles)]
            log("PASS", counts.total(), "observations,", len(calls), "metadata requests, zero transfers")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--full", action="store_true", help="use all 20,000 saved rows for one pass")
    size.add_argument("--extended", action="store_true", help="keep the window open through three six-hour refreshes")
    args = parser.parse_args()
    verify(args.binary, args.extended, args.full)
