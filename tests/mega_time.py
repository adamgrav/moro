"""Time the release worker saving and checking a synthetic public MEGA file.

OpenSSL generates the fixture outside the timed interval. Each sample starts
a new process and uses fresh output on the same volume. /usr/bin/time reports
the peak resident bytes on Darwin. The server and fixture are separate.
Pass an optional second, baseline executable for a comparison on the same
synthetic inputs. The paced run models a limit per connection, not a live host.
"""
import hashlib
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

from mega import File, assert_coverage, serve


def measure(binary, file, rounds, cap):
    mib = len(file.data) / 1024**2
    digest = hashlib.sha256(file.data).digest()
    rates, peaks = [], []
    ranges = {}
    with serve(file, ranges=ranges, bytes_per_sec=cap * 1024**2) as (base, _, calls):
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
                assert_coverage(ranges[run + 1], 0, len(file.data))
        assert len(calls) == rounds + 1
    origin = f"{cap} MiB/s per connection" if cap else "unpaced"
    print(f"{Path(binary).name} MEGA fixture {mib:g} MiB, {origin},",
          f"GET count {len(ranges[1])}, median {statistics.median(rates):.1f} MiB/s,",
          f"max worker RSS {max(peaks):.1f} MiB,", [round(n, 1) for n in rates], flush=True)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit("Usage: mega_time.py PROBE [BASELINE]")
    for size, rounds, cap in ((8, 5, 0), (128, 5, 0), (32, 3, 16)):
        sample = File(size * 1024**2)
        for executable in reversed(sys.argv[1:]):
            measure(executable, sample, rounds, cap)
