"""Interrupt real workers via synthetic environment events. Only loopback is used."""
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from origin import _Handler, ThreadingHTTPServer


def reconnect(binary):
    data = bytes(range(251)) * 12000
    offsets = []

    class Handler(_Handler):
        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            assert self.path == "/transfer"
            start = 0
            if self.headers.get("Range"):
                start = int(self.headers["Range"][6:-1])
                assert self.headers["If-Range"] == '"one"'
            offsets.append(start)
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.send_header("ETag", '"one"')
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            self.end_headers()
            for chunk in range(start, len(data), 65536):
                self.wfile.write(data[chunk:chunk + 65536])
                time.sleep(.015)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp).resolve()
                run = subprocess.run([binary, url, tmp, "reconnect"], timeout=16, capture_output=True)
                assert run.returncode == 0, (offsets, run)
                assert len(offsets) == 3 and 0 == offsets[0] < offsets[1] < offsets[2], offsets
                assert (folder / "transfer").read_bytes() == data
                assert not list(folder.glob(".moro-*"))
        finally:
            server.shutdown()
            thread.join()
    print("Network loss, suspension and two conditional range resumes passed")


if __name__ == "__main__":
    reconnect(sys.argv[1])
