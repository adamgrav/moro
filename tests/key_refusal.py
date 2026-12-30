"""Check both paste shortcuts in a host that cannot use login Keychain items."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from outline import exercise


def check(extractor):
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="no-keychain-", dir=root / ".work") as here:
        workspace = Path(here)
        for file in ("workspace.blood", "package.lock"):
            shutil.copyfile(root / file, workspace / file)
        shutil.copytree(root / "packages", workspace / "packages")
        shutil.copyfile(root / "tests/deny_key.c", workspace / "packages/desk/native/key.c")
        binary = workspace / "refusal"
        subprocess.run(["blood", "build", "desk.smoke.main", "--release", "--frozen", "-o", binary],
                       cwd=workspace, check=True, env=dict(os.environ, BLOOD_OFFLINE="1"))
        imports = subprocess.check_output(["/usr/bin/nm", "-u", binary])
        if b"_SecItem" in imports:
            raise RuntimeError("The refusal host still imports Keychain item operations")
        with tempfile.TemporaryDirectory() as queue:
            subprocess.run([binary, queue, "http://127.0.0.1:0", "", "denied-refresh"],
                           env=dict(os.environ, MORO_TEST_SILENT_ONLY="1"), check=True, timeout=30)
        print("Background and restored metadata checks used only the noninteractive key request")
        for mode in ("locked-refresh", "locked-restored", "locked-paste"):
            with tempfile.TemporaryDirectory() as queue:
                subprocess.run([binary, queue, "http://127.0.0.1:0", "", mode],
                               env=dict(os.environ, MORO_TEST_LOCKED="1"), check=True, timeout=30)
        print("One manual refresh reopened the synthetic locked item, including a queued check and an unfinished paste")
        for encoded in (False, True):
            exercise([(binary, step) for step in ("save", "start", "done")], extractor,
                     refuse_key=True, encoded=encoded)
    print("Both shortcuts preserved an editable draft after key refusal. Retry and relaunch passed.")


if __name__ == "__main__":
    check(*sys.argv[1:])
