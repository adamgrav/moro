# Transfer paths and saved-link checks

Moro 0.7 extends the existing [transfer and recovery design](design.md). It keeps the normal desktop navigation, the system libcurl adapter, the default range policy and the MEGA verification path. Stash uses the saved-link inspection lane. It never uses the transfer scheduler to check a link.

## Network changes

Moro follows the route macOS gives each socket. Changing VPN exits can leave the same interface visible and a socket that appears open. A route notification alone can be ambiguous.

* A disconnect, sleep or replacement of the active interfaces stops network work. The queue retains each writer until it acknowledges the stop. Pause and Remove still take precedence. Returning online reopens eligible work and respects server waits.
* An online reevaluation invalidates reusable MEGA connections and speed hints for future work. Give each active transfer eight seconds without new payload before stopping it. Three increases in the byte count spanning at least four seconds retire the watch. Each increase must arrive less than eight seconds after the last. A single delayed burst buys another eight seconds but cannot stop the watch. A later route signal restarts the count of fresh samples without extending the stall deadline. Ignore old progress reports and skip the early timer during rate limiting, ticket acquisition and prefix verification.
* A previously opened socket can report an actual loss before the timer expires, including during setup. Either signal can trigger one fresh attempt. Further online notifications alone cannot grant more attempts. On a conditional HTTP resume or a resumed MEGA stream, the worker reports the first write without waiting for the next 125 ms speed sample. This matters when two successive exits deliver short bursts before they stall. Replaying a block boundary or writing the same prefix cannot grant another free attempt. The new offset has to pass the previously saved byte count. A genuine reconnect also resets the guard. This bounds retries when a proxy remains unreachable.
* Without a notification the existing connection and inactivity timers still apply. A network change can interrupt a transfer. Moro does not enforce a VPN or prevent macOS from using the home connection.
* HTTP resumes use a strong validator and the saved endpoint. A changed representation or an origin without resume support may require fetching the whole response. MEGA receives a fresh ticket, rechecks its partial file and verifies the result before publication.
* An unreachable host, DNS failure or timeout with a partial file remains eligible for a slow retry every five minutes after the normal retry budget. Pause stops these attempts. Untouched URLs, short bodies and server responses retain their existing budgets. A provider restriction or certificate failure is never cleared by a route signal. If the connection returns after the slow retries, advances the partial, then drops again, that extra progress can renew the retry budget once. A second short response alone cannot renew it. A shorter replacement delivered with HTTP 200 counts only if it has a new strong identity, a known length and a committed prefix. A truncated chunked replacement still leaves the original prefix intact.

`tests/path_events.swift` exercises the adapter with synthetic device indices. `just test-timeouts` holds open one stalled socket next to a healthy one, then exercises fresh MEGA tickets through two changes, sleep and process relaunch. The longer MEGA case uses 128 MiB plus 33 bytes. It checks three interrupted prefixes across parallel ranges and an exact final byte comparison. A separate web case exits through the normal worker joins during an online change and verifies a conditional restart on the same primary in both proxy orders. The [two-change test](../tests/paths.py) stalls one web file and one MEGA file twice after brief responses. Both must finish on their third connection. All test servers and tunnels are local. This does not verify a specific VPN product.

## Connection ownership

[DownloadPath](../packages/desk/src/path.blood) is a kind and a port. A job takes its binding when it enters Downloads. The queue stores that binding with its other state. A saved bookmark still has no transfer path.

| Binding | Effect |
| --- | --- |
| Environment | Preserve the behavior of existing rows from before 0.7 that had no explicit path. |
| Direct | Default for new rows. Follow the system route, ignoring libcurl proxy variables. |
| CONNECT | Use one HTTP tunnel through the configured loopback port. |
| SOCKS5h | Use one local SOCKS5 proxy and ask it to resolve the target name. |

Explicit proxy modes accept only a canonical decimal port from 1 through 65535 on IPv4 loopback. The application never takes proxy passwords or remote proxy addresses. The native adapter applies the selected policy to each request, including redirects. See libcurl’s [proxy selection](https://curl.se/libcurl/c/CURLOPT_PROXY.html), [exclusion rules](https://curl.se/libcurl/c/CURLOPT_NOPROXY.html) and [tunneling](https://curl.se/libcurl/c/CURLOPT_HTTPPROXYTUNNEL.html).

* A download uses the selected path for web requests, MEGA download tickets and storage ranges. Link inspection, folder metadata and protected forms keep their ordinary environment behavior. A download setting does not make all app traffic private. The proxy can observe destinations. A connection to an HTTP origin is still plaintext.
* A choice is a snapshot for an attempt. A later default applies to new jobs. If a job requires a different proxy, dispatch stops before opening the source. It never silently falls back to direct.
* [The MEGA connection cache](../packages/desk/src/mega.blood) is worker-local. A failure, path change or network generation change invalidates the pool. A late outcome can still impose a server wait but cannot train a new path's speed estimate.
* **Change Connection…** requires choosing and confirming one path for one file. `Session.bind_path` checks writer ownership and commits the new binding before changing the in-memory job. Active transfers, removals, publications and completed results cannot be rebound. An explicit choice removes the automatic backup and leaves pause and wait state intact.
* The isolated review host can call `lab_path` on startup. A missing setting in the test host means direct. The [release candidate](../scripts/lab.py) uses Settings like the ordinary app. A malformed setting is an error. The standard desktop entry point never reads the file.

### Opt-in failover

[Routing](../packages/desk/src/routing.blood) stores at most one backup per job. The primary and backup must use different ports. Only two conditions together allow a switch.

1. The setting approved this backup when the user queued the file and still approves it at the moment of failure. Web rules match complete source hostnames before redirection. Up to 32 ASCII names are supported. Host rules limit use of the backup. MEGA has its own switch, off by default. Removing permission after a switch stops the next attempt on that backup, even if its port remains configured. It does not tear down an active connection. The stopped file offers **Change Connection…**.
2. The worker reports a transport loss without a server or tunnel response imposing a restriction. The old writer must have stopped. User actions, offline suspension and existing MEGA gates take precedence. An explicit denial, certificate error, ambiguous negotiation, integrity failure or server delay never authorizes switching.

The job persists its new binding before trying the backup. It cannot bounce back or try a direct connection automatically. An unreachable required proxy without an eligible backup pauses the job. A removed proxy prevents admission. A host failure may still retry on the same connection. Separately, changing VPNs can retire a connection and retry the same route without consuming the backup.

`tests/paths.py` terminates each tunnel locally, verifies the receiving route and checks the actual file after recovery. `routes_walk.blood` exercises settings, validation, rollback, cancellation and per-file confirmation with isolated AppKit controls.

## Error ownership and time

The [native adapter](../packages/desk/native/curl.c) tracks complete response headers separately from the end of the body. An error response can therefore stop a download without waiting for an absent body. A denied tunnel has its own [CONNECT response code](https://curl.se/libcurl/c/CURLINFO_HTTP_CONNECTCODE.html). Its delay comes from the CONNECT block via [curl_easy_header](https://curl.se/libcurl/c/curl_easy_header.html), never from an origin trailer.

| Event | Consequence |
| --- | --- |
| HTTP 408, 429 or 5xx from a web origin | Retry the affected operation. Preserve an explicit server delay even if automatic attempts run out. |
| CONNECT 407 | Stop with a proxy authentication message. Moro does not prompt for proxy credentials. |
| Retryable proxy refusal | Keep a per-job delay distinct from the MEGA limit. |
| MEGA quota from a download | Keep the latest shared deadline across jobs. Admit unrelated web transfers. |
| MEGA quota from metadata | Hold both further metadata requests and new MEGA transfers. |
| Metadata-only retry delay | Hold new MEGA lookups until the lookup deadline. A mixed paste can still keep independent web links. |
| Interrupted or stale path | Reacquire the ticket on retry. Never reuse an earlier connection pool to change a binding. |

The queue stores absolute deadlines at second precision and rounds explicit server delays up. The existing caps are one day for ordinary retry delays and seven days for a MEGA quota. A missing quota duration defaults to one hour. These internal limits do not predict a live provider's reset time.

A single poll can advance multiple [ranges](../packages/desk/src/ranges.blood). Inspect every completed refusal before acting on the current reader's end of stream. Keep the longest job delay and the longest provider wait independently. For example, a 45-second MEGA wait and a 1,800-second refusal on a different tunnel affect the rest of the queue for different lengths of time. A successful body from an earlier worker cannot release a newer quota. Only one eligible MEGA job probes after expiry. Its first payload confirms admission. A ticket alone is insufficient.

The [journal guard](../packages/desk/src/journal_guard.blood) drains late results after a write failure. A live server deadline survives reload, a missing volume, a missing partial and a subsequent user decision to start over. A disk fault still requires its own recovery step. An HTTP resume validates identity and prefix before appending. A MEGA resume rereads the prefix, aligns to a 16-byte boundary and verifies the whole result before publication.

## Checking saved listings

[Availability](../packages/desk/src/availability.blood) plans one metadata check per exact listing. A selected subtree and its parent have distinct identities. Opening Stash checks older results after six hours, prioritising visible rows even when the rest of the library is filtered out. **⌘R** includes recent results. The row menu scopes a refresh to one saved listing or a multipart set. Repeated actions join the current pass. If a listing already finished, a new explicit request for it takes priority in the next available batch. A retry in the queue shows **Waiting** until work begins. A background lookup may only ask for the existing key without user interaction. Explicit **Find New Files** and a fresh paste can add siblings. Routine availability checks only update existing bookmarks.

The plan keeps listing digests. Up to 96 sealed requests and 8 MiB can be staged alongside the normal limit of 20,000 saved rows and 128 MiB. Direct requests batch up to 32 files, with separate ownership for each import. Folder references stay separate. A foreground paste runs before the next background batch. Provider deadlines and offline status hold further checks. A transient failure keeps the last confirmed state and schedules a retry after 4 minutes, 15 minutes, an hour, then 6 hours. One batch-level error cannot declare every file missing. Delays use the same restart clock as Downloads.

The availability column and footer report previous observations while offline. Selection follows stable IDs, including hidden files. When a file disappears it loses its selection, and returning files stay unchecked. Incomplete multipart sets stay visible but cannot be selected. Filtering cannot hide missing parts from the completeness check. Recovery menus are anchored to their bookmark, so a change of row order cannot move an action to a different file. See [the native walkthrough](../packages/desk/src/availability_walk.blood) and [boundary cases](../packages/desk/src/availability_checks.blood).

For direct files, count distinct archive numbers in the original import even when the names change across multiple 32-file requests. Ignore the old name of a pending check until its reply arrives. If a checked part gains a sibling, update both records in the same transaction. An unavailable part cannot lower a previously confirmed total. A download of just the first part can then wait for the other volumes through a restart.

An authoritative listing can mark a missing child unavailable. A timeout keeps the last good listing. A returning child is available but unchecked. A consumed bookmark cannot be recreated by a late success or failure. The [Stash transaction](../packages/desk/src/stash.blood) also retires an obsolete failure row when an authoritative response confirms removal.

Downloads can proceed during a refresh. If an earlier volume has moved to Downloads, the same transaction updates that job’s confirmed count and the saved listings. A rollback leaves both sides untouched. Extraction of a multipart set waits while another file in the same import or shared folder is being checked. Stash edits re-evaluate the hold, including a canceled check. A restart rebuilds it from the stored pending extraction and outstanding checks. Once a missing part is confirmed, the normal missing-parts flow applies. A check cannot authorize a download of the remaining files.

If the decoder discovers a missing trailing volume after an explicit extraction request, Moro discards the incomplete output and keeps that request with the original file. A new volume from the same collection, family and destination can resume the extraction, even after relaunch with automatic extraction disabled. An ambiguous decoder message still requires review. A file in an unrelated collection cannot trigger a retry. Clear Completed retains the unfinished set. A password just entered for that set can follow the pending request in memory. With password saving off, a relaunch requires another answer.

### Replacing a bookmark

The selected row determines the replacement scope. A child remains independent even when an entire folder has a temporary error. A whole-share replacement carries the pin, title, collection and chosen folder to a single new import without overwriting existing preferences. This also applies when that bookmark is a single file at the root. A provisional replacement has bounded space of its own. At 20,000 items one saved link can still replace another. If the result would exceed capacity, Moro discards the proposal and keeps the original. Undo never duplicates a transferred pin or reselects an unavailable or explicitly cleared file. A pending, separately pasted link can also fulfill a replacement for that exact link. A late reply cannot reinstate a file removed while Find New Files was running.

A known gap in a multipart set also applies in immediate review. Choosing only some parts of an intact set is still allowed. Extraction requires a complete set in the same folder.

### Refresh cost

`just bench-checks` times a window of 96 one-file folders, including an actual SQLite update, followed by the outline update. Every twelfth reply changes a name. The remaining replies update metadata without changing the order. The benchmark excludes network and AppKit drawing time. In three alternating pairs on the same Mac with Blood 0.0.28, the median of run medians at 20,000 items went from 4.10 to 3.11 ms for the commit and from 16.99 to 6.69 ms for the outline. Renames still rebuild the tree. The 95th percentile for the revised outline was around 17 ms. These are local observations, not timing guarantees.

## Check the changes

To repeat the changed-file case after `just test-outage`, run `python3 -Bu tests/outage.py .work/outage "$MORO_7Z" --replacement`. Both versions use the real retry intervals.

Run on Apple silicon after setting up the [build tools](../README.md#build-tools). The portable core also runs on Linux. See the [validation record](validation.md) for what the fixtures cannot prove.

| Command | Coverage |
| --- | --- |
| `just test-core` | Portable provider parsing and range decisions. |
| `just test` | Native flows, real workers, [headers](../tests/error_headers.py), [connection paths](../tests/paths.py), [lookup deadlines](../tests/lookup_delay.py), [bulk checks](../tests/recheck_files.py) and [HTTP restart](../tests/web_restart.py). |
| `just test-rar` | Encrypted and multipart archives, including the optional public RAR fixtures. |
| `just test-sanitizers` | The instrumented adapter and worker fixtures under the address, undefined-behavior and thread sanitizers. |
| `just test-key-refusal` and `just test-timeouts` | Recoverable paste drafts and the full inactivity timer. |
| `just test-restarts 100` and `just endurance-posts 17 0 3` | Forced quits, archive work, protected posts, quota admission and collision handling. |
| `just test-outage` | Two relaunches, real retry timers, other hosts continuing and a second cut on the returning connection. Check both conditional offsets. |
| `just test-full-stash` | All 20,000 saved rows, 625 metadata requests, renames, filtered selection and no transfers. |
| `just test-large-resume` | Interrupted HTTP near the end of a sparse 50 GB file. |
| `just endurance-stash` | The retry ladder and six-hour automatic refreshes in AppKit. |
| `just test-volumes` and `just test-power` | Disposable APFS volumes and process sleep assertions. |
| `just package`, `just lab`, `just preview` and `just preview-availability` | Local package round trips and native views in both appearances. |
| `just bench-wake 4` | Compare silent and active workers with a hidden AppKit window at different delivery cadences. |

For a routed smoke run, run `just native` and `mkdir -p .work`, build `blood build desk.smoke.main --release -o .work/route-smoke`, then run the following. Substitute `socks5h` or `direct` for `connect` to change the synthetic path. All servers and proxies use loopback.

```sh
python3 -Bu tests/endurance.py .work/route-smoke "$MORO_7Z" \
  --route connect --window --posts --cycles 8 --interval 0 --crash-every 3 --observe-every 2
```

These fixtures exercise explicit routing in test hosts. They do not prove compatibility with a particular proxy product, Keychain prompt behavior, physical sleep or a live quota reset.
