#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mode="$1"
case "$mode" in --dev|--release) ;; *) echo 'Use --dev or --release' >&2; exit 2 ;; esac
mkdir -p target .work
work=$(mktemp -d "$PWD/target/.package.XXXXXXXX")
app="$work/Moro.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res/bin" "$res/Notices/"{Blood,7-Zip} "$work/Moro.iconset"
blood build desk.main "$mode" -o "$app/Contents/MacOS/Moro"
blood build desk.art.main --dev -o "$work/art"
"$work/art" "$work/Moro.iconset"
/usr/bin/iconutil -c icns "$work/Moro.iconset" -o "$res/Moro.icns"
/usr/bin/plutil -lint resources/Info.plist
cp resources/Info.plist "$app/Contents/"
cp resources/extract.sb "$res/"
cp LICENSE resources/NOTICE.txt "$res/Notices/"
cp -R resources/Lamina "$res/Notices/"
cp "$MORO_BLOOD_DIR/"{LICENSE,THIRD-PARTY-NOTICES.md,UNICODE-LICENSE.txt} "$res/Notices/Blood/"
cp "$MORO_7Z_DOC/"{License.txt,copying.txt,unRarLicense.txt} "$res/Notices/7-Zip/"
cp "$MORO_7Z" "$res/bin/7zz"
chmod 755 "$res/bin/7zz"
/usr/bin/codesign -f -s - --timestamp=none "$res/bin/7zz"
/usr/bin/codesign -f -s - --timestamp=none "$app"
/usr/bin/codesign --verify --deep --strict "$app"
for bin in "$app/Contents/MacOS/Moro" "$res/bin/7zz"; do
    if /usr/bin/otool -L "$bin" | grep -q $'^\t/nix/store/'; then
        echo "Unexpected dependency on a Nix store path" >&2
        exit 1
    fi
done
# Only ever replace the local build product, keeping the previous good build.
if [ -e target/Moro.app ]; then
    mv target/Moro.app "$work/previous.app"
fi
mv "$app" target/Moro.app
if [ -e "$work/previous.app" ]; then
    mv "$work/previous.app" ".work/previous-$(basename "$work").app"
fi
rm -rf "$work/Moro.iconset"
rm "$work/art"
rmdir "$work"
echo "Built $PWD/target/Moro.app"
