"""The libcurl timer must fire even when a server sends no further bytes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import mega
from origin import ETAG, UNEVEN as DATA, _Handler, ThreadingHTTPServer


def verify(binary, offset):
    requests = []
    closed = threading.Event()

    class Origin(_Handler):
        def do_GET(self):
            requests.append((self.headers.get("Range"), time.monotonic(), self.headers.get("If-Range")))
            if len(requests) > 1:
                if offset:
                    span = f"bytes {offset}-{len(DATA) - 1}/{len(DATA)}"
                    return self._send(206, {"ETag": ETAG, "Content-Range": span}, DATA[offset:])
                return self._send(200, {"ETag": ETAG}, DATA)
            if offset:
                self.send_response(200)
                self.send_header("Content-Length", str(len(DATA)))
                self.send_header("ETag", ETAG)
                self.end_headers()
                self.wfile.write(DATA[:offset])
            # Nothing else can trigger a read. Let the client end the wait.
            self.connection.settimeout(65)
            if not self.connection.recv(1):
                closed.set()
            self.close_connection = True

    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server:
        server.daemon_threads = True
        url = f"http://127.0.0.1:{server.server_port}/silent"
        thread = threading.Thread(target=server.serve_forever, args=(.05,))
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as work:
                # The rig retries one transient fault. Both attempts use the
                # regular 45-second low-speed timeout and checkpoint code.
                subprocess.run([binary, url, work, ""], check=True, timeout=60, capture_output=True)
                assert closed.wait(2)
                assert len(requests) == 2, requests
                elapsed = requests[1][1] - requests[0][1]
                assert 44 <= elapsed < 60, elapsed
                assert requests[0][0] is None
                assert requests[1][0] == (f"bytes={offset}-" if offset else None), requests
                assert requests[1][2] == (ETAG if offset else None), requests
                assert (Path(work) / "file.bin").read_bytes() == DATA
                assert not list(Path(work).glob(".moro-*"))
        finally:
            server.shutdown()
            thread.join()
    return f"HTTP retry at offset {offset} passed after {elapsed:.2f} s"


def silent_storage(binary):
    # A successful status with no data must not start more range requests.
    # After the first attempt times out the probe gets a fresh storage URL.
    file = mega.File(17 * 1024**2)
    with mega.serve(file, "silent-head") as (base, offsets, calls), tempfile.TemporaryDirectory() as work:
        (Path(work) / "key").write_text("/file/xxxxxxxx#" + file.key)
        began = time.monotonic()
        result = subprocess.run([binary, base, work, "mega"], capture_output=True, timeout=60)
        elapsed = time.monotonic() - began
        assert result.returncode == 1 and b"Quota 56" in result.stderr, result.returncode
        assert len(calls) == 2 and offsets == [0, 0], offsets
        assert 44 <= elapsed < 60, elapsed
        assert [f.name for f in Path(work).iterdir()] == ["key"]
    return f"Silent MEGA probe retried without opening additional ranges after {elapsed:.2f} s"


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(silent_storage, sys.argv[1])]
        for offset in (0, 1, 1024**2 + 32779):
            jobs.append(pool.submit(verify, sys.argv[1], offset))
        for job in jobs:
            print(job.result())
