"""Interrupt real workers via synthetic environment events. Only loopback is used."""
import json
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


def live_replacement(binary, tagged):
    """Replace the selected root while a real worker owns an open file."""
    cut = 1572875
    body = bytes(range(251)) * 12000
    starts = []
    headers = {"ETag": '"stable"'} if tagged else {}

    class Handler(_Handler):
        def do_GET(self):
            assert self.path == "/transfer"
            start = int(self.headers.get("Range", "bytes=0-")[6:-1])
            starts.append(start)
            if len(starts) == 1:
                self._send(200, headers, body[:cut], length=len(body))
                release.wait(timeout=12)
                if release.is_set():
                    self.wfile.write(body[cut:])
            elif tagged:
                assert self.headers["If-Range"] == headers["ETag"] and start > 0
                response = dict(headers, **{"Content-Range": f"bytes {start}-{len(body)-1}/{len(body)}"})
                self._send(206, response, body[start:])
            else:
                assert "Range" not in self.headers
                self._send(200, headers, body)

    def wait_for(check):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            assert proc.poll() is None, (proc.returncode, starts)
            result = check()
            if result:
                return result
            time.sleep(.005)
        raise AssertionError((check.__code__.co_firstlineno, starts))

    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        root = Path(tmp).resolve()
        target, original, other = (root / name for name in ("destination", "original", "other"))
        target.mkdir()
        release = threading.Event()
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(.025,))
        proc = subprocess.Popen([binary, base, root, "replace-live"])
        thread.start()
        try:
            part = wait_for(lambda: next((p for p in target.glob(".moro-*/partial") if p.stat().st_size == cut), None))
            checkpoint = json.loads(part.with_name("validator").read_text())["saved"]
            assert 1048576 <= checkpoint <= cut if tagged else checkpoint == 0
            target.rename(original)
            decoy = target / part.parent.name
            decoy.mkdir(parents=True)
            for name in ("partial", "validator"):
                (decoy / name).write_bytes(b"untouched")
            release.set()
            wait_for(lambda: (root / "waiting").exists())
            assert starts == [0] and list(target.iterdir()) == [decoy]
            assert {p.name: p.read_bytes() for p in decoy.iterdir()} == {
                "partial": b"untouched", "validator": b"untouched"}
            target.rename(other)
            original.rename(target)
            (target / "transfer").write_bytes(b"keep")
            (root / "back").touch()
            assert proc.wait(timeout=8) == 0
            assert starts == [0, checkpoint]
            assert (target / "transfer").read_bytes() == b"keep"
            assert (target / "transfer-1").read_bytes() == body
            assert not list(target.glob(".moro-*"))
        finally:
            release.set()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            server.shutdown()
            thread.join()
    print("Mid-transfer folder replacement passed", "checkpoint" if tagged else "restart")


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
    live_replacement(sys.argv[1], True)
    live_replacement(sys.argv[1], False)
