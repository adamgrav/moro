#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work
fixture() {
    if [ ! -f "$1" ]; then
        /usr/bin/curl --proto '=https' --proto-redir '=https' --retry 2 -fsSL "$2" -o "$1.tmp"
        mv "$1.tmp" "$1"
    fi
}
fixture .work/rarfile.tar.gz https://codeload.github.com/markokr/rarfile/tar.gz/refs/tags/v4.2
url="https://raw.githubusercontent.com/getcmdr/cmdr/13ac3658af3a01cfe14dbc2302c292b3a06c8b67/crates/cmdr-archive/test-fixtures/rar"
for archive in cmdr4_volumes_header_encrypted cmdr5_volumes_encrypted cmdr5_volumes_header_encrypted; do
    mkdir -p ".work/cmdr/$archive"
    for i in 1 2 3; do
        name="$archive.part$i.rar"
        fixture ".work/cmdr/$archive/$name" "$url/$name"
    done
done
blood build desk.rig.main --release -o .work/probe
python3 -B tests/extract.py .work/probe "$MORO_7Z" .work/rarfile.tar.gz
python3 -B tests/rar_session.py .work/probe "$MORO_7Z" .work/cmdr
blood build desk.smoke.main --release -o .work/smoke
python3 -B tests/workflow.py .work/smoke "$MORO_7Z" .work/cmdr
