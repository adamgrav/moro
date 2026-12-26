#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dest=packages/desk/native/out
mkdir -p "$dest" .work
/usr/bin/xcrun swiftc -parse-as-library -O -target arm64-apple-macosx15.0 \
    -module-cache-path "$PWD/.work/swift-cache" -module-name MoroBox -emit-library -static \
    packages/desk/native/Box.swift packages/desk/native/Activity.swift -o "$dest/libMoroBox.a"
