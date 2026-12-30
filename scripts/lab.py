#!/usr/bin/env python3
"""Build a separate, ad hoc signed Moro Lab from a local commit."""
from pathlib import Path
import plistlib
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "Moro Lab 0.7 RC"
BUNDLE = "app.moro.desktop.lab07rc"
SERVICE = "app.moro.lab07rc.queue"
ARCHIVE = "Moro-Lab-0.7.0-rc-macOS-arm64.zip"


def change(file, pairs):
    text = file.read_text()
    for before, after in pairs:
        if text.count(before) != 1:
            raise RuntimeError(f"Unexpected identity in {file.name}")
        text = text.replace(before, after)
    file.write_text(text)


def identify(source):
    plist = source / "resources/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    if (info["CFBundleIdentifier"], info["CFBundleShortVersionString"]) != ("app.moro.desktop", "0.7.0"):
        raise RuntimeError("The Lab build requires a clean 0.7.0 source export")
    info.update(CFBundleIdentifier=BUNDLE, CFBundleName="Moro Lab", CFBundleDisplayName=NAME)
    for key in ("NSDownloadsFolderUsageDescription", "NSDesktopFolderUsageDescription",
                "NSDocumentsFolderUsageDescription"):
        info[key] = info[key].replace("Moro ", "Moro Lab ")
    plist.write_bytes(plistlib.dumps(info, sort_keys=False))
    desk = source / "packages/desk"
    change(desk / "src/profile.blood", [
        ('APP_NAME: str = "Moro"', 'APP_NAME: str = "Moro Lab"'),
        ('APP_FOLDER: str = "Moro"', f'APP_FOLDER: str = "{NAME}"'),
        ('APP_FRAME: str = "MoroMainWindow"', 'APP_FRAME: str = "MoroLab07RCMainWindow"'),
        ('DOWNLOAD_LEAF: str = ""', f'DOWNLOAD_LEAF: str = "{NAME}"'),
    ])
    change(desk / "native/Activity.swift", [
        ("app.moro.desktop", BUNDLE),
        ("app.moro.queue.wait/", SERVICE + ".wait/"),
        ("Moro is downloading", "Moro Lab is downloading"),
    ])
    change(desk / "native/key.c", [
        ('"app.moro.queue"', f'"{SERVICE}"'),
        ("Moro • Download links", NAME + " • Download links"),
    ])


def run(directory, *args):
    subprocess.run(args, cwd=directory, check=True)


def build():
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    out = ROOT / "target/Moro07"
    out.mkdir(parents=True, exist_ok=True)
    release = out / f"Lab-{rev[:12]}"
    if release.exists():
        # Never replace an application which may be open.
        if (release / "SOURCE").read_text().strip() != rev:
            raise RuntimeError("Different source in the existing Lab directory")
        run(release, "/usr/bin/shasum", "-a", "256", "-c", ARCHIVE + ".sha256")
        run(ROOT, "python3", "-B", "tests/package.py", release / (NAME + ".app"), "lab")
        run(ROOT, "/usr/bin/codesign", "--verify", "--deep", "--strict", release / (NAME + ".app"))
        print("Already verified", release)
        return
    print("Building the committed tree", rev, flush=True)
    with tempfile.TemporaryDirectory(prefix=".export-", dir=out) as tmp:
        source = Path(tmp) / "source"
        source.mkdir()
        with tempfile.TemporaryFile() as output:
            subprocess.run(["git", "archive", "--format=tar", rev], cwd=ROOT, stdout=output, check=True)
            output.seek(0)
            with tarfile.open(fileobj=output) as tree:
                tree.extractall(source, filter="data")
        identify(source)
        run(source, "just", "build")
        target = source / "target"
        app = target / (NAME + ".app")
        (target / "Moro.app").rename(app)
        run(source, "bash", "scripts/package.sh", "--lab")
        staged = Path(tmp) / "verified"
        staged.mkdir()
        for item in (app, target / ARCHIVE, target / (ARCHIVE + ".sha256")):
            item.rename(staged / item.name)
        (staged / "SOURCE").write_text(rev + "\n")
        staged.rename(release)
    print("Verified", release)


if __name__ == "__main__":
    build()
