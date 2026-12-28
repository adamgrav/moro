"""Black box checks. Only the probe executable accepts the synthetic partial."""
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

import origin


def run(binary, base, folder, endpoint, validator="", ok=True):
    result = subprocess.run([binary, base + endpoint, str(folder), validator],
                            timeout=10, capture_output=True)
    assert (result.returncode == 0) == ok, (endpoint, result)
    return result.stderr


def verify(binary):
    agents = []

    class Capture(origin._Handler):
        def do_GET(self):
            agents.append(self.headers.get_all("User-Agent"))
            super().do_GET()

    with origin.serve(Capture) as base:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            run(binary, base, folder, "/uneven")
            assert (folder / "file.bin").read_bytes() == origin.UNEVEN
            plist = Path(__file__).resolve().parents[1] / "resources/Info.plist"
            version = plistlib.loads(plist.read_bytes())["CFBundleShortVersionString"]
            assert agents == [[f"Moro/{version} (macOS)"]], (version, agents)
        for path, tag in [
            ("/file", ""), ("/file", '"v1"'), ("/ignore", origin.ETAG),
            ("/wrong", origin.ETAG), ("/drop", ""), ("/redirect", ""),
            ("/redirect", origin.ETAG),  # Different effective URL, same strong tag.
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder / "file.bin").write_bytes(b"untouched")
                run(binary, base, folder, path, tag)
                assert (folder / "file-1.bin").read_bytes() == origin.DATA, path
                assert (folder / "file.bin").read_bytes() == b"untouched"
                assert not list(folder.glob(".moro-*")), path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            run(binary, base, folder, "/tail", '"stable"')
            assert (folder / "file.bin").read_bytes() == b"old"
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            run(binary, base, folder, "/named")
            assert (folder / "Original.part1.rar").read_bytes() == origin.DATA
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            assert b"Retry 2" in run(binary, base, folder, "/busy", ok=False)
            reply = run(binary, base, folder, "/later", ok=False)
            assert reply.startswith(b"Retry ") and 3580 <= int(reply.split()[1]) <= 3601, reply
            assert b"Too many requests" in run(binary, base, folder, "/earlier", ok=False)
            assert b"HTTP 503" in run(binary, base, folder, "/busy-redirect", ok=False)
            assert b"disk space" in run(binary, base, folder, "/too-big", ok=False)
            assert b"not found" in run(binary, base, folder, "/missing", ok=False)
            assert not list(folder.iterdir())
            assert b"changed" in run(binary, base, folder, "/file", "swap", False)
            assert next(folder.glob(".moro-*/partial")).read_bytes() == b"unrelated"
    print("Transfer checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
