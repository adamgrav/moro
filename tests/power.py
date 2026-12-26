"""Check only the fixture process's temporary idle-sleep assertions."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def check(process, folder):
    steps = [
        ("disabled", 0), ("busy", 1), ("busy-again", 1), ("paused", 0),
        ("offline", 0), ("extracting", 1), ("sleeping", 0), ("awake", 1), ("shutdown", 0),
    ]
    for step, expected in steps:
        until = time.monotonic() + 5
        while not (folder / step).exists():
            assert process.poll() is None and time.monotonic() < until, step
            time.sleep(.01)
        while True:
            time.sleep(.08)
            report = subprocess.check_output(["/usr/bin/pmset", "-g", "assertions"], timeout=3)
            count = sum(f"pid {process.pid}(".encode() in line and b"PreventUserIdleSystemSleep" in line
                        for line in report.splitlines())
            if count == expected:
                break
            assert time.monotonic() < until, (step, expected, count)
        (folder / (step + ".ok")).touch()
    assert process.wait(timeout=5) == 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.Popen([sys.argv[1], tmp, "http://127.0.0.1:1", "", "power"])
        try:
            check(proc, Path(tmp))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    print("Idle-sleep assertion held only for active work and released at shutdown")
