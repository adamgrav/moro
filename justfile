default:
    @just --list

# Compile the Apple framework bridges for direct Blood builds.
native:
    bash scripts/bridge.sh

# Build, sign and verify a local Apple Silicon bundle.
build: native
    bash scripts/bundle.sh --release

# Side-by-side local release candidate from the committed source tree.
lab:
    python3 -B scripts/lab.py

# Round-trip a signed local build through a ZIP and test the unpacked resources.
package: build
    bash scripts/package.sh

dev: native
    bash scripts/bundle.sh --dev

run: dev
    /usr/bin/open target/Moro.app

test-core:
    blood test packages/moro

# A separate host with no Keychain item operations. Uses the loopback share.
test-key-refusal: native
    python3 -B tests/key_refusal.py "$MORO_7Z"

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

# Real-time retries and three six-hour refreshes in a disposable AppKit Stash.
endurance-stash: native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/endurance-stash
    python3 -Bu tests/availability.py .work/endurance-stash --extended

# One real AppKit refresh of all 20,000 saved rows, including bulk renames.
test-full-stash: native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/full-stash
    python3 -Bu tests/availability.py .work/full-stash --full

# Read and verify high HTTP offsets with a sparse 50 GB logical file.
test-large-resume: native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/large-resume
    python3 -Bu tests/large_resume.py .work/large-resume

# Leave one origin unreachable for multiple five-minute waits and a relaunch.
test-outage periods="2": native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/outage
    python3 -Bu tests/outage.py .work/outage "$MORO_7Z" --periods {{quote(periods)}}

# Force a one-time switch for every new job. Only the backup is reachable.
endurance-failover cycles="5" interval="0": native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/endurance-failover
    python3 -Bu tests/endurance.py .work/endurance-failover "$MORO_7Z" --window --posts --route socks5h --failover --cycles {{cycles}} --interval {{interval}} --crash-every 2

# Same batches and verification through the native Stash and Downloads views.
endurance-window cycles="576" interval="150": native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/endurance-window
    python3 -Bu tests/endurance.py .work/endurance-window "$MORO_7Z" --window --cycles {{cycles}} --interval {{interval}} --crash-every 11

# Resolve each source from a synthetic protected post before importing it.
# Five batches cover each layout with each file type.
endurance-posts cycles="5" interval="0" crash_every="2": native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/endurance-posts
    python3 -Bu tests/endurance.py .work/endurance-posts "$MORO_7Z" --window --posts --cycles {{cycles}} --interval {{interval}} --crash-every {{crash_every}}

# Silent loopback connections exercise the full 45-second inactivity timeout.
test-timeouts: native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/timer-test
    python3 -Bu tests/network_timer.py .work/timer-test
    python3 -Bu tests/limiter.py .work/timer-test --watch

# Stop the app twice per generated queue while transfers and extraction overlap.
test-restarts trials="100": native
    mkdir -p .work
    /usr/bin/clang -std=c17 -Wall -Wextra -Werror tests/slow_decoder.c -o .work/restart-decoder
    blood build desk.rig.main --release -o .work/restart-test
    python3 -Bu tests/restart_mixed.py .work/restart-test "$MORO_7Z" .work/restart-decoder --trials {{quote(trials)}}

# Repeatable controlled runs with independent and shared rate limits.
bench-ranges: native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.sample.main --release -o .work/sample
    python3 -Bu tests/range_matrix.py .work/sample --meter .work/usage --plans 1x4 2x4 4x4 auto 8x4/2048 --profiles lanes shared wan skew --rounds 3
    python3 -Bu tests/range_matrix.py .work/sample --meter .work/usage --plans 1x4 8x2 auto --mib 128 --profiles slow-reuse slow-reply --rounds 2

# Four queue entries at each per-host limit, using the normal workers.
bench-batch: native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.rig.main --release -o .work/batch-test
    python3 -Bu tests/backlog.py .work/batch-test .work/usage
    python3 -Bu tests/batch.py .work/batch-test .work/usage --rounds 4 --check-route

# Pass a JDownloader application path to opt in to a local-only paired run.
bench-workers peer="": native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.rig.main --release -o .work/worker-test
    python3 -Bu tests/worker_bench.py .work/worker-test .work/usage {{if peer == "" { "" } else { "--jdownloader " + quote(peer) }}}

# Measure file handoffs and sustained transfers through the native event loop.
bench-window: native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.smoke.main --release -o .work/window-test
    python3 -Bu tests/window_bench.py .work/window-test .work/usage

# Observe power assertions for the test process only. Does not sleep the Mac.
test-power: native
    mkdir -p .work
    blood build desk.smoke.main --release -o .work/power
    python3 -B tests/power.py .work/power

# Isolate silent socket waits and paced HTTP writes in workers and AppKit.
bench-wake rounds="4": native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.rig.main --release -o .work/wake-rig
    blood build desk.smoke.main --release -o .work/wake-ui
    python3 -Bu tests/wake_profile.py .work/wake-rig .work/wake-ui .work/usage --rounds {{quote(rounds)}}

# A private, hidden AppKit window and process-only idle statistics.
bench-idle peer="": native
    mkdir -p .work
    /usr/bin/clang -O2 -Wall -Wextra -Werror tests/usage.c -o .work/usage
    blood build desk.smoke.main --release -o .work/idle
    python3 -Bu {{if peer == "" { "tests/idle.py .work/idle .work/usage" } else { "tests/worker_bench.py .work/idle .work/usage --idle --jdownloader " + quote(peer) } }}

# Structural Stash costs at the 20,000-item limit, independent of AppKit.
bench-stash rounds="15": native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/catalog-test
    .work/catalog-test http://127.0.0.1:0 .work catalog {{quote(rounds)}}

# One full check window of independent folders at two library sizes.
bench-checks: native
    mkdir -p .work
    blood build desk.rig.main --release -o .work/catalog-test
    python3 -B -c 'import tempfile, subprocess; tmp = tempfile.TemporaryDirectory(); subprocess.run([".work/catalog-test", "http://127.0.0.1:0", tmp.name, "bench-refresh"], check=True); tmp.cleanup()'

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

preview-availability: native
    mkdir -p .work/availability
    blood build desk.preview.main --dev -o .work/preview
    .work/preview .work/availability --stash

# Instrument the worker and AppKit test programs in separate runs.
test-sanitizers: native
    bash scripts/sanitizers.sh
