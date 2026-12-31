# Moro

A native macOS download manager written in [Blood](https://blood-lang.org/). Save links now, choose files later, and follow each download through to its folder in Finder.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/availability-dark.png">
  <img src="docs/availability-light.png" alt="Stash with a nested folder, one missing child, a pending retry and a link that can be replaced" width="1040">
</picture>

## Try it

Moro 0.7.0 is a local preview for Apple silicon, targeting macOS 15 or newer. Open `target/Moro.app` after a [local build](#build). Moro uses the login Keychain to protect saved links. If you have tried an earlier ad hoc build, macOS may ask again for permission to use **Moro • Download links** when you save or resume. [How Moro stores links](docs/design.md#what-stays-private) explains which information stays on disk.

**Trying it alongside an older build?** Run `just lab` for a separate, ad hoc signed **Moro Lab 0.7 RC**. It builds the committed revision into a new directory under `target/Moro07` and verifies the unpacked ZIP. It has its own queue, Keychain item and default `Downloads/Moro Lab 0.7 RC` folder. All **Moro Lab 0.7 RC** builds share this profile. Quit one before opening another. Your regular Moro bookmarks stay where they are. Lab ignores the old `DownloadPath` file.

The standard build keeps 0.6 downloads, Stash, preferences and history. Quit the old build before upgrading. Existing files retain their saved connections while allowed. New files follow Settings → Connection. See the [0.7 test record](docs/preview-07.md) for what was verified and the [0.6 record](docs/preview-06.md) for earlier upgrades.

### Save now or review immediately

- **⌘V** saves recognized links in **Stash**. Drop text or click **Paste Links** for the same action. Moro opens Stash as soon as the save succeeds. New imports appear below pinned shares with their folders collapsed. A four-second summary reports the result, number of links, new files and known sizes. You can switch back to Downloads while the check finishes. Moro only reads the clipboard on request. Normal text editors keep their paste shortcut.
- **⇧⌘V** saves the links and opens [Review Pasted Links](docs/review.png) after inspection. Check the files you want, then choose **Download**. **Save for Later** or Escape leaves the whole import parked. Review has its own checkboxes. In the archive password field, Return finishes editing. Use **⌘Return** to confirm the selection.
- **⌘N** opens the editor for a batch you want to change first. If you paste a whole post, Moro stores just the recognized links. It can contact MEGA and Snahp for metadata or challenges. Saving a link never starts a file transfer.

Moro checks a link once if you paste it again before the first check finishes. Repeat the exact group with **⇧⌘V** to open Review when it’s ready. A partial overlap normally reviews just the new links. For a multipart archive, Moro can include a previously saved volume when you explicitly paste it together with its siblings.

Answer a Snahp password or image challenge if asked. **Skip Link** defers that source. **Cancel** stops the current check. Unresolved entries stay in Stash with **Retry**, **Unlock** or **Replace**. Moro keeps the original until the replacement resolves. If you also paste the replacement as a separate link, you can retry it independently.

### See what’s available

Open Stash and browse immediately. Moro checks saved MEGA links that have no result or were last checked at least six hours ago. Visible rows go first. **⌘R** refreshes eligible links across Stash, including rows hidden by a search. Use **… → Refresh This Share** or right-click a row to check one share. A set of separately saved archive volumes offers **Refresh This Archive**. A check never starts a download, submits a password or visits an ordinary web link. If the saved key is locked, Moro waits for a manual refresh.

The Availability column reports the last check. **Not checked** on a web link means Moro will first contact that server when you download the file. **Refresh This Share** updates the files already in Stash. Use **Find New Files** to look for additions.

A missing file stays visible and loses its checkmark. If it returns, you decide whether to select it again. A missing volume blocks its archive. **Replace…** in the row or **Replace Link…** in the menu keeps the original until the new link resolves. A connection problem keeps the last result and shows a retry time. Host waits survive a relaunch and apply to manual refreshes too.

### Keep a bookmark and download only what’s new

1. Open a share’s **…** menu in Stash. Choose **Pin Import** or **[Organize Import](docs/organize-dark.png)**. A display name, collection or pin keeps that import in Stash after files start. The name changes only in Moro. The status menu also filters by collection.
2. Select a destination and start the files you want. Moro remembers your choice for that import. When you select files from different imports, each uses its saved folder unless you choose a single destination for the batch.
3. Later, choose **Find New Files** to read the whole share again, including files added since the import or removed locally. Use **Download New Files** on that folder or filter Stash to **[New files](docs/new-light.png)** and select a subset. Refresh itself never starts a transfer.

Filtering the list keeps any files you checked earlier. Before you start, the footer counts hidden selections and files you have already downloaded.

A source fingerprint marks files you have fetched before. It cannot tell whether you have since moved, edited or deleted them. To download one again, remove its completed row from Downloads first. Select it in Stash or use **Download Including Previous**. **Settings → General → Forget History** forgets all receipts and keeps both lists.

### Pick a folder or just a few files

Folder labels include the parent path when MEGA supplies it. The parent path above a selected subfolder is for context only. Moro saves from the folder you selected. Names sort naturally, so Episode 2 comes before Episode 10. Stash puts a folder’s namesake file above its extras.

Expand a share in **Stash** and check a folder to select its available descendants. Search for a folder to see its contents with their ancestors. Filtered folder actions include only matches. The footer counts earlier selections hidden by the filter. Click the destination in the footer to change it for this download, then click **Download**. Unchecked files stay in Stash across relaunches.

For a multipart archive, paste the complete set of direct links together, even if you have already saved part 1. If a link fails, use **… → Retry** in Stash. If the whole set was unavailable, retry the failed entries one by one. Where the original sources still match, selecting one volume lets you include the rest. Moro keeps separate imports apart when only their filenames match.

Choose one destination for the whole set. If you start with a subset, add the other parts later from Stash. Supply an optional archive password in Review or let Moro ask during extraction. The site password and the archive password are separate.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dark.png">
  <img src="docs/light.png" alt="Downloads grouped by destination with folder progress, active transfers and finished files" width="1040">
</picture>

### Follow downloads and recover from errors

The footer shows the combined download rate across active files and a rolling average over the last 60 seconds. Click the graph to [expand the history](docs/speed-dark.png). A file row shows only that file’s rate. Actions for selections, link checks and recovery take priority in the footer.

**Downloads** shows the destination, enclosing folders and actual saved filenames, including collision suffixes. Use the status menu or click the review count to see problems. Click a destination heading to open it. A completed file’s folder button reveals its extracted output when available. **⌘R** reveals the original. For an extracted archive, Moro checks the file still matches before revealing it.

Use **…**, right-click or Delete on a row. **Remove from Stash** has a 12-second Undo. Starting a download moves an unorganized bookmark out of Stash. Removing a transfer asks before discarding its owned partial. **Pause Instead** retains progress. **Clear Completed** removes finished rows across filters. It keeps history, files and extracted folders. A waiting archive stays in the list.

### Choose a connection

Most people can leave **Settings → Connection** on **System connection**. macOS routes the download. If your VPN disconnects, macOS may allow downloads to resume over the home connection. Moro has no VPN-only switch. A dropped connection can interrupt the transfer briefly. Moro keeps the partial file and checks whether it can continue safely. If the server stays unreachable after a download has made progress, Moro moves to five-minute retries. Pause the file to stop retries. A server that changed the file or cannot resume it may require a fresh download.

If you run an HTTP CONNECT or SOCKS5 proxy on this Mac, you can select its local port. **Specific proxy** pauses a download if Moro cannot reach that proxy. **Automatic failover** lets new downloads try a second local proxy once after connection loss. Set which web hosts can switch. MEGA requires a separate opt-in. Switching can change the address the host sees. Host limits, errors and waiting periods never trigger a switch.

The setting covers file transfers and MEGA download tickets. Link checks and Snahp forms keep the usual connection. It applies when a file enters Downloads. Revoking permission to use a backup stops the next attempt on that proxy. See **File Details…** for its saved connection. To change one stopped file, use **… → Change Connection…**. Choosing the system connection explicitly removes the proxy for that file. Any wait still applies. [More about connections](docs/network-07.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/failover-dark.png">
  <img src="docs/failover-light.png" alt="Optional local proxy failover settings with MEGA switching turned off" width="544">
</picture>

### Reorder a queue or set a limit

- **⌘-click** adds or removes a row. **Shift-click** selects a range. A folder and its visible children can overlap in a selection. Each file counts once. Use the [selection bar](docs/bulk-dark.png) to pause, resume, move or remove multiple files.
- In **Queue order**, drag a waiting file or group into place. In a filtered view, dropping before a folder places the selection before its first visible file. **Move to Front** gives it priority when a slot is free. Active files continue and paused files stay paused. The order persists. **Reset Queue Order** clears manual priorities.
- **[Settings → Transfers](docs/transfers-dark.png)** sets the total bandwidth budget and file limits. The footer’s **Speed** menu overrides the budget for 30 minutes. **Use Settings** ends the override. The budget applies to file payloads, so short bursts and protocol overhead can show up in a network monitor.
- An optional daily window limits **new starts** by local time. For example, 22:00 to 07:00 spans midnight. A running transfer can finish. **Schedule → Allow Early Starts** temporarily lifts the time restriction. Pauses and provider retry timers still apply.

### Finish a split archive

Moro groups related parts under one row. [Review](docs/parts.png) offers to include the rest before you start. If a volume is missing later, use **[Find Parts](docs/missing-dark.png)** in Downloads. Moro looks for unique matches in Stash and asks before starting them in the same folder. Refresh the share or paste the complete set if matching fails. If the list never included the final volume, sometimes only the decoder can tell that another part is needed.

**Clear Completed** keeps the files needed by a pending extraction. If a password you just entered is waiting for more parts, Moro can reuse it during this session. With password saving off, reopening Moro requires you to enter it again.

**[Settings → Archives](docs/extraction-dark.png)** controls automatic extraction and the output folder. Follow the [extraction progress](docs/unpacking-light.png) in Downloads. Two optional settings start off.

- **Remember successful passwords** stores the encrypted answer for that specific archive after successful use. Disabling it stops recall and new saves. **Forget Passwords** removes stored entries. A site challenge is never remembered this way.
- **Move original archives to Trash** applies to eligible new downloads after successful extraction and verification. Existing or changed volumes stay in place. Moro keeps the originals if it detects an incomplete set, a decoder warning or a problem during verification. A move can stop partway through if conditions change. Check Downloads and Trash before removing anything else.

### Leave a queue running

By default, closing the window quits Moro. You can hide it with **⌘H** or minimize it. **Settings → General** (**⌘,**) offers three options that start off.

- **Keep Moro in the menu bar** lets you close the window and continue the queue. Open Moro, pause all, resume all or quit from the menu bar. **⌘Q** quits the app.
- **Keep Mac awake while downloading or extracting** requests an idle sleep assertion during active work. The display can sleep. Pauses, quota waits and an empty queue release the assertion. This does not override closing the lid or choosing Sleep.
- **Notify me when downloads finish or need attention** asks macOS for permission when enabled. Summaries contain counts only. If macOS declines access or can’t accept a delivery, the Downloads footer can still show the counts.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/settings-dark.png">
  <img src="docs/settings-light.png" alt="General settings with menu bar mode enabled and the sleep and notification options switched off" width="544">
</picture>

| What happened | What to do |
| --- | --- |
| The network changed or the Mac slept | Leave the app open. Eligible downloads resume when connectivity returns. A manually paused file stays paused. |
| MEGA reached a transfer limit | Check the retry time in Downloads. Other hosts can continue. On expiry one MEGA file tries first. |
| A drive went away | Reconnect the original drive at its original path. Moro checks its identity before writing. A different drive with the same name won’t take its place. |
| A disk filled up | Free space on the affected disk. The queue checks again automatically. Use **Retry Now** for queue storage or **Check Again** for a waiting archive. |
| A partial file went missing or changed | Restore the original and choose **Retry**, or choose **Start Over** to create a fresh download. The suspect file is left alone. |
| An archive needs a password | Answer the prompt or retry that archive later. Unrelated transfers and extractions can continue. After a relaunch, enter the password again unless it was remembered. |

See the suspended queue in [light](docs/queue-wait-light.png) and [dark](docs/queue-wait-dark.png) mode. The [recovery guide](docs/design.md#state-and-recovery) explains what happens if Moro stops during a file write or extraction.

## What works

- **Public MEGA shares** with a key in the link. Browse files, folders and selected children. File integrity is checked before publication. A transfer quota response pauses new MEGA transfers until the shared retry time. Moro remembers this across restarts. One file retries first while other hosts can continue. There is no account login or quota bypass.
- **Snahp** links on `lnk.snahp.eu` and `links.snahp.it`. The user answers each challenge. The parser can read links in text, common forum markup and base64 blocks. A page requiring browser JavaScript may need manual handling.
- **HTTP and HTTPS** downloads. Safe resumption requires a matching strong ETag, final address and valid range. Otherwise a retry can restart at byte zero. Direct links are shown without a preliminary request, so a server can supply a different filename or size at download time.
- **RAR, ZIP and 7z** extraction, including `.part01.rar`, `.rar` with `.r00`, and numbered `.7z.001` or `.zip.001` sets. Existing names get a suffix. Original volumes are kept by default. Send independent direct-link parts together. Parts from a shared MEGA folder can arrive in separate imports into the same destination.
- Up to four simultaneous file transfers, with a separate per-host file limit. Moro adapts MEGA downloads to the file size, the number of eligible files and the server’s response times. A large file downloading alone can use up to eight connections. When repeated requests are slow to start, Moro can stream the remainder in one request. Downloads holds up to 20,000 files, including completed rows. Receipts kept after **Clear Completed** don’t count toward this limit. Stash has a separate 20,000-entry limit and a 128 MiB limit on stored strings. Each paste accepts up to 4 MiB of text and individual links up to 32 KiB. Pausing an active transfer keeps its partial file. Removing an unfinished transfer discards its owned partial. Reopening Moro after a quit continues eligible work.

There is no browser extension, clipboard watcher, debrid service or background daemon. There is no migration from another download manager.

## Keyboard

| Shortcut | Action |
| --- | --- |
| ⌘V / ⇧⌘V | Save to Stash / save and review. In the main search field only ⇧⌘V starts an import. In a sheet both paste into the active editor. |
| ⌘N | Open the link editor |
| ⌘1 / ⌘2 | Downloads / Stash |
| ⌘Return | Submit the link editor, Review selection or connection change |
| ⌘F / Escape | Search / clear search or dismiss a sheet |
| ↑ / ↓ | Move between rows |
| ← / → | Collapse / expand the selected folder |
| ⌘A | Check all matching files in Stash |
| Space | Use the selected row’s primary action |
| Return / ⌘I | Show file details |
| ⌘R | Refresh Stash or reveal the selected download in Finder |
| ⌘O | Open the default destination |
| Delete | Remove checked Stash entries or the focused row, with confirmation in Downloads |
| ⌘Z | Restore the last Stash removal while Undo is available |
| ⌘, | Settings |

## Build

Use an Apple silicon Mac with Xcode selected by `xcode-select` and a graphical login session for the AppKit tests. Run the following from the repository root after setting up the [build tools](#build-tools). The finished app runs without a package manager.

The first fetch uses Git to download [Lamina 0.1.1](https://github.com/adamgrav/lamina). The [lockfile](package.lock) pins its exact revision and content hash. While Lamina is private, this step requires read access to its repository. Fetch once before setting `BLOOD_OFFLINE=1`.

```sh
blood pkg fetch
just test
just package
open target/Moro.app
```

`just build` produces the ad hoc signed app. `just package` also creates `target/Moro-macOS-arm64.zip` and a SHA-256 file, unpacks the ZIP, verifies both signatures and tests the bundled extractor. These are local builds without Developer ID signing or notarization.

### Build tools

Install [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), Git, `just`, Python 3.12 or newer and a RAR-capable build of 7-Zip. For a manual setup, export these variables before building.

| Variable | Value |
| --- | --- |
| `MORO_7Z` | Absolute path to the standalone `7zz` executable |
| `MORO_7Z_DOC` | Directory containing that build’s `License.txt`, `copying.txt` and `unRarLicense.txt` |
| `MORO_BLOOD_DIR` | Blood distribution directory containing `LICENSE`, `THIRD-PARTY-NOTICES.md` and `UNICODE-LICENSE.txt` |

**Optional Nix setup.** The flake supplies the pinned tools and sets these paths. You still need Xcode. With direnv configured, review `.envrc` and run `direnv allow` once. Otherwise, enter `nix develop` once per shell.

### Development commands

| Command | Purpose |
| --- | --- |
| `just native` | Build the CryptoKit and macOS activity bridges before direct `blood build` commands |
| `just dev` / `just run` | Build / build and launch a development app |
| `just test-core` | Run the portable Blood suite, also supported on x86-64 Linux |
| `just test` | Run local protocol, recovery, extraction, worker and native UI checks |
| `just test-rar` | Fetch pinned public test archives and exercise encrypted multipart RAR |
| `just test-timeouts` | Verify recovery from silent MEGA and HTTP responses at real timeout intervals |
| `just test-outage` | Leave one server unreachable through slow retries and a relaunch, then verify the exact resume offset |
| `just test-full-stash` | Refresh 20,000 saved files through the native window and verify ownership, renames and zero transfers |
| `just test-large-resume` | Exercise HTTP offsets near 50 GB using a sparse file and an interrupted transfer |
| `just test-volumes` | Mount two temporary APFS disk images for real disk-full and drive replacement checks |
| `just test-power` | Verify the idle-sleep assertion and its release without putting the Mac to sleep |
| `just test-key-refusal` | Deny both paste shortcuts in a disposable host, then retry with a test key |
| `just test-restarts 100` | Exercise mixed transfers and an orphaned decoder with two forced exits per trial |
| `just test-sanitizers` | Check app and worker paths with AddressSanitizer, UBSan and ThreadSanitizer |
| `just bench` | Measure Stash, the queue, local transfer throughput and offscreen UI |
| `just bench-checks` | Time a saved-link refresh and its outline update at up to 20,000 items |
| `just bench-stash` | Measure filtering and ordering of 20,000 saved files, with and without pins |
| `just bench-ranges` | Compare MEGA stream counts, delayed responses on reused connections and independent or shared rate limits on loopback |
| `just bench-batch` | Verify a 3,000-file web queue, resumed ranges, route changes and four-file MEGA batches at each per-host limit |
| `just bench-workers` | Measure one worker process against a paced loopback source. [Optional paired comparison](docs/validation.md#same-mac-comparison) |
| `just bench-window` | Exercise 64 short saves and five sustained transfers in the native window with a private queue |
| `just bench-idle` | Sample macOS counters with an empty private queue and invisible window |
| `just endurance` | Exercise one disposable queue for about a day with regular interruptions and forced restarts |
| `just endurance-window` | Run the same day-long workload through a private, transparent AppKit window |
| `just endurance-posts` | Exercise 15 synthetic protected posts through AppKit with two forced restarts |
| `just endurance-stash` | Watch real retry timers and three six-hour refreshes in a disposable Stash |
| `just endurance-failover` | Force every file onto a configured backup and check the connection after restart |
| `just preview-availability` | Render Stash availability and link recovery states in both appearances |
| `just preview` | Render synthetic light, dark and review screenshots under `.work/` |

## Under the hood

Moro’s AppKit interface, queue, intake, transfer protocols, MEGA verification, archive handling and icon are written in Blood. The desktop app uses macOS SQLite for persistence and [Lamina](https://github.com/adamgrav/lamina/tree/1837ec9bfee43d855d8722b9ebd314ee991e9604/packages/lamina) for reading protected posts. Public MEGA downloads run without the MEGA SDK. Four C adapters cover libcurl, Keychain access, filesystem checks and a confined child process. Two Swift adapters expose Apple CryptoKit, network and power events, the continuous timer, local time, Finder Trash and local notifications. The only separate executable shipped is 7-Zip. See [the bundled notices](resources/NOTICE.txt) and [7-Zip’s licence](https://www.7-zip.org/license.txt).

Moro encrypts saved links in both lists and removes the encrypted link from each completed row. Names, hostnames, destinations, progress and other queue metadata remain visible in the local database. Downloaded files are ordinary files on disk. Archive answers stay in memory unless you opt in to encrypted storage for a specific archive. Read the [design and data handling notes](docs/design.md) and [validation record](docs/validation.md) before trusting important transfers to this preview.

## Contributing and license

[Contributing](CONTRIBUTING.md) explains how to run the portable tests, work on the Mac app and report a problem without sharing download links.

Moro’s original code is [MIT licensed](LICENSE) by Countermatter. [Third-party notices](resources/NOTICE.txt) cover Lamina, Blood and the separate 7-Zip executable. The app includes the license texts in `Contents/Resources/Notices`.
