"""Exercise the actual decoder and its sandbox on generated and RAR fixtures."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile
import zlib

from origin import _Handler, ThreadingHTTPServer


def run(binary, decoder, folder, mode="archive", error=b""):
    result = subprocess.run([binary, "http://127.0.0.1:1", str(folder), mode, decoder],
                            capture_output=True, timeout=20)
    assert not list(folder.glob(".moro-*")), result
    if error:
        assert result.returncode == 1 and error in result.stderr, result
        return None
    assert result.returncode == 0, result
    out = Path(result.stdout.decode())
    assert out.is_dir()
    for path in out.rglob("*"):
        assert not path.is_symlink()
        if path.is_file():
            assert subprocess.check_output(["/usr/bin/xattr", "-p", "com.apple.quarantine", str(path)]).startswith(b"0081;")
            assert path.stat().st_mode & 0o111 == 0
    return out


def delayed(binary, decoder):
    with tempfile.TemporaryDirectory() as source, tempfile.TemporaryDirectory() as target:
        data = bytes(range(251)) * 1000
        (Path(source) / "notes.bin").write_bytes(data)
        subprocess.run([decoder, "a", "-mx0", "-v100k", "Film.7z", "notes.bin"],
                       cwd=source, capture_output=True, check=True)
        parts = {p.name: p.read_bytes() for p in Path(source).glob("Film.7z.*")}
        assert len(parts) == 3
        folder = Path(target).resolve()
        seen = []

        class Server(_Handler):
            def do_GET(self):
                seen.append(self.path[1:])
                self._send(200, {}, parts[self.path[1:]])

        with ThreadingHTTPServer(("127.0.0.1", 0), Server) as server:
            thread = threading.Thread(target=server.serve_forever, args=(.05,))
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                cmd = [binary, url, str(folder), "parts-late-7z", decoder]
                for n in (1, 3):
                    result = subprocess.run(cmd, timeout=20, capture_output=True)
                    assert result.returncode == 0, (n, result)
                    assert sorted(seen) == sorted(parts)[:n] and not list(folder.glob(".moro-*"))
                    assert (folder / "Film").exists() == (n == 3)
                assert (folder / "Film/notes.bin").read_bytes() == data
                assert all((folder / k).read_bytes() == v for k, v in parts.items())
            finally:
                server.shutdown()
                thread.join()
    print("Explicit extraction survived a missing trailing volume and relaunch with auto extraction off")


def generated(binary, decoder):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        src = folder / "test.bin"
        src.write_bytes(bytes(range(251)) * 1000)
        data = src.read_bytes()
        (folder / "test").write_text("previous")
        subprocess.run([decoder, "a", "-mx0", "-p", "-mhe=on", "-v100k", "test.7z", "test.bin"],
                       input=b"password\npassword\n", cwd=tmp, capture_output=True, check=True)
        assert len(list(folder.glob("*.7z.*"))) == 3
        run(binary, decoder, folder, "wrong", b"password")
        run(binary, decoder, folder, "stop", b"Stopped")
        out = run(binary, decoder, folder)
        assert out.name == "test-1"
        assert (out / src.name).read_bytes() == data
        assert (folder / "test").read_text() == "previous"
        assert src.read_bytes() == data
        (folder / "test.7z.002").unlink()
        run(binary, decoder, folder, error=b"part 2")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        with zipfile.ZipFile(folder / "Travel.zip", "w") as archive:
            archive.writestr("Folder/Test.txt", "Moro")
        out = run(binary, decoder, folder)
        assert (out / "Folder/Test.txt").read_text() == "Moro"
    print("7z and ZIP extraction checks passed")
    delayed(binary, decoder)


def rar(binary, decoder, corpus):
    # Upstream test archive from github.com/markokr/rarfile at v4.2.
    digest = "dcf487b64541c07a47888d51fd199a96aae320e735a8ed923d698c4e6062f39f"
    assert hashlib.sha256(Path(corpus).read_bytes()).hexdigest() == digest
    with tarfile.open(corpus, "r:gz") as src:
        for version in (3, 5):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp).resolve()
                for part in (3, 1, 2):
                    name = f"rar{version}-vols.part{part}.rar"
                    (folder / name).write_bytes(src.extractfile("rarfile-4.2/test/files/" + name).read())
                out = run(binary, decoder, folder)
                assert zlib.crc32((out / "vols/bigfile.txt").read_bytes()) == 0x509ad74c
                assert zlib.crc32((out / "vols/smallfile.txt").read_bytes()) == 0xd08a1f86
                assert len(list(folder.glob("*.rar"))) == 3
        for name in ("rar5-psw.rar", "rar5-hpsw.rar"):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp).resolve()
                (folder / name).write_bytes(src.extractfile("rarfile-4.2/test/files/" + name).read())
                run(binary, decoder, folder, "wrong", b"password")
                out = run(binary, decoder, folder)
                assert zlib.crc32((out / "stest1.txt").read_bytes()) == 0xc5b7e6a2
    print("RAR3 and RAR5 multipart and password checks passed")


if __name__ == "__main__":
    exe = str(Path(sys.argv[2]).resolve())
    generated(sys.argv[1], exe)
    if len(sys.argv) > 3:
        rar(sys.argv[1], exe, sys.argv[3])
