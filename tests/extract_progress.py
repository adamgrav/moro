"""Private, generated archives only. Exercise a sandboxed child and AppKit."""
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

smoke, real, stub = map(Path, sys.argv[1:])
count = 4096
entry = b"fixture\n" * 4096


def check(mode, payload, expected):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        archive = root / "input.zip"
        if payload:
            archive.write_bytes(payload)
        else:
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for i in range(count):
                    z.writestr(f"member-{i:04d} 99%.txt", entry)

        run = subprocess.run(
            [smoke, root, "http://127.0.0.1:1", stub if payload else real, "extract-progress-" + mode],
            capture_output=True, timeout=30,
        )
        for marker in (b"hidden-test-entry", b"one-use-fixture-secret", b"not enough space"):
            assert marker not in run.stdout + run.stderr
            for store in root.glob("store*"):
                if store.is_file():
                    assert marker not in store.read_bytes()
        run.check_returncode()
        samples = list(map(int, (root / "samples").read_text().splitlines()))
        if expected is not None:
            assert samples == expected, samples
        else:
            assert any(0 < n < 100 for n in samples), samples
            assert samples == sorted(set(samples)) and samples[-1] <= 100
        output = root / "Folder" / "Set"
        if mode in ("locked", "stop"):
            assert not output.exists()
        elif payload:
            assert (output / "result.txt").read_bytes() == b"fixture"
        else:
            assert len(list(output.iterdir())) == count
            for i in range(count):
                assert (output / f"member-{i:04d} 99%.txt").read_bytes() == entry
        print(f"extract-progress-{mode} passed, samples {samples}")


check("synthetic", b"s", [42, 64])
check("silent", b"q", [])
check("locked", b"e", [42])
check("stop", b"c", [42])
check("real", None, None)
