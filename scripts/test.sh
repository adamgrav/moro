#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work
blood check
/usr/bin/clang -std=c17 -mmacosx-version-min=15 -fsyntax-only -Wall -Wextra -Werror packages/desk/native/*.c
blood lint packages/moro
blood lint packages/desk
/usr/bin/xcrun swiftc -parse-as-library -target arm64-apple-macosx15.0 \
    -module-cache-path "$PWD/.work/swift-cache" \
    packages/desk/native/Activity.swift tests/path_events.swift -o .work/path-events
.work/path-events
blood build desk.rig.main --release -o .work/probe
blood build desk.smoke.main --release -o .work/smoke
python3 -B -m unittest discover -s tests
python3 -B tests/transfer.py .work/probe
python3 -B tests/error_headers.py .work/probe
python3 -B tests/lookup_delay.py .work/probe --queue
python3 -B tests/recheck_files.py .work/probe
python3 -B tests/paths.py .work/probe
python3 -B tests/web_restart.py .work/probe
python3 -B tests/mega.py .work/probe
python3 -B tests/mega_reuse.py .work/probe --close 7
python3 -B tests/snahp.py .work/probe
python3 -B tests/journal.py .work/probe
python3 -B tests/limiter.py .work/probe
/usr/bin/clang -std=c17 -Wall -Wextra -Werror tests/slow_decoder.c -o .work/slow-decoder
python3 -B tests/archive_restart.py .work/probe "$MORO_7Z" .work/slow-decoder
python3 -B tests/restart_mixed.py .work/probe "$MORO_7Z" .work/slow-decoder
python3 -B tests/passwords.py .work/probe "$MORO_7Z"
python3 -B tests/recycle.py .work/probe "$MORO_7Z"
python3 -B tests/extract.py .work/probe "$MORO_7Z" "$@"
python3 -B tests/session.py .work/probe "$MORO_7Z"
python3 -B tests/soak_cases.py .work/probe "$MORO_7Z"
python3 -B tests/endurance.py .work/probe "$MORO_7Z" --cycles 2
/usr/bin/clang -std=c17 -Wall -Wextra -Werror tests/progress_decoder.c -o .work/progress-decoder
python3 -B tests/extract_progress.py .work/smoke "$MORO_7Z" .work/progress-decoder
python3 -B tests/smoke.py .work/smoke
python3 -B tests/window_bench.py .work/smoke
python3 -B tests/availability.py .work/smoke
python3 -B tests/outline.py .work/smoke "$MORO_7Z"
python3 -B tests/workflow.py .work/smoke "$MORO_7Z"
