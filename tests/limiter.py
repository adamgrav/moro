"""Loopback HTTP and MEGA downloads sharing the same live rate limit."""
import argparse
from contextlib import suppress
import json
from pathlib import Path
import subprocess
import tempfile
import threading

import mega
from origin import _Handler, ThreadingHTTPServer, ETAG


def measure(binary, mode, file):
    requests, spans, tickets = {}, {}, []
    changing = mode == "change"
    quota = mode == "quota"
    web = memoryview(file.data)[:65536] if quota else file.data
    count = 4 if changing or mode == "watch" else 2

    class Origin(_Handler):
        def handle(self):
            with suppress(ConnectionResetError, BrokenPipeError):
                super().handle()

        def do_POST(self):
            [cmd] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert cmd["a"] == "g" and cmd["g"] == 1 and cmd["p"] == "xxxxxxxx"
            tickets.append(cmd)
            reply = {"s": len(file.data), "at": file.attr, "g": f"{url}/blob/{len(tickets)}"}
            # Large metadata replies must never be charged as payload.
            reply["padding"] = "x" * 512000
            self._send(200, {}, json.dumps([reply]).encode())

        def do_GET(self):
            if self.path.startswith("/blob/"):
                _, _, ticket, interval = self.path.split("/")
                lo, hi = map(int, interval.split("-"))
                spans.setdefault(int(ticket), []).append((lo, hi))
                if quota:
                    if lo:
                        return self._send(509, {"X-MEGA-Time-Left": "60"})
                    self._send(200, {}, file.content[:16384], length=hi+1)
                    self.connection.settimeout(4)
                    self.connection.recv(1)
                    self.close_connection = True
                    return
                self._send(200, {}, memoryview(file.content)[lo:hi + 1])
                return
            headers = {"ETag": ETAG}
            offset = 0
            if value := self.headers.get("Range"):
                assert self.headers["If-Range"] == ETAG
                offset = int(value.removeprefix("bytes=").removesuffix("-"))
                headers["Content-Range"] = f"bytes {offset}-{len(web)-1}/{len(web)}"
            requests.setdefault(self.path[1:], []).append(offset)
            self._send(206 if offset else 200, headers, memoryview(web)[offset:])

    with tempfile.TemporaryDirectory() as work, ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server:
        server.daemon_threads = True
        url = f"http://127.0.0.1:{server.server_port}"
        folder = Path(work)
        (folder / "key").write_text("/file/xxxxxxxx#" + file.key)
        thread = threading.Thread(target=server.serve_forever, args=(.02,))
        thread.start()
        try:
            run = subprocess.run([binary, url, work, "pace-" + mode], capture_output=True,
                                 timeout=65 if mode == "watch" else 12)
            assert not run.returncode, (run, requests, spans)
            # Measure through publication, excluding the sanitizer teardown.
            elapsed = int((folder / "elapsed").read_text()) / 1e9
        finally:
            server.shutdown()
            thread.join()
        assert len(tickets) == (2 if changing else 1), tickets
        paused = []
        message = f"{count} jobs, {elapsed:.3f} s"
        if mode not in ("free", "quota"):
            age, total, smallest = map(int, (folder / "sample").read_text().split())
            message += f", {total} B in {age / 1e9:.3f} s, smallest {smallest} B"
        if changing:
            delay, *paused = map(int, (folder / "paused").read_text().split())
            message += f", paused in {delay / 1e6:.1f} ms"
            assert delay < 200_000_000 and len(paused) == count and min(paused) > 0
            assert spans[1][0][0] == 0
        if mode == "steady":
            expected = (count * len(file.data) - 16384) / 65536
            assert expected - .015 <= elapsed < expected + 1.5, (elapsed, expected)
        if mode == "free":
            assert elapsed < 4, elapsed
        for i in range(1, count):
            name = f"web-{i}.bin"
            assert requests[name] == ([0, paused[i-1]] if changing else [0]), requests
            assert (folder / name).read_bytes() == web
        if quota:
            assert len(spans[1]) > 1 and not (folder / file.name).exists()
        else:
            start = paused[-1] // 16 * 16 if changing else 0
            mega.assert_coverage(spans[len(tickets)], start, len(file.data))
            assert (folder / file.name).read_bytes() == file.data
            assert not list(folder.glob(".moro-*"))
        print(f"Limiter {mode} passed, {message}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("--watch", action="store_true", help="Hold four lanes beyond the 45-second low-speed timeout")
    args = parser.parse_args()
    if not args.watch:
        measure(args.binary, "steady", mega.File(98309, "shared.bin"))
    large = mega.File(17 * 1024**2 + 19, "shared.bin")
    if args.watch:
        measure(args.binary, "watch", large)
    else:
        measure(args.binary, "change", large)
        measure(args.binary, "free", large)
        measure(args.binary, "quota", large)
