"""Invoke target/action on native controls in a private, invisible window."""
from pathlib import Path
import subprocess
import sys
import tempfile

import origin
import paths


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

# Real Pause, Change Connection and Resume while the original socket
# is still open, in both directions. The proxy fixture never forwards.
for primary, backup in (("connect", "socks5h"), ("socks5h", "connect")):
    with paths.servers("checkpoint") as served, tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "DownloadPath").write_text(served.paths[primary])
        (root / "backup").write_text(served.paths[backup])
        trial = subprocess.run([sys.argv[1], tmp, served.base, "", "change-live"], timeout=22, capture_output=True)
        assert not trial.returncode, (trial.returncode, trial.stderr[-900:], served.transfer)
        assert (root / "transfer.bin").read_bytes() == origin.UNEVEN
        assert [(x[0], x[3]) for x in served.transfer] == [(primary, None), (backup, "bytes=1359715-")]
        assert not list(root.glob(".moro-*"))
print("Active HTTP file paused, manually rebound and resumed at byte 1359715 in both directions")
