# Moro

A native macOS download manager written in [Blood](https://blood-lang.org/). Save links now, choose files later, and follow each download through to its folder in Finder.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/stash-dark.png">
  <img src="docs/stash-light.png" alt="Stash with a nested share, two selected files and individual retry, replace and unlock actions" width="1040">
</picture>

## Try it

Moro 0.5 is a local preview for Apple Silicon, targeting macOS 15 or newer. Open `target/Moro.app` after a [local build](#build). Moro uses the login Keychain to protect saved links. If you have tried an earlier ad hoc build, macOS may ask again for permission to use **Moro • Download links** when you save or resume. [How Moro stores links](docs/design.md#what-stays-private) explains which information stays on disk.

### Save now or review immediately

- **⌘V** saves recognized links in **Stash**. Drop text or click **Paste Links** for the same action. Moro opens Stash as soon as the save succeeds. New imports appear first with their folders collapsed. A four-second summary reports the result, number of links, new files and known sizes. You can switch back to Downloads while the check finishes. Moro only reads the clipboard on request. Normal text editors keep their paste shortcut.
- **⇧⌘V** saves the links and opens [Review Pasted Links](docs/review.png) after inspection. Check the files you want, then choose **Download**. **Save for Later** or Escape leaves the whole import parked. Review has its own checkboxes.
- **⌘N** opens the editor for a batch you want to change first. If you paste a whole post, Moro stores just the recognized links. It can contact MEGA and Snahp for metadata or challenges. Saving a link never starts a file transfer.

If checks overlap, a small message counts the links already being checked. Pasting the exact same group with **⇧⌘V** reuses its check. A partial overlap reviews just the new links. You can still select any resolved files in Stash.

Answer a Snahp password or image challenge if asked. **Skip Link** defers that source. **Cancel** stops the current check. Unresolved entries stay in Stash with **Retry**, **Unlock** or **Replace**. A replacement has to resolve before the original goes away. Use **… → Refresh Share** on a saved folder to check for new files and missing children.

### Pick a folder or just a few files

Folder labels include the parent path when MEGA supplies it. Use **Refresh Share** to update older bookmarks. The parent path above a selected subfolder is for context only. Moro saves from the folder you selected. Within each folder, names sort naturally, so Episode 2 comes before Episode 10.

Expand a share in **Stash** and check a folder to select its available descendants. Search for a folder to see its contents with their ancestors. Filtered folder actions include only matches. The footer counts earlier selections hidden by the filter. Click the destination in the footer to change it for this download, then click **Download**. Unchecked files stay in Stash across relaunches.

For multipart archives, include the remaining parts or start with your selection and add the rest later. Choose the same destination for the whole set. Supply an optional archive password in Review or let Moro ask during extraction. The site password and the archive password are separate.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dark.png">
  <img src="docs/light.png" alt="Downloads grouped by destination with folder progress, active transfers and finished files" width="1040">
</picture>

### Follow downloads and recover from errors

The footer shows the combined download rate across active files and a rolling average over the last 60 seconds. Click the graph to [expand the history](docs/speed-dark.png). A file row shows only that file’s rate. Actions for selections, link checks and recovery take priority in the footer.

**Downloads** shows the destination, enclosing folders and actual saved filenames, including collision suffixes. Use the status menu or click the review count to see problems. Click a destination heading to open it. A completed file’s folder button reveals its extracted output when available. **⌘R** reveals the original.

Use **…**, right-click or Delete on a row. **Remove from Stash** has a 12-second Undo. Starting a download moves its bookmark out of Stash. Removing a transfer asks before discarding its owned partial. **Pause Instead** retains progress. **Clear Completed** clears finished history across filters and leaves saved files, originals and extracted folders on disk. A waiting archive stays in the list.

![Selecting part of a multipart archive in Review](docs/parts.png)

### Leave a queue running

Keep Moro open. You can hide it with **⌘H** or minimize the window. Closing the window quits the app. **Settings** (**⌘,**) has two options that are off by default.

- **Keep Mac awake while downloading or extracting** requests an idle sleep assertion during active work. The display can sleep. Pauses, quota waits and an empty queue release the assertion. This does not override closing the lid or choosing Sleep.
- **Notify me when downloads finish or need attention** asks macOS for permission when enabled. Summaries contain counts only. If macOS declines access or can’t accept a delivery, the Downloads footer can still show the counts.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/settings-dark.png">
  <img src="docs/settings-light.png" alt="Moro settings with both the sleep and notification options switched off" width="514">
</picture>

| What happened | What to do |
| --- | --- |
| The network changed or the Mac slept | Leave the app open. Eligible downloads resume when connectivity returns. A manually paused file stays paused. |
| MEGA reached a transfer limit | Check the retry time in Downloads. Other hosts can continue. On expiry one MEGA file tries first. |
| A drive went away | Reconnect the original drive at its original path. Moro checks its identity before writing. A different drive with the same name won’t take its place. |
| A disk filled up | Free space on the affected disk. The queue checks again automatically. Use **Retry Now** for queue storage or **Check Again** for a waiting archive. |
| A partial file went missing or changed | Restore the original and choose **Retry**, or choose **Start Over** to create a fresh download. The suspect file is left alone. |
| An archive needs a password | Answer the prompt or retry that archive later. Unrelated transfers and extractions can continue. After a relaunch you’ll need to supply the password again. |

See the suspended queue in [light](docs/queue-wait-light.png) and [dark](docs/queue-wait-dark.png) mode. The [recovery guide](docs/design.md#state-and-recovery) explains what happens if Moro stops during a file write or extraction.

## What works

- **Public MEGA shares** with a key in the link. Browse files, folders and selected children. File integrity is checked before publication. A transfer quota response pauses new MEGA transfers until the shared retry time. Moro remembers this across restarts. One file retries first while other hosts can continue. There is no account login or quota bypass.
- **Snahp** links on `lnk.snahp.eu` and `links.snahp.it`. The user answers each challenge. The parser can read links in text, common forum markup and base64 blocks. A page requiring browser JavaScript may need manual handling.
- **HTTP and HTTPS** downloads. Safe resumption requires a matching strong ETag, final address and valid range. Otherwise a retry can restart at byte zero. Direct links are shown without a preliminary request, so a server can supply a different filename or size at download time.
- **RAR, ZIP and 7z** extraction, including `.part01.rar`, `.rar` with `.r00`, and numbered `.7z.001` or `.zip.001` sets. Existing names get a suffix. Original volumes are kept. Send independent direct-link parts together. Parts from a shared MEGA folder can arrive in separate imports into the same destination.
- Up to four simultaneous file transfers, with a separate per-host file limit. Moro adapts MEGA downloads to the file size, the number of eligible files and the server’s response times. A large file downloading alone can use up to eight connections. When repeated requests are slow to start, Moro can stream the remainder in one request. Downloads holds up to 20,000 files including history. Stash has a separate 20,000-entry limit and a 128 MiB limit on stored strings. Each paste accepts up to 4 MiB of text and individual links up to 32 KiB. Pausing an active transfer keeps its partial file. Removing an unfinished transfer discards its owned partial. Closing the main window quits Moro. Reopen to continue eligible work.

There is no browser extension, clipboard watcher, debrid service or background daemon. There is no migration from another download manager.

## Keyboard

| Shortcut | Action |
| --- | --- |
| ⌘V / ⇧⌘V | Save to Stash / save and review |
| ⌘N | Open the link editor |
| ⌘1 / ⌘2 | Downloads / Stash |
| ⌘Return | Check the text in the link editor |
| ⌘F / Escape | Search / clear search or dismiss a sheet |
| ↑ / ↓ | Move between rows |
| ← / → | Collapse / expand the selected folder |
| ⌘A | Check all matching files in Stash |
| Space | Use the selected row’s primary action |
| Return / ⌘I | Show file details |
| ⌘R / ⌘O | Reveal the original in Finder / open the default destination |
| Delete | Remove checked Stash entries or the focused row, with confirmation in Downloads |
| ⌘Z | Restore the last Stash removal while Undo is available |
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
| `just native` | Build the CryptoKit and macOS activity bridges before direct `blood build` commands |
| `just dev` / `just run` | Build / build and launch a development app |
| `just test-core` | Run the portable Blood suite, also supported on x86-64 Linux |
| `just test` | Run local protocol, recovery, extraction, worker and native UI checks |
| `just test-rar` | Fetch pinned public test archives and exercise encrypted multipart RAR |
| `just test-timeouts` | Verify recovery from silent MEGA and HTTP responses at real timeout intervals |
| `just test-volumes` | Mount two temporary APFS disk images for real disk-full and drive replacement checks |
| `just test-power` | Verify the idle-sleep assertion and its release without putting the Mac to sleep |
| `just test-restarts 100` | Exercise mixed transfers and an orphaned decoder with two forced exits per trial |
| `just test-sanitizers` | Check app and worker paths with AddressSanitizer, UBSan and ThreadSanitizer |
| `just bench` | Measure Stash, the queue, local transfer throughput and offscreen UI |
| `just bench-ranges` | Compare MEGA stream counts, delayed responses on reused connections and independent or shared rate limits on loopback |
| `just bench-batch` | Verify a 3,000-file web queue, resumed ranges, route changes and four-file MEGA batches at each per-host limit |
| `just bench-workers` | Measure one worker process against a paced loopback source. [Optional paired comparison](docs/validation.md#same-mac-comparison) |
| `just bench-window` | Exercise 64 short saves and five sustained transfers in the native window with a private queue |
| `just bench-idle` | Sample macOS counters with an empty private queue and invisible window |
| `just endurance` | Exercise one disposable queue for about a day with regular interruptions and forced restarts |
| `just endurance-window` | Run the same day-long workload through a private, transparent AppKit window |
| `just preview` | Render synthetic light, dark and review screenshots under `.work/` |

## Under the hood

Moro’s AppKit interface, queue, intake, transfer protocols, MEGA verification, archive handling and icon are written in Blood. Four C adapters cover libcurl, Keychain access, filesystem checks and a confined child process. Two Swift adapters expose Apple CryptoKit, network and power events, the continuous timer and local notifications. The only separate executable shipped is 7-Zip. See [the bundled notices](resources/NOTICE.txt) and [7-Zip’s licence](https://www.7-zip.org/license.txt).

Moro encrypts saved links in both lists and removes the encrypted link from each completed row. Names, hostnames, destinations, progress and other queue metadata remain visible in the local database. Downloaded files are ordinary files on disk. Archive passwords are held for the current attempt in memory and must be re-entered after a restart. Read the [design and data handling notes](docs/design.md) and [validation record](docs/validation.md) before trusting important transfers to this preview.
