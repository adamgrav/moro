"""Invoke target/action on native controls in a private, invisible window."""
from pathlib import Path
import subprocess
import sys
import tempfile

import origin


with origin.serve() as base, tempfile.TemporaryDirectory() as tmp:
    result = subprocess.run([sys.argv[1], tmp, base], timeout=25, capture_output=True)
    assert result.returncode == 0, (result.returncode, result.stderr[-1100:])
    folder = Path(tmp)
    assert (folder / "file").read_bytes() == origin.DATA
    assert not (folder / "skip").exists()


class StatusTransfer(origin._Handler):
    def do_GET(self):
        if self.headers.get("Range"):
            assert self.headers["If-Range"] == origin.ETAG
            return super().do_GET()
        # Withhold the tail until Moro pauses or quits. Only a conditional
        # resume can finish the first download and release the test.
        self.close_connection = True
        self._send(200, {"ETag": origin.ETAG}, origin.DATA[:65537], length=len(origin.DATA))
        self.connection.settimeout(30)
        self.connection.recv(1)


with origin.serve(StatusTransfer) as base, tempfile.TemporaryDirectory() as tmp:
    result = subprocess.run([sys.argv[1], tmp, base, "", "status"], timeout=15, capture_output=True)
    assert result.returncode == 0, (result.returncode, result.stderr[-1100:])
    assert (Path(tmp) / "file").read_bytes() == origin.DATA
    partial, = Path(tmp).glob(".moro-*/partial")
    prefix = partial.read_bytes()
    assert prefix and origin.DATA.startswith(prefix) and not (Path(tmp) / "keep").exists()


for mode in ("shift", "reorder", "connections"):
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run([sys.argv[1], tmp, "http://127.0.0.1:1", "", mode], timeout=15, capture_output=True)
        assert result.returncode == 0, (mode, result.returncode, result.stderr[-1100:])
print("AppKit controls, download routing, queue reordering, menu bar, background delivery and disk checks passed")
