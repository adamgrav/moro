"""Interrupt the real web reader, including an edited partial of the same size."""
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


def verify(binary):
    chunk = 1024 * 1024
    data = b"".join(bytes([n]) * chunk for n in range(24))
    seen = []
    release = threading.Event()

    class Handler(_Handler):
        def do_GET(self):
            assert self.path == "/payload"
            offset = int(self.headers.get("Range", "bytes=0-")[6:-1])
            seen.append(offset)
            headers = {"ETag": '"v1"'}
            if offset:
                assert self.headers["If-Range"] == '"v1"'
                headers["Content-Range"] = f"bytes {offset}-{len(data)-1}/{len(data)}"
                return self._send(206, headers, data[offset:])
            self._send(200, headers, data[:21*chunk], length=len(data))
            release.wait(timeout=12)
            self.close_connection = True

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/payload"
            with tempfile.TemporaryDirectory() as tmp:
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
                subprocess.run(cmd, check=True, timeout=8)
                assert seen == [0, saved], seen
                result = root / "result.bin"
                assert hashlib.sha256(result.read_bytes()).digest() == hashlib.sha256(data).digest()
                assert not list(root.glob(".moro-*"))
        finally:
            release.set()
            server.shutdown()
            thread.join()
    print("Web crash checkpoint, same-inode edit rejection and verified prefix resume passed")


if __name__ == "__main__":
    verify(sys.argv[1])
