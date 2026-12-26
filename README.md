# Moro

A native macOS download manager written in [Blood](https://blood-lang.org/). Paste a whole post, pick the files you want, and have the extracted folder waiting in Finder.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dark.png">
  <img src="docs/light.png" alt="Moro’s native queue with active transfers, a multipart archive, a paused recording and completed files" width="1040">
</picture>

## Try it

Moro 0.1 is a local preview for Apple Silicon, targeting macOS 15 or newer. Open `target/Moro.app` after a [local build](#build). The first time you add files, Moro uses the login Keychain to protect the saved links. Allow access to your chosen destination and outbound network connections when prompted.

1. Copy one or more links, or the surrounding text. Press **⌘V** in the main window, drop text onto the window, or use **Add Links**. Moro only reads the clipboard on request.
2. Complete any Snahp password or image challenge. The archive password is separate. **Skip Link** moves past one protected page in a batch. **Cancel** stops the whole import.
3. Review the list. Files marked **Already in list** stay out of the selected count and byte total. To pick a subset of a large folder, choose **Deselect All** first, filter, then **Select Matches**. Filtering alone preserves the selection. Change the destination here for this import, or in **Settings** for future imports.
4. For a multipart set, **Include More Parts** adds matching volumes from the listing, even across a filter. Enter an optional archive password or wait for Moro to ask. Choose **Download**.
5. The row stays in **All Downloads**. Click its folder button to reveal the extracted folder when available. Use **⌘R** for the original file. Open **…** or right-click for priority and archive controls. **Needs Attention** collects errors. **Clear History** leaves saved files on disk.

![Reviewing a partial archive selection in a synthetic MEGA folder](docs/parts.png)

## What works

- **Public MEGA shares** with a key in the link. Browse files, folders and selected children. File integrity is checked before publication. A transfer quota response pauses new MEGA transfers until the shared retry time. Moro remembers this across restarts. One file retries first while other hosts can continue. There is no account login or quota bypass.
- **Snahp** links on `lnk.snahp.eu` and `links.snahp.it`. The user answers each challenge. The parser can read links in text, common forum markup and base64 blocks. A page requiring browser JavaScript may need manual handling.
- **HTTP and HTTPS** downloads. Safe resumption requires a matching strong ETag, final address and valid range. Otherwise a retry can restart at byte zero. Direct links are shown without a preliminary request, so a server can supply a different filename or size at download time.
- **RAR, ZIP and 7z** extraction, including `.part01.rar`, `.rar` with `.r00`, and numbered `.7z.001` or `.zip.001` sets. Existing names get a suffix. Original volumes are kept. Send independent direct-link parts together. Parts from a shared MEGA folder can arrive in separate imports into the same destination.
- Up to four simultaneous transfers, with a separate per-host limit. The queue holds up to 20,000 rows including history. Pausing an active transfer keeps its partial file. Removing an unfinished transfer discards its owned partial. Closing the main window quits Moro. Reopen to continue eligible work.

There is no browser extension, clipboard watcher, debrid service or background daemon. There is no migration from another download manager.

## Keyboard

| Shortcut | Action |
| --- | --- |
| ⌘V / ⌘N | Review the clipboard / open the link editor |
| ⌘Return | Check the text in the link editor |
| ⌘F / Escape | Search / clear search or dismiss a sheet |
| ↑ / ↓ | Select a file |
| Space | Use the selected row’s primary action |
| Return / ⌘I | Show file details |
| ⌘R / ⌘O | Reveal the original in Finder / open the default destination |
| Delete | Ask to remove the selected row |
| ⌘, | Settings |

## Build

Use an Apple Silicon Mac with Nix flakes, Xcode selected by `xcode-select` and a graphical login session for the AppKit tests. The flake pins [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23) and a RAR-capable 7-Zip. No package manager is required to run the built app.

```sh
nix develop
just test
just package
open target/Moro.app
```

`just build` produces the ad hoc signed app. `just package` also creates `target/Moro-macOS-arm64.zip` and a SHA-256 file, unpacks the ZIP, verifies both signatures and tests the bundled extractor. These are local builds without Developer ID signing or notarization.

| Command | Purpose |
| --- | --- |
| `just native` | Build the CryptoKit bridge before direct `blood build` commands |
| `just dev` / `just run` | Build / build and launch a development app |
| `just test-core` | Run the portable Blood suite, also supported on x86-64 Linux |
| `just test` | Run local protocol, recovery, extraction, worker and native UI checks |
| `just test-rar` | Fetch pinned public test archives and exercise encrypted multipart RAR |
| `just test-sanitizers` | Check app and worker paths with AddressSanitizer, UBSan and ThreadSanitizer |
| `just bench` | Measure the queue, local transfer throughput and offscreen UI |
| `just preview` | Render synthetic light, dark and review screenshots under `.work/` |

## Under the hood

AppKit, the queue, intake, transfer protocols, MEGA verification, archive handling and the icon are written in Blood. Three small C adapters cover libcurl callbacks, Keychain constants and a confined child process. A Swift adapter exposes Apple CryptoKit’s authenticated encryption. The only separate executable shipped is 7-Zip. See [the bundled notices](resources/NOTICE.txt) and [7-Zip’s licence](https://www.7-zip.org/license.txt).

Moro encrypts download links and removes the encrypted link from each completed row. Names, hostnames, destinations, progress and other queue metadata remain visible in the local database. Downloaded files are ordinary files on disk. Archive passwords are held for the current attempt in memory and must be re-entered after a restart. Read the [design and data handling notes](docs/design.md) and [validation record](docs/validation.md) before trusting important transfers to this preview.
