"""Resume a 50 GB logical file without writing a 50 GB fixture.

An interrupted origin creates the initial stage. Seed the unwritten middle
with a sparse hole in that same inode. The reader independently rechecks it
on each launch. Only the small head and tail cross the loopback connection.
"""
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


MIB = 1024 * 1024
TOTAL = 50_000_000_000
OFFSET = TOTAL - (24 * MIB + 137)
CUT = OFFSET + 19 * MIB + 11
TAG = '"large-v1"'


def seed(partial, head):
    validator = partial.with_name("validator")
    record = json.loads(validator.read_bytes())
    assert record["tag"] == TAG and record["saved"] >= MIB
    assert record["checksum"] == zlib.crc32(head[:record["saved"]])
    assert partial.read_bytes() == head
    with partial.open("r+b") as output:
        # Keep allocation bounded even on a filesystem without sparse support.
        for size in range(64 * MIB, OFFSET, 64 * MIB):
            output.truncate(size)
            if partial.stat().st_blocks * 512 > 16 * MIB:
                raise RuntimeError("Large resume test requires sparse files")
        output.truncate(OFFSET)
    block = bytes(8 * MIB)
    checksum = zlib.crc32(head)
    for pos in range(len(head), OFFSET, len(block)):
        checksum = zlib.crc32(block[:OFFSET - pos], checksum)
    record.update(saved=OFFSET, checksum=checksum, size=TOTAL)
    validator.write_text(json.dumps(record))
    return validator


def verify(binary):
    head = bytes(range(256)) * 8192
    tail = (bytes(range(251)) * ((TOTAL - OFFSET) // 251 + 1))[:TOTAL - OFFSET]
    requests = []
    release = threading.Event()
    started = time.monotonic()

    class Origin(_Handler):
        def do_GET(self):
            requests.append((self.path, self.headers.get("Range"), self.headers.get("If-Range")))
            self.close_connection = True
            if len(requests) == 1:
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("ETag", TAG)
                self.end_headers()
                # Break the stream after one complete chunk.
                self.wfile.write(f"{len(head):x}\r\n".encode() + head + b"\r\n")
                return
            if not self.headers.get("Range"):
                return self._send(412, {})
            start = int(self.headers["Range"][6:-1])
            if not OFFSET <= start < CUT:
                return self._send(416, {})
            stop = CUT if len(requests) == 2 else TOTAL
            headers = {"ETag": TAG, "Content-Range": f"bytes {start}-{TOTAL - 1}/{TOTAL}"}
            self._send(206, headers, tail[start-OFFSET:stop-OFFSET], length=TOTAL-start)
            if stop == CUT:
                release.wait(timeout=15)

    with ThreadingHTTPServer(("127.0.0.1", 0), Origin) as server, tempfile.TemporaryDirectory() as folder:
        thread = threading.Thread(target=server.serve_forever, args=(.05,))
        thread.start()
        try:
            root = Path(folder).resolve()
            (root / "test-key").write_bytes(secrets.token_bytes(32))
            cmd = [binary, f"http://127.0.0.1:{server.server_port}/payload", root, "web-restart"]
            first = subprocess.run(cmd, capture_output=True, timeout=30)
            assert first.returncode and requests == [("/payload", None, None)], first
            partial, = root.glob(".moro-*/partial")
            validator = seed(partial, head)
            print("Seeded at", OFFSET, "bytes with", partial.stat().st_blocks * 512, "physical bytes")
            child = subprocess.Popen(cmd)
            try:
                deadline = time.monotonic() + 180
                while partial.stat().st_size != CUT:
                    assert child.poll() is None and time.monotonic() < deadline, requests
                    time.sleep(.02)
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=5)
                release.set()
            saved = json.loads(validator.read_bytes())["saved"]
            assert OFFSET + 16 * MIB <= saved < CUT, saved
            assert requests[1] == ("/payload", f"bytes={OFFSET}-", TAG), requests
            print("Interrupted at", CUT, "bytes, last checkpoint", saved)
            subprocess.run(cmd, check=True, timeout=180)
            assert requests[2:] == [("/payload", f"bytes={saved}-", TAG)], requests
            result = root / "result.bin"
            assert result.stat().st_size == TOTAL and result.stat().st_blocks * 512 < 64 * MIB
            assert not list(root.glob(".moro-*"))
            zero = bytes(8 * MIB)
            with result.open("rb") as source:
                assert source.read(len(head)) == head
                for pos in range(len(head), OFFSET, len(zero)):
                    count = min(len(zero), OFFSET - pos)
                    assert source.read(count) == zero[:count], pos
                assert source.read() == tail
            print("Both conditional ranges and every byte of", TOTAL, "verified in",
                  round(time.monotonic() - started, 2), "seconds")
        finally:
            release.set()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    verify(sys.argv[1])
