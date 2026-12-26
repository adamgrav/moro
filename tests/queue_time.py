"""Measure the real queue paths using fresh temporary keys and storage."""
import subprocess
import sys
import tempfile

for count in (1000, 10000, 20000):
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([sys.argv[1], "http://127.0.0.1:0", folder, "measure", str(count)],
                       check=True, timeout=90)
