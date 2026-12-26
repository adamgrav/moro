"""Time short MEGA jobs against a synthetic keep-alive origin, including final sync."""
import argparse
import collections
import itertools
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time

from mega import File
from origin import _Handler, ThreadingHTTPServer


def measure(binary, files, setup_ms=0, reuse=True, close_after=0):
    sockets = itertools.count()
    tickets, payloads = [], []
    midpoint = len(files) // 2
    phases = {name: index // midpoint for index, name in enumerate(files)}
    connections = [set(), set()]

    class Handler(_Handler):
        def setup(self):
            super().setup()
            self.socket_id = next(sockets)
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if setup_ms:
                time.sleep(setup_ms / 1000)

        def request_for(self, name):
            assert not self.headers.get("Cookie") and not self.headers.get("Authorization")
            assert not self.headers.get("Range") and not self.headers.get("If-Range")
            connections[phases[name]].add(self.socket_id)
            return files[name]

        def do_POST(self):
            assert self.path.startswith("/cs?id=")
            entry, = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            name = entry["p"]
            obj = self.request_for(name)
            assert entry["a"] == "g" and entry["g"] == 1
            tickets.append(name)
            reply = [{"at": obj.attr, "s": len(obj.data), "g": f"{base}/{name}"}]
            self._send(200, {"Set-Cookie": "synthetic=session; Path=/"}, json.dumps(reply).encode())

        def do_GET(self):
            _, name, span = self.path.split("/")
            obj = self.request_for(name)
            assert not self.headers.get("Content-Type")
            assert span == f"0-{len(obj.data)-1}"
            payloads.append(name)
            headers = {}
            if close_after and len(payloads) % close_after == 0:
                headers["Connection"] = "close"
                self.close_connection = True
            return self._send(200, headers, obj.content)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                links = [f"/file/{key}#{obj.key}" for key, obj in files.items()]
                (folder / "links").write_text("\n".join(links[:midpoint]) + "\n\n" + "\n".join(links[midpoint:]))
                begin = time.monotonic()
                subprocess.run([binary, base, folder, "warm-mega"], timeout=45, check=True)
                elapsed = time.monotonic() - begin
                counts = collections.Counter(files.keys())
                assert counts == collections.Counter(tickets) == collections.Counter(payloads)
                assert connections[0].isdisjoint(connections[1]), "Reused an old path after a change"
                count = sum(map(len, connections))
                if reuse:
                    # At most one connection per lane in each epoch plus forced closes.
                    assert count <= 8 + (len(files) // close_after if close_after else 0), count
                for obj in files.values():
                    assert (folder / obj.name).read_bytes() == obj.data
                assert not list(folder.glob(".moro-*"))
        finally:
            server.shutdown()
            thread.join()
    print(json.dumps({"mode": "reuse" if reuse else "baseline", "files": len(files), "tcp": count,
                      "setup_ms": setup_ms, "close_every": close_after, "elapsed_s": round(elapsed, 4)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("--previous")
    parser.add_argument("--baseline", action="store_true", help="Test a build without cross-file reuse")
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--setup-ms", type=int, default=0)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--close", type=int, default=0)
    opt = parser.parse_args()
    assert 12 <= opt.count <= 120 and opt.count % 2 == 0
    files = {f"file{i:04d}": File(131071 + i, f"sample-{i}.bin", index=i) for i in range(opt.count)}
    builds = [(opt.binary, not opt.baseline)]
    if opt.previous:
        builds.append((opt.previous, False))
    for _ in range(opt.rounds):
        for path, enabled in builds:
            measure(path, files, opt.setup_ms, enabled, opt.close)
        builds.reverse()
