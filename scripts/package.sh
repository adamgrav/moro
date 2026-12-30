#!/usr/bin/env bash
# Produce a private local ZIP, verifying exactly what comes out of it.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
    "") flavor=standard; name=Moro.app; dest=Moro-macOS-arm64.zip ;;
    --lab) flavor=lab; name="Moro Lab 0.7 RC.app"; dest=Moro-Lab-0.7.0-rc-macOS-arm64.zip ;;
    *) echo "Use just package or just lab" >&2; exit 2 ;;
esac
work=$(mktemp -d "$PWD/target/.zip.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
/usr/bin/ditto -c -k --norsrc --keepParent "target/$name" "$work/$dest"
/usr/bin/ditto -x -k "$work/$dest" "$work/Unpacked App"
app="$work/Unpacked App/$name"
resources="$app/Contents/Resources"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$app"
/usr/bin/codesign --verify --strict "$resources/bin/7zz"
/usr/bin/plutil -lint "$app/Contents/Info.plist"
diff -rq "target/$name" "$app"
python3 -B tests/package.py "$app" "$flavor"
blood build desk.smoke.main --release -o .work/smoke
python3 -B tests/outline.py .work/smoke "$resources/bin/7zz"
python3 -B tests/workflow.py .work/smoke "$resources/bin/7zz"
if [[ -d .work/cmdr ]]; then
    python3 -B tests/workflow.py .work/smoke "$resources/bin/7zz" .work/cmdr
fi
mv -f "$work/$dest" "target/$dest"
(cd target && /usr/bin/shasum -a 256 "$dest" > "$dest.sha256" && /usr/bin/shasum -a 256 -c "$dest.sha256")
