"""Local public-share protocol fixture. All keys and bytes are synthetic.
LibreSSL encrypts independently of the app's CommonCrypto decryption.
"""
import base64
import contextlib
import json
from pathlib import Path
import subprocess
import sys
import secrets
import sqlite3
import time
import tempfile
import threading
from urllib.parse import urlsplit, parse_qs

from origin import _Handler, ThreadingHTTPServer


RANGE_BYTES = 4 * 1024**2
SOLO_BYTES = 2 * 1024**2


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def aes(data, key, mode="cbc", iv=bytes(16)):
    cmd = ["/usr/bin/openssl", "enc", "-aes-128-" + mode, "-nopad", "-K", key.hex()]
    if mode != "ecb":
        cmd += ["-iv", iv.hex()]
    return subprocess.run(cmd, input=data, capture_output=True, check=True).stdout


def padded(data):
    return data + bytes(-len(data) % 16)


def xor(x, y):
    return bytes(a ^ b for a, b in zip(x, y))


def attr(name, key):
    raw = b"MEGA" + json.dumps({"n": name}, ensure_ascii=False).encode()
    return b64(aes(padded(raw), key))


class File:
    def __init__(self, size, name="Blood orange 🍊.bin", data=None, index=0):
        key = bytes(range(index, index + 16))
        nonce = bytes(range(80 + index, 88 + index))
        self.name = name
        self.data = (bytes(range(251)) * (1 + size // 251))[:size] if data is None else data
        assert len(self.data) == size
        self.content = aes(self.data, key, "ctr", nonce + bytes(8))
        self.attr = attr(self.name, key)
        tags = []
        start = 0
        while start < size:
            span = min(8, len(tags) + 1) * 131072
            part = self.data[start:start + span]
            tags.append(aes(padded(part), key, iv=nonce * 2)[-16:])
            start += span
        tag = aes(b"".join(tags), key)[-16:] if tags else bytes(16)
        suffix = nonce + xor(tag[:4], tag[4:8]) + xor(tag[8:12], tag[12:16])
        self.raw = xor(key, suffix) + suffix
        self.key = b64(self.raw)


@contextlib.contextmanager
def serve(file, mode="", gate=None, *, ranges=None, bytes_per_sec=0, delayed=()):
    offsets = []
    calls = []
    overlap = threading.Event()
    streams = threading.Barrier(8, timeout=5)

    class Server(ThreadingHTTPServer):
        request_queue_size = 24

    class Handler(_Handler):
        def handle(self):
            # A failed range cancels peers, including idle keep-alive sockets.
            with contextlib.suppress(ConnectionResetError, BrokenPipeError):
                super().handle()

        def do_POST(self):
            path = urlsplit(self.path)
            assert path.path == "/cs"
            [item] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(item)
            if item["a"] == "f":
                assert parse_qs(path.query)["n"] == ["zzzzzzzz"]
                assert item["r"] == 1 and item["c"] == 1
                return self._send(200, {}, json.dumps([{"f": tree(file, mode)}]).encode())
            assert item["a"] == "g"
            if "n" in item:
                assert parse_qs(path.query)["n"] == ["zzzzzzzz"]
                assert item["n"] in ("xxxxxxxx", "yyyyyyyy")
            else:
                assert item["p"] == "xxxxxxxx"
            reply = {"s": len(file.data), "at": file.attr}
            if "g" in item:
                assert item["ssl"] == 2
                reply["g"] = f"{base}/blob/{len(calls)}"
            if mode == "oversize":
                reply["s"] = 2**60
            if mode == "quota":
                reply = {"e": -17, "tl": 321}
            if mode == "gone":
                reply = -9
            if mode == "bad":
                reply["at"] = "broken"
            self._send(200, {"Content-Type": "application/json"}, json.dumps([reply]).encode())

        def do_GET(self):
            assert self.path.startswith("/blob/")
            _, _, ticket, span = self.path.split("/")
            start, end = map(int, span.split("-"))
            assert 0 <= start <= end < len(file.data)
            offsets.append(start)
            if ranges is not None:
                ranges.setdefault(int(ticket), []).append((start, end))
            if ticket == "2" and start in delayed:
                time.sleep(.5)
            if mode == "silent-head" and (ticket != "1" or start > 0):
                return self._send(509, {"X-MEGA-Time-Left": "56"})
            if mode in ("silent-head", "stalled-quota") and start == 0:
                # A prefix permits other ranges, so the peer quota must
                # interrupt it. A header alone must wait for the real timer.
                silent = mode == "silent-head"
                self._send(200, {}, b"" if silent else file.content[:16384], length=end + 1)
                self.connection.settimeout(65 if silent else 4)
                with contextlib.suppress(ConnectionResetError):
                    self.connection.recv(1)
                self.close_connection = True
                return
            if mode == "time" or (mode in ("late-quota", "stalled-quota") and start > 0):
                return self._send(509, {"X-MEGA-Time-Left": "56"})
            data = memoryview(file.content)[start:end + 1]
            size = len(data)
            first_ticket = "2" if mode == "suffix-crash" else "1"
            if mode.startswith("suffix-") and ticket == first_ticket:
                if size > SOLO_BYTES:
                    # Only a single suffix can exceed the normal range.
                    assert start >= 18 * 1024**2 and end + 1 == len(file.data)
                    if mode == "suffix-cut":
                        return self._send(200, {}, data[:777777])
                    if mode == "suffix-quota":
                        return self._send(509, {"X-MEGA-Time-Left": "56"})
                    if mode == "suffix-corrupt":
                        data = bytes(data[:-1]) + bytes([data[-1] ^ 1])
                else:
                    # Long wait, quick delivery. The first eight requests
                    # must remain intact when a later refill changes size.
                    time.sleep(.55)
            if mode == "solo" and start < 16 * 1024**2:
                # The first response authorizes the other seven. Hold all
                # eight open to distinguish actual overlap from split GETs.
                assert size == SOLO_BYTES
                self._send(200, {}, data[:16384], length=size)
                streams.wait()
                self.wfile.write(data[16384:])
                return
            if bytes_per_sec:
                # A per-connection bottleneck with a separate clock per
                # request. Pace against absolute deadlines to avoid drift.
                self._send(200, {}, length=size)
                began = time.monotonic()
                for at in range(0, size, 65536):
                    block = data[at:at + 65536]
                    due = began + (at + len(block)) / bytes_per_sec
                    time.sleep(max(0, due - time.monotonic()))
                    self.wfile.write(block)
                return
            if mode == "ranges" and start > 0:
                # Hold one response until another connection requests a
                # later interval. A serial client cannot pass this gate.
                if start == RANGE_BYTES:
                    if not overlap.wait(4):
                        return self._send(503, {})
                else:
                    overlap.set()
            if mode == "late-cut" and ticket == "1" and start == RANGE_BYTES:
                # A peer advertises a shorter body and closes cleanly.
                # No later bytes may bridge this gap on disk or at retry.
                return self._send(200, {}, data[:777777])
            simple_crash = mode == "crash" and len(offsets) == 1
            if simple_crash or (mode == "suffix-crash" and ticket == "2" and size > SOLO_BYTES):
                self._send(200, {}, data[:777777], length=size)
                self.wfile.flush()
                gate.wait(timeout=12)
                self.close_connection = True
                return
            if mode in ("cut", "bad-prefix") and len(offsets) == 1:
                data = bytes(data[:777777])
                if mode == "bad-prefix":
                    data = data[:700000] + bytes([data[700000] ^ 1]) + data[700001:]
                self.close_connection = True
            if mode == "flaky" and len(data) > 40009:
                data = data[:40009]
                self.close_connection = True
            if mode == "corrupt" and end == len(file.data) - 1:
                data = bytes(data[:-1]) + bytes([data[-1] ^ 1])
            self._send(200, {}, data, length=size)

    with Server(("127.0.0.1", 0), Handler) as server:
        base = "http://127.0.0.1:%s" % server.server_port
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        worker.start()
        try:
            yield base, offsets, calls
        finally:
            server.shutdown()
            worker.join()


def check(binary, file, mode="", expected=None, *, delayed=()):
    ranges = {}
    with serve(file, mode, ranges=ranges, delayed=delayed) as (base, offsets, calls), tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "key").write_text("/file/xxxxxxxx#" + file.key)
        result = subprocess.run([binary, base, tmp, "flaky" if mode == "flaky" else "mega"], capture_output=True, timeout=15)
        assert calls, result
        if expected is not None:
            assert result.returncode == 1 and expected in result.stderr, result
            assert list(folder.iterdir()) == [folder / "key"]
        else:
            assert result.returncode == 0, (len(file.data), mode, result)
            assert (folder / file.name).read_bytes() == file.data
        cut_at = RANGE_BYTES if mode == "late-cut" else 0
        if mode.startswith("suffix-"):
            spans = sorted(ranges[1])
            assert_coverage(spans, 0, len(file.data))
            assert all(b-a+1 == SOLO_BYTES for a, b in spans[:-1])
            assert spans[-1][1] - spans[-1][0] + 1 > SOLO_BYTES, spans
            cut_at = spans[-1][0]
        if mode in ("cut", "late-cut", "suffix-cut"):
            resume = cut_at + 777776
            assert len(calls) == 2 and ranges[2][0][0] == resume, ranges
            assert_coverage(ranges[2], resume, len(file.data))
        if mode == "flaky":
            assert offsets == [0, 40000, 80000, 120000, 160000], offsets
        if mode in ("bad", "oversize"):
            assert not offsets
        return ranges


def assert_coverage(spans, start, size):
    """Exclusive cursor with inclusive range ends, regardless of arrival order."""
    for left, right in sorted(spans):
        assert left == start and left <= right < size, spans
        start = right + 1
    assert start == size, spans


def switches(binary):
    # A short first response forces a nonzero, block-aligned restart.
    # Delay two successive replies in each slot of the circular window.
    # The last two cases leave one byte beyond a full range or in total.
    resume = 777776
    file = File(resume + 32 * SOLO_BYTES + 1)
    for switch in (*range(1, 9), 23, 24):
        start = resume + switch * SOLO_BYTES
        spans = sorted(check(binary, file, "cut", delayed=(start - SOLO_BYTES, start))[2])
        assert all(hi-lo+1 == SOLO_BYTES for lo, hi in spans[:-1])
        assert len(spans) == 1 + min(switch + 8, 32), (switch, spans)
    print("MEGA resumed at every slot with complete, disjoint ranges")


def parallel(binary):
    # Multiple windows plus an uneven tail. One storage ticket per attempt.
    file = File(24 * 1024**2 + 37)
    spans = check(binary, file, "ranges")
    assert list(spans) == [1] and spans[1][0][0] == 0, spans
    assert len(spans[1]) > 4 and max(b - a + 1 for a, b in spans[1]) <= RANGE_BYTES, spans
    assert_coverage(spans[1], 0, len(file.data))
    denied = check(binary, file, "time", b"Quota 56")
    assert denied == {1: [(0, RANGE_BYTES - 1)]}, denied
    delayed = check(binary, file, "late-quota", b"Quota 56")
    assert list(delayed) == [1] and len(delayed[1]) > 1, delayed
    check(binary, file, "stalled-quota", b"Quota 56")
    check(binary, file, "corrupt", b"integrity")
    check(binary, file, "cut")
    check(binary, file, "late-cut")
    large = File(64 * 1024**2 + 19)
    spans = check(binary, large, "solo")
    assert len(spans) == 1 and len(spans[1]) == 33
    assert_coverage(spans[1], 0, len(large.data))
    assert check(binary, large, "time", b"Quota 56") == {1: [(0, 2 * 1024**2 - 1)]}
    check(binary, large, "stalled-quota", b"Quota 56")
    check(binary, large, "late-cut")
    check(binary, large, "suffix-ok")
    check(binary, large, "suffix-cut")
    check(binary, large, "suffix-quota", b"Quota 56")
    check(binary, large, "suffix-corrupt", b"integrity")
    process_restart(binary, suffix=large)
    print("MEGA concurrent ranges, resume, integrity and storage quota checks passed")


SHARE = bytes(range(20, 36))


def tree(file, mode):
    def node(handle, parent, name=None):
        directory = name is not None
        raw = bytes(range(17, 33)) if directory else file.raw
        envelope = b64(aes(raw, SHARE, "ecb"))
        return {"h": handle, "p": parent, "t": int(directory),
                "a": attr(name, raw) if directory else file.attr,
                "k": "user:" + b64(bytes(len(raw))) + "/root0000:" + envelope,
                "s": 0 if directory else len(file.data)}

    if mode == "clash":
        return [node("xxxxxxxx", "subtree1"), node("root0000", "", "Vault"),
                node("yyyyyyyy", "root0000"), node("subtree1", "root0000", file.name)]
    return [node("xxxxxxxx", "subtree1"), node("root0000", "", "Vault"),
            node("yyyyyyyy", "root0000"),
            node("subtree1", "subtree1" if mode == "cycle" else "root0000", "../Shell")]


def folders(binary, file):
    for suffix, expected in (("", ["Vault/_Shell", "Vault"]),
                             ("/file/yyyyyyyy", ["Vault"]),
                             ("/folder/subtree1", ["Vault/_Shell"]),
                             ("clash", ["Vault/Blood orange 🍊-1.bin", "Vault"]),
                             ("/file/abcdefgh", []), ("cycle", [])):
        with serve(file, suffix) as (base, offsets, calls), tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = "/folder/zzzzzzzz#" + b64(SHARE)
            (folder / "key").write_text(path if suffix in ("cycle", "clash") else path + suffix)
            result = subprocess.run([binary, base, tmp, "folder"], capture_output=True, timeout=10)
            assert calls, result
            if expected:
                assert result.returncode == 0, (suffix, result)
                assert result.stdout.decode().splitlines() == [p + "/" + file.name for p in expected], result
                assert (folder / file.name).read_bytes() == file.data
                assert len(calls) == 2 and offsets == [0]
            else:
                assert result.returncode == 1 and not offsets, result


def inspect(binary):
    file = File(111)
    handles = [b64(i.to_bytes(6, "big")) for i in range(70)]
    wanted = {h: f"image-{i:02d}.jpg" for i, h in enumerate(handles)}
    entries = {h: {"s": 111, "at": attr(name, bytes(range(16)))} for h, name in wanted.items()}
    entries[handles[9]] = -9
    entries[handles[34]] = {"s": 111, "at": "bad"}
    calls = []

    class Handler(_Handler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            # Metadata requests contain only the operation and opaque public handles.
            assert all(item == {"a": "g", "p": item["p"]} for item in payload)
            calls.append([item["p"] for item in payload])
            reply = [entries[h] for h in calls[-1]]
            self._send(200, {}, json.dumps(reply).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        worker.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                urls = [f"https://mega.nz/file/{h}#{file.key}" for h in handles]
                urls.insert(66, "https://example.net/interlude.txt")
                (Path(tmp) / "links").write_text("\n".join(urls))
                base = f"http://127.0.0.1:{server.server_port}"
                p = subprocess.run([binary, base, tmp, "inspect"], capture_output=True, timeout=10)
                assert p.returncode == 0, p
                assert list(map(len, calls)) == [32, 32, 2, 4], calls
                assert sum(calls, []) == handles
                expected = [wanted[h] for i, h in enumerate(handles) if i not in (9, 34)]
                expected.insert(64, "interlude.txt")
                assert p.stdout.decode().splitlines() == expected, p
                assert len(p.stderr.splitlines()) == 2 and file.key.encode() not in p.stderr, p
        finally:
            server.shutdown()
            worker.join()


def inspection_wait(binary):
    """Check mixed, top-level and HTTP quota signals before transfer."""
    file = File(111)
    good = {"s": 111, "at": file.attr}
    folder = "https://mega.nz/folder/Folder01#" + b64(SHARE)
    nodes = [f"https://mega.nz/file/node{i:04d}#{file.key}" for i in range(4)]
    web = "https://example.net/web.bin"
    for mode, seconds in (("mixed", 62), ("object", 86), ("scalar", 3600),
                          ("http", 47), ("folder", 73)):
        calls = []

        class Handler(_Handler):
            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                calls.append(request)
                if mode == "mixed":
                    # Quota, success, longer wait in one response.
                    return self._send(200, {}, json.dumps([{"e": -17, "tl": 60}, good,
                                                            {"e": -17, "tl": seconds}]).encode())
                if len(calls) == 1:
                    return self._send(200, {}, json.dumps([good]).encode())
                if mode == "http":
                    return self._send(509, {"Retry-After": str(seconds)})
                error = {"e": -17, "tl": seconds}
                reply = -17 if mode == "scalar" else [error] if mode == "folder" else error
                self._send(200, {}, json.dumps(reply).encode())

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as tmp:
            base = f"http://127.0.0.1:{server.server_port}"
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
            thread.start()
            try:
                if mode == "mixed":
                    urls = [*nodes[:3], folder, web]
                elif mode == "folder":
                    urls = [nodes[0], web, folder, *nodes[1:3]]
                else:
                    urls = [nodes[0], web, *nodes[1:3], folder]
                (Path(tmp) / "links").write_text("\n".join(urls))
                p = subprocess.run([binary, base, tmp, "inspection-wait", str(seconds)],
                                   capture_output=True, timeout=10)
                assert p.returncode == 0, (mode, p)
                assert len(calls) == (1 if mode == "mixed" else 2), (mode, calls)
            finally:
                server.shutdown()
                thread.join()
    print("MEGA metadata waits persist without blocking independent web transfers")


def process_restart(binary, resume=None, *, suffix=None):
    # Stop in the first response or inside a later continuous suffix.
    file = suffix or File(1618890)
    mode = "suffix-crash" if suffix else "crash"
    gate = threading.Event()
    ranges = {}
    with serve(file, mode, gate, ranges=ranges) as (base, offsets, calls), tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "test-key").write_bytes(secrets.token_bytes(32))
        link = folder / "link"
        link.write_text("/folder/zzzzzzzz#" + b64(SHARE) + "/file/xxxxxxxx")
        nested = folder / "Vault" / "_Shell"
        cmd = [binary, base, tmp, "restart"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            until = time.monotonic() + 10
            while True:
                assert proc.poll() is None and time.monotonic() < until, (offsets, calls)
                cut_at = 0
                if suffix:
                    cut_at = next((lo for lo, hi in ranges.get(2, []) if hi-lo+1 > SOLO_BYTES), None)
                if cut_at is not None and any(p.stat().st_size == cut_at + 777777
                                              for p in nested.glob(".moro-*/partial")):
                    break
                time.sleep(.005)
            assert not (nested / file.name).exists()
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=5)
            gate.set()
        link.unlink()
        for db in folder.glob("restart.db*"):
            assert file.key.encode() not in db.read_bytes()
        cmd[0] = resume or binary
        rerun = subprocess.run(cmd, capture_output=True, timeout=10)
        assert not rerun.returncode, rerun
        assert (nested / file.name).read_bytes() == file.data
        assert_coverage(ranges[2], 0, len(file.data))
        assert ranges[3][0][0] == cut_at + 777776, ranges
        assert_coverage(ranges[3], cut_at + 777776, len(file.data))
        assert [c["a"] for c in calls] == ["f", "g", "g"], calls
        assert not list(nested.glob(".moro-*"))


def shift_calendar(folder, adjustment):
    """Simulate a clock correction across launch on this boot. Only edit our fixture."""
    with contextlib.closing(sqlite3.connect(folder / "store")) as db, db:
        changed = 0
        for key, raw in db.execute("SELECT id,payload FROM queue").fetchall():
            row = json.loads(raw)
            field = "after" if key else "mega_after"
            if not row.get(field):
                continue
            assert row["wait_stamp"]["boot"] and row["wait_stamp"]["offset"]
            row[field] += adjustment
            db.execute("UPDATE queue SET payload = ? WHERE id = ?", (json.dumps(row), key))
            changed += 1
        assert changed == 2  # both the individual delay and the provider gate


def quota_restart(binary, resume=None, *, empty_head=False):
    """A shared wait must survive a restart and leave web downloads free."""
    files = {f"node{i:04d}": File(65536 + i, f"Part {i}.bin", index=i) for i in range(3)}
    events = []
    first = next(iter(files))
    if empty_head:
        # A local completion without a storage response cannot clear a
        # shared wait. Keep admitting one probe until one receives data.
        files[first] = File(0, "Empty.bin")
    probe = list(files)[int(empty_head)]
    tickets = []

    class Handler(_Handler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply = []
            for item in request:
                key = item["p"]
                f = files[key]
                info = {"s": len(f.data), "at": f.attr}
                if "g" in item:
                    events.append((key, time.monotonic()))
                    tickets.append(key)
                    if len(tickets) == 1:
                        info = {"e": -17, "tl": 2}
                    else:
                        info["g"] = base + "/blob/" + key
                reply.append(info)
            self._send(200, {}, json.dumps(reply).encode())

        def do_GET(self):
            if self.path == "/web.bin":
                events.append(("web", time.monotonic()))
                return self._send(200, {}, b"web")
            _, _, key, span = self.path.split("/")
            f = files[key]
            assert span == f"0-{len(f.data) - 1}"
            if key == probe:
                # A 509 can arrive after a successful API ticket. Other
                # transfers must wait until the actual storage response.
                time.sleep(.10)
                if tickets.count(probe) == (1 if empty_head else 2):
                    events.append(("509", time.monotonic()))
                    return self._send(509, {"X-MEGA-Time-Left": "1"})
                events.append(("ready", time.monotonic()))
            self._send(200, {}, f.content)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as tmp:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        folder = Path(tmp)
        (folder / "test-key").write_bytes(secrets.token_bytes(32))
        links = [f"https://mega.nz/file/{k}#{f.key}" for k, f in files.items()] + [base + "/web.bin"]
        (folder / "links").write_text("\n".join(links))
        try:
            cmd = [binary, base, tmp, "quota-session"]
            for attempt in range(2):
                if attempt:
                    cmd[0] = resume or binary
                result = subprocess.run(cmd, capture_output=True, timeout=16)
                assert result.returncode == 0, (result, events)
                if attempt == 0:
                    assert [e[0] for e in events] == [first, "web"]
                    assert (folder / "web.bin").read_bytes() == b"web"
                    (folder / "links").unlink()
                    if empty_head:
                        shift_calendar(folder, -3600)
            before = [first, "web", first] + ([probe] if empty_head else [])
            limited = len(before)
            assert [e[0] for e in events[:limited + 3]] == before + ["509", probe, "ready"], events
            assert len(events) == 8 and sorted(tickets[limited:]) == list(files)[1 + int(empty_head):], events
            assert events[2][1] - events[0][1] >= 2 and events[limited + 1][1] - events[limited][1] >= 1, events
            for f in files.values():
                assert (folder / f.name).read_bytes() == f.data
            assert not list(folder.glob(".moro-*"))
        finally:
            server.shutdown()
            thread.join()
    print("MEGA shared wait, web traffic, restart and storage retry checks passed",
          "including an empty probe" if empty_head else "")


def verify(binary):
    quota_restart(binary)
    quota_restart(binary, empty_head=True)
    parallel(binary)
    check(binary, File(50), "oversize", b"disk space")
    process_restart(binary)
    inspect(binary)
    inspection_wait(binary)
    folders(binary, File(164761))
    for size in (0, 1, 15, 16, 17, 131072, 393215, 393216, 4718592):
        check(binary, File(size))
    file = File(7021001)
    check(binary, file, "cut")
    check(binary, file, "bad-prefix", b"integrity")
    check(binary, File(164761), "flaky")
    for mode, expected in (("bad", b"key"), ("gone", b"available"),
                           ("quota", b"Quota 321"), ("time", b"Quota 56"),
                           ("corrupt", b"integrity")):
        check(binary, file, mode, expected)
    print("MEGA transfer checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
