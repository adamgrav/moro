default:
    @just --list

# Build, sign and verify a local Apple Silicon bundle.
build:
    bash scripts/bundle.sh --release

# Round-trip a signed local build through a ZIP and test the unpacked resources.
package: build
    bash scripts/package.sh

dev:
    bash scripts/bundle.sh --dev

run: dev
    /usr/bin/open target/Moro.app

test-core:
    blood test packages/moro

test: test-core
    bash scripts/test.sh

# Optional public RAR test inputs from two pinned projects. Only this test downloads fixtures.
test-rar:
    bash scripts/rar-tests.sh

# Local-only performance samples. No personal queues or Keychain entries.
bench:
    mkdir -p .work
    blood build desk.rig.main --release -o .work/probe
    python3 -B tests/queue_time.py .work/probe
    python3 -B tests/throughput.py .work/probe 128 5
    python3 -B tests/mega_time.py .work/probe
    blood build desk.preview.main --release -o .work/preview
    .work/preview .work

preview:
    mkdir -p .work
    blood build desk.preview.main --dev -o .work/preview
    .work/preview .work
