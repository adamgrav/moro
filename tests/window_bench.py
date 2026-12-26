"""Exercise actual transfer turns in an invisible native AppKit window."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import threading
import time

from worker_bench import session


def small(binary):
    count = 64
    data = bytes(range(256)) * 512
    stamps = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            assert self.path == f"/control-{len(stamps)}.bin"
            stamps.append(time.monotonic())
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("ETag", '"constant"')
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(.02,))
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as dest:
                start = time.monotonic()
                subprocess.run([binary, dest, base, "", "small"], timeout=45, check=True)
                elapsed = time.monotonic() - start
                assert len(stamps) == count
                for index in range(count):
                    assert (Path(dest) / f"control-{index}.bin").read_bytes() == data
                assert not list(Path(dest).glob(".moro-*"))
        finally:
            server.shutdown()
            thread.join()
    intervals = sorted((b - a) * 1000 for a, b in zip(stamps, stamps[1:]))
    print(json.dumps({"program": "AppKit", "files": count, "size": len(data),
                      "elapsed_s": round(elapsed, 3), "first_to_last_s": round(stamps[-1] - stamps[0], 3),
                      "median_interval_ms": round(statistics.median(intervals), 2),
                      "p95_interval_ms": round(intervals[59], 2)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("sampler", type=Path, nargs="?", help="also measure five 160 MiB paced transfers")
    args = parser.parse_args()
    small(args.probe)
    if args.sampler:
        session(args, "AppKit", 1)
