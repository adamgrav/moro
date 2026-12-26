# Moro

Moro is a native macOS download manager. Read [the design](docs/design.md) and [validation record](docs/validation.md) before touching transfers or recovery.

- Enter with `nix develop`. Use `blood guide` and the skill next to the pinned compiler. `just native` prepares the Apple CryptoKit adapter before direct desktop builds. The desktop recipes run it automatically.
- Use Blood for product logic. Keep `packages/moro` pure, deterministic and portable. Keep platform adapters narrowly scoped. Avoid compatibility layers.
- Run `just test-core` in the inner loop. Run `just test` for desktop changes, `just test-rar` after archive changes, `just test-sanitizers` for native or concurrency changes and `just package` before delivering a local bundle. Use `just preview` to inspect native views in both appearances.
- The portable tests and normal desktop suite use synthetic inputs, disposable files and loopback origins. Only the optional RAR fixture fetch contacts public source hosts. Keep real credentials and personal links out of logs, errors, tests, process arguments and commits.
- Keep Stash separate from transfer admission. Exercise both paste shortcuts and restart with `tests/outline.py` via `just test`. A successful save, refresh, Undo or review dismissal must never start a file transfer.
- Preserve user work. Never overwrite, delete or adopt files based only on name or size. Test all recovery changes across both sides of publication.
- Ask before creating a GitHub repository, publishing or changing visibility. Any new GitHub repository must be private.
