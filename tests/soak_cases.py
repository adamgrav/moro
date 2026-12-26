"""Interrupt real workers via synthetic environment events. Only loopback is used."""
from pathlib import Path
import secrets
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


def phase(binary, parent, name):
    run = subprocess.run([binary, "http://127.0.0.1:1", parent, name], capture_output=True, timeout=16)
    assert run.returncode == 0, (name, run.stderr[-1200:])


def select_root(parent, folder):
    (parent / "test-key").write_bytes(secrets.token_bytes(32))
    (parent / "root").write_text(str(folder))


def check_outputs(folder):
    assert not list(folder.rglob(".moro-*"))
    assert sorted(p.name for p in (folder / "Saved").iterdir()) == [f"{i}.bin" for i in range(4)]
    for i in range(4):
        assert (folder / "Saved" / f"{i}.bin").read_bytes() == b"abc"


def replacement(binary):
    with tempfile.TemporaryDirectory() as tmp:
        parent = Path(tmp).resolve()
        folder = parent / "destination"
        folder.mkdir()
        select_root(parent, folder)
        phase(binary, parent, "volume-seed")
        saved = parent / "original"
        folder.rename(saved)
        phase(binary, parent, "volume-missing")
        assert not folder.exists()
        folder.mkdir()
        phase(binary, parent, "volume-missing")
        assert not list(folder.iterdir())
        folder.rmdir()
        saved.rename(folder)
        phase(binary, parent, "volume-restore")
        check_outputs(folder)
    print("Missing destination, same-path replacement, partial and rename recovery passed")


if __name__ == "__main__":
    reconnect(sys.argv[1])
    replacement(sys.argv[1])
