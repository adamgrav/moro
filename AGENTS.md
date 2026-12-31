# Moro

Moro is a native macOS download manager. Read [the design](docs/design.md) and [validation record](docs/validation.md) before touching transfers or recovery.

- Set up the [build tools](README.md#build-tools). Use `blood guide` and the skill next to the pinned compiler. `just native` prepares the Apple CryptoKit adapter before direct desktop builds. The desktop recipes run it automatically.
- Use Blood for product logic. Keep `packages/moro` pure, deterministic and portable. Keep platform adapters narrowly scoped. Avoid compatibility layers.
- Run `just test-core` in the inner loop. Run `just test` for desktop changes, `just test-rar` after archive changes, `just test-sanitizers` for native or concurrency changes and `just package` before delivering a local bundle. Use `just preview` to inspect native views in both appearances.
- The portable tests and normal desktop suite use synthetic inputs, disposable files and loopback origins. Only the optional RAR fixture fetch contacts public source hosts. Keep real credentials and personal links out of logs, errors, tests, process arguments and commits.
- Run `just test-timeouts` after changes to network timers or socket handling. Use `just test-restarts 100` for interruption and extraction recovery, `just test-volumes` for real but disposable APFS images, and `just test-power` for idle sleep controls. `just endurance` runs for about a day. `just endurance 12 0` is a short check. `just endurance-window 11 0` exercises the same files through the native Stash and Downloads pages with a forced relaunch.
- Measure production range decisions with `just bench-ranges` and queue throughput with `just bench-batch`. Run `just bench-workers` and `just bench-idle` for process counters. An optional JDownloader comparison must use the isolated profile from the harness. Never open a personal queue.
- Keep Stash separate from transfer admission. Exercise both paste shortcuts and restart with `tests/outline.py` via `just test`. A successful save, refresh, Undo or review dismissal must never start a file transfer.
- Preserve user work. Never overwrite, delete or adopt files based only on name or size. Test all recovery changes across both sides of publication.
- Ask before creating a GitHub repository, publishing or changing visibility. Any new GitHub repository must be private.
