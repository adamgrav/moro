# Moro

Moro is a native download manager. Write product logic in Blood 0.0.23.
Keep the portable model in packages/moro pure, deterministic, and independent
of native integration. Use narrow adapters for OS and library calls.

- Enter with `nix develop`. Use `blood guide` and the skill next to the compiler.
- Run `blood test packages/moro` in the inner loop. Check and lint changed packages.
- Prefer the smallest design that meets the public contract. No compatibility paths.
- Tests use synthetic inputs, temporary files, and loopback HTTP only.
- Keep secrets out of logs, errors, tests, process arguments, and commits.
- Never overwrite, delete, or adopt files based only on name or size.
- Preserve user work. No publishing or changes to remote settings.
