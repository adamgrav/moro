"""Instrument the *same* local response behind three paths. No socket forwards traffic."""
import contextlib
from email.utils import formatdate
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

from mega import File
from origin import _Handler, ThreadingHTTPServer, UNEVEN, ETAG

PREFIX = 195147
MIB = 1024**2


def take(sock, n):
    result = b""
    while len(result) < n:
        part = sock.recv(n - len(result))
        if not part:
            raise ConnectionResetError
        result += part
    return result


def authority(state):
    if state.mode == "other-authority" and state.transfer:
        return "mirror.moro.invalid"
    return state.host


def handshake(sock, state, path):
    # This fixture never connects to any requested host. It terminates a
    # single tunnel in-process with either HTTP or a self-signed TLS test.
    # Only an extra storage tunnel fails in this case. Keep the
    # already-started first range alive while peers return a refusal.
    refuse = state.refuse
    if state.mode == "peer-limit" and not any(op[1].startswith("/storage/") for op in state.transfer):
        refuse = 0
    if path == "connect":
        header = b""
        while not header.endswith(b"\r\n\r\n"):
            header += take(sock, 1)
            assert len(header) < 4096
        line = header.split(b"\r\n")[0]
        assert line == f"CONNECT {authority(state)}:{state.port} HTTP/1.1".encode(), line
        assert b"authorization:" not in header.lower() and b"if-range:" not in header.lower()
        state.handshakes.append((path, authority(state)))
        if state.mode == "stall-proxy":
            state.release.wait(5)
            return False
        if refuse:
            wait = "9999"
            if state.mode == "date":
                wait = formatdate(time.time()+120, usegmt=True)
            elif state.mode == "malformed":
                wait = "not-a-deadline"
            elif state.mode == "duplicate":
                wait = "97\r\nRetry-After: 98"
            sock.sendall(f"HTTP/1.1 {refuse} No\r\nRetry-After: {wait}\r\nContent-Length: 0\r\n\r\n".encode())
            return False
        sock.sendall(b"HTTP/1.1 200 Established\r\nRetry-After: 9999\r\n\r\n")
    else:
        version, length = take(sock, 2)
        assert version == 5 and 0 in take(sock, length)
        sock.sendall(b"\x05\x00")
        assert take(sock, 3) == b"\x05\x01\x00"
        addr_type = take(sock, 1)[0]
        if addr_type == 3:
            name = take(sock, take(sock, 1)[0]).decode("ascii")
        else:
            assert addr_type == 1
            name = socket.inet_ntoa(take(sock, 4))
        assert name == authority(state) and int.from_bytes(take(sock, 2), "big") == state.port
        state.handshakes.append((path, name))
        sock.sendall(bytes([5, int(bool(refuse)), 0, 1, 127, 0, 0, 1, 0, 0]))
        if refuse:
            return False
    return True


@contextlib.contextmanager
def servers(mode="web", *, file=None, refuse=0, tls=None, delay=0, host="127.0.0.1", span=PREFIX, cuts=3):
    state = SimpleNamespace(mode=mode, transfer=[], handshakes=[], failures=[], release=threading.Event(),
                            host=host, refuse=refuse, seq=0, drop=False, transferred=0, peer=threading.Event())
    lock = threading.Lock()

    class Server(ThreadingHTTPServer):
        request_queue_size = 24

        def handle_error(self, request, client_address):
            state.failures.append(str(sys.exc_info()[1]))

    class Handler(_Handler):
        def setup(self):
            self.route = self.server.label
            self.request.settimeout(6)
            self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if self.route != "direct" and not handshake(self.request, state, self.route):
                raise ConnectionResetError
            if mode == "stall-handshake":
                # The proxy already accepted CONNECT. Withhold ServerHello.
                state.release.wait(25)
                raise ConnectionResetError
            if tls:
                self.request = tls.wrap_socket(self.request, server_side=True)
            with lock:
                state.seq += 1
                self.sequence = state.seq
            super().setup()

        def __init__(self, *args):
            with contextlib.suppress(ConnectionAbortedError, ConnectionResetError, BrokenPipeError, ssl.SSLError):
                super().__init__(*args)

        def record(self, name):
            assert not self.headers.get("Proxy-Authorization") and not self.headers.get("Authorization")
            assert self.headers["Host"] == f"{authority(state)}:{state.port}"
            state.transfer.append((self.route, name, self.sequence, self.headers.get("Range")))

        def do_POST(self):
            assert self.path.startswith("/cs?id=")
            entry, = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if mode == "inspect" and "g" not in entry:
                self.record("inspect")
                data = [{"at": file.attr, "s": len(file.data)}]
                return self._send(200, {}, json.dumps(data).encode())
            assert entry["a"] == "g" and entry["g"] == 1 and entry["ssl"] == 2
            assert not self.headers.get("Cookie")
            self.record("ticket")
            suffix = ""
            if mode == "handoff":
                suffix = "/" + str(sum(row[1] == "ticket" for row in state.transfer))
            result = [{"at": file.attr, "s": len(file.data), "g": base + "/storage" + suffix}]
            self._send(200, {"Set-Cookie": "synthetic=session; Path=/"}, json.dumps(result).encode())

        def do_GET(self):
            self.record(self.path)
            if delay and mode != "peer-quota":
                time.sleep(delay)
            if mode == "late-stop":
                if self.path == "/reply":
                    return self._send(200, {}, b'[{"e":-17,"tl":321}]')
                assert self.path == "/storage/0-11"
                return self._send(509, {"X-MEGA-Time-Left": "456"})
            if mode == "stall":
                state.release.wait(5)
                return
            if mode == "other-authority":
                if self.path == "/file":
                    return self._send(302, {"Location": f"http://mirror.moro.invalid:{state.port}/other",
                                            "Set-Cookie": "synthetic=session; Path=/"})
                assert self.path == "/other" and not self.headers.get("Cookie")
            if mode == "redirect" and self.path == "/file":
                return self._send(302, {"Location": "/other", "Retry-After": "888"})
            if mode.startswith("error-"):
                return self._send(int(mode[6:]), {"Retry-After": "72", "X-MEGA-Time-Left": "115"})
            if mode == "handoff" and self.path == "/burst":
                start = int(self.headers["Range"][6:-1]) if "Range" in self.headers else 0
                headers = {"ETag": ETAG}
                if start:
                    assert self.headers["If-Range"] == ETAG
                    headers["Content-Range"] = f"bytes {start}-{len(file.data)-1}/{len(file.data)}"
                end = start + span if start < cuts * span else len(file.data)
                self._send(206 if start else 200, headers, file.data[start:end], length=len(file.data)-start)
                if end < len(file.data):
                    self.close_connection = True
                    self.connection.settimeout(23)
                    assert not self.connection.recv(1)
                return
            if file:
                assert self.path.startswith("/storage/")
                assert not self.headers.get("Content-Type") and not self.headers.get("Cookie")
                lo, hi = map(int, self.path.rsplit("/", 1)[1].split("-"))
                assert 0 <= lo <= hi < len(file.data)
                payload = file.content[lo:hi + 1]
                if mode == "tamper" and lo == 0:
                    payload = bytes([payload[0] ^ 1]) + payload[1:]
                if mode == "handoff":
                    ticket = int(self.path.split("/")[2])
                    if ticket <= cuts:
                        cut = (ticket - 1) * (span // 16 * 16) + span
                        if hi < cut:
                            return self._send(200, {}, payload)
                        if lo < cut:
                            self._send(200, {}, payload[:cut-lo], length=len(payload))
                        self.close_connection = True
                        self.connection.settimeout(23)
                        assert not self.connection.recv(1)
                        return
                if mode == "peer-quota":
                    if lo == 0:
                        self.close_connection = True
                        self._send(200, {}, payload[:PREFIX], length=len(payload))
                        assert state.peer.wait(4)
                        self.connection.shutdown(socket.SHUT_WR)
                        return
                    state.peer.set()
                    if delay:
                        time.sleep(delay)
                    return self._send(509, {"X-MEGA-Time-Left": "321"})
                if mode == "peer-limit" and lo == 0:
                    self.close_connection = True
                    self._send(200, {}, payload[:PREFIX], length=len(payload))
                    state.release.wait(.7)
                    return
                if mode == "drop" and lo == 0:
                    with lock:
                        if not state.drop:
                            state.drop = True
                            return self.cut(payload, {})
                return self._send(200, {}, payload)
            assert self.path in ["/file", "/other"]
            if mode == "checkpoint":
                if self.headers.get("Range"):
                    assert self.headers["If-Range"] == ETAG
                    start = int(self.headers["Range"][6:-1])
                    assert MIB <= start < len(UNEVEN)
                    return self._send(206, {"ETag": ETAG, "Content-Range": f"bytes {start}-{len(UNEVEN)-1}/{len(UNEVEN)}"},
                                      UNEVEN[start:])
                self._send(200, {"ETag": ETAG}, UNEVEN[:MIB + 311139], length=len(UNEVEN))
                state.release.wait(8)
                return
            if mode == "stall-body" and self.route == "connect":
                self.close_connection = True
                self._send(200, {"ETag": ETAG}, UNEVEN[:PREFIX], length=len(UNEVEN))
                self.connection.settimeout(65)
                assert not self.connection.recv(1)
                return
            if mode in ["drop", "reject-range", "changed", "stall-body"]:
                if mode == "stall-body":
                    assert self.headers["Range"] and self.route == "socks5h"
                    state.drop = True
                if not state.drop:
                    state.drop = True
                    return self.cut(UNEVEN, {"ETag": ETAG})
                if self.headers.get("Range"):
                    assert self.headers.get("If-Range") == ETAG
                    assert self.headers["Range"] == f"bytes={PREFIX}-"
                    if mode == "reject-range":
                        return self._send(416, {"Content-Range": f"bytes */{len(UNEVEN)}"})
                    if mode == "changed":
                        return self._send(200, {"ETag": '"next"'}, b"replacement")
                    return self._send(206, {"ETag": ETAG, "Content-Range": f"bytes {PREFIX}-{len(UNEVEN)-1}/{len(UNEVEN)}"},
                                      UNEVEN[PREFIX:])
                assert mode == "reject-range"
            self._send(200, {"ETag": ETAG}, UNEVEN)

        def cut(self, data, headers):
            self.close_connection = True
            self._send(200, headers, data[:PREFIX], length=len(data))
            self.connection.shutdown(socket.SHUT_WR)

    with contextlib.ExitStack() as stack:
        state.paths = {}
        for label in ["direct", "connect", "socks5h"]:
            server = stack.enter_context(Server(("127.0.0.1", 0), Handler, bind_and_activate=False))
            server.label = label
            server.server_bind()

            def activate(listener=server):
                listener.server_activate()
                thread = threading.Thread(target=listener.serve_forever, kwargs={"poll_interval": .01})
                thread.start()
                stack.callback(thread.join)
                stack.callback(listener.shutdown)

            if mode == "both" and label == "socks5h":
                state.activate_backup = activate
            else:
                activate()
            if label == "direct":
                state.port = server.server_port
                base = f"http://127.0.0.1:{state.port}"
                state.base = base
                state.paths[label] = "direct"
            else:
                state.paths[label] = f"{label}:{server.server_port}"
        try:
            yield state
        finally:
            state.release.set()
    assert not state.failures, state.failures


def run(binary, s, kind, paths, *, err="", file=None, changed=False):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if file:
            (folder / "key").write_text("/file/xxxxxxxx#" + file.key)
        updates = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        # Hostile environment. Direct must ignore proxy variables, an
        # explicit tunnel must ignore both bypass variables.
        updates.update(http_proxy="http://127.0.0.1:1", https_proxy="http://127.0.0.1:1",
                       ALL_PROXY="http://127.0.0.1:1")
        if "direct" not in paths or paths[0] != "direct":
            updates.update(NO_PROXY="*", no_proxy="*")
        specs = [s.paths.get(v, v) for v in paths]
        p = subprocess.run([binary, s.base, folder, "path", kind, *specs], env=updates, capture_output=True, timeout=12)
        outputs = sorted(folder.glob("test-*.bin"))
        assert not list(folder.glob(".moro-*")), (kind, paths, p)
        assert not s.failures, s.failures
        if kind == "late-stop":
            assert p.returncode == 0 and not outputs, p
        elif err:
            assert p.returncode == 1 and err.encode() in p.stderr and not outputs, (kind, paths, p)
            if s.mode == "date":
                assert 110 <= int(p.stderr.split()[2]) <= 120, p
            if err == "Canceled":
                elapsed = int(p.stderr.split()[1])
                assert 155 <= elapsed < 480, elapsed
                print("cancel total ms", elapsed, "after stop", elapsed-160)
        else:
            assert p.returncode == 0, (kind, paths, p, s.failures)
            assert len(outputs) == (1 if kind.endswith("-resume") else len(paths)), p
            expected = file.data if file else (b"replacement" if changed else UNEVEN)
            for out in outputs:
                assert out.read_bytes() == expected
        if kind.endswith(("-resume", "-corrupt")):
            assert p.stdout == f"kept {PREFIX}\n".encode(), p
        assert b"127.0.0.1" not in p.stderr and b"http://" not in p.stderr
        return s.transfer


def verify(binary):
    for path in ["direct", "connect", "socks5h"]:
        with servers("late-stop") as s:
            events = run(binary, s, "late-stop", [path])
            assert [v[:2] for v in events] == [(path, "/reply"), (path, "/storage/0-11")]
        with servers("redirect") as s:
            events = run(binary, s, "web", [path])
            assert [v[:2] for v in events] == [(path, "/file"), (path, "/other")]
        with servers("error-429") as s:
            events = run(binary, s, "web", [path], err="Retry 72")
            assert len(events) == 1 and events[0][0] == path
        with servers("stall") as s:
            run(binary, s, "cancel", [path], err="Canceled")
            assert len(s.transfer) == 1 and s.transfer[0][0] == path
    for kind in ["socks5h", "connect"]:
        with servers("other-authority") as s:
            events = run(binary, s, "web", [kind])
            assert [v[:2] for v in events] == [(kind, "/file"), (kind, "/other")]
            assert s.handshakes == [(kind, "127.0.0.1"), (kind, "mirror.moro.invalid")]
        with servers(host="media.moro.invalid") as s:
            run(binary, s, "name", [kind])
            assert s.handshakes == [(kind, s.host)] and s.transfer[0][0] == kind
    for code in [407, 429, 503, 509]:
        with servers(refuse=code) as s:
            run(binary, s, "web", ["connect"], err="Proxy false 0 " if code == 407 else "Proxy true 9999 ")
            assert not s.transfer and len(s.handshakes) == 1
    for mode in ["date", "malformed", "duplicate"]:
        with servers(mode, refuse=503) as s:
            run(binary, s, "web", ["connect"], err="Proxy true " if mode == "date" else "Proxy true 0 ")
            assert not s.transfer and len(s.handshakes) == 1
    with servers(refuse=1) as s:
        run(binary, s, "web", ["socks5h"], err="Proxy true")
        assert not s.transfer and len(s.handshakes) == 1
    with servers("stall-proxy") as s:
        run(binary, s, "cancel", ["connect"], err="Canceled")
        assert not s.transfer
    with servers() as s:
        for spec in ["connect:0001", "socks5h:0", "connect:65536", "socks5h:127.0.0.1:7", "direct ", "http://bad"]:
            run(binary, s, "web", [spec], err="needs its original proxy")
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))
            run(binary, s, "web", [f"connect:{closed.getsockname()[1]}"], err="Proxy true")
        assert not s.transfer and not s.handshakes
    print("Explicit paths, redirects, refusal, remote hostnames, cancellation and environment checks passed")
    with fixture_tls() as ctx:
        for channel in ["direct", "connect", "socks5h"]:
            with servers(tls=ctx) as s:
                run(binary, s, "tls", [channel], err="certificate")
                assert not s.transfer and len(s.handshakes) == (channel != "direct")
    print("Untrusted origin certificates rejected on all three paths")
    for mode in ["drop", "reject-range", "changed"]:
        with servers(mode) as s:
            events = run(binary, s, "web-resume", ["connect", "socks5h"], changed=mode == "changed")
            assert [e[0] for e in events] == ["connect", "socks5h"] + ["socks5h"] * (mode == "reject-range")
            assert events[1][3]
            if mode == "reject-range":
                assert events[-1][3] is None
    print("Cross-path HTTP validator, 416 and changed-resource checks passed")
    small = File(2*MIB + 63, "test.bin")
    large = File(20*MIB + 1, "ranges.bin")
    with servers(file=small) as s:
        paths = ["direct", "connect", "connect", "socks5h", "direct"]
        events = run(binary, s, "mega", paths, file=small)
        assert [e[0] for e in events] == [path for path in paths for _ in range(2)]
        assert len(set(e[2] for e in events)) == 4, events
        assert sum(e[1] == "ticket" for e in events) == 5
    with servers(file=large) as s:
        events = run(binary, s, "mega", ["connect"], file=large)
        assert all(e[0] == "connect" for e in events) and len(events) == 7, events
        assert len(set(e[2] for e in events)) >= 2
    for code in [429, 509]:
        with servers(f"error-{code}", file=large) as s:
            events = run(binary, s, "mega", ["socks5h"], file=large, err="Quota 115" if code == 509 else "Retry 72")
            assert len(events) == 2 and all(e[0] == "socks5h" for e in events)
    with servers(refuse=509, file=small) as s:
        run(binary, s, "mega", ["connect"], file=small, err="Proxy true 9999 ")
        assert not s.transfer
    for route in ["connect", "socks5h"]:
        with servers("peer-limit", refuse=503, file=large) as s:
            err = "Proxy true 9999 " if route == "connect" else "Proxy true 0 "
            events = run(binary, s, "mega", [route], file=large, err=err)
            assert len(s.handshakes) >= 2 and len(events) == 2, events
    print("A refused peer tunnel stops a stalled first range")
    with servers("stall", file=large) as s:
        run(binary, s, "mega-cancel", ["socks5h"], file=large, err="Canceled")
        assert len(s.transfer) == 2
    # The binding and worker stay the same here. A mid-body interruption
    # still requires a new ticket and a fresh pool even if some sibling
    # range connections were healthy when the transfer stopped.
    for path in ["direct", "connect", "socks5h"]:
        with servers("drop", file=large) as s:
            events = run(binary, s, "mega-resume", [path, path], file=large)
            at = [i for i, e in enumerate(events) if e[1] == "ticket"]
            assert len(at) == 2 and at[0] == 0 and all(e[0] == path for e in events)
            before, after = events[:at[1]], events[at[1]:]
            assert {e[2] for e in before}.isdisjoint(e[2] for e in after)
            assert min(int(e[1].split("/")[-1].split("-")[0]) for e in after[1:]) == PREFIX//16*16
    print("Interrupted MEGA ranges reacquired their ticket and all sockets even on an unchanged path")
    for kind in ["mega-resume", "mega-corrupt"]:
        with servers("drop", file=large) as s:
            events = run(binary, s, kind, ["socks5h", "direct"], file=large,
                         err="integrity check failed" if kind.endswith("corrupt") else "")
            assert [e[0] for e in events if e[1] == "ticket"] == ["socks5h", "direct"]
            ranges = [e for e in events if e[0] == "direct" and e[1].startswith("/storage/")]
            assert min(int(e[1].split("/")[-1].split("-")[0]) for e in ranges) == PREFIX//16*16
            assert len(set(e[2] for e in events)) >= 3
    print("MEGA tickets, origin waits, cache separation, fresh retry, aligned resume and tamper rejection passed")


def successive_routes(binary):
    data = File(MIB + 33, "moving.bin")
    with servers("handoff", file=data, cuts=2) as s, tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "test-key").write_bytes(os.urandom(32))
        (folder / "key").write_text("/file/xxxxxxxx#" + data.key)
        result = subprocess.run([binary, s.base, folder, "path-bursts"], capture_output=True, timeout=30)
        web = [r[3] for r in s.transfer if r[1] == "/burst"]
        storage = [int(r[1].split("/")[-1].split("-")[0]) for r in s.transfer if r[1].startswith("/storage/")]
        assert not result.returncode, (web, storage, result.stderr)
        assert web == [None, "bytes=195147-", "bytes=390294-"], web
        assert storage == [0, 195136, 390272], storage
        assert sum(r[1] == "ticket" for r in s.transfer) == 3
        assert (folder / "web.bin").read_bytes() == (folder / "moving.bin").read_bytes() == data.data
        assert not list(folder.glob(".moro-*"))
    return "Two consecutive online changes after sub-second bursts resumed HTTP and MEGA on fresh connections"


def moving_mega(binary, *, deep=False):
    span = 26 * MIB + PREFIX if deep else PREFIX
    stride = span // 16 * 16
    route = "direct" if deep else "socks5h"
    scenario = "path-handoff-deep" if deep else "path-handoff"
    data = File((128 if deep else 20) * MIB + 33, "moving.bin")
    with servers("handoff", file=data, span=span) as s, tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "test-key").write_bytes(os.urandom(32))
        (folder / "key").write_text("/file/xxxxxxxx#" + data.key)
        (folder / "DownloadPath").write_text(s.paths[route])
        for lap in [3, 4]:
            result = subprocess.run([binary, s.base, folder, scenario], capture_output=True, timeout=25)
            assert result.returncode == 0, (s.transfer, result.stderr)
            assert len([r for r in s.transfer if r[1] == "ticket"]) == lap, s.transfer
            if lap == 3:
                partial, = folder.glob(".moro-*/partial")
                assert partial.read_bytes() == data.data[:stride * 2 + span]
        assert (folder / "moving.bin").read_bytes() == data.data
        assert not list(folder.glob(".moro-*"))
        assert all(r[0] == route for r in s.transfer)
        used, tickets, offsets = set(), [], []
        lanes = [set() for _ in range(4)]
        for _, request, conn, _ in s.transfer:
            if request == "ticket":
                tickets.append(set())
                offsets.append([])
                tickets[-1].add(conn)
            else:
                # A peer already in flight can reach the server after
                # cancellation. Identify it by its own ticket, not arrival.
                ticket = int(request.split("/")[2])
                assert 1 <= ticket <= len(tickets), s.transfer
                group = ticket - 1
                offsets[group].append(int(request.split("/")[-1].split("-")[0]))
                tickets[group].add(conn)
                lanes[group].add(conn)
        for group in tickets:
            assert group and not group.intersection(used)
            used.update(group)
        begins = [min(values) for values in offsets]
        assert begins == [n * stride for n in range(4)], s.transfer
        if deep:
            assert all(len(group) >= 2 for group in lanes[:3]), lanes
            assert all(len(spans) > 4 for spans in offsets[:3]), offsets
            print("Storage sockets", list(map(len, lanes)), "requests", list(map(len, offsets)))
    print("MEGA resumed through online change, replacement, sleep and relaunch with fresh tickets at", begins)


@contextlib.contextmanager
def fixture_tls():
    with tempfile.TemporaryDirectory() as d:
        cert, key = Path(d) / "cert.pem", Path(d) / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=localhost", "-keyout", key, "-out", cert], capture_output=True, check=True)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        yield ctx


def automatic(binary, timers=False):
    def attempt(s, mode, *, primary="connect", closed=False, file=None):
        backup = "socks5h" if primary == "connect" else "connect"
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as blocked:
            root = Path(tmp)
            (root / "test-key").write_bytes(os.urandom(32))
            if file:
                (root / "key").write_text("/file/xxxxxxxx#" + file.key)
            blocked.bind(("127.0.0.1", 0))
            spec = f"{primary}:{blocked.getsockname()[1]}" if closed else s.paths[primary]
            blocked.close()  # a genuinely refused port, not a silent SYN timeout
            (root / "DownloadPath").write_text(spec)
            (root / "backup").write_text(s.paths[backup])
            env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
            env.update(no_proxy="*", NO_PROXY="*", ALL_PROXY="http://127.0.0.1:1")

            def launch(step):
                result = subprocess.run([binary, s.base, root, "path-auto-" + step], env=env,
                                        capture_output=True, timeout=68 if timers else 28)
                assert not result.returncode, (step, s.mode, result, s.transfer, s.handshakes)
                assert b"127.0.0.1" not in result.stderr and not s.failures
                if file:
                    assert all(file.key.encode() not in p.read_bytes() for p in root.glob("store*"))

            launch(mode)
            path = root / "transfer.bin"
            if mode == "grace-quit":
                assert not path.exists() and len(s.transfer) == 1
                s.release.set()
                launch("grace-restart")
                assert [(t[0], t[-1]) for t in s.transfer] == [
                    (primary, None), (primary, f"bytes={MIB + 311139}-")]
                assert all(t[0] == primary for t in s.handshakes)
                assert path.read_bytes() == UNEVEN and not list(root.glob(".moro-*"))
                return
            if mode == "both":
                assert not path.exists() and not s.handshakes and not s.transfer
                s.activate_backup()
                launch("restart")
            if mode in ["finish", "included", "both"]:
                expected = file.data if file else (b"replacement" if s.mode == "changed" else UNEVEN)
                assert path.read_bytes() == expected and not list(root.glob(".moro-*"))
                assert s.transfer[-1][0] == backup
                assert all(t[0] == backup for t in s.transfer) if closed else s.transfer[0][0] == primary
            else:
                assert not path.exists()
                assert all(t[0] == primary for t in s.handshakes + s.transfer), s.handshakes
            assert not any(t[0] == "direct" for t in s.transfer)

    if timers:
        with servers("stall-handshake") as s:
            attempt(s, "handshake")
            assert len(s.handshakes) == 1 and not s.transfer
        with servers("stall-body") as s:
            attempt(s, "finish")
            assert len(s.transfer) == 2 and s.transfer[1][-1] == f"bytes={PREFIX}-"
        print("TLS negotiation timeout kept the primary. A silent payload resumed on the approved backup")
        return

    for primary in ["connect", "socks5h"]:
        with servers("checkpoint") as s:
            attempt(s, "grace-quit", primary=primary)
        for case in ["specific", "excluded", "included"]:
            with servers() as s:
                attempt(s, case, primary=primary, closed=True)
                assert len(s.transfer) == int(case == "included")
        for mode in ["drop", "changed", "reject-range"]:
            with servers(mode) as s:
                attempt(s, "finish", primary=primary)
                assert s.transfer[1][-1] == f"bytes={PREFIX}-"
                assert all(t[0] != primary for t in s.transfer[1:])
    print("Normal quit during a route change kept both primary bindings and resumed at the exact checkpoint")
    with servers("both") as s:
        attempt(s, "both", closed=True)
        assert len(s.transfer) == 1
    print("Both tunnel orders, host exclusions, validator changes, one switch, stop and relaunch passed")

    for code in (401, 403, 404, 407, 408, 429, 451, 503, 509):
        with servers(f"error-{code}") as s:
            attempt(s, "wait" if code in [408, 429, 503, 509] else "denied")
            assert len(s.transfer) == 1
    for code in (403, 407, 429, 503, 509):
        with servers(refuse=code) as s:
            attempt(s, "tunnel" if code >= 429 else "denied")
            assert not s.transfer and len(s.handshakes) == 1
    with servers(refuse=1) as s:
        attempt(s, "refused", primary="socks5h")
        assert len(s.handshakes) == 1 and not s.transfer
    with fixture_tls() as ctx, servers(tls=ctx) as s:
        attempt(s, "certificate")
        assert len(s.handshakes) == 1 and not s.transfer
    print("Authentication, refusals, certificates, origin and proxy deadlines never switched")

    small = File(2 * MIB + 33, "transfer.bin")
    for mode, expected in [("drop", "finish"), ("drop", "conservative"),
                           ("error-509", "quota"), ("error-429", "wait"), ("tamper", "integrity")]:
        with servers(mode, file=small) as s:
            attempt(s, expected, file=small)
            tickets = [r for r in s.transfer if r[1] == "ticket"]
            assert len(tickets) == 1 + (expected == "finish"), s.transfer
            if expected == "finish":
                assert tickets[0][2] != tickets[1][2]
                assert s.transfer[-1][1].startswith(f"/storage/{PREFIX // 16 * 16}-")
    print("MEGA opt-in, fresh tickets, verified partial resume, quota, tamper and default isolation passed")
    large = File(20 * MIB + 33, "transfer.bin")
    with servers(file=small) as s:
        attempt(s, "probe", file=small, closed=True)
        assert not s.handshakes and not s.transfer
    print("A failed post-quota probe kept the original route until host admission is confirmed")
    for delay in (0, .05, .40):
        with servers("peer-quota", file=large, delay=delay) as s:
            attempt(s, "late-peer" if delay > .20 else "quota", file=large)
            assert s.peer.is_set() and len([t for t in s.transfer if t[1] == "ticket"]) == 1
    print("Peer quota or unresolved headers prevented automatic failover after a short first range")


def session(binary):
    def trigger(mode):
        result = subprocess.run([binary, s.base, root, "path-" + mode], env=env, capture_output=True, timeout=14)
        assert not result.returncode, (mode, result)
        return result

    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
    env["no_proxy"] = "*"  # deliberately hostile to proxy bindings
    small = File(2*MIB + 33, "metadata.bin")
    with servers("inspect", file=small) as s, tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "test-key").write_bytes(os.urandom(32))
        (root / "DownloadPath").write_text(s.paths["connect"] + "\n")
        (root / "links").write_text("https://mega.nz/file/xxxxxxxx#" + small.key)
        trigger("inspect")
        assert [x[:2] for x in s.transfer][:2] == [("direct", "inspect"), ("connect", "ticket")], s.transfer
        assert s.transfer[-1][0] == "connect" and len(s.transfer) == 3
        assert (root / "metadata.bin").read_bytes() == small.data
        assert all(small.key.encode() not in p.read_bytes() for p in root.glob("store*"))
    print("Queue routes inspection separately from the transfer ticket and bytes")

    for action in ["remove", "crash"]:
        with servers("checkpoint") as s, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "test-key").write_bytes(os.urandom(32))
            binding = root / "DownloadPath"
            binding.symlink_to(root / "test-key")
            refused = subprocess.run([binary, s.base, root, "path-" + action], env=env, capture_output=True, timeout=7)
            assert refused.returncode == 1 and not s.transfer
            binding.unlink()
            binding.write_text(s.paths["connect"])
            (root / "sentinel").write_bytes(b"untouched")
            if action == "remove":
                trigger("remove")
                assert not (root / "sample.bin").exists() and len(s.transfer) == 1
                print("Pause, Resume, Remove before acknowledgment sent exactly one GET")
            else:
                cmd = [binary, s.base, root, "path-crash"]
                with subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
                    try:
                        end = time.monotonic()+7
                        while time.monotonic() < end:
                            assert p.poll() is None, p.stderr.read()
                            files = list(root.glob(".moro-*/validator"))
                            if files and json.loads(files[0].read_bytes())["saved"] >= MIB:
                                break
                            time.sleep(.005)
                        else:
                            raise AssertionError("no durable prefix")
                    finally:
                        if p.poll() is None:
                            p.kill()
                        p.wait(timeout=5)
                assert p.returncode == -9 and len(s.transfer) == 1
                previous = files[0].read_bytes()
                kept = json.loads(previous)["saved"]
                part = files[0].with_name("partial")
                before = part.read_bytes()
                assert len(before) >= kept and UNEVEN.startswith(before)
                binding.unlink()
                trigger("blocked")
                binding.write_text(s.paths["socks5h"])
                trigger("blocked")
                assert len(s.transfer) == 1 and files[0].read_bytes() == previous and part.read_bytes() == before
                binding.write_text(s.paths["connect"])
                trigger("recover")
                assert [v[0] for v in s.transfer] == ["connect", "connect"] and s.transfer[-1][3] == f"bytes={kept}-"
                assert (root / "sample.bin").read_bytes() == UNEVEN
                print("Killed at", len(before), "bytes, preserved", kept, "discarded", len(before)-kept,
                      "missing and changed proxies blocked, resumed exactly once")
            assert (root / "sentinel").read_bytes() == b"untouched" and not list(root.glob(".moro-*"))


if __name__ == "__main__":
    automatic(sys.argv[1])
    session(sys.argv[1])
    verify(sys.argv[1])
