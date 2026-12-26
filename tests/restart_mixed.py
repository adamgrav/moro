"""Interrupt two active writers and a quota timer in one durable queue.

Only generated data, synthetic keys, test-only workers and loopback are used.
The first kill also leaves the stub decoder alive. Later runs use real 7-Zip.
"""
import argparse
from contextlib import closing, contextmanager
import io
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile

from mega import File
from origin import _Handler, ThreadingHTTPServer


def journal(root):
    with closing(sqlite3.connect(root / "store")) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        queue = [json.loads(row[0]) for row in db.execute("SELECT payload FROM queue ORDER BY id")]
        assert len(queue) == 4
        return queue[0], queue[1:]


@contextmanager
def worker(args, base, root, decoder):
    process = subprocess.Popen([args.binary, base, root, "endurance", decoder])

    def until(check):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            assert process.poll() is None, process.returncode
            try:
                result = check()
            except FileNotFoundError:
                result = False
            if result:
                return result
            time.sleep(.015)
        raise AssertionError(f"Stalled at line {check.__code__.co_firstlineno}")

    try:
        yield process, until
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


def exercise(args, root, trial):
    web = bytes(range(251)) * 15000
    part = 2097163 + trial
    share = File(1111111, "Share.bin", index=trial % 95)
    cut = 393441 + trial
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as store:
        store.writestr("Notes/readme.txt", b"fixture")
    web_done, share_done, limited = (threading.Event() for _ in range(3))
    web_gets, share_gets, tickets = [], [], []

    class Handler(_Handler):
        def do_POST(self):
            request, = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert request["p"] == "file0001"
            info = {"s": len(share.data), "at": share.attr}
            if "g" in request:
                tickets.append(time.monotonic())
                if len(tickets) == 1:
                    self._send(200, {}, b'[{"e":-17,"tl":3}]')
                    limited.set()
                    return
                info["g"] = base + "/content"
            self._send(200, {}, json.dumps([info]).encode())

        def prefix(self, headers, data, count, event):
            self._send(200, headers, data[:count], length=len(data))
            event.wait(35)
            self.close_connection = True

        def do_GET(self):
            if self.path == "/Kit.zip":
                assert limited.wait(10)
                # The decoder marker signals a later queue tick than the wait.
                time.sleep(.15)
                return self._send(200, {}, archive.getvalue())
            if self.path == "/Web.bin":
                offset = int(self.headers.get("Range", "bytes=0-")[6:-1])
                web_gets.append(offset)
                headers = {"ETag": '"web"'}
                if len(web_gets) == 1:
                    return self.prefix(headers, web, part, web_done)
                assert self.headers["If-Range"] == headers["ETag"]
                headers["Content-Range"] = f"bytes {offset}-{len(web) - 1}/{len(web)}"
                return self._send(206, headers, web[offset:])
            assert self.path.startswith("/content/")
            lo, hi = map(int, self.path.split("/")[-1].split("-"))
            assert hi == len(share.data) - 1
            share_gets.append(lo)
            if len(share_gets) == 1:
                return self.prefix({}, share.content, cut, share_done)
            return self._send(200, {}, share.content[lo:])

    def partial(size):
        return next((f for f in root.glob(".moro-*/partial") if f.stat().st_size == size), None)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(.02,))
        thread.start()
        (root / "test-key").write_bytes(secrets.token_bytes(32))
        links = f"https://mega.nz/file/file0001#{share.key}\n{base}/Web.bin\n{base}/Kit.zip"
        incoming = root / "batch-1"
        incoming.write_text(links)
        marker = None
        try:
            with worker(args, base, root, args.stub) as (_, until):
                prefix = until(lambda: partial(part))
                marker = until(lambda: next(root.glob(".moro-*/output/writer"), None))
                until(lambda: marker.read_bytes() == b"busy")
                checkpoint = json.loads(prefix.with_name("validator").read_text())["saved"]
                assert 1048576 <= checkpoint < part
                assert len(tickets) == 1 and not share_gets
            web_done.set()
            incoming.unlink()
            prefs, rows = journal(root)
            assert prefs["mega_after"] > 0 and sum(bool(row.get("expansion")) for row in rows) == 1
            # A user claims the names between attempts.
            (root / "Web.bin").write_bytes(b"other")
            (root / "Kit").mkdir()
            (root / "Kit/kept").write_bytes(b"other")
            with worker(args, base, root, args.extractor) as (_, until):
                until(lambda: (root / "Web-1.bin").exists())
                assert web_gets == [0, checkpoint]
                assert marker.read_bytes() == b"busy"
                (marker.parent / "release").touch()
                until(lambda: (root / "Kit-1/Notes/readme.txt").exists())
                until(lambda: partial(cut))
                assert tickets[1] - tickets[0] >= 3
                assert not (root / "Share.bin").exists()
            share_done.set()
            journal(root)
            (root / "Share.bin").write_bytes(b"other")
            with worker(args, base, root, args.extractor) as (proc, until):
                until(lambda: (root / "done-1").is_file())
                (root / "stop").touch()
                assert proc.wait(timeout=10) == 0
            prefs, rows = journal(root)
            assert not prefs.get("mega_after") and len(tickets) == 3
            assert all(row.get("finished") and not row.get("sealed") and not row.get("issue") for row in rows)
            assert share_gets == [0, cut // 16 * 16]
            assert web_gets == [0, checkpoint]
            for filename in ("Share.bin", "Web.bin", "Kit/kept"):
                assert (root / filename).read_bytes() == b"other"
            assert (root / "Web-1.bin").read_bytes() == web
            assert (root / "Kit.zip").read_bytes() == archive.getvalue()
            assert (root / "Kit-1/Notes/readme.txt").read_bytes() == b"fixture"
            assert (root / "Share-1.bin").read_bytes() == share.data
            assert not list(root.glob(".moro-*")) and not list(root.glob("*-2*"))
        finally:
            if marker and marker.exists():
                (marker.parent / "release").touch(exist_ok=True)
            web_done.set()
            share_done.set()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("extractor")
    parser.add_argument("stub")
    parser.add_argument("--trials", type=int, default=1)
    args = parser.parse_args()
    assert 0 < args.trials <= 1000
    for i in range(args.trials):
        with tempfile.TemporaryDirectory() as tmp:
            exercise(args, Path(tmp).resolve(), i)
        print(f"Mixed queue, orphan decoder, quota, two mid-transfer kills and collisions passed {i + 1}")
