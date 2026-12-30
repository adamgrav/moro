"""Run a mixed queue against loopback with periodic forced termination.

The rig owns one disposable SQLite database from the first to the last batch.
Its binary may be replaced atomically between kills for a cross-build run.
"""
import argparse
from collections import Counter
import contextlib
import os
from types import SimpleNamespace
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile

from mega import File
from origin import _Handler, ThreadingHTTPServer


def log(*args):
    print(datetime.now(timezone.utc).isoformat(timespec="seconds"), *args, flush=True)


def sample(process, rows):
    """Resource checks belong to the private test process only."""
    pid = str(process.pid)
    try:
        rss = subprocess.check_output(["/bin/ps", "-p", pid, "-o", "rss="], timeout=8)
        files = subprocess.check_output(["/usr/sbin/lsof", "-a", "-nP", "-p", pid, "-Ff"],
                                        timeout=8, stderr=subprocess.DEVNULL)
        count = sum(x.startswith(b"f") and x[1:].isdigit() for x in files.splitlines())
        log("sample", rows, "rows", int(rss), "KiB", count, "descriptors")
    except (subprocess.SubprocessError, OSError, ValueError) as ex:
        log("resource_sample_skipped", rows, type(ex).__name__)


def posts_for(n, base, sources):
    """Supply one Snahp-shaped document per source using the smoke host's loopback overrides."""
    pages = {}
    sibling = f'<a href="{base}/unexpected-{n}">Unrelated</a><input name="Pass1">'
    skip = f'<aside id="nav">{sibling}</aside>'
    for index, source in enumerate(sources):
        encoded = source.replace("#", "&#35;").replace("Part-", "Part&#45;")
        anchor = f'<a href="{encoded}">Résumé &amp; notes</a>'
        content = [f'<div id=content>{skip}{anchor}</div>{sibling}',
                   f'<p id=content>{anchor}<p>{sibling}',
                   f'<ul><li id=content>{anchor}<li>{sibling}</ul>',
                   f'<section id=CONTENT>{source}</section>{sibling}',
                   f'<article id=content><!--omit-->{anchor}{anchor}{skip}</article>']
        pages[f"/reader/{n}/{index}"] = content[(n + index) % len(content)].encode("utf-8")
    return pages


def exercise(args, folder):
    (folder / "test-key").write_bytes(secrets.token_bytes(32))
    drops = []
    quota = []
    results = {}
    posts = {}
    seen = []
    deaths = pending_at_kill = 0
    traffic = Counter()
    failures = []
    binding = SimpleNamespace(mode="endurance", host="127.0.0.1", handshakes=[], refuse=0)

    class Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address):
            failures.append("handler failure")
            super().handle_error(request, client_address)

    class Handler(_Handler):
        def setup(self):
            if self.server.tunnel:
                # The tunnel terminates here. No forwarded sockets or live endpoints.
                from paths import handshake
                self.request.settimeout(10)
                assert handshake(self.request, binding, args.route)
            super().setup()

        def check_path(self, purpose):
            tunnel = purpose in ("ticket", "body") and args.route in ("connect", "socks5h")
            assert self.server.tunnel == tunnel, (purpose, self.server.tunnel, tunnel)
            assert self.headers["Host"] == f"127.0.0.1:{binding.port}"
            assert not self.headers.get("Proxy-Authorization")
            traffic[purpose] += 1

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply = []
            for item in request:
                self.check_path("ticket" if "g" in item else "inspect")
                assert item["p"] == key
                info = {"s": len(file.data), "at": file.attr}
                if "g" in item:
                    info["g"] = base + "/content"
                    if n % 2 and not quota:
                        info = {"e": -17, "tl": 2}
                        quota.append(time.monotonic())
                reply.append(info)
            self._send(200, {}, json.dumps(reply).encode())

        def do_GET(self):
            self.check_path("post" if self.path.startswith("/reader/") else "body")
            if self.path.startswith("/reader/"):
                assert self.path in posts
                return self._send(200, {"Content-Type": "text/html; charset=utf-8"}, posts.pop(self.path))
            if self.path.startswith("/content/"):
                assert self.path == f"/content/0-{len(file.data)-1}"
                if not n % 2 and not quota:
                    quota.append(time.monotonic())
                    return self._send(509, {"X-MEGA-Time-Left": "2"})
                quota.append(time.monotonic())
                return self._send(200, {}, file.content)
            if self.path == f"/Kit-{n}.zip":
                return self._send(200, {}, archive.getvalue())
            assert self.path == f"/Part-{n}.bin"
            offset = int(self.headers["Range"][6:-1]) if "Range" in self.headers else 0
            drops.append(offset)
            headers = {"ETag": f'"payload-{n}"'}
            if len(drops) == 1:
                headers["Connection"] = "close"
                self.close_connection = True
                return self._send(200, headers, raw[:65713], length=len(raw))
            assert offset == 65713 and self.headers["If-Range"] == headers["ETag"]
            headers["Content-Range"] = f"bytes {offset}-{len(raw)-1}/{len(raw)}"
            self._send(206, headers, raw[offset:])

    def launch():
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        env["no_proxy"] = "*"
        if args.window:
            return subprocess.Popen([args.binary, folder, base, args.extractor, "endurance"], env=env)
        return subprocess.Popen([args.binary, base, folder, "endurance", args.extractor], env=env)

    def wait_for(ready):
        deadline = time.monotonic() + 40
        while not ready():
            assert process.poll() is None, (n, process.returncode)
            assert time.monotonic() < deadline, (n, drops, quota)
            time.sleep(.025)

    with contextlib.ExitStack() as stack:
        def listen(tunnel):
            server = stack.enter_context(Server(("127.0.0.1", 0), Handler))
            server.tunnel = tunnel
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
            thread.start()
            stack.callback(thread.join)
            stack.callback(server.shutdown)
            return server.server_port

        binding.port = listen(False)
        base = f"http://127.0.0.1:{binding.port}"
        if args.route:
            setting = "direct" if args.route == "direct" else f"{args.route}:{listen(True)}"
            (folder / "DownloadPath").write_text(setting)
            if args.failover:
                # A private bound socket with no listener refuses every
                # primary connection. Only the application can choose the
                # healthy backup. No other process can acquire this port.
                blocked = stack.enter_context(socket.socket())
                blocked.bind(("127.0.0.1", 0))
                primary = "connect" if args.route == "socks5h" else "socks5h"
                (folder / "Primary").write_text(f"{primary}:{blocked.getsockname()[1]}")
        process = launch()
        start = time.time()
        log("starting", args.cycles, "mixed batches")
        try:
            for n in range(1, args.cycles+1):
                if args.until and time.time() + 45 >= args.until:
                    break
                started = time.time()
                raw = bytes([n % 256]) * (160000 + n)
                file = File(130997 + n, f"Share-{n}.bin", index=n % 99)
                archive = io.BytesIO()
                message = f"Batch {n}".encode()
                with zipfile.ZipFile(archive, "w") as store:
                    store.writestr("Notes/readme.txt", message)
                key = f"file{n:04d}"
                bundle = f"https://mega.nz/file/{key}#{file.key}\n{base}/Part-{n}.bin\n{base}/Kit-{n}.zip"
                if args.posts:
                    posts = posts_for(n, base, bundle.splitlines())
                    bundle = "\n".join(f"https://lnk.snahp.eu{path}" for path in posts)
                drops.clear()
                quota.clear()
                (folder / "next").write_text(bundle)
                (folder / "next").rename(folder / f"batch-{n}")
                extracted = folder / f"Kit-{n}/Notes/readme.txt"
                if args.crash_every and n % args.crash_every == 0:
                    wait_for(lambda: extracted.exists() and drops and quota)
                    pending_at_kill += int(len(drops) == 1 and len(quota) == 1)
                    process.kill()
                    process.wait(timeout=5)
                    deaths += 1
                    (folder / f"batch-{n}").unlink()
                    process = launch()
                wait_for(lambda: (folder / f"done-{n}").is_file())
                assert not failures, (n, failures)
                assert not posts, (n, "unread post")
                assert drops == [0, 65713], drops
                assert len(quota) == 2 and quota[1] - quota[0] >= 2, quota
                expected = {f"Part-{n}.bin": raw, file.name: file.data, f"Kit-{n}.zip": archive.getvalue(),
                            f"Kit-{n}/Notes/readme.txt": message}
                for name, payload in expected.items():
                    assert (folder / name).read_bytes() == payload, name
                leftovers = list(folder.glob(".moro-*"))
                assert not leftovers, (n, deaths, [
                    sorted(child.name for child in path.iterdir()) if path.is_dir() and not path.is_symlink()
                    else "replaced" for path in leftovers
                ])
                results.update({name: hashlib.sha256(payload).digest() for name, payload in expected.items()})
                seen.append(n)
                if args.observe_every and (n == 1 or n % args.observe_every == 0):
                    sample(process, 3 * n)
                log("verified", n, "jobs", 3*n, "relaunches", deaths, "quota_s", round(quota[1]-quota[0], 3))
                delay = started + args.interval - time.time()
                if n < args.cycles and delay > 0:
                    if args.until:
                        delay = min(delay, max(0, args.until - time.time() - 44))
                    if delay:
                        time.sleep(delay)
            (folder / "stop").touch()
            # An otherwise idle AppKit run loop can sleep for ten seconds.
            assert process.wait(timeout=20 if args.window else 10) == 0
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    assert seen and not failures
    with sqlite3.connect(folder / "store") as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        rows = [json.loads(row[0]) for row in db.execute("SELECT payload FROM queue WHERE id > 0")]
        receipts = dict(db.execute("SELECT fingerprint, finished FROM history"))
        assert not db.execute("SELECT 1 FROM passwords LIMIT 1").fetchone()
        assert not db.execute("SELECT 1 FROM library LIMIT 1").fetchone()
    assert len(rows) == 3*len(seen) == len(receipts)
    assert receipts == {row["fingerprint"]: row["finished"] for row in rows}
    assert all(not job.get("sealed") and job.get("finished") and not job.get("issue") for job in rows)
    assert {Path(job["target"]).name for job in rows} == {name for name in results if "/" not in name}
    assert all(hashlib.sha256((folder / name).read_bytes()).digest() == digest for name, digest in results.items())
    if args.route:
        kind = {"direct": "Direct", "connect": "Connect", "socks5h": "Socks5h"}[args.route]
        assert all(row["path"]["kind"] == kind for row in rows), rows[0]["path"]
        if args.route != "direct":
            assert binding.handshakes and all(row["path"]["port"] == int(setting.split(":")[1]) for row in rows)
        assert all(bool(job.get("on_backup")) == args.failover for job in rows)
        if args.failover:
            assert all(job.get("backup") is None for job in rows)
            log("one switch per file on", len(rows), "jobs. The primary listener was unavailable")
        assert traffic["inspect"] == len(seen) and traffic["post"] == (3*len(seen) if args.posts else 0)
        assert traffic["ticket"] == 2*len(seen) and traffic["body"] == 4*len(seen) + len(seen)//2
        log("route", args.route, "tunnels", len(binding.handshakes), "verified", dict(traffic))
    if args.posts:
        log("post documents read", 3 * len(seen))
    log("kills while both retries pending", pending_at_kill, "of", deaths)
    log("PASS", len(rows), "jobs", deaths, "forced restarts", round(time.time()-start), "seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("extractor")
    parser.add_argument("--route", choices=("direct", "connect", "socks5h"), help="instrument the download path")
    parser.add_argument("--failover", action="store_true", help="use the selected tunnel as a backup to a refused port")
    parser.add_argument("--window", action="store_true", help="use desk.smoke with an invisible AppKit window")
    parser.add_argument("--posts", action="store_true", help="pass every link through a local protected post")
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--interval", type=float, default=0, help="seconds between batch starts")
    parser.add_argument("--crash-every", type=int, default=2)
    parser.add_argument("--observe-every", type=int, default=0, help="sample RSS and descriptor counts every N batches")
    parser.add_argument("--until", type=float, help="optional Unix time limit")
    options = parser.parse_args()
    if options.failover and options.route not in ("socks5h", "connect"):
        parser.error("--failover needs a working --route socks5h or --route connect")
    if options.posts and not options.window:
        parser.error("--posts needs the window host and its local post server")
    assert 0 < options.cycles <= 6000 and options.interval >= 0
    with tempfile.TemporaryDirectory() as temp:
        exercise(options, Path(temp).resolve())
