"""Compare complete disk saves over loopback. Includes process startup.
Both runs use the same materialized bytes, destination volume and fsync.
"""
import hashlib
from pathlib import Path
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from origin import _Handler, ThreadingHTTPServer


def measure(binary, mib=64, rounds=5):
    block = bytes(range(256)) * 4096
    digest = hashlib.sha256()
    for _ in range(mib):
        digest.update(block)

    class Handler(_Handler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(block) * mib))
            self.send_header("ETag", '"fixed"')
            self.end_headers()
            for _ in range(mib):
                self.wfile.write(block)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/file.bin"
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            values = {"curl": [], "Moro": []}
            for run in range(rounds + 1):
                for which in (["curl", "Moro"] if run % 2 == 0 else ["Moro", "curl"]):
                    with tempfile.TemporaryDirectory() as tmp:
                        path = Path(tmp) / "file.bin"
                        cmd = (["/usr/bin/curl", "-q", "-fsS", "-o", str(path), url]
                               if which == "curl" else [binary, url, tmp, ""])
                        start = time.monotonic_ns()
                        subprocess.run(cmd, check=True, timeout=30)
                        with path.open("rb+") as f:
                            os.fsync(f.fileno())
                        elapsed = (time.monotonic_ns() - start) / 1e9
                        check = hashlib.sha256()
                        with path.open("rb") as f:
                            for chunk in iter(lambda: f.read(len(block)), b""):
                                check.update(chunk)
                        assert check.digest() == digest.digest()
                        if run:
                            values[which].append(mib / elapsed)
            for name, rates in values.items():
                print(name, "median %.1f MiB/s," % statistics.median(rates), [round(x) for x in rates])
            print("Moro / curl: %.1f%%" % (100 * statistics.median(values["Moro"]) / statistics.median(values["curl"])))
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    measure(sys.argv[1], *map(int, sys.argv[2:]))
