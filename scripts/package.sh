#!/usr/bin/env bash
# Produce a private local ZIP, verifying exactly what comes out of it.
set -euo pipefail
cd "$(dirname "$0")/.."
dest=Moro-macOS-arm64.zip
work=$(mktemp -d "$PWD/target/.zip.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
/usr/bin/ditto -c -k --norsrc --keepParent target/Moro.app "$work/$dest"
/usr/bin/ditto -x -k "$work/$dest" "$work/Unpacked App"
app="$work/Unpacked App/Moro.app"
resources="$app/Contents/Resources"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$app"
/usr/bin/codesign --verify --strict "$resources/bin/7zz"
/usr/bin/plutil -lint "$app/Contents/Info.plist"
diff -rq target/Moro.app "$app"
python3 -B tests/package.py "$app"
blood build desk.smoke.main --release -o .work/smoke
python3 -B tests/outline.py .work/smoke "$resources/bin/7zz"
python3 -B tests/workflow.py .work/smoke "$resources/bin/7zz"
if [[ -d .work/cmdr ]]; then
    python3 -B tests/workflow.py .work/smoke "$resources/bin/7zz" .work/cmdr
fi
mv -f "$work/$dest" "target/$dest"
(cd target && /usr/bin/shasum -a 256 "$dest" > "$dest.sha256" && /usr/bin/shasum -a 256 -c "$dest.sha256")
