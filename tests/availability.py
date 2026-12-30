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

from urllib.parse import parse_qs, urlsplit

from mega import File, SHARE, aes, attr, b64
from origin import _Handler, ThreadingHTTPServer


def log(*args):
    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), *args, flush=True)


def nested(binary, wait=0):
    sample = File(111)
    stamps = []
    calls = []
    errors = []
    listings = {}
    directory = bytes(range(17, 33))
    group_key = "root0000:" + b64(aes(directory, SHARE, "ecb"))
    file_key = "root0000:" + b64(aes(sample.raw, SHARE, "ecb"))
    names = [attr(f"Frame {n}.dat", bytes(range(16))) for n in range(48)]
    for i in range(6):
        label = f"Visible {i}" if i in (1, 4) else f"Hidden {i}"
        tree = [{"h": h, "p": p, "t": 1, "a": attr(name, directory), "k": group_key}
                for h, p, name in (("root0000", "", label), ("nest0000", "root0000", "North"),
                                  ("nest0001", "nest0000", "Plates"))]
        tree.extend({"h": f"Leaf{1000+i*48+n}", "p": "nest0001", "t": 0, "s": 111,
                     "a": name, "k": file_key} for n, name in enumerate(names))
        listings[f"Tree{1000+i}"] = tree

    class Origin(_Handler):
        def do_GET(self):
            errors.append("Unexpected payload")
            self._send(400, {})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            name = parse_qs(urlsplit(self.path).query).get("n", [""])[0]
            if name not in listings or payload != [{"a": "f", "r": 1, "c": 1}]:
                errors.append("Expected only a folder listing")
                return self._send(400, {})
            calls.append(name)
            stamps.append(time.monotonic())
            if wait and len(calls) == 1:
                return self._send(429, {"Retry-After": str(wait)})
            tree = listings[name]
            if name == "Tree1000" and calls.count(name) == 1:
                tree = [e for e in tree if e["h"] != "Leaf1000"]
            self._send(200, {}, json.dumps([{"f": tree}]).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server, tempfile.TemporaryDirectory() as work:
        thread = threading.Thread(target=server.serve_forever, args=(.05,))
        thread.start()
        folder = Path(work)
        try:
            (folder / "test-key").write_bytes(secrets.token_bytes(32))
            (folder / "sample-key").write_text(sample.key)
            (folder / "tree-key").write_text(b64(SHARE))
            url = f"http://127.0.0.1:{server.server_port}"
            run = subprocess.run([binary, folder, url, "", "outline-watch"], capture_output=True, timeout=30)
            assert run.returncode == 0 and not errors, (errors, calls, run.stderr[-650:])
            assert len(calls) == 12, calls
            if wait:
                elapsed = stamps[1] - stamps[0]
                assert elapsed >= wait, ("early metadata request", elapsed)
                log("PASS automatic resumption after a", wait, "second host wait, next request at", round(elapsed, 3))
            for part in (calls[:6], calls[6:]):
                assert set(part[:2]) == {"Tree1001", "Tree1004"} and set(part) == set(listings), calls
            with sqlite3.connect(folder / "store") as db:
                assert db.execute("SELECT COUNT(*) FROM queue WHERE id>0").fetchone() == (0,)
                assert db.execute("SELECT COUNT(*) FROM history").fetchone() == (0,)
                rows = [json.loads(row[0]) for row in db.execute("SELECT payload FROM stash ORDER BY id")]
            assert len(rows) == 288 and len({r["listing"] for r in rows}) == 6
            assert all(r["checked_at"] and r["state"] == "Ready" and r["group"].endswith("/North/Plates")
                       and r["name"] == f"Frame {i % 48}.dat" for i, r in enumerate(rows))
            journal = (folder / "store").read_bytes()
            assert all(key.encode() not in journal for key in [sample.key, b64(SHARE)])
            assert not list(folder.glob(".moro-*")) and not list(folder.glob("*.dat"))
            log("PASS nested", calls, "two visible folders first, 288 files twice, one disappearance, zero transfers")
        finally:
            server.shutdown()
            thread.join()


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
    if not args.extended and not args.full:
        nested(args.binary)
        nested(args.binary, wait=2)
    verify(args.binary, args.extended, args.full)
