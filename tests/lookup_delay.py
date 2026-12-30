"""A delay on MEGA metadata must stop later lookups without starting a file."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread


def verify(binary, queue=False):
    for status in (429, 503):
        calls = []

        class Reply(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                calls.append("metadata")
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.send_header("Retry-After", "90")
                self.end_headers()

            def do_GET(self):
                calls.append("body")
                self.send_error(404)

        with tempfile.TemporaryDirectory() as work, ThreadingHTTPServer(("127.0.0.1", 0), Reply) as server:
            origin = f"http://127.0.0.1:{server.server_port}"
            t = Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
            t.start()
            try:
                # A web link forces a flush of outstanding public file lookups.
                # A folder issues a separate request. Neither needs a body GET.
                public = "https://mega.nz/file/File0001#" + "A" * 43
                folder = "https://mega.nz/folder/Folder01#" + "A" * 22
                web = "https://example.net/safe.bin"
                (Path(work) / "links").write_text("\n".join([public, web, folder]))
                cmd = [binary, origin, work, "lookup-delay" if queue else "inspect"]
                result = subprocess.run(cmd, capture_output=True, timeout=12, env=dict(os.environ, NO_PROXY="*", no_proxy="*"))
            finally:
                server.shutdown()
                t.join()
        assert result.returncode == 0, (status, result)
        assert calls == ["metadata"], (status, calls)
        if not queue:
            assert result.stdout.splitlines() == [b"safe.bin"] and len(result.stderr.splitlines()) == 2, result
        print("MEGA inspection delay", status, "queue" if queue else "worker", "passed")


if __name__ == "__main__":
    verify(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "--queue":
        verify(sys.argv[1], True)
