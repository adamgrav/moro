"""End-to-end tests using the tiny Cmdr multipart test archives.

Obtain the named inputs under crates/cmdr-archive/test-fixtures/rar/ at
https://github.com/getcmdr/cmdr/tree/13ac3658af3a01cfe14dbc2302c292b3a06c8b67
The expected digests are from the upstream *.part1.expected.json files.
"""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from origin import _Handler, ThreadingHTTPServer

EXPECTED = {
    "notes.txt": "078633b9e4719d6cb370af1e8ce34254cd4f462f32e8440ec29f9e11a9f6f0c1",
    "spanning.bin": "72b2edcaccdf4ecd0eaa17793d674d6cd813d37719e4fea106b1a8c09454ee35",
    "hidden.txt": "81c3d4a9bd80d28a38ca2537b42c1c1bf5122ad3de1e54b9131509f025407994"
}
SETS = {
    "cmdr4_volumes_header_encrypted": "0ee78c20b44215802e795711ec5295be45ae7984af2fbf813f39bfe7bd246874",
    "cmdr5_volumes_encrypted": "c280d88a91696f3e3aa5767525be3a6f000a3bed029f5889ea9b12418acd10c8",
    "cmdr5_volumes_header_encrypted": "2a88e1a3731a6bf1d6bb1f04910b4f85c7c85a2ce3387c7fd8a7920f006449e8",
}


def check(binary, decoder, corpus, name, mode):
    parts = {f"Film.part{i}.rar": (corpus / name / f"{name}.part{i}.rar").read_bytes()
             for i in range(1, 4)}

    assert hashlib.sha256(b"".join(parts.values())).hexdigest() == SETS[name]

    class Server(_Handler):
        def do_GET(self):
            self._send(200, {}, parts[self.path[1:]])

    with ThreadingHTTPServer(("127.0.0.1", 0), Server) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp).resolve()
                collision = folder / "Film.part2.rar"
                collision.write_bytes(b"leave this alone")
                url = f"http://127.0.0.1:{server.server_port}"
                if mode == "parts-late-rar":
                    first = subprocess.run([binary, url, str(folder), mode, decoder], timeout=20, capture_output=True)
                    assert first.returncode == 0, (name, first)
                    assert not (folder / "Film").exists() and not list(folder.glob(".moro-*"))
                    assert not (folder / "Film.part3.rar").exists() and collision.read_bytes() == b"leave this alone"
                    assert b"test_password_1" not in first.stdout + first.stderr
                    assert all(b"test_password_1" not in p.read_bytes() for p in folder.glob("store*"))
                proc = subprocess.run([binary, url, str(folder), mode, decoder],
                                      timeout=20, capture_output=True)
                assert proc.returncode == 0, (name, proc)
                assert collision.read_bytes() == b"leave this alone"
                for member, data in parts.items():
                    path = "Film-1.part2.rar" if member == collision.name else member
                    assert (folder / path).read_bytes() == data
                got = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (folder / "Film").iterdir()}
                assert got == EXPECTED, got
                assert not list(folder.glob(".moro-*"))
                for secret in (b"test_password_1", b"wrong_password"):
                    assert secret not in proc.stdout + proc.stderr
                    assert all(secret not in p.read_bytes() for p in folder.glob("store*"))
        finally:
            server.shutdown()
            thread.join()
    print(name, mode, "passed")


if __name__ == "__main__":
    for kind in SETS:
        for case in ("parts", "parts-correct", "parts-retry", "parts-late-rar", "parts-arrive-rar"):
            check(sys.argv[1], sys.argv[2], Path(sys.argv[3]), kind, case)
