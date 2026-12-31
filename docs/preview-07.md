# Moro 0.7 preview

This is a local release candidate for Apple silicon. Use **Moro Lab 0.7 RC** alongside the regular app. Lab has an independent queue, settings, Keychain item and download folder. Quit an earlier 0.7 RC before opening another one, as they share the Lab profile. Both packages are locally ad hoc signed. Neither is notarized. macOS can request Keychain access again when a local build changes.

## Try it

1. Paste a MEGA folder with **⌘V**. Leave it in Stash. A saved bookmark can stay there indefinitely. No file data is downloaded by the availability check.
2. Open it again after six hours. The visible eligible links refresh first. **⌘R** asks for an earlier check across Stash. Right-click a folder and choose **Refresh This Share** for just that listing. Repeated requests for a listing in progress share the check. A host wait still applies.
3. If a checked file disappears, it loses its checkmark. If it returns, it stays unchecked. A missing part keeps a multipart archive from being selected. Use **Find New Files** for additions to a folder, or **Replace…** on the row for a dead link. Until the replacement succeeds, the original stays in Stash.
4. Start a file with **Download**. If the connection drops, Moro keeps the partial and tries to continue when it can. You can pause retries. A server that changed the file or cannot confirm a safe offset can require a fresh download.

### Which connection to use

Leave **Settings → Connection** on **System connection** to follow the Mac’s current route. This can include a VPN. If macOS allows traffic over the home connection after a disconnect, Moro can resume there. There is no VPN-only setting.

**Specific proxy** uses one local proxy. An unreachable required proxy pauses the transfer. **Automatic failover** allows one switch to a configured second proxy for a connection failure. You choose the eligible source hosts. MEGA switching starts off and requires separate permission. A server refusal, account restriction, transfer limit or certificate failure is never a reason to switch. Neither mode falls back to a direct connection on its own.

These preferences apply to new file transfers, including MEGA tickets and storage requests. They do not redirect metadata checks or web forms. A queued file keeps its choice across relaunch. If you disable a backup for that host, the next attempt on that backup stops and explains why. You can use **Change Connection…** on a stopped file. Any server wait remains in effect.

## How it was checked

The compiler and package changes were separated from the application work. The original source passed the same 119 portable tests on Blood 0.0.25 and 0.0.28. Both ran the nested Stash and queue benchmarks. The final candidate at `de519c0fbb6a` passed 120 portable tests and the native suite. These comparisons used the same saved-link reader revision. The compiler upgrade did not change Moro’s pinned Lamina source.

The [build guide](../README.md#build) lists the prerequisites. Run the commands from the repository root. The fixtures use generated data, isolated application state and loopback origins. The RAR checks also use a verified cache of public test archives. No test in this record requires a personal share, account, proxy, Keychain password or existing download queue.

### Stash

- Compared native captures of all 16 approved scenarios plus the manual and restored states, in both appearances. All 36 decoded images matched at the same dimensions, including the compact window. The [native walkthrough](../packages/desk/src/availability_walk.blood) drives refresh, menus, filters, selection, wait, return and replacement paths. The menu checks exercise actual targets and accessibility labels. If the row disappears while the menu is open, it closes without sending an action.
- [The window test](../tests/availability.py) also runs real worker requests. Two visible, folded trees went first among six imports with 48 nested files each. The automatic and manual passes used six listings each. The returning child stayed unchecked. In a separate pass, the first listing request received an HTTP 429. The next listing waited for the server’s deadline and then continued automatically. No file transfers started.
- For 270 individual saved links the first pass made nine requests. At capacity, 20,000 saved links made 625 requests of up to 32 files each. In a release build the first pass took **5.83 seconds** on this Mac with the local responder. This includes scheduling and updating Stash. Internet latency and provider limits will affect elapsed time.
- The [refresh benchmark](network-07.md#refresh-cost) isolates the time spent updating 96 one-file folders in a library of 20,000. On the final build the median SQLite change took 3.93 ms per reply and the outline update took 7.92 ms. The corresponding 95th percentiles were 4.91 ms and 18.52 ms. These measurements exclude server time and AppKit drawing. The separate [nested list check](../packages/desk/src/catalog_bench.blood) measured a median of 2.99 ms to search 20,000 nested files with no pins.
- `just test-key-refusal` substitutes a test Keychain adapter. With interaction disallowed the app leaves bookmarks intact and waits for a manual action. This does not predict every system Keychain prompt.

### Interrupted downloads

| Case | What the fixture verified |
| --- | --- |
| Same interface, new route notification | A stalled HTTP connection resumed at byte 852,009 in 8.32 seconds. Healthy continuous and intermittent transfers kept their original sockets. |
| No route notification | Silent connections retried after roughly 45–51 seconds. A single saved byte was enough to test a conditional resume. A server delay still took precedence. |
| Lost network, interface replacement, sleep and relaunch | MEGA reacquired download tickets and opened new sockets. The first run resumed at offsets 195,136, 390,272 and 585,408, rereading the overlapping 11 bytes each time. The final file matched the source. |
| Two successive route changes | [Both workers](../tests/paths.py) received a burst shorter than the speed sampling interval, then stalled. The previous build missed the second quick retry. With the fix, HTTP requested bytes 195,147 and 390,294. MEGA requested 195,136 and 390,272. Both files passed a full comparison. Replaying the same prefix did not allow an extra immediate retry. |
| Parallel MEGA file | For 128 MiB plus 33 bytes, three cuts were followed by restarts at bytes 27,458,112, 54,916,224 and 82,374,336. The fixture checked the overlap and final contents. |
| Large HTTP file | [The 50 GB check](../tests/large_resume.py) used a sparse local file. It interrupted the download at 49,994,756,994 bytes, checked both conditional requests and verified every byte of the final result. This exercises large offsets without transferring 50 GB over the network. |
| Prolonged loss | [The outage test](../tests/outage.py) restarts during the 90-second and five-minute waits. Two other files finish. The origin returns and cuts the response again. Both resumed requests must include the exact previous offset and validator. A second version returns a different file and cuts off sooner. Moro must resume at the new file’s shorter checkpoint. |
| Proxy stops responding | Checked both directions between local CONNECT and SOCKS5h, including refusal, interruption, a stopped backup and relaunch. Quitting during a possible route change kept the primary and resumed from byte 1,359,715. Metadata retained its normal route. |
| Proxy or host refuses a request | Checked authentication, HTTP errors, explicit delays, MEGA quota, certificate mismatch and a missing response from another active range. No automatic route change was permitted. |

[Connection handling](network-07.md) explains the distinction between resuming an existing file, changing a proxy and waiting for the host. A route notification is only a hint. Testing injected events does not establish how fast a specific VPN product reports a change.

### Upgrade, extraction and recovery

- Upgraded disposable 0.6 queues and earlier 0.7 experiments. Checked pinned names and collections, selection, preferences, partials, waits, history and both sides of archive publication. One archive case on an earlier build exceeded the test timeout during a concurrent build. It passed unchanged in isolation. Another 72 archive upgrades, each with two reopens, passed on the candidate. A full case took a median of 0.084 seconds and at most 0.143 seconds.
- `just test-restarts 100` covers 100 mixed cycles with a decoder left running, two mid-transfer kills, folder collisions and a saved host wait. `just test-volumes` uses disposable APFS images, including an out-of-space write, disappearance, a different disk at the same path and cross-volume extraction.
- `just test-rar` and the split 7z fixtures exercised correct, incorrect and omitted passwords, encrypted headers and late volumes. A request to extract a set with a missing final volume can survive restart until the user adds it. Clear Completed protects unresolved sets. A similarly named file in a different collection cannot complete the set. With password saving off, the answer for an incomplete request can be used again when the next volume arrives during the same session. Relaunch still requires a new answer.
- `just test-sanitizers` checked the adapters and workers under the address, undefined-behavior and thread sanitizers. `just test-power` exercised sleep assertions without sleeping the computer.
- `just package` and `just lab` validated both ZIP round trips, signatures, included libraries and bundled extraction. A separate local experiment launched and reopened both sets of startup code at once with synthetic home directories. Queue locations, destination roots, frame names and preferences stayed separate.

### Two files across the same interruptions

A separate test added an event driver to the local worker test host. It ran the 50 GB sparse web file alongside a 128 MiB plus 33 byte encrypted MEGA file. It injected a new interface, two successive route changes while still online and sleep. The test stopped the process after the queue saved both partials. It reopened that queue a second later and verified all final bytes.

| Step | HTTP start byte | MEGA start byte |
| --- | ---: | ---: |
| Initial request in the pair | 49,974,834,039 | 0 |
| New interface | 49,979,028,456 | 27,458,112 |
| First change of route | 49,983,222,873 | 54,916,224 |
| Second change of route | 49,987,417,290 | 82,374,336 |
| Reopen the queue | 49,991,611,707 | 109,832,448 |

At exit, the journal reported 49,991,611,707 HTTP bytes and 109,832,459 MEGA bytes. The web server required the exact validator on each request. The MEGA worker reread 11 overlapping bytes at each restart. No file was published early. This test left the physical Mac awake and used local services with synthetic network events.

### Endurance checks stopped early

The remaining tests were stopped by request on 31 December 2026 at 09:07 CET. Four queues on this revision finished 1,267 batches. Each completed batch verified the bytes of a generated MEGA file, an interrupted web download, a ZIP and the extracted contents. That accounts for **3,801 of the planned 6,912 transfers**. The batch checks included the expected provider wait, retry offset and absence of temporary files. The app recovered from **69 forced quits** within those batches.

| Session | Through last verified batch | Files verified | Forced quits |
| --- | ---: | ---: | ---: |
| One continuous Lab window | 9 h 11 min | 939 | 0 |
| Lab with restarts | 9 h 46 min | 954 | 24 |
| Required local proxy | 9 h 46 min | 963 | 0 |
| Primary unavailable, backup allowed | 9 h 46 min | 945 | 45 |

The [mixed workload](../tests/endurance.py) used real local sockets and generated data. The required-proxy trial used the workers alone. The three window trials also resolved protected posts. The continuous window had 53 memory samples as the list grew. The median of its first six readings was 113.6 MiB resident and the last six had a median of 111.8 MiB. That is encouraging but does not rule out leaks. The interrupted tests did not reach the final database, receipt, routing and whole-directory verification.

- **Stash** checked 270 links and began the first automatic six-hour refresh after 6 h 00 min 01 s. The visible link went first. Four simulated failures retried on their own schedules. There were 549 observations in 24 metadata requests before the stop. Two further six-hour cycles and the final database assertions are unverified.
- **Long outages** reached the 114th scheduled five-minute wait in both queues with the same 852,009-byte partial retained. The test stopped before restoring those listeners. The shorter recovery tests passed. A separate earlier build completed 90 long waits and resumed twice after 28,002 seconds. Its result is excluded from the candidate counts.
- **Long restart** stopped during the gap between launches. The rapid reopen in the preceding table passed twice, including from a fresh source export. The 12-hour reopen remains unverified.
- **Earlier failure** on a preceding build involved a 40-second timeout in the ninth proxy batch. An investigation also found that repeated route notifications could grant retries without progress. That case has a fix and regression coverage. The original trace is insufficient to say what caused that one timeout.

The new build continued producing verified batches during the router maintenance window. These local tests do not establish that a transfer traversed a restarted router or a VPN.

## Transfer measurements

These are local observations on one Mac with Blood 0.0.28. Internet servers, routing and the amount of other work on the Mac will change the numbers. A MiB is 1,048,576 bytes. The app displays decimal MB/s.

### How many connections to use

[The range matrix](../tests/range_matrix.py) uses the normal file, range and integrity handling against controlled delays. `just bench-ranges` made 72 transfers. The first four rows use 64 MiB with three runs per setting. The last two use 128 MiB with two runs per setting. These are medians in MiB/s. The eight-stream comparison uses 4 MiB requests in the first group and 2 MiB in the second.

| Simulated host | One stream | Eight streams | Automatic |
| --- | ---: | ---: | ---: |
| 18 MiB/s per socket | 17.7 | 100.1 | 90.7 |
| 60 MiB/s shared | 38.2 | 52.8 | 54.3 |
| Slower first response | 6.0 | 65.7 | 80.5 |
| 65 ms replies, shared and per-socket limits | 15.7 | 55.8 | 54.4 |
| Slow follow-up requests | 60.3 | 22.2 | 39.1 |
| Slow replies throughout | 43.4 | 14.7 | 27.9 |

Opening more connections helps most when each connection has a separate limit. A host that takes nearly a second to answer each request favors one long response. The default pays a learning cost before switching. No single setting led all six profiles, so this release keeps the adaptive policy. A change of route clears what Moro learned about the old connection.

### Four files in the queue

[The batch check](../tests/batch.py) ran the same four encrypted files of approximately 64 MiB apiece with different limits on concurrent downloads. Each cell gives median total throughput in MiB/s from four runs.

| Simulated host | One file | Two files | Three files | Four files |
| --- | ---: | ---: | ---: | ---: |
| 18 MiB/s per socket | 90.4 | 110.9 | 87.7 | 115.8 |
| 60 MiB/s shared | 54.1 | 58.1 | 57.0 | 58.9 |

The [backlog test](../tests/backlog.py) saved and checked 3,000 small files in 5.14 seconds. Each had an independent destination and journal entry.

### Local overhead

- At a 64 MiB/s cap, the median of three steady 160 MiB transfers was 63.42 MiB/s through the workers and 63.60 MiB/s with the native window. Process CPU time was 87 ms and 126 ms respectively.
- During 29.9 seconds idle with the native window hidden, Moro used 0.004% of one core, had 14 interrupt wakeups and used a 24.8 MiB physical footprint.
- A [separate measurement](../tests/wake_profile.py) compared waiting for a silent server with actively receiving data at 64 MiB/s. Median CPU use was 0.72% of one core while waiting and 5.69% during transfer with the window running. The worker measurements were 0.02% and 3.92%. There were 16 samples per condition. A silent active socket still costs more than an empty queue.

### Which reader to use

The [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28) comparison included both the language’s HTTP client with its [AWS-LC provider](https://github.com/anomalyco/blood/blob/v0.0.28/pkg/tls/awslc/README.md) and Rill, a separate experimental reader. It also compared two builds of libcurl. The app still uses the macOS library.

- **720 standalone samples** across four clients, 15 workloads and 12 rounds. At a 64 MiB/s limit all four delivered about 61–63 MiB/s for one 48 MiB HTTPS file. For 16 small responses on a single HTTPS connection, Blood led at 241 MiB/s, then Rill at 215 MiB/s. For a single uncapped 32 MiB HTTPS file the order reversed, with 733 MiB/s for Rill and 611 MiB/s for Blood.
- **768 completed file comparisons** in a test-only build. Every reader received the same generated encrypted file of 32 MiB plus 197 bytes and the same verification and file writing steps. Two protocols, six workloads, four readers, four or eight streams and eight rounds per combination. All completed files had the expected SHA-256. The 128 resume cases checked the aligned overlap as well. Another 112 fault, refusal and cancellation cases checked that a failed read did not publish a file.

| Reader | Shared HTTPS, MiB/s | Process CPU, ms | Peak resident memory, MiB | Uncapped HTTPS, MiB/s |
| --- | ---: | ---: | ---: | ---: |
| macOS libcurl | 51.51 | 270 | 25.30 | 121 |
| Blood HTTP | 51.54 | 106 | 34.30 | 533 |
| Rill | 51.42 | 71 | 32.50 | 610 |
| Nix libcurl | 51.29 | 71 | 31.45 | 664 |

These are medians from 16 trials per cell, combining both stream counts. CPU time and memory are for the shared 60 MiB/s case. The tests used local TLS 1.3, a generated certificate and fixture-only trust roots. The alternatives changed only the storage reader in this experiment. They still used libcurl for the ticket. An uncapped local transfer magnifies implementation differences. At the shared limit, the strongest result for Rill was a reduction in CPU use. The other libcurl build was close, so the results cannot isolate the programming language or TLS backend as the cause.

### Comparing matched runs

Each comparison below pairs one reading with macOS libcurl in the same round of the shared HTTPS test. Both readers used the same number of connections and the same generated input. The order varied, with each reader in each position twice for each stream count. These figures are medians of individual changes. A ratio of the two overall medians can give a slightly different number.

| Alternative | Pairs | Median throughput change | Median CPU saving | Lower CPU time | Extra resident memory |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blood HTTP | 16 | −0.25% | 60.5% | 16 of 16 | +9.3 MiB |
| Rill | 16 | +0.58% | 74.0% | 16 of 16 | +7.3 MiB |
| Nix libcurl | 16 | +0.41% | 73.6% | 16 of 16 | +6.3 MiB |

This is process CPU time per completed file. It cannot be translated directly into battery life. The different implementations also use different amounts of memory and can rely on different work outside the client process.

Changing readers would require equivalent coverage for proxy policy, server waits, cancellation, redirects, memory bounds, trust handling and recovery across a real application session. The standalone experiment and controlled storage tests do not establish that equivalence. There is no new HTTP or TLS dependency in the shipped app.

## Limits

No personal links, live MEGA quota, commercial VPN exit, physical sleep or actual cable change was used to qualify this build. The hidden AppKit hosts, local sockets, simulated connectivity events and disposable APFS images cover the application paths. They cannot promise an uninterrupted socket or that a third party will allow a resume. A useful next field check is a file you own, with a known digest, across an actual VPN transition. Record elapsed time, verified final bytes and whether the existing partial was reused.

The [recovery design](design.md), [connection rules](network-07.md), [0.6 record](preview-06.md) and [earlier validation](validation.md) describe the underlying policies and previous baselines.
