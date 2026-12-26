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
with tempfile.TemporaryDirectory() as tmp:
    result = subprocess.run([sys.argv[1], tmp, "http://127.0.0.1:1", "", "shift"], timeout=15, capture_output=True)
    assert result.returncode == 0, (result.returncode, result.stderr[-1100:])
print("AppKit controls after reordering and filtering, and disk delivery checks passed")
