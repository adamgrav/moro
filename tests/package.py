"""Check a freshly unpacked app without opening a desktop or a real queue."""
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys


def check(app, flavor="standard"):
    assert flavor in {"standard", "lab"}
    lab = flavor == "lab"
    contents = app / "Contents"
    resources = contents / "Resources"
    main = contents / "MacOS/Moro"
    decoder = resources / "bin/7zz"
    info = plistlib.loads((contents / "Info.plist").read_bytes())
    assert info["CFBundleExecutable"] == main.name
    assert info["CFBundleIdentifier"] == ("app.moro.desktop.lab07rc" if lab else "app.moro.desktop")
    assert info["CFBundleDisplayName"] == ("Moro Lab 0.7 RC" if lab else "Moro")
    assert info["CFBundleShortVersionString"] == "0.7.0" and info["CFBundleVersion"] == "7"
    binary_data = main.read_bytes()
    assert b"Moro/0.7.0 (macOS)" in binary_data
    for marker in (b"app.moro.lab07rc.queue", b"MoroLab07RCMainWindow", b"Moro Lab 0.7 RC"):
        assert (marker in binary_data) == lab, marker
    for marker in (b"app.moro.queue", b"MoroMainWindow"):
        assert (marker in binary_data) != lab, marker
    for old in (b"MoroNetwork07MainWindow", b"app.moro.lab07.queue", b"Moro Lab 07", b"DownloadPath configuration"):
        assert old not in binary_data, old
    for name in ("LICENSE", "NOTICE.md", "licenses/PYTHON.txt", "licenses/WHATWG.txt"):
        expected = (Path("resources/Lamina") / name).read_bytes()
        assert expected and (resources / "Notices" / "Lamina" / name).read_bytes() == expected
    assert (resources / info["CFBundleIconFile"]).is_file()
    assert (resources / "extract.sb").read_bytes() == Path("resources/extract.sb").read_bytes()
    # Verify the original license texts after the signed ZIP round trip.
    notices = resources / "Notices"
    originals = {
        "LICENSE": Path("LICENSE"),
        "NOTICE.txt": Path("resources/NOTICE.txt"),
    }
    for folder, variable, names in [
        ("7-Zip", "MORO_7Z_DOC", ("License.txt", "copying.txt", "unRarLicense.txt")),
        ("Blood", "MORO_BLOOD_DIR", ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt")),
    ]:
        for name in names:
            originals[f"{folder}/{name}"] = Path(os.environ[variable]) / name
    for name, source in originals.items():
        expected = source.read_bytes()
        assert expected and (notices / name).read_bytes() == expected, name
    assert not any(p.is_symlink() or p.name.startswith(".") for p in app.rglob("*"))
    for binary in (main, decoder):
        output = subprocess.check_output(["/usr/bin/otool", "-L", binary], text=True)
        assert "libxml2." not in output
        for link in output.splitlines()[1:]:
            assert link.strip().startswith(("/System/Library/", "/usr/lib/")), link
        arch = subprocess.check_output(["/usr/bin/lipo", "-archs", binary], text=True).split()
        assert "arm64" in arch
        version = subprocess.check_output(["/usr/bin/vtool", "-show-build", binary], text=True)
        minimum = re.search(r"\bminos +([\d.]+)", version)[1]
        assert tuple(map(int, minimum.split(".")[:2])) <= tuple(map(int, info["LSMinimumSystemVersion"].split(".")))
    for marker in (b"/Users/", b"/nix/store/", b"test_password_1", b"lnk.snahp.eu/fixture"):
        assert marker not in main.read_bytes(), marker
    bad = b"https://example.org/rejected-private-placeholder"
    p = subprocess.run([main, "--check-mega"], input=bad, capture_output=True, timeout=5)
    assert p.returncode == 1 and b"Expected one public MEGA" in p.stderr and bad not in p.stderr + p.stdout
    print("Bundle contents, OS dependencies, minimum versions and local diagnostic passed")


if __name__ == "__main__":
    check(Path(sys.argv[1]), *sys.argv[2:])
