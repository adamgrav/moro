"""Collect an idle sample from the hidden native test host on macOS."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile


def interval(data, seconds):
    rows = [list(map(int, line.split())) for line in data.splitlines()]
    end = rows[-1][0]
    rows = [r for r in rows if end - r[0] <= seconds * 1e9]
    first, last = rows[0], rows[-1]
    elapsed = (last[0] - first[0]) / 1e9
    assert elapsed >= seconds - .5
    return dict(seconds=round(elapsed, 2),
                cpu_percent=round((last[1] - first[1])/1e7/elapsed, 3),
                process_mw=round((last[2] - first[2])/1e6/elapsed, 2) if last[2] else None,
                interrupt_wakeups=last[3] - first[3],
                rss_mib=round(statistics.median(r[4] for r in rows)/1024**2, 1),
                footprint_mib=round(statistics.median(r[5] for r in rows)/1024**2, 1))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as output:
        host = subprocess.Popen([sys.argv[1], tmp, "http://127.0.0.1:1", "", "idle"])
        sampler = subprocess.Popen([sys.argv[2], str(host.pid), "100"], stdout=output)
        try:
            assert host.wait(timeout=60) == 0
            assert sampler.wait(timeout=4) == 0
            output.seek(0)
            print(json.dumps(interval(output.read(), 30)))
        finally:
            for process in [host, sampler]:
                if process.poll() is None:
                    process.kill()
                    process.wait()
