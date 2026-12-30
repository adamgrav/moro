"""Let a resumable partial outlive the usual retry budget on real clocks.

Use the invisible AppKit endurance host, no test time or database edits.
A closed local port simulates a prolonged outage for one file. Two other
downloads must finish. Relaunch twice and cut the first returning response.
"""
import argparse
from contextlib import closing, ExitStack
from http.server import HTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time

from endurance import log
from origin import _Handler, ThreadingHTTPServer, UNEVEN

CUT = 852009
TAG = '"unchanged"'


def rows(folder):
    # The app keeps an exclusive lock. Read a stable snapshot of this
    # fixture's tiny database and WAL. Never open the live files in SQLite.
    def snapshot():
        return {p.name: p.read_bytes() for p in (folder / "store", folder / "store-wal") if p.exists()}

    for _ in range(10):
        state = snapshot()
        if state == snapshot():
            break
    else:
        raise AssertionError("changing journal")
    assert "store" in state
    with tempfile.TemporaryDirectory() as copy:
        for name, data in state.items():
            (Path(copy) / name).write_bytes(data)
        with closing(sqlite3.connect(Path(copy) / "store")) as db:
            return [json.loads(r[0]) for r in db.execute("SELECT payload FROM queue WHERE id>0")]


def exercise(binary, extractor, folder, periods, replacement):
    # A new representation starts from zero. Its first durable checkpoint
    # can be smaller than the old version's when the connection drops again.
    second = 423773 if replacement else 1229113
    data = UNEVEN[::-1] if replacement else UNEVEN
    tag = '"replacement"' if replacement else TAG
    (folder / "test-key").write_bytes(secrets.token_bytes(32))
    (folder / "DownloadPath").write_text("direct")
    controls = {"one.bin": b"one", "two.bin": b"two"}
    requests = []
    others = []

    class Control(_Handler):
        def do_GET(self):
            name = self.path[1:]
            others.append(name)
            self.close_connection = True
            self._send(200, {"Connection": "close"}, controls[name])

    class Partial(_Handler):
        def do_GET(self):
            requests.append((self.path, self.headers.get("Range"), self.headers.get("If-Range")))
            headers = {"ETag": TAG, "Connection": "close"}
            self.close_connection = True
            if len(requests) == 1:
                # Close only this listener, retaining the bound port as a
                # nonlistener while the active response is still open.
                origin.server_close()
                origin.socket = socket.socket()
                origin.server_bind()
                self._send(200, headers, UNEVEN[:CUT], length=len(UNEVEN))
                return
            headers["ETag"] = tag
            if replacement and len(requests) == 2:
                self._send(200, headers, data[:second], length=len(data))
                return
            start = CUT if len(requests) == 2 else second
            end = second if start == CUT else len(data)
            headers["Content-Range"] = f"bytes {start}-{len(data)-1}/{len(data)}"
            self._send(206, headers, data[start:end], length=len(data)-start)

    def launch():
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        env["no_proxy"] = "*"
        return subprocess.Popen([binary, folder, base, extractor, "endurance"], env=env)

    def quit_child():
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)

    started = time.monotonic()
    with ExitStack() as stack:
        healthy = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Control))
        origin = stack.enter_context(HTTPServer(("127.0.0.1", 0), Partial))
        thread = threading.Thread(target=healthy.serve_forever, args=(.1,))
        thread.start()
        stack.callback(thread.join)
        stack.callback(healthy.shutdown)
        base = f"http://127.0.0.1:{origin.server_port}"
        other = f"http://127.0.0.1:{healthy.server_port}"
        batch = folder / "batch-1"
        batch.write_text("\n".join([base + "/partial.bin"] + [f"{other}/{k}" for k in controls]))
        child = launch()
        stack.callback(quit_child)
        origin.timeout = 35
        origin.handle_request()
        assert requests == [("/partial.bin", None, None)], requests
        batch.unlink()
        count = previous = level = 0
        deadline = time.monotonic() + 180
        while count < periods:
            assert child.poll() is None and time.monotonic() < deadline, (child.poll(), count)
            waiting, = [j for j in rows(folder) if j["name"] == "partial.bin"]
            assert waiting["phase"] not in ("Failed", "Paused", "Done"), waiting["phase"]
            if waiting["phase"] != "Waiting" or waiting["after"] == previous:
                time.sleep(.25 if not count else 1)
                continue
            assert waiting["bytes"] == CUT and waiting["wait_reason"] == "Transport", (
                waiting["bytes"], waiting["wait_reason"])
            failures = waiting["failures"]
            previous = waiting["after"]
            delay = previous - int(time.time())
            log("retry level", failures, "delay", delay, "seconds", waiting["bytes"], "bytes")
            level = min(level + 1, 5)
            assert failures == level, (failures, level)
            expected = (3, 10, 30, 90, 300)[level - 1]
            assert expected - 2 <= delay <= expected + 1, (level, delay)
            if level == 4:
                quit_child()
                child = launch()
                log("relaunched during 90-second wait")
            deadline = time.monotonic() + 410
            if failures < 5:
                continue
            count += 1
            assert all((folder / k).read_bytes() == v for k, v in controls.items())
            if count == 1:
                quit_child()
                child = launch()
                log("relaunched with unreachable origin and two completed files")
            if count < periods:
                time.sleep(20)
                held, = [j for j in rows(folder) if j["name"] == "partial.bin"]
                assert held["phase"] == "Waiting" and held["after"] == previous, held["phase"]
                assert child.poll() is None
                time.sleep(max(0, previous - time.time() - 3))
        origin.server_activate()
        origin.timeout = 350
        log("restored listener, waiting for automatic resume")
        origin.handle_request()
        assert requests[1:] == [("/partial.bin", f"bytes={CUT}-", TAG)], requests
        assert time.time() + 1 >= previous, "retry before scheduled time"
        log("cut the returning response at", second, "with", tag)
        limit = time.monotonic() + 6
        while True:
            retry, = [j for j in rows(folder) if j["name"] == "partial.bin"]
            if retry["phase"] == "Waiting" and retry["after"] != previous:
                break
            assert retry["phase"] != "Failed" and time.monotonic() < limit, retry["phase"]
            time.sleep(.025)
        assert retry["bytes"] == second and retry["failures"] == 1
        assert retry["wait_reason"] == "Transport" and 1 <= retry["after"] - int(time.time()) <= 4
        origin.timeout = 35
        origin.handle_request()
        assert time.time() + 1 >= retry["after"], "early retry on returning connection"
        assert requests[2:] == [("/partial.bin", f"bytes={second}-", tag)], requests
        (folder / "stop").touch()
        assert child.wait(timeout=35) == 0
        assert (folder / "done-1").is_file()
        assert (folder / "partial.bin").read_bytes() == data
        assert not list(folder.glob(".moro-*"))
        final = rows(folder)
        assert len(final) == 3 and all(j["phase"] == "Done" and not j.get("sealed") for j in final)
        assert sorted(others) == sorted(controls)
        log("PASS", periods, "slow intervals, conditional resumes at", CUT, "and", second, "after",
            round(time.monotonic()-started), "seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("extractor")
    parser.add_argument("--periods", type=int, default=2)
    parser.add_argument("--replacement", action="store_true", help="return HTTP 200 with a new ETag after the outage")
    args = parser.parse_args()
    if args.periods < 2:
        parser.error("Use two or more slow retry intervals")
    with tempfile.TemporaryDirectory() as root:
        exercise(args.binary, args.extractor, Path(root).resolve(), args.periods, args.replacement)
