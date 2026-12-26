default:
    @just --list

# Compile the Apple framework bridges for direct Blood builds.
native:
    bash scripts/bridge.sh

# Build, sign and verify a local Apple Silicon bundle.
build: native
    bash scripts/bundle.sh --release

# Round-trip a signed local build through a ZIP and test the unpacked resources.
package: build
    bash scripts/package.sh

dev: native
    bash scripts/bundle.sh --dev

run: dev
    /usr/bin/open target/Moro.app

test-core:
    blood test packages/moro

test: test-core native
    bash scripts/test.sh

# Optional public RAR test inputs from two pinned projects. Only this test downloads fixtures.
test-rar: native
    bash scripts/rar-tests.sh

# Optional. Create, mount and release two throwaway 512 MiB APFS images.
test-volumes: native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/volume-test
    python3 -Bu tests/volumes.py .work/volume-test "$MORO_7Z"

# A private queue, three new transfers every 150 seconds for roughly one day.
endurance cycles="576" interval="150": native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/endurance
    python3 -Bu tests/endurance.py .work/endurance "$MORO_7Z" --cycles {{cycles}} --interval {{interval}} --crash-every 11

# Repeatable controlled runs with independent and shared rate limits.
bench-ranges: native
    mkdir -p .work
    blood build desk.sample.main --release -o .work/sample
    python3 -Bu tests/range_matrix.py .work/sample --plans 1x4 2x4 4x4 8x2 8x4 --profiles lanes shared wan skew --rounds 3

# A private, hidden AppKit window and process-only idle statistics.
bench-idle: native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.smoke.main --release -o .work/idle
    python3 -B tests/idle.py .work/idle .work/usage

# Local-only performance samples. No personal queues or Keychain entries.
bench: native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/probe
    python3 -B tests/queue_time.py .work/probe
    python3 -B tests/throughput.py .work/probe 128 5
    python3 -B tests/mega_time.py .work/probe
    blood build desk.preview.main --release -o .work/preview
    .work/preview .work

preview: native
    mkdir -p .work
    blood build desk.preview.main --dev -o .work/preview
    .work/preview .work

# Instrument the worker and AppKit test programs in separate runs.
test-sanitizers: native
    bash scripts/sanitizers.sh
