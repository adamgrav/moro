# Validation

See the [0.7 test record](preview-07.md) for Stash availability, reconnection, proxy selection, transport measurements and the two local app profiles. The [0.6 test record](preview-06.md) covers earlier upgrades and timings. The sections below document the 0.4 and 0.5 baselines and shared test harnesses.

This record covers the local Apple Silicon previews on 26–27 December 2026. The original measurements from `8bfb312` are retained below for context. The Outline runs used isolated synthetic inputs. Prior live protocol checks are identified separately.

## Reproduce

Use the [build instructions](../README.md#build) in a graphical macOS login session. Test programs write only to their own temporary directories, substitute random keys for the login Keychain and use a private pasteboard. Native controls run in an invisible AppKit window. The production app never accepts a test network endpoint.

```sh
BLOOD_NO_VERDICT_CACHE=1 just test
just test-rar
just test-timeouts
just test-volumes
just test-power
just test-sanitizers
just test-restarts 100
just endurance 12 0
just endurance-window 11 0
just preview
just bench
just package
```

`just test` uses local fixtures. `just test-rar` separately downloads small test archives from two pinned projects and verifies hashes before use. The sanitizer runs can reuse that cache. The build toolchain itself needs its pinned dependencies.

| Area | Evidence |
| --- | --- |
| Portable logic | 81 uncached Blood tests on macOS and Linux, including adaptive range decisions, mixed text, the overflow signal at 20,001 links, safe names, volume ordering, queue admission, [same-name roots and 20,000 nested files](../packages/moro/src/outline_tests.blood) |
| Plain paste | [Three launches of an AppKit test host](../tests/outline.py) with one private database and test key. ⌘V shows no Review and fetches no file body. Reopen, search by folder, verify hidden selections, remove, undo and start just one nested file. Verify the bytes and the collision suffix on a third launch. No private paste text or link keys in the journal or output |
| Failure and recovery | [Bookmark tests](../packages/desk/src/stash_checks.blood) exercise interrupted inspection, a canceled replacement, a late reply, renamed, missing and returning children, a removed public share and a rollback between inserting jobs and deleting bookmarks. The desktop test checks independent ⇧⌘V selection, Save for Later and an editable draft after SQLite refuses a write |
| Folder controls | [Journal checks](../packages/desk/src/journal_checks.blood) cover failed edits, a parent pause across relaunch, a separate manual pause, busy removal, a swapped partial left untouched, and a waiting archive protected during history cleanup |
| HTTP | [Loopback tests](../tests/transfer.py) for changed entities, ignored or malformed ranges, redirects, dropped connections, a previously written last byte, resumed filename, space checks, unrelated files and exchanged staging files |
| Public-share protocol | [Independent OpenSSL fixtures](../tests/mega.py) for key and attribute interoperability, integrity boundaries, tampered bytes, repeated short reads, quota responses, mixed metadata, folder selection and interruption |
| Shared quota | Simulate a MEGA API delay, complete a web download, restart with the saved deadline, then return HTTP 509 on the first storage request. Check the elapsed time for both delays. Confirm only one MEGA file retries until data arrives and check all three files byte for byte |
| Restart | Kill a subprocess after 777,777 bytes, reopen its queue without the original link, resume from byte 777,776, verify output and count one folder listing across both processes |
| Archive publication | [Force exit](../tests/archive_restart.py) before and after the output move and after a user moves the folder. Reopen twice. Never replace the unrelated directory. Avoid automatically extracting again if the original output disappeared after publication |
| Worker lifecycle | [Session tests](../tests/session.py) for pause, priority, retry, removal and quit, including a silent connection while a site challenge awaits an answer |
| Archive formats | [Generated and public fixtures](../tests/extract.py) for ZIP, encrypted split 7z, RAR3/5 and encrypted headers. [Multipart downloads](../tests/rar_session.py) cover three RAR4/5 sets split into three volumes each, out-of-order parts, collisions, missing or incorrect passwords, a correct answer on the first try, and SHA-256 checks of the contents |
| Desktop | A long paste, settings, selection, keyboard dispatch, pause and Finder-independent disk checks. [Full workflow](../tests/workflow.py) from ⇧⌘V through a synthetic Snahp form and image question, base64 link, encrypted folder metadata, filtered review, quota wait, file verification and automatic extraction. Check cancel versus skip on protected batches, then select parts across two imports, exclude duplicates from totals and handle matching or conflicting passwords |
| Bundle | [Unpack and check](../scripts/package.sh) the app, its signature, architecture, minimum OS, dependencies, notices and resources. Run the Stash workflow and archive extraction against the unpacked resources, including encrypted multipart RAR5 when cached |

RAR test inputs are from [rarfile v4.2](https://github.com/markokr/rarfile/tree/v4.2/test/files) and [Cmdr’s synthetic fixtures](https://github.com/getcmdr/cmdr/tree/13ac3658af3a01cfe14dbc2302c292b3a06c8b67/crates/cmdr-archive/test-fixtures/rar). No user archives or site credentials are needed.

## 0.5 unattended operation

These checks use native workers with isolated state. Network and clock changes are injected into the same handlers used by the desktop. No test puts the actual Mac to sleep, disconnects its network, changes the system clock or requests access to its notifications.

| Case | What the check establishes |
| --- | --- |
| Route lost or changed, sleep and wake | [Loopback interruption tests](../tests/soak_cases.py) check increasing resume offsets. They cover pausing or removing work during interruption and a swapped destination during an active write. The session suite also interrupts a protected-link check. |
| Provider limits | The [MEGA cases](../tests/mega.py) exercise metadata, storage and mixed replies. A time correction across a same-boot relaunch preserves the provider delay. Manual resume must honor that delay. An interrupted probe cannot release all waiting files. |
| Silent sockets | [Unresponsive loopback origins](../tests/network_timer.py) exercise the standard 45-second low-speed setting. The MEGA probe must recover without opening parallel ranges. HTTP retries must begin at zero, one byte and 1,081,355 bytes and save the correct contents. |
| Partial changed after a forced quit | [The HTTP test](../tests/web_restart.py) edits one byte without changing the length. The worker rejects the partial before a range request, resumes after restoration and retains the original when it cannot record a replacement or the announced replacement is too large for the disk. |
| Space or volume lost | [Temporary APFS images](../tests/volumes.py) exercise a real out-of-space write, preservation of a partial, a different volume at the same path and remount of the original. The journal suite separately forces SQLite to return `SQLITE_FULL`. |
| Crash during extraction | [The mixed test](../tests/restart_mixed.py) stops a worker twice per queue while HTTP, an encrypted share and a confined decoder overlap. The next process must respect an orphaned decoder’s lock and existing output names. |
| Full SQLite volume after the final rename | The [volume fixture](../tests/volumes.py) puts the queue on a separate 512 MiB APFS image. A trigger expands the history insert until a real filesystem write fails. The [test host](../packages/desk/src/volume_checks.blood) retries once while full, checks the publishing intent and completes the transaction on the same connection after space returns. The saved inode must stay the same with a single receipt and no extra transfer. |
| Full response on a nearly full disk | A 21 MiB web partial and its saved validator must survive a 20 MiB replacement when the volume cannot also keep a 16 MiB reserve. Freeing space permits a successful resume. The APFS check passed four consecutive runs on temporary volumes. |
| Idle sleep assertion | [The power check](../tests/power.py) inspects the actual test process’s macOS assertions through active work, waiting and shutdown. |
| Notification summaries | [Portable tests](../packages/moro/src/alerts_tests.blood) cover batching, failure priority and clearing a resolved password reminder. Native tests cover the preference and footer fallback. Delivery by Notification Center still needs a manual check. |

To exercise the same queue across two local builds, run `python3 -B tests/upgrade.py OLD_PROBE NEW_PROBE "$MORO_7Z"` with two release builds of `desk.rig.main`. This checks partial MEGA files, a shared provider deadline and extraction before, after and outside the committed destination. It leaves the user’s queue and Keychain alone.

`just endurance` runs [one disposable SQLite queue](../tests/endurance.py) on loopback. Each batch interrupts HTTP after 65,713 bytes, alternates a two-second MEGA API or storage wait, then verifies three saved files and the extracted ZIP contents. Every eleventh batch forces a quit after extraction while transfers are pending. The final gate checks the database, completed entries and output hashes. For a short run use `just endurance 12 0`.

The `just endurance-window` variant runs [the same checks](../packages/desk/src/endurance.blood) through a transparent AppKit window. Each batch enters Stash, waits for inspection and goes through Select All and Download Selected. The event loop also handles the provider countdown, retries and extraction. No clipboard access or interaction with the user's queue is required. `just endurance-window 11 0` includes one forced quit and immediate relaunch.

A separate adapter check substituted a private, in-process notification center in a temporary copy of [Activity.swift](../packages/desk/native/Activity.swift). It exercised individual and coalesced sleep, wake, mount and unmount messages. The test process released its actual idle-sleep assertion on sleep, could not reacquire it while sleeping, then acquired it after wake. Twenty more start and stop cycles delivered the expected signals. The Mac stayed awake and no system notification was posted.

The adaptive release worker completed 100 consecutive mixed recovery trials with two forced exits per trial. Each trial verified the output after restarting alongside a surviving decoder. Test queues created by both 0.3 and 0.4 also passed the [upgrade checks](../tests/upgrade.py) on this build. The window host also passed six batches with forced exits every second batch. These short runs increase the number of interruptions but cannot test elapsed time overnight.

Five development queues were stopped early on 27 December after 559 mixed batches, 1,677 jobs and 38 forced restarts. They covered several builds, including an AppKit run and a queue carried across worker updates. The longest interval from launch to the last verified batch was 5 h 55 min. At shutdown, a separate read-only check verified all five SQLite databases, the expected completed rows and filenames, every downloaded payload, all 559 ZIPs and their extracted contents. These are partial endurance results. The separate five-minute regression loop completed 72 cycles after two checks failed in the first cycle because the test copy lacked the extraction profile.

The separate native window on the frozen 0.5 build at `7e4dfbc` ran for 17 h 54 min 37 s. It completed 355 batches and verified 1,065 jobs in one process before its scheduled cutoff. The final database and file checks passed. The [paced test results](preview-06.md#paced-tests-with-the-native-window) list this baseline and the four 0.6 runs separately.

### Timing and open observations

A native smoke test once reported an import timeout under heavy load. Its five-second clock had started before testing settings, notifications and a 150,000-character paste. Injecting a 5.3-second delay before clicking reproduced the timeout. The [fixture](../packages/desk/src/click_checks.blood) now measures the import and resume from their own actions. Both checks passed twice with the setup delay and in the regular test suite.

During one AddressSanitizer run the protected-link conflict fixture saw an additional page request. The payload counts were correct. The extra request did not recur in 20 repetitions of the original case, 54 instrumented repetitions or another 144 with injected timing variations across both password cases. The fixture now reports the import number, challenge type, answer count and number of jobs on an unexpected challenge. Its cause is still open.

I repeated the [protected import workflow](../tests/workflow.py) on `4e0483c` with both the release and AddressSanitizer hosts. The fixture varied delays on the page, image, form response and folder listing across all 24 permutations of 0, 7, 67 and 241 ms. Each trial took two imports to complete a three-volume RAR5 set. One case reused the archive password. The other supplied conflicting passwords and required exactly one new archive prompt. All 96 trials passed, including the challenge counts, two-second simulated provider wait, original directory preservation and extracted file hashes. The earlier unexpected page request did not recur.

## Update from the 0.1 preview

A separate local run started the [MEGA restart and quota cases](../tests/mega.py) with the 0.1 test executable built from `8d4ad14`. The 0.2 executable built from `8bfb312` reopened those disposable databases. It resumed the interrupted transfer at the expected offset, verified the output bytes and honored the saved provider delay. The [archive checkpoints](../tests/archive_restart.py) also passed across the two builds before and after the output move and after a folder replacement. This exercise used temporary keys. It does not check the macOS prompt for an existing Keychain item after a signature change.

## 0.4 performance

Run `just bench-ranges` for JSON lines from the [release worker](../packages/desk/src/range_sample.blood). The [loopback origin](../tests/range_matrix.py) measures TCP reuse, simulates latency and independent or shared bottlenecks, checks that each byte is requested exactly once and compares the SHA-256 digest of the published file with independently generated plaintext. Elapsed time includes the ticket, first byte, ordered decryption and verification, file sync, quarantine and publication. Input generation, process startup, metadata discovery, and the final independent hash check fall outside the transfer timer. CPU and resident memory cover the worker process. These figures exclude the fixture and the desktop.

A 64 MiB sweep used 135 transfers across nine configurations and five network models. The follow-up below used the same 160 MiB encrypted input, randomized configuration order and three runs per cell. Values are median MiB/s. The request delay is added to each GET.

| Conditions | 4 × 4 MiB | 8 × 2 MiB | 8 × 4 MiB¹ | 8 × 8 MiB¹ |
| --- | ---: | ---: | ---: | ---: |
| 18 MiB/s per request, 35 ms | 59.37 | 100.65 | 110.89 | 104.44 |
| Shared 60 MiB/s cap, 35 ms | 56.51 | 57.87 | 58.14 | 56.62 |
| 24 MiB/s except first request at 6, 35 ms | 60.70 | 103.20 | 96.42 | 72.58 |
| 16 MiB/s per request, 75 MiB/s shared cap, 65 ms | 48.33 | 58.38 | 66.00 | 65.02 |

¹ These two experiments limited the adapter buffer to 2 MiB per stream. Backpressure and other allocations still matter. In the 65 ms case the median peak resident sizes were 22.6, 26.1, 41.7 and 60.2 MiB respectively. Eight 2 MiB requests keep the aggregate adapter capacity at 16 MiB while limiting the cost of a single slow response. [Policy tests](../packages/moro/src/ranges_tests.blood) cover the cutoffs. The [integration test](../tests/mega.py) holds all eight sockets open, exercises a resumed transfer that changes window size and checks a quota response behind a stalled head.

```sh
nix develop
just native
mkdir -p .work
blood build desk.sample.main --release -o .work/sample
python3 -Bu tests/range_matrix.py .work/sample --mib 160 --profiles wan lanes shared skew \
  --rounds 3 --plans 4x4 8x2 8x4/2048 8x8/2048
```

### Initial fixed-window policy

A second pass measured the one-file `auto` plan before adaptive switching. This table uses the default 64 MiB input, three repetitions per cell and the same bottleneck models as above. All rates are medians in MiB/s. The single GET has no per-range size limit.

| Bottleneck | Single GET | 2 × 4 MiB | 4 × 4 MiB | Auto (8 × 2 MiB) | 8 × 4 MiB¹ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent | 17.71 | 29.44 | 56.21 | 92.58 | 97.92 |
| Shared | 44.76 | 50.22 | 55.34 | 54.43 | 55.85 |
| Delayed with shared cap | 15.66 | 24.10 | 45.77 | 54.89 | 59.65 |
| One slow request | 5.97 | 29.32 | 47.23 | 82.25 | 65.50 |

The same executable also verified the automatic plan at 4, 15, 16, 32, 63, 64, 66 and 128 MiB on unpaced and cold per-connection fixtures. A short file can lose more to additional connections than it gains in parallel transfer. That earlier version fixed its policy at admission and reevaluated it on resume. The single-file results do not describe four concurrent files.

[Connection reuse](../tests/mega_reuse.py) was measured separately on 24 small encrypted files across two simulated routes with a shared origin for metadata and storage. Six paired trials in alternating order reduced connections from 24 to 4. With a 25 ms delay per new connection, median elapsed time fell from 1.063 s to 0.393 s. Without that delay, the medians were 0.234 s and 0.237 s. The suite also forces the origin to drop a connection.

### Adapting to response delays

The first storage response can arrive quickly even when every subsequent request on that connection takes much longer. The [range tests](../packages/moro/src/ranges_tests.blood) exercise the cost comparison, two-response rule, expiry, server identity, network route, and the requirement for fresh evidence on each file. A [completed request](../packages/desk/native/curl.c) supplies timing to the Blood policy. Receive buffering and waiting for earlier ranges can affect body times. The policy estimates delivered throughput and does not measure a server’s available bandwidth directly.

The [fixture](../tests/mega.py) checks shortened, corrupted and quota-denied suffixes. A forced quit 777,777 bytes into the suffix retains the contiguous prefix. The next process requests a new ticket, resumes on a 16-byte boundary and verifies the whole file. `just bench-batch` also forces a nonzero resume, delays consecutive responses in each of eight positions, and checks that every byte in the retry belongs to exactly one interval. The last two cases finish with 2 MiB plus one byte and with a single byte respectively.

On the 128 MiB loopback file, delaying the start of each response made the fixed window slower than a single GET. Each socket delivered 64 MiB/s once its response began. Medians use two runs of each plan, including the first response and final sync.

| Delay before data | One GET | Fixed 8 × 2 MiB | Adaptive | Adaptive requests |
| --- | ---: | ---: | ---: | ---: |
| 104 ms on a new socket, 740 ms on reuse | 59.71 MiB/s | 22.31 MiB/s | 39.23 MiB/s | 18 |
| 930 ms every time | 43.21 MiB/s | 14.70 MiB/s | 27.94 MiB/s | 10 |

The fixed window used 64 requests in both cases. With response delays set to 35–65 ms, the adaptive plan kept all 32 requests on the earlier 64 MiB fixtures. It delivered medians of 91.82 MiB/s with independent rates, 53.90 with the shared cap, 54.96 with the delayed shared cap and 82.75 with a single slow request across three trials each.

The same 104/740 ms model on a **1,400,000,037-byte file** gave the following two-run results in forward then reverse order. A file-backed generator kept memory use in the fixture down. All six outputs passed the integrity check and SHA-256 comparison, including the last partial block. The origin logged complete coverage with no overlap in every trial.

| Plan | Median time | Median MiB/s | Requests | Median peak RSS, MiB |
| --- | ---: | ---: | ---: | ---: |
| Single GET | 20.99 s | 63.61 | 1 | 11.25 |
| Fixed 8 × 2 MiB | 64.94 s | 20.56 | 668 | 24.25 |
| Adaptive | 22.13 s | 60.33 | 18 | 25.60 |

The delay before switching matters less as file size increases. These are controlled results. The [live comparison](#live-mega-measurements) used a smaller public file on a real connection.

An early prototype reused a good outcome for a full minute without checking the next file. On a synthetic 30 MiB/s per-connection link, the initial delay fell from 740 ms on file one to 15 ms for files two through four. Four serial 64 MiB downloads took 10.37 and 10.41 seconds with that prototype. Independently measuring every file took 5.03 and 5.06 seconds. **Moro now checks each file** before using the earlier result.

Four more paired trials per condition alternated the order of the two adaptive workers. Each completed a queue of four files of 64 MiB plus zero to three bytes, one active file at a time. Both workers adapted during each transfer. The second could also recheck a previous success on the same origin. The table shows median queue time and total request counts.

| Delays | Fresh measurement per file | Recheck after success | Requests, fresh / recheck |
| --- | ---: | ---: | ---: |
| 104 ms on a new socket, 740 ms on reuse | 10.56 s | 8.48 s | 56 / 24 |
| 930 ms every time | 14.30 s | 12.22 s | 40 / 16 |
| 740 ms, then 15 ms from file two | 5.07 s | 5.16 s | 109 / 109 |

Rechecking costs a little time when the server recovers. It avoided repeating the first file’s decision on all three subsequent files. The [batch fixture](../tests/batch.py) also verifies that a route change discards the previous decision and the two routes use disjoint connections.

A private AppKit run exercised the real one-minute lifetime in a single process. Seven batches paired a 64 MiB share with a dropped web connection and a ZIP. With 620 ms before each storage response, the first share used ten requests. The second started 27.1 seconds after the first completed and used two. The third started 65.5 seconds after the first completed and used ten again. This shows that a successful recheck did not extend the original observation. The next four batches exercised an immediate response, HTTP 509 with a two-second delay, a new two-request transfer, and a 250 ms interruption after the first 256 KiB. Moro waited 2.45 seconds after the quota response. The stalled transfer fell back to the full window before switching later. All 21 jobs, extracted files and the database passed verification.

An earlier run on a busy machine used ten requests for the second file at 27.3 seconds. A diagnostic replay and the release run above both used two. The original observation has no per-read timings, so it remains unclear which condition prevented the shortcut. Each request still covered a distinct interval.

### Socket scheduling

On the same 96 MiB input, each trial ran the preceding worker (`cba6da3`) and the [socket-driven worker](../packages/desk/native/curl.c) (`25392a2`) back to back. The starting order alternated. The medians below use six runs of each version per condition. The interrupt count comes from the process lifetime, including startup. Transfer time uses the same boundaries as above.

| Bottleneck | Previous MiB/s | Socket MiB/s | Previous wakeups | Socket wakeups |
| --- | ---: | ---: | ---: | ---: |
| Shared | 55.82 | 55.83 | 12,390 | 1,930 |
| Independent | 92.64 | 92.80 | 10,828 | 1,922 |
| Delayed with shared cap | 57.05 | 56.44 | 12,103 | 1,929 |
| One slow request | 91.43 | 91.70 | 9,540 | 1,931 |
| Cold connections | 67.84 | 67.92 | 10,879 | 1,956 |
| Unpaced loopback | 776.94 | 741.12 | 576 | 305 |

The change reduced wakeups at comparable transfer rates on paced connections. It cost about 5% on uncapped loopback. CPU time varied in both directions. The counter alone does not establish a battery saving. A separate local TLS experiment with a temporary test CA also showed fewer wakeups on the shared-cap fixture (12,147 to 1,916 at 56.32 and 56.84 MiB/s). That experiment used an isolated build. The shipped app has no test trust override.

To repeat the regular comparison, keep a separate release build of `desk.sample.main` from the baseline revision. After `just bench-ranges` builds the current worker and meter, run the following in the current checkout.

```sh
python3 -Bu tests/range_matrix.py .work/sample --meter .work/usage \
  --baseline /path/to/previous-sample --mib 96 --plans auto \
  --profiles local lanes shared skew wan cold-lanes --rounds 6
```

The `--baseline` option only accepts synthetic input. A timeout or interrupt stops the meter and its worker together. The test removes the disposable output after the worker stops.

### Queue selection

[The scheduler](../packages/moro/src/dispatch.blood) counts busy hosts before evaluating the queue. [The desktop](../packages/desk/src/queue.blood) passes each eligible row directly to the selector and gets back its original index. This avoids allocating a candidate array and a second index array proportional to the backlog. The [tests](../packages/moro/src/dispatch_tests.blood) include busy hosts near the end of the list, delayed rows, host caps, priorities and stable ties.

In a local comparison, 50,000 generated queue states produced the same decisions as the preceding selector. With 20,000 rows on the same host, selecting the first available job took 146 µs before and 59 µs after. With one of two host slots occupied, the times were 208 µs and 149 µs. Those are medians of three interleaved runs of 200 calls per implementation with a short hostname. Long-hostname cases also improved. The end-to-end times for saving 3,000 small files varied in both directions. `just bench` reports the cost of the empty-host selection on three queue sizes.

### Folders and small files

Run `just bench-batch` to exercise the normal queue and transfer workers. The [small-file test](../tests/backlog.py) downloads 3,000 distinct 32-byte HTTP files, each requested once. It checks all the bytes, the finished records, removal of each sealed link and SQLite integrity. A run with four workers took 4.50 s with 24.6 MiB peak resident memory. These numbers include creating the queue and publishing the files. There is no window in this test.

The [folder test](../tests/batch.py) uses four independently encrypted files of 64 MiB with uneven final blocks. It rotates the per-host limit through four positions in each of four rounds with the global file limit set to four. It checks all 128 outputs and the byte ranges at the origin. The table shows medians across the four runs per configuration. Rates cover the batch from process launch to exit, including the temporary queue and file sync. Memory is the resident peak for that worker process.

| Files per host | 60 MiB/s shared | CPU seconds | Peak MiB | 18 MiB/s per request | CPU seconds | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 54.5 MiB/s | 0.59 | 30.2 | 93.0 MiB/s | 0.44 | 30.3 |
| 2 | 58.0 MiB/s | 0.51 | 49.7 | 112.6 MiB/s | 0.46 | 49.7 |
| 3 | 56.3 MiB/s | 0.70 | 36.0 | 88.7 MiB/s | 0.56 | 47.7 |
| 4 | 58.8 MiB/s | 0.60 | 36.7 | 116.8 MiB/s | 0.60 | 35.3 |

Two per host remains the default. Four was a little faster here with higher CPU time and lower peak resident memory. Three could leave the last file working alone on a window chosen while other files were still active. Different file sizes, host limits and connection delays change this tradeoff.

### Redrawing large folders

With 20,000 nested files, the native test recycled 13 cells. Completing files in queue order cost 9.85 ms per redraw before consecutive rows reused their parent path, and 6.12 ms afterward. Corresponding p95 figures were 11.34 ms and 7.82 ms. Under name sort and search the medians were 9.71 ms and 6.78 ms. Each figure is the median of four interleaved release runs with 40 synthetic completions per order and size, excluding the window server.

### Progress while a file is running

Moro can update a visible file or folder in place. [The control test](../packages/desk/src/click_checks.blood) starts with an unknown length, switches to a percentage, changes speed and resets the byte count. It checks the fill width, status, accessibility label, tooltip and the identity of the Pause control. A file three quarters complete must also update both of its parent folders.

The release preview from `7176b39` and the optimized build ran in alternating order eight times each. All 22 corresponding previews rendered identically with the same display profile, including the two appearances. Each entry below is the median across those runs. Progress measurements include updating the window and asking AppKit to display its contents. The 20,000-file case makes 50 updates with the branch open and 50 with it closed.

| AppKit work | Rebuild row | Update progress in place |
| --- | ---: | ---: |
| 10,000 files, name search, typical update | 882 µs | 20 µs |
| 20,000 nested files, typical update | 1,218 µs | 26 µs |
| 20,000 nested files, p95 update | 4,252 µs | 35 µs |
| 60 scroll updates | 313 ms | 304 ms |
| 20,000 files, completion in queue order | 4.76 ms | 4.67 ms |
| 20,000 files, completion with name search | 4.97 ms | 5.25 ms |
| Whole preview process, CPU seconds | 2.99 | 2.57 |

Only progress benefits consistently. Completion still changes the outline, and the p95 completion time increased from 5.82 to 6.41 ms in queue order and 5.81 to 6.47 ms with a name search. The whole preview includes drawing settings, Stash and review sheets and saving their PNGs. The window server is outside the process counters.

The 20,000-file render also passed under AddressSanitizer. One slow capture initially advanced the example speed graph by one second. The [preview fixture](../packages/desk/src/example.blood) now keeps the illustrative history fixed. With a 2.5-second delay before the compact window, all 22 sanitized previews matched the release images pixel for pixel. The app still samples real transfers every second.

### Live MEGA measurements

The optional live path accepts one authorized share on standard input and requires the exact byte count of a unique file within it. Each plan spends that many provider bytes, including a single-stream plan. A failed transfer stops the run. Never put a share in arguments or shell history. Keep links, source metadata, private captures and individual sample outputs out of the repository.

On 26 December 2026 a single live pass with a 128,448,094-byte public SDK fixture produced 26.30, 47.26, 54.51 and 7.60 MiB/s in order for 4 × 4 MiB, one GET, 8 × 2 MiB and 2 × 4 MiB. All four outputs matched. The first-byte times ranged from 195 to 796 ms. Changing server, connection conditions or test order may dominate an individual run. The first attempt to compare with JDownloader returned a provider quota response before any payload arrived. Neither that wait nor a transfer that never started counts as a speed measurement.

A later paired run compared the same 128,448,094-byte file on this Mac with the isolated JDownloader worker described below. Each side ran one file at a time. JDownloader used one chunk. The order was JDownloader, Moro single GET, Moro fixed window, then the reverse. All six SHA-256 digests matched. Each process started fresh. The observer sampled the output file about every 15 ms and process counters every 25 ms. Rates run from the first observed nonempty output to final sync and omit the bytes already present at the first observation. These times exclude application startup, metadata discovery, ticket retrieval and the wait for the first output. They differ from the end-to-end loopback measurements.

| Worker | First pass MiB/s | Reverse pass MiB/s | CPU seconds, in order | Peak physical footprint, MiB |
| --- | ---: | ---: | ---: | ---: |
| JDownloader 50639 | 33.64 | 59.80 | 1.88, 2.33 | 258.9, 286.8 |
| Moro single GET | 61.57 | 57.36 | 0.76, 0.74 | 7.8, 7.8 |
| Moro fixed 8 × 2 MiB | 13.30 | 15.03 | 0.84, 0.73 | 24.8, 24.7 |

On one reused connection, three subsequent responses took 928–940 ms each to start. Two of those delivered 2 MiB in another 53–71 ms. The fixed plan made 62 storage requests. Basing the choice on the first request alone missed the problem in another trial. The first request began responding in 104 ms, while subsequent requests frequently needed over 700 ms. That prototype managed 16.98 MiB/s.

The [adaptive policy](../packages/moro/src/ranges.blood) switched during the transfer. It used 17 ranges of 2 MiB and one 92,796,510-byte suffix. Those requests totaled exactly the file size. The observed rate reached **37.77 MiB/s** from first output to sync, with 4.097 seconds from the ticket request through publication. The suffix alone delivered **71.90 MiB/s** after its first byte. Both prototypes passed the integrity check and produced the same SHA-256 digest. These last two runs recorded per-response timings in a disposable build. Neither used an earlier file to select one request at the start.

A single GET won on this sample. Parallel ranges still benefit connections with independent throughput limits. The two paired runs and one adaptive run have too little data to rank overall speed, CPU or energy across the two applications. The disposable Java runtime and test profile were removed after the comparison.

## Same Mac comparison

The optional paired tests expect the macOS JDownloader installation layout with its bundled Java runtime. They copy program files into a fresh temporary directory for each session. [The harness](../tests/worker_bench.py) starts a separate headless JVM with a private home, one file, one chunk per file, clipboard monitoring off, no saved account and a new queue. [The sandbox](../tests/worker.sb) confines writes to the copy and restricts TCP connections to the test origin. The installed application and its live profile stay closed.

```sh
nix develop
just bench-workers /Applications/JDownloader2.app
just bench-idle /Applications/JDownloader2.app
just bench-window
```

Omit the peer path to measure Moro alone. The tests take a few minutes. The [sampler](../tests/usage.c) reads [macOS per-process counters](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/resource.h#L358-L405). Neither the parent test process nor the loopback origin is counted. Energy readings are estimates for one process. CPU scheduling, other work and the measurement window affect them. They cannot establish a battery-life advantage.

### One active file

Each session transfers five different filenames with the same 160 MiB contents over HTTP at a 64 MiB/s cap. Moro and JDownloader 50639 alternate in the order Moro, JDownloader, JDownloader, Moro. The sampler runs every 25 ms. Each timer starts when the server begins pacing the body. It ends on observation of the final file and a file sync. Verification then checks SHA-256 for every file. The data below exclude startup, queue setup and the 200 ms delay before each response body.

All 60 files across three complete sequences passed verification. Each row shows medians. First files are reported separately because the JVM was still warming up. File two was the warmup, and files three through five were counted as steady transfers.

| Worker and position | Files | MiB/s | CPU seconds | Peak physical footprint | Interrupt wakeups | Estimated joules |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Moro, first | 6 | 63.56 | 0.129 | 4.5 MiB | 324 | 0.164 |
| JDownloader, first | 6 | 63.45 | 1.450 | 218.7 MiB | 94.5 | 4.193 |
| Moro, steady | 18 | 63.59 | 0.166 | 4.8 MiB | 331.5 | 0.112 |
| JDownloader, steady | 18 | 63.55 | 0.180 | 229.4 MiB | 72 | 0.097 |

Both workers approached the cap. The memory difference was consistent across the three sequences. JDownloader also woke fewer times in this single-stream test. Background work on the Mac was especially heavy during the second sequence. The steady CPU and energy rankings each reversed between runs. This test measures ordinary HTTP in a worker process. It cannot establish a winner for sustained MEGA transfers or whole-app battery use.

### Idle processes

The separate idle check takes three 30-second samples after 90 seconds of initialization. Moro runs the real event loop and system observers with one invisible window. JDownloader runs headlessly. Both use an empty temporary queue. A minimized or visible Java window can behave differently.

| Process | Peak physical footprint | CPU as a share of one core | Interrupt wakeups per 30 s |
| --- | ---: | ---: | ---: |
| Moro | 27.6 MiB | 0.006% | 12 |
| JDownloader | 188.1 MiB | 0.015% | 198 |

These are medians. CPU time and estimated power were close to zero in both cases. The clearest difference was memory use.

### AppKit handoff

The [native queue test](../tests/window_bench.py) sends 64 files of 128 KiB serially through a private, transparent AppKit window. It verifies every file. Its optional second pass measures the five larger paced transfers. The native timings include application work omitted by the worker-only comparison.

The loopback comparison ran three release builds in all six orders. All 1,152 outputs matched the expected contents. The table shows medians across six runs per build. The last column is the median of each run’s 95th percentile between requests.

| Change | Launch to exit | First to last GET | Typical interval | p95 interval |
| --- | ---: | ---: | ---: | ---: |
| 65 ms polling while active | 7.017 s | 6.594 s | 110.26 ms | 116.53 ms |
| Also wake on completion | 2.611 s | 2.257 s | 37.67 ms | 40.99 ms |
| Also keep controls with each job | 0.912 s | 0.570 s | 8.35 ms | 10.95 ms |

The event loop still checks for progress at 65 ms while transfers run. A worker can now wake it when a transfer ends. Reordering the queue also costs less because the controls for a visible file move with that file. These gains matter most when moving between many short jobs. They say little about the rate of one large transfer over the internet.

### Active window

An additional comparison used `just bench-window` with the same baseline as the [progress test](#progress-while-a-file-is-running). Four sessions per version ran in balanced order with 64 small files and five 160 MiB files each. All 552 saves passed their content checks. The table covers the last three large files in each session. Values are medians across 12 measurements per version. The process includes AppKit and the queue, and excludes the loopback origin and window server.

| Window | MiB/s | CPU seconds per file | Billion instructions | Interrupt wakeups | Peak physical footprint | Estimated joules |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rebuild row | 63.56 | 0.403 | 1.137 | 397.5 | 32.4 MiB | 0.241 |
| Update in place | 63.53 | 0.317 | 0.647 | 394 | 32.2 MiB | 0.128 |

The median elapsed time between the first and last GET for 64 small files was 0.575 s before and 0.577 s after. An earlier prototype comparison under varying system load showed a similar instruction reduction and a larger drop in CPU time (41%). The final comparison measured 21% less CPU time. The estimated energy difference remains specific to these runs.

## 0.3 transfer comparison

Run `python3 -B tests/mega_time.py .work/probe PATH_TO_PREVIOUS_PROBE` after building the release worker. The second binary is optional. This comparison used the 0.2 worker and the 0.3 range implementation. Each row uses the same encrypted fixture for both workers and excludes a warmup. The harness verifies continuous range coverage and the saved file hash.

| Local fixture | Previous median | Range median | Previous / range peak RSS |
| --- | ---: | ---: | ---: |
| 32 MiB at 16 MiB/s per connection, 3 runs | 15.6 MiB/s | 56.4 MiB/s | 11.6 / 24.2 MiB |
| 128 MiB unpaced, 5 runs | 833.4 MiB/s | 824.5 MiB/s | 12.3 / 28.2 MiB |
| 8 MiB unpaced, 5 runs | 212.1 MiB/s | 230.6 MiB/s | 12.4 / 12.2 MiB |

The 3.6× gain was measured with an independent bottleneck per connection. A shared bandwidth limit, latency, throttling or a slow range can change the result.

### Live MEGA sample, 26 December 2026

The public SDK listing returned 1,615 items in 529 ms. In one sequential pair the same 17,337,076-byte file took 2.031 s with one GET (8.54 MB/s), then 1.332 s with four concurrent ranges (13.02 MB/s). Both transfers passed integrity verification and the temporary files were discarded. Times include acquiring a storage ticket, transfer, verification and file sync. They exclude the folder listing.

This development probe compared both algorithms in one executable before the final change to how the worker checks for quota replies on other streams. The 1.52× ratio is a single short-file observation. Startup cost, caching and test order can affect it. Sustained throughput and a comparison with another client remain open.

For a useful live comparison, use the same authorized file on the same connection, one file active in each client, one client at a time. Compare elapsed time through verification as well as sustained aggregate rates.

[Range tests](../tests/mega.py) require overlapping requests and exercise uneven tails, corrupted data, early EOF on the first and later ranges, resumed coverage, and a quota response behind a stalled head. [Native checks](../packages/desk/src/outline_checks.blood) cover redirect, focus without disclosure, partial and failed imports, dismissal, expiry, and expanding and collapsing the graph.

## 0.2 measurements

| Workload | Observed |
| --- | ---: |
| 10,000 bookmarks, seal and commit / load / move half | 94 / 4 / 86 ms |
| 20,000 bookmarks, seal and commit / load / move half | 182 / 9 / 170 ms |
| 10,000 synthetic MEGA jobs, seal and commit / load | 100 / 10 ms |
| Pause all / resume all at 10,000 jobs | 84 / 75 ms |
| Clear 5,000 completed jobs from history | 29 ms |
| 10,000 jobs, initial list layout | 21 ms, 13 reusable cells |
| Search and name sort, visible transfer update, median / p95 | 1.19 / 2.55 ms |
| Same list, one row completing, median / p95 | 1.72 / 5.01 ms |
| 20,000 jobs in 200 subfolders, initial layout | 27 ms, 13 reusable cells |
| Same tree, progress with root open then closed, median / p95 | 1.95 / 5.51 ms |
| 128 MiB simulated MEGA transfer, median | 845.0 MiB/s |
| 8 and 128 MiB simulated MEGA transfers, maximum worker RSS | 12.4 MiB |
| 128 MiB direct HTTP, median | 1,038.4 MiB/s |
| Same endpoint and payload, system curl, median | 700.6 MiB/s |

[Queue timing](../packages/desk/src/measure.blood) includes actual SQLite operations with a temporary key. Stash timing starts with prepared share metadata and excludes the host request. Moving half includes opening the sealed references, sealing the jobs and committing both tables. Loading reads rows from an open database.

[UI samples](../packages/desk/src/example.blood) use synthetic rows and offscreen AppKit redraws. The 100 progress updates and 60 completion updates time the UI pass only. The 20,000-file sample checks the byte total on every update and collapses the root halfway through. Measurements exclude network, database work, the window server and physical display latency.

[HTTP measurements](../tests/throughput.py) alternate the order of curl and Moro after warm-up. [MEGA measurements](../tests/mega_time.py) prepare independent encrypted fixtures before starting the timer. Both report five complete loopback saves including process startup and disk sync, followed by a separate hash check. The memory measurement belongs to a single transfer process. The origin, fixture generation and desktop are separate. Loopback throughput is sensitive to buffering, disk cache, process startup and scheduling. It cannot predict internet throughput or establish a general advantage over curl.

## Live coverage and release limits

During the earlier 0.1 preview, the [public SDK integration dataset](https://github.com/meganz/sdk/blob/v10.23.0/tests/integration/SdkTest_test.cpp#L12214-L12233) supplied a real-world compatibility check. A development transfer listed 1,615 files, downloaded a 638,933-byte sample, verified the provider integrity tag and discarded the sample. The later signed app independently verified the same listing through its metadata diagnostic in 1.11 seconds. No production quota was intentionally exhausted. The [SDK’s handling of transfer waits](https://github.com/meganz/sdk/blob/v10.23.0/src/transfer.cpp#L512-L540) informed the retry policy.

Live protected posts, personal Keychain prompts, VoiceOver with a screen reader, physically unplugging a drive, real sleep or network changes, notification delivery, other macOS releases and a full 24 hours on a single build remain outside the automated evidence. Blood is [early pre-alpha](https://github.com/anomalyco/blood/tree/v0.0.25#readme). This app relies on macOS TLS and cryptographic primitives. Tests and instrumentation cannot certify memory safety or substitute for an independent security review.

For first use, try a small authorized file in a new folder. Check a representative encrypted multipart collection, restart partway through and verify the saved and extracted contents before retiring another downloader. Public distribution also needs a project licensing decision, a redistribution review for the decoder, signing and notarization.
