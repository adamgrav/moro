"""Exercise the same scheduler, workers and user actions as the app."""
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from origin import _Handler, ThreadingHTTPServer


def verify(binary, decoder):
    data = bytes(range(256)) * 8192
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("Notes/readme.txt", "Moro")
    other = io.BytesIO()
    with zipfile.ZipFile(other, "w") as archive:
        archive.writestr("Notes/readme.txt", "Second")
    offsets = []
    release = threading.Event()

    class Handler(_Handler):
        def handle(self):
            try:
                super().handle()
            except ConnectionResetError:  # Pause and quit close an active response.
                pass

        def do_GET(self):
            if self.path == "/challenge":
                return self._send(200, {}, b'<div id="content"><input name=Pass1></div>')
            if self.path == "/silent":
                (folder / "accepted").touch()
                release.wait(timeout=8)
                self.close_connection = True
                return
            if self.path == "/a.bin":
                return self._send(200, {}, data[:1024])
            if self.path == "/Pack.zip":
                return self._send(200, {}, blob.getvalue())
            if self.path == "/other/Pack.zip":
                return self._send(200, {}, other.getvalue())
            if self.path == "/gone":
                return self._send(404, {})
            assert self.path == "/slow.bin"
            start = 0
            if self.headers.get("Range"):
                start = int(self.headers["Range"][6:-1])
                assert self.headers["If-Range"] == '"stable"'
            offsets.append(start)
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.send_header("ETag", '"stable"')
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            self.end_headers()
            for chunk in range(start, len(data), 65536):
                try:
                    self.wfile.write(data[chunk:chunk + 65536])
                except (BrokenPipeError, ConnectionResetError):
                    break
                time.sleep(.015)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            for mode in ("silent-pause", "silent-quit"):
                release = threading.Event()
                with tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp).resolve()
                    try:
                        result = subprocess.run([binary, base, tmp, mode, decoder],
                                                capture_output=True, timeout=4)
                        assert result.returncode == 0 and (folder / "accepted").exists(), result
                    finally:
                        release.set()
            for mode in ("session", "quit", "remove"):
                offsets.clear()
                with tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp).resolve()
                    result = subprocess.run([binary, base, tmp, mode, decoder],
                                            capture_output=True, timeout=16)
                    assert result.returncode == 0, (mode, offsets, result)
                    if mode == "session":
                        assert len(offsets) == 2 and offsets[0] == 0 < offsets[1], offsets
                        assert (folder / "slow.bin").read_bytes() == data
                        assert (folder / "a.bin").read_bytes() == data[:1024]
                        assert not (folder / "gone").exists()
                        assert {(folder / name / "Notes" / "readme.txt").read_text()
                                for name in ("Pack", "Pack-1")} == {"Moro", "Second"}
                        assert (folder / "Pack-1.zip").is_file()
                        assert not list(folder.glob(".moro-*"))
                    elif mode == "remove":
                        assert not (folder / "slow.bin").exists()
                    else:
                        assert not (folder / "slow.bin").exists()
                        assert list(folder.glob(".moro-*/partial"))
        finally:
            server.shutdown()
            thread.join()
    print("Queue, concurrent worker, pause, auto-extract, remove, silent response and quit checks passed")


if __name__ == "__main__":
    verify(*sys.argv[1:])
