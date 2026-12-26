"""Local public-share protocol fixture. All keys and bytes are synthetic.
LibreSSL encrypts independently of the app's CommonCrypto decryption.
"""
import base64
import contextlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit, parse_qs

from origin import _Handler, ThreadingHTTPServer


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def aes(data, key, mode="cbc", iv=bytes(16)):
    cmd = ["/usr/bin/openssl", "enc", "-aes-128-" + mode, "-nopad", "-K", key.hex()]
    if mode != "ecb":
        cmd += ["-iv", iv.hex()]
    return subprocess.run(cmd, input=data, capture_output=True, check=True).stdout


def padded(data):
    return data + bytes(-len(data) % 16)


def xor(x, y):
    return bytes(a ^ b for a, b in zip(x, y))


def attr(name, key):
    raw = b"MEGA" + json.dumps({"n": name}, ensure_ascii=False).encode()
    return b64(aes(padded(raw), key))


class File:
    def __init__(self, size):
        key = bytes(range(16))
        nonce = bytes(range(80, 88))
        self.name = "Blood orange 🍊.bin"
        self.data = (bytes(range(251)) * (1 + size // 251))[:size]
        self.content = aes(self.data, key, "ctr", nonce + bytes(8))
        self.attr = attr(self.name, key)
        tags = []
        start = 0
        while start < size:
            span = min(8, len(tags) + 1) * 131072
            part = self.data[start:start + span]
            tags.append(aes(padded(part), key, iv=nonce * 2)[-16:])
            start += span
        tag = aes(b"".join(tags), key)[-16:] if tags else bytes(16)
        suffix = nonce + xor(tag[:4], tag[4:8]) + xor(tag[8:12], tag[12:16])
        self.raw = xor(key, suffix) + suffix
        self.key = b64(self.raw)


@contextlib.contextmanager
def serve(file, mode=""):
    offsets = []
    calls = []

    class Handler(_Handler):
        def do_POST(self):
            path = urlsplit(self.path)
            assert path.path == "/cs"
            [item] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(item)
            assert item["a"] == "g" and item["p"] == "xxxxxxxx"
            reply = {"s": len(file.data), "at": file.attr}
            if "g" in item:
                assert item["ssl"] == 2
                reply["g"] = base + "/blob"
            if mode == "quota":
                reply = {"e": -17, "tl": 321}
            if mode == "gone":
                reply = -9
            if mode == "bad":
                reply["at"] = "broken"
            self._send(200, {"Content-Type": "application/json"}, json.dumps([reply]).encode())

        def do_GET(self):
            assert self.path.startswith("/blob/")
            start, end = map(int, self.path.split("/")[-1].split("-"))
            assert end == len(file.data) - 1
            offsets.append(start)
            if mode == "time":
                return self._send(509, {"X-MEGA-Time-Left": "56"})
            data = file.content[start:]
            size = len(data)
            if mode == "cut" and len(offsets) == 1:
                data = data[:777777]
                self.close_connection = True
            if mode == "corrupt":
                data = data[:-1] + bytes([data[-1] ^ 1])
            self._send(200, {}, data, length=size)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base = "http://127.0.0.1:%s" % server.server_port
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        worker.start()
        try:
            yield base, offsets, calls
        finally:
            server.shutdown()
            worker.join()


def check(binary, file, mode="", expected=None):
    with serve(file, mode) as (base, offsets, calls), tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "key").write_text(file.key)
        result = subprocess.run([binary, base, tmp, "mega"], capture_output=True, timeout=15)
        assert calls, result
        if expected is not None:
            assert result.returncode == 1 and expected in result.stderr, result
            assert list(folder.iterdir()) == [folder / "key"]
        else:
            assert result.returncode == 0, (len(file.data), mode, result)
            assert (folder / file.name).read_bytes() == file.data
        if mode == "cut":
            assert offsets == [0, 393216], offsets
        if mode == "bad":
            assert not offsets


def verify(binary):
    for size in (0, 1, 15, 16, 17, 131072, 393215, 393216, 4718592):
        check(binary, File(size))
    file = File(7021001)
    check(binary, file, "cut")
    for mode, expected in (("bad", b"key"), ("gone", b"available"),
                           ("quota", b"Quota 321"), ("time", b"Quota 56"),
                           ("corrupt", b"integrity")):
        check(binary, file, mode, expected)
    print("MEGA transfer checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
