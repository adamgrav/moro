# Contributing to Moro

Start with the [user guide](README.md) and [design notes](docs/design.md). A useful bug report gives the macOS and Moro versions, whether the build is standard or Lab, a minimal sequence of steps and the expected and actual results.

Use invented names, loopback servers and disposable files. Never post real share links, keys, passwords, queue databases, cookies, proxy details or unedited logs. Check screenshots for names, paths and other personal information. For link handling, show the shape of the input using a synthetic example.

## Portable checks

The [core package](packages/moro) runs on Apple silicon macOS and x86-64 Linux. For these checks you need Blood 0.0.28, Git, Clang and `just`. The desktop packaging paths and 7-Zip are only needed for the app. See [Build tools](README.md#build-tools) for the optional direnv and Nix setup. On NixOS enable `nix-ld` for the upstream compiler.

Run from the repository root.

```sh
blood pkg fetch
export BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1
just test-core
```

The first fetch uses Git and the exact Lamina revision in [package.lock](package.lock). Keep the core deterministic. Put platform-specific work in [desk](packages/desk).

## Mac app

Use a graphical login session and the [build instructions](README.md#build). The desktop recipes compile the native bridges into an ignored directory. The regular test suite uses disposable data and loopback origins. It does not need your download account. Avoid using your everyday queue for development.

- Run `just test` for desktop changes. Cover paste to Stash, immediate review, relaunch and cancellation for intake changes.
- Use `just lab` for manual testing. It builds the **committed** tree. Lab builds share a test profile with each other. Quit one before opening another.
- Run `just preview-availability` for Stash captures. The README uses the synthetic `mixed-dark.png` and `mixed-light.png` states from `.work/availability/`, saved as `docs/availability-dark.png` and `docs/availability-light.png`.
- Run `just package` for bundle changes. It creates an ad hoc signed build, then unpacks and checks it. Keep the MIT file and [third-party notices](resources/NOTICE.txt) with the app.

Run optional tests deliberately. `just test-rar` downloads external test fixtures into `.work/`. Packaging and sanitizer tests reuse the multipart fixtures when `.work/cmdr` exists. `just test-volumes` attaches disposable disk images. The [validation guide](docs/validation.md) describes the longer recovery and power checks.

## Before submitting

Include a synthetic regression for the behavior you changed, the commands you ran and any checks you could not run. For a transfer change, verify the final bytes after interruption. For UI changes, show both appearances and describe keyboard behavior. Keep local builds, test outputs and credentials out of commits.
