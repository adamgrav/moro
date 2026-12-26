"""Time the release worker saving and checking a synthetic public MEGA file.

OpenSSL generates the fixture outside the timed interval. Each sample starts
a new process and uses fresh output on the same volume. /usr/bin/time reports
the peak resident bytes on Darwin. The server and fixture are separate.
"""
import hashlib
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

from mega import File, serve


def measure(binary, mib, rounds):
    file = File(mib * 1024**2)
    digest = hashlib.sha256(file.data).digest()
    rates, peaks = [], []
    with serve(file) as (base, offsets, calls):
        for run in range(rounds + 1):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder / "key").write_text("/file/xxxxxxxx#" + file.key)
                started = time.monotonic_ns()
                result = subprocess.run(["/usr/bin/time", "-l", binary, base, tmp, "mega"],
                                        check=True, capture_output=True, timeout=30)
                elapsed = (time.monotonic_ns() - started) / 1e9
                peak = int(re.search(rb"(\d+) +maximum resident set size", result.stderr)[1])
                got = hashlib.sha256()
                with (folder / file.name).open("rb") as f:
                    for part in iter(lambda: f.read(1024**2), b""):
                        got.update(part)
                assert got.digest() == digest
                if run:
                    rates.append(mib / elapsed)
                    peaks.append(peak / 1024**2)
        assert len(calls) == rounds + 1 and offsets == [0] * (rounds + 1)
    print(f"MEGA fixture {mib} MiB, median {statistics.median(rates):.1f} MiB/s,",
          f"max worker RSS {max(peaks):.1f} MiB,", [round(n) for n in rates])


if __name__ == "__main__":
    for size in (8, 128):
        measure(sys.argv[1], size, 5)
