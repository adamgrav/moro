default:
    @just --list

# Build, sign and verify a local Apple Silicon bundle.
build:
    bash scripts/bundle.sh --release

dev:
    bash scripts/bundle.sh --dev

run: dev
    /usr/bin/open target/Moro.app

test-core:
    blood test packages/moro

test: test-core
    bash scripts/test.sh

preview:
    mkdir -p .work
    blood build desk.preview.main --dev -o .work/preview
    .work/preview .work
