#!/usr/bin/env bash
# Keep each instrumentation runtime separate. Optional RAR cases use the
# already-verified fixtures downloaded by just test-rar.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .work
export UBSAN_OPTIONS=halt_on_error=1
for check in asan ubsan tsan; do
    probe=".work/rig-$check"
    blood build desk.rig.main --dev "--$check" -o "$probe"
    python3 -B tests/session.py "$probe" "$MORO_7Z"
    python3 -B tests/soak_cases.py "$probe" "$MORO_7Z"
    python3 -B tests/mega_reuse.py "$probe" --close 7
    python3 -B tests/paths.py "$probe"
    python3 -B tests/error_headers.py "$probe"
    python3 -B tests/lookup_delay.py "$probe" --queue
    python3 -B tests/recheck_files.py "$probe"
    if [[ $check != tsan ]]; then
        python3 -B tests/mega.py "$probe"
    fi
    if [[ $check == asan ]]; then
        python3 -B tests/journal.py "$probe"
        /usr/bin/clang -std=c17 -Wall -Wextra -Werror tests/slow_decoder.c -o .work/slow-decoder
        python3 -B tests/archive_restart.py "$probe" "$MORO_7Z" .work/slow-decoder
        python3 -B tests/restart_mixed.py "$probe" "$MORO_7Z" .work/slow-decoder
        python3 -B tests/transfer.py "$probe"
        python3 -B tests/web_restart.py "$probe"
        python3 -B tests/snahp.py "$probe"
        blood build desk.smoke.main --dev --asan -o .work/ui-asan
        python3 -B tests/smoke.py .work/ui-asan
        python3 -B tests/window_bench.py .work/ui-asan
        python3 -B tests/outline.py .work/ui-asan "$MORO_7Z"
        python3 -B tests/workflow.py .work/ui-asan "$MORO_7Z"
        if [[ -d .work/cmdr ]]; then
            python3 -B tests/workflow.py .work/ui-asan "$MORO_7Z" .work/cmdr
        fi
    elif [[ -d .work/cmdr ]]; then
        python3 -B tests/rar_session.py "$probe" "$MORO_7Z" .work/cmdr
    fi
done
