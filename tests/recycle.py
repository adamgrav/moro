"""Only a test double receives claimed files. No system Trash or login key."""
from pathlib import Path
import subprocess
import sys
import tempfile


def check(probe, decoder):
    for case in ("late", "disabled", "rejected", "declined", "canceled", "missing", "empty",
                 "changed", "partial", "crash", "collision", "success"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "input"
            source.mkdir()
            (root / "Test Bin").mkdir()
            payload = bytes(range(251)) * 600
            (source / "file.bin").write_bytes(payload)
            subprocess.run([decoder, "a", "-mx0", "-v100k", "Set.7z", "file.bin"],
                           cwd=source, capture_output=True, check=True, timeout=15)
            parts = sorted(source.glob("Set.7z.*"))
            assert len(parts) == 2
            replacement = bytes(parts[1].stat().st_size)
            (root / "replacement").write_bytes(replacement)

            def run(step):
                result = subprocess.run([probe, "http://127.0.0.1:1", root, "recycle", decoder, step],
                                        capture_output=True, timeout=20)
                assert result.returncode == 0, (case, step, result.stderr, result.stdout)

            run(case)
            if case in {"crash", "collision"}:
                if case == "collision":
                    (root / parts[0].name).write_text("mine")
                run("recover")
            for i, original in enumerate(parts):
                visible = root / original.name
                binned = root / "Test Bin" / original.name
                if case == "success" or (case == "partial" and i == 0):
                    assert not visible.exists() and binned.read_bytes() == original.read_bytes()
                else:
                    assert not binned.exists()
                    if case == "changed" and i == 1:
                        assert (root / "kept").read_bytes() == original.read_bytes()
                        assert visible.read_bytes() == replacement
                    elif case == "collision" and i == 0:
                        assert visible.read_text() == "mine"
                        assert any(p.is_file() and p.read_bytes() == original.read_bytes() for p in root.glob("Set*"))
                    else:
                        assert visible.read_bytes() == original.read_bytes()
            extracted = {"missing": "moved/file.bin", "empty": "moved"}.get(case, "Set/file.bin")
            assert (root / extracted).read_bytes() == payload
            assert not list(root.glob(".moro-*")), case
    print("Opt-in post-extraction cleanup passed 12 scenarios with a simulated Trash service")


if __name__ == "__main__":
    check(*sys.argv[1:])
