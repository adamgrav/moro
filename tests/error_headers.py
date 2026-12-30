"""An error status is definitive at the end of its headers, even if its body never arrives."""
import json
import os
import select
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

from mega import File
from origin import ThreadingHTTPServer, _Handler


def verify(binary, obj, operation, status, mode, expect, *, delay=82):
    events = []
    release = threading.Event()

    class Handler(_Handler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            events.append("ticket")
            if operation == "ticket":
                return self.error_reply()
            attrs = [{"at": obj.attr, "s": len(obj.data), "g": base + "/storage"}]
            self._send(200, {}, json.dumps(attrs).encode())

        def do_GET(self):
            events.append("body")
            self.error_reply()

        def error_reply(self):
            self.close_connection = True
            self.send_response(status)
            self.send_header("Content-Length", "200")
            if mode == "split":
                # BaseHTTPRequestHandler buffers status and fields separately
                # from wfile until flush_headers() or end_headers().
                self.flush_headers()
                self.wfile.flush()
                time.sleep(.09)
            self.send_header("Retry-After", str(delay))
            if status == 509:
                self.send_header("X-MEGA-Time-Left", "120")
            self.end_headers()
            if mode == "stall":
                release.wait(4)
            else:
                self.connection.shutdown(socket.SHUT_WR)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01})
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                if operation != "web":
                    (folder / "key").write_text("/file/xxxxxxxx#" + obj.key)
                stamp = time.monotonic()
                # Measure the actual diagnostic. ThreadSanitizer can spend
                # >2 s in process teardown even for a no-argument invocation.
                # Leave its exit checks enabled and validate their result too.
                cmd = [binary, base, tmp, "" if operation == "web" else "mega"]
                with subprocess.Popen(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE) as result:
                    try:
                        message = b""
                        while b"\n" not in message and len(message) < 4096:
                            left = max(0, stamp + 2 - time.monotonic())
                            if not select.select([result.stderr], [], [], left)[0]:
                                break
                            part = os.read(result.stderr.fileno(), 4096)
                            if not part:
                                break
                            message += part
                        elapsed = time.monotonic() - stamp
                        release.set()
                        out, tail = result.communicate(timeout=6)
                    finally:
                        if result.poll() is None:
                            result.kill()
                            result.wait(timeout=4)
                assert not out and not tail, (out[:80], tail[:80])
                assert not [f for f in folder.iterdir() if f.name != "key"]
                calls = (["ticket"] if operation != "web" else []) + (["body"] if operation != "ticket" else [])
                info = (operation, status, mode, result.returncode, message.strip(), events, round(elapsed, 2))
                print(*info, flush=True)
                assert result.returncode == 1 and message.strip() == expect and events == calls and elapsed < 2, info
        finally:
            release.set()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    sample = File(4096, "synthetic.bin")
    failures = 0
    for how in ["close", "split", "stall"]:
        for source, code, message in [("web", 429, b"Retry 82"), ("web", 503, b"Retry 82"),
                                      ("ticket", 509, b"Quota 120"), ("storage", 509, b"Quota 120"),
                                      ("storage", 429, b"Retry 82"), ("ticket", 503, b"Retry 82")]:
            try:
                verify(sys.argv[1], sample, source, code, how, message)
            except (AssertionError, subprocess.TimeoutExpired) as exc:
                print("FAILED", source, code, how, str(exc)[:155], flush=True)
                failures += 1
    assert failures == 0, failures
