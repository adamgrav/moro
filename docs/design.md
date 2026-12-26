# How Moro handles a download

The AppKit thread owns the queue, database and in-memory key for saved links. Worker tasks own their network streams and temporary file descriptors. Work crosses that boundary through typed Blood channels, keyed by stable IDs. The main thread never waits for a network reply to paint a row.

## From paste to file

1. [Intake](../packages/moro/src/intake.blood) finds unique web links in encounter order. The [inspection worker](../packages/desk/src/workers.blood) resolves protected pages and asks for public MEGA metadata. Inspection contacts the relevant hosts and may disclose public handles before you select files. A direct HTTP link needs no inspection request.
2. [Review](../packages/desk/src/review.blood) keeps its own selection. Already-listed files count toward the expected size of an archive set, but the selected bytes and new-file count exclude them. The destination is fixed when you confirm. A single transaction adds the selected rows, skipping sources already in the queue or in history. Remove an existing row before adding the same source again.
3. [Admission](../packages/moro/src/dispatch.blood) considers priority first, then the least busy eligible host, then arrival order. Both global and per-host limits must permit a start. A priority bump never preempts running work. A paused lane is reusable after the worker acknowledges cancellation.
4. The worker opens a private sibling directory and writes a partial. [HTTP](../packages/desk/src/http.blood) validates lengths and conditional ranges. [MEGA](../packages/desk/src/mega.blood) obtains a fresh ticket, streams the file and verifies its integrity tag. Known lengths are checked against free space. Space can still change while other downloads run.
5. The queue owner saves publication intent to SQLite. [Staging](../packages/desk/src/stage.blood) checks file identity, marks it quarantined, syncs and renames exclusively. A collision increments the suffix before the extension. A final path or a matching length alone never establishes ownership.
6. If automatic extraction is on, a separate helper takes over a complete set. Extraction status and Finder actions stay on its original rows. Automatic work survives a restart. Paused downloads stay paused.

## State and recovery

`~/Library/Application Support/Moro/Queue.sqlite3` contains a preferences record and one JSON record per job. SQLite uses an exclusive writer and a write-ahead log. A second instance cannot write the same queue. Live byte counters stay in memory. Relaunch uses the actual owned partial length instead of trusting the last visible progress number.

| Point of interruption | Next launch |
| --- | --- |
| Download running | Requeue the owned partial, or surface an error if its identity changed |
| Removal requested | Finish discarding only the owned partial |
| Final rename in progress | Match device, inode, link count and size at the recorded destination, otherwise check the staging file |
| Automatic extraction pending | Wait for known parts and start again when complete |
| Extraction just published | Match the directory identity, then mark the whole set extracted in one transaction |
| Extracted directory moved between rename and commit | Leave other folders alone and flag the archive for manual review |

Moro uses hidden `.moro-…` siblings in the chosen destination. Keep the destination mounted and avoid modifying them. When a staging path has changed identity, Moro favors leaving an orphan over removing data it cannot identify. If the disk or a partial disappears, restore access or remove the affected row and re-add the link. A normal quit closes worker channels, cancels remaining operations and joins all workers. The app does not download while closed.

## Providers

- Public **MEGA** file metadata is grouped in requests of up to 32. A folder listing decrypts the node attributes once per import. Selected children retain the folder and node handles, path and individual key. Restarting a child requests a fresh transfer ticket without listing that folder again. A ticket is temporary and never enters history.
- The [file verifier](../packages/desk/src/aes.blood) uses CommonCrypto for the published format’s AES operations. On resume it checks existing complete chunks again, reuses the saved prefix of a partial chunk at a 16-byte boundary and compares the final tag with the link key. Failure discards the unverified contents of that partial before manual retry.
- A MEGA transfer quota response stores the latest shared deadline. The server’s delay takes precedence within a seven-day bound. A missing delay uses a one-hour fallback. Ordinary retryable errors have a separate finite budget. Moro rounds a server delay up to whole seconds. A timer uses no transfer slot. When the wait ends, one eligible MEGA file starts. The other MEGA slots reopen after storage sends file data. A fresh ticket alone is insufficient. The implementation is independent of the [MEGA SDK](https://github.com/meganz/sdk/tree/v10.23.0). It supports public downloads only.
- **Web links** use macOS libcurl multi with bounded buffers. Continuing requires a strong validator, the same effective endpoint and a valid range for the stored offset. The [HTTP conditional request rules](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.5) guide this behavior. An unusable partial response causes a full request. A complete prefix interrupted just before publication is revalidated by fetching the last byte again. HTTP has no general content authenticity guarantee.
- **Snahp** is a resolver. The [HTML reader](../packages/desk/src/snahp.blood) follows same-origin form redirects, keeps cookies on one stream and displays the challenge for you to answer. It does not execute page scripts. Resolved links return through normal inspection. Inspect the selected sources before downloading.

## Archives

The [grouping logic](../packages/desk/src/package_files.blood) matches volume series, stem, import or shared folder, relative directory and destination. Known volumes from one shared folder can be selected in stages. Standalone ZIP and 7z downloads remain independent. Missing parts can be detected from the listing, numbering or decoder errors. An unseen final volume cannot always be predicted.

The app obtains private snapshots of verified files under their original archive names. It tries APFS cloning first, then copies if necessary. This lets multipart extraction work even when an existing user file forced a rename. The app starts the bundled 7-Zip with an [explicit macOS sandbox profile](../resources/extract.sb), passes an answer on standard input, checks the output tree and moves the result to an unused directory. The decoder has no network access and can write only inside the private output tree. Extracted regular files are quarantined and have execute bits removed. The original volumes remain in place. Treat all downloaded content as untrusted.

## What stays private

- On the first add, [Keychain glue](../packages/desk/native/key.c) retrieves or creates a random 32-byte generic password for service `app.moro.queue` and account `download-links`. [The vault](../packages/desk/src/vault.blood) uses [Apple CryptoKit AES-GCM](https://developer.apple.com/documentation/cryptokit/aes/gcm) with a fresh nonce and authenticated job ID on each source record. Publishing a file clears the sealed link from its current queue record. Older encrypted records can persist in SQLite pages, journals or backups. A locked Keychain or changed ad hoc signature can require macOS approval. Losing the key prevents resuming existing private links.
- Queue names, provider hostnames, target paths, sizes, timestamps, status, errors, deduplication digests and preferences are ordinary local data. The partial directory can hold an HTTP validator, endpoint digest and suggested filename. The queue design does not encrypt media, partial files, archive snapshots, process memory or backups.
- Site credentials, session cookies and archive answers are never written to the queue. An optional archive password is scoped to the new archive rows. Conflicting saved answers cause a fresh request when a password is required. Relaunch loses session passwords. No clipboard monitor or analytics service runs.
- The UI tests use an isolated pasteboard, temporary key and disposable directories. CLI diagnostics take a single link on standard input. `target/Moro.app/Contents/MacOS/Moro --check-mega` contacts the provider for metadata and reports a count and elapsed time. It does not queue or download the files.

## Extending the app

Keep [the portable package](../packages/moro/src/) independent of UI and networking. Add a typed host route, turn inputs into durable source references at inspection and resolve temporary addresses only in a worker. Return a verified receipt or a typed failure. Leave scheduling, conflict handling and publication in the queue owner. Cover cancellation, interruptions, expired links, quotas, misleading lengths and private data in a loopback fixture.

A future standalone Blood MEGA library could expose public-share parsing, metadata enumeration, ticket renewal, streaming verification and a small transport/crypto boundary. Keep UI, SQLite, Keychain policy and extraction with Moro. A second real consumer or a non-Apple port would justify the API and separate versioning. The current module boundary keeps that option open without a second repository.
