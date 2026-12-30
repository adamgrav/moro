"""Interrupt the real web reader, including an edited partial of the same size."""
from contextlib import closing, nullcontext
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zlib

from origin import _Handler, ThreadingHTTPServer


def verify(binary, parent=None, pressure=None, *, finish_chunked=False):
    chunk = 1024 * 1024
    data = b"".join(bytes([n]) * chunk for n in range(24))
    seen = []
    replacement_size = 1 << 60 if pressure is None else 20 * chunk
    reject_range = threading.Event()
    replace = threading.Event()
    chunked = threading.Event()
    finish = threading.Event()
    holding = threading.Event()
    end_stream = threading.Event()
    next_data = data[::-1] + b"end"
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
                if chunked.is_set():
                    self.send_response(200)
                    self.send_header("Transfer-Encoding", "chunked")
                    self.send_header("ETag", '"v3"')
                    self.end_headers()
                    # A stream can end with an error *after* transferring
                    # enough bytes for multiple durable checkpoints.
                    payload = next_data if finish.is_set() else next_data[:3 * chunk]
                    try:
                        self.wfile.write(f"{len(payload):x}\r\n".encode())
                        self.wfile.write(payload)
                        if holding.is_set():
                            end_stream.wait(10)
                        if finish.is_set():
                            self.wfile.write(b"\r\n0\r\n\r\n")
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    self.close_connection = True
                    return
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
                def check_counts():
                    # Admission runs before the first network byte. The disk
                    # length includes an uncommitted tail after a hard kill.
                    with closing(sqlite3.connect(root / "web.db")) as db:
                        row, = db.execute("SELECT payload FROM queue WHERE id>0")
                    job = json.loads(row[0])
                    assert (job["bytes"], job["size"]) == (saved, len(data)), (job["bytes"], job["size"], saved)

                initial = partial.stat()
                with partial.open("r+b") as output:
                    output.seek(chunk)
                    output.write(b"X")
                assert partial.stat().st_ino == initial.st_ino and partial.stat().st_size == initial.st_size
                bad = subprocess.run(cmd, capture_output=True, timeout=8)
                assert bad.returncode and b"changed" in bad.stderr and seen == [0], bad
                assert not (root / "result.bin").exists() and partial.stat().st_size == initial.st_size
                check_counts()
                with partial.open("r+b") as output:
                    output.seek(chunk)
                    assert output.read(1) == b"X"
                    output.seek(chunk)
                    output.write(data[chunk:chunk+1])
                replace.set()
                with (pressure if pressure is not None else nullcontext()):
                    full = subprocess.run(cmd, capture_output=True, timeout=8)
                    assert full.returncode and b"disk space" in full.stderr and seen == [0, saved], full
                    assert partial.read_bytes() == data[:21*chunk], "a known-length reset discarded the prefix"
                    replace.clear()
                    chunked.set()
                    short = subprocess.run(cmd, capture_output=True, timeout=8)
                    assert short.returncode and seen == [0, saved, saved], short
                    if pressure is not None:
                        assert b"disk space" in short.stderr, short
                assert partial.read_bytes() == data[:21*chunk], "unfinished chunked replacement lost saved bytes"
                assert json.loads(partial.with_name("validator").read_bytes()) == checkpoint
                check_counts()
                chunked.clear()
                tried = [0, saved, saved]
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
                if finish_chunked:
                    chunked.set()
                    finish.set()
                if pressure is None and not finish_chunked:
                    # Kill the process with a complete original prefix
                    # followed by an uncommitted replacement suffix.
                    chunked.set()
                    holding.set()
                    child = subprocess.Popen(cmd, stderr=subprocess.PIPE)
                    try:
                        deadline = time.monotonic() + 8
                        while partial.stat().st_size != initial.st_size + 3 * chunk:
                            if child.poll() is not None or time.monotonic() > deadline:
                                raise AssertionError("Replacement suffix was not staged")
                            time.sleep(.005)
                    finally:
                        if child.poll() is None:
                            child.kill()
                        child.wait(timeout=5)
                        end_stream.set()
                    holding.clear()
                    chunked.clear()
                    assert partial.read_bytes()[:initial.st_size] == data[:21*chunk]
                    assert json.loads(current.read_bytes()) == checkpoint
                    check_counts()
                    tried.append(saved)
                subprocess.run(cmd, check=True, timeout=8)
                assert seen == tried + [saved, saved], seen
                result = root / "result.bin"
                assert hashlib.sha256(result.read_bytes()).digest() == hashlib.sha256(next_data if finish_chunked else data).digest()
                assert not list(root.glob(".moro-*"))
        finally:
            release.set()
            server.shutdown()
            thread.join()
    print("Web checkpoint, edit detection, replacement preflight, failed reset and verified resume passed")


if __name__ == "__main__":
    verify(sys.argv[1])
    verify(sys.argv[1], finish_chunked=True)
    print("Chunked replacement held the old checkpoint through failure and published the full new body")
