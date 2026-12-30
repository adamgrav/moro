"""Interrupt the real web reader, including an edited partial of the same size."""
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import zlib

from origin import _Handler, ThreadingHTTPServer


def verify(binary, parent=None, pressure=None):
    chunk = 1024 * 1024
    data = b"".join(bytes([n]) * chunk for n in range(24))
    seen = []
    replacement_size = 1 << 60 if pressure is None else 20 * chunk
    reject_range = threading.Event()
    replace = threading.Event()
    reject_reset = threading.Event()
    release = threading.Event()

    class Handler(_Handler):
        def do_GET(self):
            assert self.path == "/payload"
            offset = int(self.headers.get("Range", "bytes=0-")[6:-1])
            seen.append(offset)
            headers = {"ETag": '"v1"'}
            if offset:
                assert self.headers["If-Range"] == '"v1"'
                if reject_range.is_set():
                    return self._send(416, {"Content-Range": "bytes */3"})
                if replace.is_set():
                    # The origin ignores the range and starts a full
                    # replacement. Space must be checked before either reset.
                    return self._send(200, {"ETag": '"v2"'}, b"replacement", length=replacement_size)
                if reject_reset.is_set():
                    # The origin ignores If-Range. Fail the atomic checkpoint
                    # replacement after validation and before any data loss.
                    saved_record = partial.with_name("validator")
                    saved_record.rename(partial.with_name("original-record"))
                    saved_record.mkdir()
                    return self._send(200, {"ETag": '"v2"'}, b"replacement")
                headers["Content-Range"] = f"bytes {offset}-{len(data)-1}/{len(data)}"
                return self._send(206, headers, data[offset:])
            if reject_range.is_set():
                assert not self.headers.get("Range") and not self.headers.get("If-Range")
                return self._send(200, {"ETag": '"v2"'}, b"replacement", length=replacement_size)
            self._send(200, headers, data[:21*chunk], length=len(data))
            release.wait(timeout=12)
            self.close_connection = True

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/payload"
            with tempfile.TemporaryDirectory(dir=parent) as tmp:
                root = Path(tmp).resolve()
                (root / "test-key").write_bytes(secrets.token_bytes(32))
                cmd = [binary, url, root, "web-restart"]
                process = subprocess.Popen(cmd, stderr=subprocess.PIPE)
                try:
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        partial = next(root.glob(".moro-*/partial"), None)
                        if partial and partial.stat().st_size == 21 * chunk:
                            break
                        if process.poll() is not None:
                            raise AssertionError(process.communicate())
                        time.sleep(.005)
                    else:
                        raise AssertionError("Did not reach crash point")
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait(timeout=5)
                    release.set()

                checkpoint = json.loads(partial.with_name("validator").read_bytes())
                saved = checkpoint["saved"]
                assert 17 * chunk <= saved < partial.stat().st_size
                assert checkpoint["checksum"] == zlib.crc32(data[:saved])
                initial = partial.stat()
                with partial.open("r+b") as output:
                    output.seek(chunk)
                    output.write(b"X")
                assert partial.stat().st_ino == initial.st_ino and partial.stat().st_size == initial.st_size
                bad = subprocess.run(cmd, capture_output=True, timeout=8)
                assert bad.returncode and b"changed" in bad.stderr and seen == [0], bad
                assert not (root / "result.bin").exists() and partial.stat().st_size == initial.st_size
                with partial.open("r+b") as output:
                    output.seek(chunk)
                    assert output.read(1) == b"X"
                    output.seek(chunk)
                    output.write(data[chunk:chunk+1])
                replace.set()
                with (pressure if pressure is not None else nullcontext()):
                    full = subprocess.run(cmd, capture_output=True, timeout=8)
                assert full.returncode and b"disk space" in full.stderr and seen == [0, saved], full
                assert partial.read_bytes() == data[:21*chunk], "insufficient space for replacement lost saved bytes"
                assert json.loads(partial.with_name("validator").read_bytes()) == checkpoint
                replace.clear()
                tried = [0, saved]
                if pressure is None:
                    # An unsatisfied suffix must lead to one unconditional GET.
                    # Reject an oversized replacement before resetting the old
                    # validator or truncating any of the unwitnessed tail.
                    original = partial.with_name("validator").read_bytes()
                    reject_range.set()
                    denied = subprocess.run(cmd, capture_output=True, timeout=8)
                    tried.extend([saved, 0])
                    assert denied.returncode and b"disk space" in denied.stderr and seen == tried, denied
                    assert not (root / "result.bin").exists() and partial.read_bytes() == data[:21*chunk]
                    assert partial.with_name("validator").read_bytes() == original
                    reject_range.clear()
                reject_reset.set()
                failed = subprocess.run(cmd, capture_output=True, timeout=8)
                assert failed.returncode and seen == tried + [saved]
                assert partial.read_bytes() == data[:21*chunk], "lost prefix before replacing its validator"
                current = partial.with_name("validator")
                current.rmdir()
                partial.with_name("original-record").rename(current)
                reject_reset.clear()
                subprocess.run(cmd, check=True, timeout=8)
                assert seen == tried + [saved, saved], seen
                result = root / "result.bin"
                assert hashlib.sha256(result.read_bytes()).digest() == hashlib.sha256(data).digest()
                assert not list(root.glob(".moro-*"))
        finally:
            release.set()
            server.shutdown()
            thread.join()
    print("Web checkpoint, edit detection, replacement preflight, failed reset and verified resume passed")


if __name__ == "__main__":
    verify(sys.argv[1])
