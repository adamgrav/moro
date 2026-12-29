# Moro 0.6 preview

This is a local Apple silicon preview from 28 December 2026. **Try the Stash workflow first.** Paste a folder with ⌘V, give it a name in **Organize Import**, then download one file. Clear the completed row and refresh the share. The bookmark should remain, the file should be marked as downloaded before and **Download New Files** should skip it. The [guide](../README.md#keep-a-bookmark-and-download-only-whats-new) explains the difference between clearing a row and forgetting history.

## Native views

The AppKit preview renders the actual controls with synthetic data. Screen captures illustrate states. They do not measure throughput. The import review is also available [with a nested selection](review.png) and [with split archives](parts.png).

| Workflow | Light | Dark |
| --- | --- | --- |
| Keep a bookmark and check new files | [Light](stash-light.png) | [Dark](stash-dark.png) |
| Pin, rename or assign a collection | [Light](organize-light.png) | [Dark](organize-dark.png) |
| Select the new files after refresh | [Light](new-light.png) | [Dark](new-dark.png) |
| Follow the queue | [Light](light.png) | [Dark](dark.png) |
| Move or pause a selection | [Light](bulk-light.png) | [Dark](bulk-dark.png) |
| Set a limit or a daily window | [Light](transfers-light.png) | [Dark](transfers-dark.png) |
| Decide whether to add the other volumes | [Light](check-parts-light.png) | [Dark](check-parts-dark.png) |
| Find a missing volume | [Light](missing-light.png) | [Dark](missing-dark.png) |
| Follow the decoder | [Light](unpacking-light.png) | [Dark](unpacking-dark.png) |
| Choose extraction options | [Light](extraction-light.png) | [Dark](extraction-dark.png) |
| Run with the window closed | [Light](settings-light.png) | [Dark](settings-dark.png) |
| Inspect the last minute of activity | [Light](speed-light.png) | [Dark](speed-dark.png) |
| Read the import confirmation | [Light](import-light.png) | [Dark](import-dark.png) |
| Review a network interruption | [Light](queue-wait-light.png) | [Dark](queue-wait-dark.png) |

## Upgrade and recovery

The 0.5 comparison uses the previous local release and disposable queues. No test reads a personal database or the login Keychain.

- [Native upgrade](../tests/outline.py). The 0.5 host pasted a folder, a direct link and an invalid share. With the test key and saved rows intact, the 0.6 host reopened the bookmark, preserved non-default transfer settings, organized the import and started a single selected file. The original file at the destination stayed untouched. In a second run, 0.5 completed the file before the upgrade and 0.6 backfilled its receipt. New opt-ins stayed off. Each launch checks for unexpected transfers and for exposed link keys in the output or database.
- [Worker upgrade](../tests/upgrade.py). The new worker resumed a partial file and the saved provider wait. It recovered extraction on either side of the final rename and recognized a changed destination.
- [Crash recovery](../tests/restart_mixed.py). A release worker completed 100 consecutive mixed queue trials with two forced terminations each. The fixture keeps a decoder alive after its parent exits, checks the lock and verifies the final bytes.
- [Archive cleanup](../tests/recycle.py). All 21 scenarios use a simulated Trash service. The real decoder processes a multipart set. Coverage includes an unrelated trailing volume, same-size input and output replacements, revocation during the first move, a rejected journal update, missing receipts, restoration under a new name and a crash between moves. Cleanup is off by default. A failure during a move can leave some members in Trash.
- [Archive answers](../tests/passwords.py). Correct, incorrect, unneeded and canceled answers, relaunch and explicit forgetting are exercised with temporary keys. Remembered answers apply only to matching archive sets. Snahp answers are separate.
- [Native controls](../packages/desk/src/click_checks.blood). The isolated window exercises keyboard, selection, queue moves, menu bar behavior and delivery while hidden. The [Snahp workflow](../tests/workflow.py) reaches a verified output through a challenge, selection, simulated MEGA wait and ZIP or encrypted multipart RAR5. The RAR cases also cover separate imports and an existing destination.
- The [portable core](../packages/moro) now passes 118 uncached tests in developer, release, AddressSanitizer and UndefinedBehaviorSanitizer configurations on Apple silicon and x86-64 Linux. The cross-platform run used `7281f5a`. Its core sources match this build. The Mac suite also checked native work with ThreadSanitizer. The [disk tests](../tests/volumes.py) exercised full APFS volumes, replacement by an identically named volume and cross-volume extraction recovery.
- [Stash recovery](../tests/workflow.py). Seven native workflows use a three-volume RAR5 fixture. They cover a saved or in-flight first volume, a failed previous lookup, interrupted metadata for either part, a second failure, and a complete outage. The retry cases reopen Stash in a fresh process. Selecting one part then offers both siblings. The test checks the persisted count, one ticket and one data request per volume, and every extracted byte. [Journal tests](../packages/desk/src/repeated_checks.blood) hold one part for Undo and compare restoring it before and after the next retry.

## Performance

The original performance tests below used generated data and release builds on Blood 0.0.23. See [the upgrade comparison](#blood-0025) for the current package. The transfer tables report MiB/s. A MiB is 1,048,576 bytes. The GUI displays decimal units for ordinary file rates.

### Stash

The [Stash benchmark](../packages/desk/src/catalog_bench.blood) refreshes membership, filters, ordering and the outline in memory without SQLite, network traffic or drawing. The nested case includes multipart sets and 100 files per import. Each case ran 15 times after a warmup with 20,000 files and 10% of imports pinned.

| Case | Median | p95 |
| --- | ---: | ---: |
| Direct files | 1.41 ms | 1.59 ms |
| Direct files with a search | 1.70 ms | 2.01 ms |
| Nested imports | 2.53 ms | 2.67 ms |
| Nested imports with a search | 2.38 ms | 2.48 ms |

A separate four-round comparison between two 0.6 implementations used seven samples per case. Splitting out the pinned imports before sorting and avoiding unnecessary path splits reduced the median for direct files from 4.80 to 1.40 ms and for nested imports from 4.79 to 3.31 ms at 10% pinned. All 18 cases were faster in that comparison. These figures compare implementations on the same fixtures. Timing a real host listing a folder would include network and service delays.

### Redrawing a completed download

**Name** order already sorts the visible files by their case-folded titles, comparing digit runs numerically. A folder containing only these files can reuse that order. A folder containing subfolders still has to interleave their names, and a multipart group orders its volumes numerically. The [outline](../packages/moro/src/outline.blood) takes the shortcut only when its caller supplies that guarantee. Queue order, Stash and Review still order their children independently.

For each size and sort, two isolated release processes alternated which rendered first on each update. The test measured an offscreen AppKit completion, including the native view update, at 890 × 568 points. Six pairs of 40 frames gave 240 matched observations per case. The baseline was 0.6 before this change. The percentage is the median of the per-frame changes, so it can differ from comparing the two medians.

| Downloads | Before | After | Paired time change | Paired instruction change |
| --- | ---: | ---: | ---: | ---: |
| 20,000, name and search | 9.16 ms | 7.65 ms | −17.2% | −22.3% |
| 20,000, queue order | 8.16 ms | 7.83 ms | −3.3% | −2.2% |
| 5,000, name and search | 3.74 ms | 3.51 ms | −6.7% | −10.7% |
| 200, name and search | 2.76 ms | 2.77 ms | +0.6% | −0.7% |

In a separate comparison between 0.5 and 0.6 before this change, the larger 0.6 outline used about 1.5–1.8% more instructions to redraw 20,000 jobs. Other processes were active on this Mac, so small wall-time differences are inconclusive. The [folder tests](../packages/moro/src/outline_tests.blood) check mixed parents, matching names and archive part order. A separate generated comparison matched all visible rows in 25 trees, including collapsed folders.

The optimization saved 14.7% in a second 20,000-job Name comparison under lighter load. A separate direct comparison of 0.5 with `6bc3695` measured a **5.2% reduction in Name redraw time** and 21.0% fewer instructions. Queue order was effectively unchanged, with 1.3% longer wall time and 0.4% fewer instructions. Queue order never takes the shortcut. Each of these comparisons used its own alternating pairs.

### Reusing native controls

The first 0.6 builds kept visible rows alive but replaced their child controls during a redraw. With the number of jobs held constant, switching between Downloads and Stash produced steadily increasing counts of AppKit observation objects. Reusing the labels and buttons helped. Recreating their parent containers still caused growth.

In `670e961`, each row or pane [keeps its own reusable controls](../packages/desk/src/control_pool.blood). The number of controls of a given kind is bounded by the most that parent has displayed at once. Each layout box owns its own children. No editable field enters the pool. The [native check](../packages/desk/src/click_checks.blood) clears and reuses a nested set across an autorelease boundary, then checks the label, image, tooltip, accessibility name, checkbox state and delivered command. All 30 reference screenshots in the two appearances matched byte for byte.

I ran each case three times per revision in fresh AppKit processes, reversing the build order for the middle run. The window fixture updates 1,000 times and drains an autorelease pool after each update. This table gives the median change in the window process’s physical footprint from update 100 to update 1,000. Only the last row grows the queue.

| Changes between frames | Before reuse (`49320e5`) | With reuse (`670e961`) |
| --- | ---: | ---: |
| Switch between Downloads and Stash | +39.11 MiB | +0.70 MiB |
| Switch one job between active and complete | +22.39 MiB | +0.50 MiB |
| Replace every visible filename | +26.08 MiB | −0.12 MiB |
| Refresh the speed display | +4.61 MiB | +0.20 MiB |
| Update the busy message | +2.09 MiB | +0.08 MiB |
| Repeat an unchanged view | +0.02 MiB | +0.02 MiB |
| Append one completed job each time | +10.97 MiB | +1.33 MiB |

The tab case gained a median of 891,889 live allocator blocks before reuse and 19 after. The physical footprint also includes framework caches. Small changes in either direction can reflect allocation timing.

I also repeated the previous native redraw comparison with `670e961`. Each row below covers six pairs of processes and 40 updates per pair for the specified list size and order. The order alternated between versions on each update and between process pairs. Each percentage is the median of matched frame changes. Negative values mean less work or elapsed time.

| Compared with | Jobs and order | Wall time | Main thread CPU time | Process instructions |
| --- | --- | ---: | ---: | ---: |
| 0.5.0 | 20,000 by name | −24.9% | −25.1% | −31.5% |
| 0.5.0 | 20,000 in queue order | −14.2% | −14.1% | −12.2% |
| 0.5.0 | 200 by name | −36.6% | −37.5% | −31.6% |
| 0.5.0 | 200 in queue order | −35.1% | −36.3% | −30.7% |
| `49320e5` | 20,000 by name | −17.4% | −17.3% | −13.3% |
| `49320e5` | 20,000 in queue order | −14.8% | −15.0% | −12.0% |
| `49320e5` | 200 by name | −35.3% | −36.5% | −31.2% |
| `49320e5` | 200 in queue order | −38.1% | −38.3% | −30.7% |

The Mac had other work in progress. For example, the median time per frame in the 20,000-job Name comparison with 0.5 ranged from roughly 6 to 15 ms for the new version across the six processes. Every tested size and order, including 5,000 and 10,000 jobs, used fewer instructions and less time in the paired medians. These figures cover the native redraw path, excluding downloads, storage and physical display latency.

### Transfers

The [native window harness](../tests/window_bench.py) ran six sessions of 0.5 and six of 0.6 in three blocks, in ABBA, BAAB and BAAB order. A was 0.5. Each session checked 64 small files and five 160 MiB files from a paced loopback origin. All 828 outputs passed. The first two large files in each session were excluded from steady-state measurements.

| Native window, medians | 0.5 | 0.6 |
| --- | ---: | ---: |
| 18 steady transfers per build, 64 MiB/s cap | 63.545 MiB/s | 63.560 MiB/s |
| Process footprint during those transfers | 31.82 MiB | 32.47 MiB |
| First to last of 64 small requests, 6 sessions | 1.28 s | 1.07 s |

Both versions kept up with the artificial cap. Host load ranged from largely idle to saturated between sessions. Small queues varied from 0.61 to 2.75 seconds. This comparison does not establish a CPU, battery or latency improvement. An independent idle sample over 29.92 seconds reported 0.01% process CPU, 13 interrupt wakeups and a 27.7 MiB footprint in one invisible, empty 0.6 window.

- The [backlog test](../tests/backlog.py) processed 3,000 small HTTP files in 4.79 seconds. The [four-file test](../tests/batch.py) with a per-host limit of four reached a combined median of 58.75 MiB/s over four trials with a shared cap and 115.36 MiB/s with independent limits.
- A [50-second limiter check](../tests/limiter.py) admitted 3,291,486 bytes across four jobs in 50.002 seconds at a shared 65,536 B/s setting. The smallest share received 815,920 bytes. An initial allowance and normal buffering explain the difference from a strict wire limit. The simultaneous transfers survived the normal inactivity timeout. An independent run with a silent server confirmed the 45-second MEGA and HTTP retry paths.
- The [adaptive range policy](../packages/moro/src/ranges.blood) is unchanged. Seven alternatives were tried across 492 timed runs and 540 verified output files, including multi-file tests. Widening one range saved 2.8% with delayed responses on reused connections but lost 7–8% when that socket slowed later. The origin also wrote more speculative data when a quota response was pending. Those writes cannot tell us how a provider bills the transfer.

The transfer measurements used the 0.6 preview before the Finder guard, outline optimization and final simplifications. The initial transfer settings, underlying range policy and Stash sorting were the same. The [earlier comparison with JDownloader](validation.md#same-mac-comparison) and [live MEGA checks](validation.md#live-mega-measurements) are separate. No live service was contacted for these 0.6 measurements.

I repeated the [idle](../tests/idle.py) and [paced transfer](../tests/window_bench.py) tests separately using the `670e961` window host. It used 0.025% of one core, 13 interrupt wakeups and a 27.8 MiB footprint in a 29.95-second idle sample. The transfer check verified 64 small files and five 160 MiB files. The last three transfers reached 63.66, 63.52 and 63.80 MiB/s under the 64 MiB/s cap. These are single-session checks on this Mac.

### Endurance

The initial preview at `6bc3695` passed two runs with an invisible AppKit window. Each batch interrupts HTTP, checks the two-second simulated MEGA wait and extracts a ZIP. After shutdown the [fixture](../tests/endurance.py) checks SQLite integrity, every history receipt against the completed queue and the hashes of all saved and extracted files.

| Batches | Jobs | Forced relaunches | Elapsed |
| ---: | ---: | ---: | ---: |
| 55 | 165 | 5 | 3 min 9 s |
| 360 | 1,080 | 0 | 20 min 39 s |

The uninterrupted run took 37 samples of the window process after completed batches. It held 9–12 numeric file descriptors. Resident memory was 111.2 MiB at the first sample, 115.9 MiB at the last and at most 124.5 MiB in those samples. This excludes separate decoder processes and peaks between batches. It does not bound memory use for larger queues.

Both runs started each batch as soon as the previous batch finished. The separate paced runs exercise idle periods.

### Interrupted cleanup

A forced exit just after SQLite committed could previously leave a private directory behind. The first long 0.6 run stopped at batch 88 after checking the payloads but finding a temporary entry. It had completed 87 batches and never reached its final database check. A controlled replay with a delay immediately after the commit reproduced an empty directory for a ZIP and a directory containing the HTTP validator for a direct download. The first run did not record which kind of directory it saw.

[File publication](../packages/desk/src/queue.blood) and [archive publication](../packages/desk/src/package_files.blood) now retire the owned staging area **before** the completion transaction. At that point the rename has succeeded and the earlier intent identifies the result. A failed final write still leaves a recoverable intent. The [file](../packages/desk/src/journal_checks.blood) and [archive](../packages/desk/src/archive_checks.blood) tests reject those writes. Both caught the previous ordering and passed after the change. The two controlled post-commit kills also passed on `49320e5` and on `670e961`. Moro never scans a user's folders to remove items by name.

### Running out of space while writing history

The Mac ran out of free space during two early reruns. One disposable queue logged a failed SQLite write. The other test timed out at the same time. Neither is counted as a pass. The repeats used separate temporary APFS volumes.

The [optional volume test](../tests/volumes.py) now checks an actual full-disk error on a 512 MiB image while the download destination still has room. A trigger expands the history insert inside the completion transaction. The filesystem runs out of space after the exclusive rename. The [test host](../packages/desk/src/volume_checks.blood) checks that the original publishing intent survives, no receipt has been committed and a second attempt while full still suspends the queue. After space returns, the same process and SQLite connection complete the transaction with one receipt. The file keeps its original inode, no second download starts, and SQLite’s integrity check passes.

### Matched runs after the cleanup fix

Each revision completed both repeated cases on its own temporary APFS volume. All four passed the database, receipt, file and extraction checks.

| Revision | Jobs | Forced relaunches | Elapsed |
| --- | ---: | ---: | ---: |
| `49320e5`, cleanup fix | 165 | 5 | 3 min 5 s |
| `670e961`, control reuse | 165 | 5 | 3 min 7 s |
| `49320e5`, cleanup fix | 1,080 | 0 | 21 min 30 s |
| `670e961`, control reuse | 1,080 | 0 | 19 min 53 s |

The two uninterrupted runs each grew one queue to 1,080 rows. Both held 9–15 numeric file descriptors at the 37 batch checkpoints. A separate [process sampler](../tests/usage.c) recorded memory about twice a second. I compared the median physical footprint from 30 to 60 seconds after startup with the last 30 seconds.

| Revision | Early | Late | Largest sample |
| --- | ---: | ---: | ---: |
| `49320e5` | 45.08 MiB | 121.70 MiB | 123.56 MiB |
| `670e961` | 45.33 MiB | 40.11 MiB | 50.08 MiB |

These figures cover the window process. macOS accounts for resident memory and physical footprint differently, especially under pressure. The runs overlapped and other work was active on the Mac. The samples do not establish peak memory, battery use or a throughput comparison. The repeated fixed-queue measurements above isolate UI changes more closely.

### Blood 0.0.25

The workspace moved from 0.0.23 to [Blood 0.0.25](https://github.com/anomalyco/blood/releases/tag/v0.0.25). The [0.0.24 changes](https://github.com/anomalyco/blood/releases/tag/v0.0.24) include new file error distinctions and a way to transfer an owned string to a byte vector. The [staging path](../packages/desk/src/stage.blood) now handles both access-denied and operation-not-permitted failures without reconnecting. Temporary test directories returned EACCES with ordinary permissions and EPERM with the immutable flag. Both showed the folder permission message with no private path.

The [vault](../packages/desk/src/vault.blood) takes the bytes of serialized link data directly and clears that temporary vector after sealing it. Temporary password buffers are cleared after use too. Strings elsewhere in the program, the native UI and system services can still retain copies. Existing links use the same on-disk format.

The new build passed the portable checks in all four modes on both platforms. On macOS, the native suite covered 100 mixed recovery trials with two forced exits per trial, the disk, timeout and sanitizer suites, RAR extraction and the 0.5 upgrade. Four runs swapped compiler builds between save, start and completion with a common 0.6 schema. The same 30 light and dark screenshots matched byte for byte.

For the compiler comparison, the same `670e961` code used each pin. For the release comparison, the baseline was `7e4dfbc` on 0.0.23 and the candidate was `4e0483c` on 0.0.25. We used eight alternating process pairs for checks and Stash, and the same 240 matched redraws per size and sort described above. All changes below are medians of paired ratios.

| Comparison | Earlier | Later | Time change |
| --- | ---: | ---: | ---: |
| Compiler only, cold `blood check` | 1,024.71 ms | 1,005.84 ms | −1.7% |
| Compiler only, 20,000 jobs, Queue | 5.81 ms | 5.82 ms | +1.3% |
| Compiler only, 20,000 jobs, Name | 5.60 ms | 5.47 ms | −1.5% |
| 0.5 to 0.6, 20,000 jobs, Queue | 6.91 ms | 5.95 ms | −14.9% |
| 0.5 to 0.6, 20,000 jobs, Name | 7.61 ms | 5.75 ms | −24.1% |

Across 18 Stash cases, the median compiler-only change was +0.3%. Nine were faster. The redraw gains between releases come mainly from the application work. Process load and warm filesystem caches limit conclusions about small differences. The check used fresh home and cache directories, verdict reuse disabled and no compiler daemon.

The updated native test host measured 27.6 MiB of physical footprint in a 29.96 s idle sample. It verified 64 small files and five 160 MiB transfers, with 63.60 MiB/s at the median of the final three under a 64 MiB/s cap. A separate 1,080-job uninterrupted run passed in 19 min 18 s, with a largest sampled footprint of 50.30 MiB. All transfers used local fixtures.

### Stash on disk

I compared the two 0.6 builds, `670e961` and `4e0483c`, using eight alternating pairs at each of three sizes. These timings include the application changes. A private test host injected a resolved listing in the ordinary paste flow, using a fresh SQLite database and an ephemeral key. The save interval covers staging, sealing the saved links, committing the rows and updating the result. It excludes the provider response and drawing the window.

| Initial files | Save on 0.0.25 | Refresh on 0.0.25 | Restore on 0.0.25 |
| ---: | ---: | ---: | ---: |
| 20 | 0.52 ms | 0.41 ms | 0.35 ms |
| 2,000 | 15.43 ms | 27.86 ms | 18.13 ms |
| 19,998 | 178.94 ms | 256.82 ms | 209.60 ms |

After saving, the test pinned and labeled the import. The next listing changed every source key, reversed the order, renamed and moved a file, omitted one and added another. The third listing restored the missing file and added one more. Across 48 databases, the test reloaded and opened 1,056,960 ready entries, checked the stable identities, verified that a missing file could not be opened and tested that an extra paste at 20,000 items left the list intact. Each database passed its integrity check. Searches for the synthetic share and key markers found none in the database files.

A separate transparent AppKit window alternated a collapsed 20,000-item share with two searches. The file suffix matched half the rows. A collection name matched all 20,000. The 0.0.25 build took 8.51 ms to restore the collapsed outline, 17.30 ms for the first search and 18.37 ms for the second. These are medians of four process medians after 100 warm-up updates each. They exclude the window server. All runs used fewer than 60 outline cells.

Across four runs, the median change in physical footprint between updates 100 and 1,000 was +0.92 MiB on the share search and +0.49 MiB on the tab test. The largest sampled footprint for the share on the new build was 54.78 MiB. The [earlier reuse comparison](#reusing-native-controls) used three repetitions and different builds.

### Local transfers on 0.0.25

The [backlog test](../tests/backlog.py) saved and checked 3,000 small HTTP files in 4.32 seconds. The [four-file test](../tests/batch.py) at a limit of four reached 58.78 MiB/s on a 60 MiB/s shared link and 115.64 MiB/s with a separate 18 MiB/s cap per connection. Each figure is the median across four trials. The worker host sustained 63.52 MiB/s under a 64 MiB/s cap. These are separate from the window measurements above.

The [range matrix](../tests/range_matrix.py) included 72 local transfers. On a 64 MiB object with an 18 MiB/s per-connection cap, automatic scheduling reached a median of 88.76 MiB/s and a single request reached 17.68 MiB/s. With a 930 ms reply delay on a 128 MiB object, one request reached 43.30 MiB/s and automatic scheduling reached 27.94 MiB/s. The latter case has only two trials per plan. Adapting after the first replies still costs time. These tests use simulated server behavior and cannot predict live MEGA speeds.

### Why longer ranges stayed experimental

A separate local study compared seven scheduling experiments with their
matched controls. The 896 completed transfers all produced the expected
bytes. Another 274 deliberately hit a simulated quota stop. These runs
include four paired repeats per condition for the two final trace studies.
The percentage change is the median of paired changes in elapsed time.

| Simulated response | Split after 2 MiB | Later decision |
| --- | ---: | ---: |
| 104 ms on a fresh socket, 740 ms on reuse | −42.8% | −12.7% |
| 138 ms per reply at 60 MiB/s per connection | +25.1% | +8.3% |
| Each byte beyond 32 MiB slows from 64 to 14 MiB/s per socket | +144.1% | +125.4% |

In the last case, the long responses waited for earlier data to drain.
A first version of the simulator let a blocked writer bank enough time
to catch up in a burst. Limiting the send buffer and the amount of credit
reversed the result for the 138 ms case. All figures above use the stricter
model and record each 64 KiB write or shorter final block.

In one refusal test the early split requested 122.50 MiB by the time the
server refused a peer after 350 ms. The control requested 18 MiB. Requested
lengths, server writes and billable traffic are different measurements.
The review builds keep the existing policy. A matched live test is still
needed to explain the observed difference with JDownloader.

### Paced tests with the native window

Each batch exercised Stash, an interrupted HTTP response, a simulated
provider delay and a ZIP extraction. The harness checked three outputs,
the extracted contents and the saved queue. The 0.6 checks also covered
download history. Each of the four 0.6 runs completed all 576 batches.
The 0.5 test reached its time limit after 355 of at most 370 batches.

| Version and revision | Blood | Batch interval | Jobs | Forced relaunches | Elapsed |
| --- | --- | ---: | ---: | ---: | ---: |
| 0.5 `7e4dfbc` | 0.0.23 | 180 s | 1,065 | 0 | 17 h 54 min 37 s |
| 0.6 `49320e5` | 0.0.23 | 75 s | 1,728 | 52 | 11 h 58 min 56 s |
| 0.6 `670e961` | 0.0.23 | 70 s | 1,728 | 0 | 11 h 11 min 8 s |
| 0.6 `6879c41` | 0.0.25 | 24 s | 1,728 | 0 | 3 h 50 min 8 s |
| 0.6 `4e0483c` | 0.0.25 | 25 s | 1,728 | 52 | 3 h 59 min 43 s |

The target intervals make the elapsed times unsuitable for speed comparisons.
The harness forced a restart every eleventh batch in two of the runs. `4e0483c`
was the source for the original packaged preview. The uninterrupted
`6879c41` run predates the change to how temporary link bytes are
held. The footprint checks should be attributed to their own builds.

For the two uninterrupted 0.6 runs, the physical footprint sampler
collected 79,614 observations on `670e961` and 27,377 on `6879c41`.
The early and final 30-second medians were 35.03 and 47.66 MiB for
the first, and 36.59 and 47.64 MiB for the second. The largest samples
were 51.20 and 52.69 MiB, respectively. Neither set of measurements
covers a live provider, a personal Keychain or an actual sleep cycle.

### Long sessions with protected posts

Two Moro Lamina release test hosts ran one four-hour session each.
The native window was hidden. Every input was a synthetic, locally
served post. Each batch had three downloads, a two-second simulated
provider wait, an HTTP interruption at byte 65,713 and a ZIP to extract.
Both runs matched every saved file and extracted note. After shutdown
the queue passed its integrity check and the receipts agreed with the jobs.

| App source | Batches | Downloaded | Elapsed | Forced exits | Median retry |
| --- | ---: | ---: | ---: | ---: | ---: |
| `bdd23af` | 576 | 1,728 | 3 h 59 min 47 s | 52 | 2.997 s |
| `966420c` | 576 | 1,728 | 3 h 59 min 44 s | 0 | 2.993 s |

We started a batch every 25 seconds. The first run used a test harness
under development and restarted after every eleventh batch. The second
used the committed harness and one process. Both held 9–15 numeric file
descriptors across 58 spot checks. The uninterrupted window averaged
1.46% of one CPU core including all the waits. Across 28,384 samples its
physical footprint peaked at 48.80 MiB. The first and last 30-second
medians were 34.92 and 40.41 MiB. Sampling excludes separate decoder
processes and can miss brief peaks.

A third session put each of 355 direct layouts through the Lab build
three times with different payloads. We sent one batch every ten seconds.
All 1,065 files matched after shutdown. The run lasted 59 min 6 s in
one process with a median retry of 2.981 s. It averaged 2.43% of one
core including waits, with a peak sampled footprint of 51.78 MiB
and 9–12 descriptors in 72 spot checks. The Lab build uses the
candidate reader described below.

These are checks of different source snapshots and pacing. They say
nothing about provider limits or throughput on a live connection.

### Protected posts with Lamina

Regular Moro now uses the [same Lamina reader as Moro Lab](design.md#link-intake-and-protected-posts) with the regular Moro queue and Keychain service. It does not import the Lab profile. The December 29 run of the regular app’s inspection worker matched all 415 expected results below, including all 28 intended challenges, with no outside links or unexpected prompts.

The December 28 regular preview used the system libxml2 reader. The separate
**Moro Lamina** preview uses `github:adamgrav/lamina@v0.1.0` at `b47fd32`.
It has its own queue, Keychain service and application identifier. The default
download folder is shared. The comparison build is ad hoc signed for local use.

For the comparison below we built the same Snahp path from `4e0483c` with
each reader in a disposable copy. The files under `packages` were unchanged
through `d2c1d76`. We replayed the full suite with the original private
candidate at `ff5eada` and again with the archive for the v0.1.0 tag.
The release and sanitizer test executables for the alternative
had no direct link to libxml2. They used the application's Snahp path against
a loopback service. The production resolver, session and destination rules
stayed the same.

For example, in `<p id=content>one<p>two`, the result should contain
only `one`. A form in the second paragraph should never request an answer.
In a list, nested items stay with their parent and the next outer item
starts a sibling. We checked 227 targeted examples against detached WebKit
documents and then sent the same inputs to the importer.

| Reader on macOS | Expected outcomes | Pages returning a link outside the target | Pages requesting an unexpected challenge |
| --- | ---: | ---: | ---: |
| System libxml2 2.9.13 | 131 / 227 | 43 | 47 |
| Earlier Lamina | 11 / 227 | 102 | 105 |
| Revised Lamina | 227 / 227 | 0 | 0 |

The suite concentrates on omitted and stray closing tags, repeated ids,
nested lists and skipped siblings. It cannot estimate real-site error rates.
We checked challenge image requests and form submissions on the server.
Two pages needed a real challenge in the simulation. The revised path also
passed 1,040 ordinary posts, 1,024 literal comparisons, 32 entity cases and
48 image cases including 16 deliberate rejections. That is 2,371 expected
outcomes. The final replay also passed 96 encrypted multipart workflows.
These cover every ordering of four local response delays in release and
AddressSanitizer builds, with split and conflicting filenames. The timings
below use the tagged source, including the compact entity lookup.

| In-memory read and filter | libxml2 | Lamina |
| --- | ---: | ---: |
| 20 links | 48.61 µs | 16.66 µs |
| 200 links | 421.99 µs | 159.58 µs |
| 1,000 links | 2.10 ms | 0.83 ms |

The separate timing binary included both adapters. It checked the exact
fields and destinations before each workload. Each of five processes ran
24 paired batches, with each adapter first twelve times. Times are medians
of the five process medians. Filtering includes decoding, deduplication
and validation. Network activity, user interaction and storage are excluded.
This change affects reading protected posts and has no bearing on the
speed of file transfers.

The first run took place under heavy system load. The local proof archive
retains that dataset and the quieter repeat above. Each has 1,560 pairs.
The median libxml2 to Lamina ratios were 3.04× and 2.88× for 20 links,
and 2.54× and 2.52× for 1,000. Ratios use the individual paired timings.
The reader still needs testing on a wider range of real pages.

### The next cell

The larger comparison adds 94 cases with explicit closing tags and 94
corresponding cases using omitted ends. A link or password prompt in a
neighboring table cell or definition can otherwise be mistaken for part of
the selected post. The expectations come from detached WebKit documents.
The native runs check links and observe challenge requests on loopback.

| Reader | Earlier 227 | Explicit ends | Omitted ends | Total correct | Outside link | Unexpected challenge |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| System libxml2 | 131 | 94 | 84 | 309 / 415 | 47 | 49 |
| Tagged Lamina 0.1.0 | 227 | 94 | 26 | 347 / 415 | 27 | 14 |
| Local Lamina 0.1.1 | 227 | 94 | 94 | 415 / 415 | 0 | 0 |

All 28 intended challenges still occurred on 0.1.1. The patched reader
also passed the ordinary, literal, entity and image cases above, for 2,559
expected outcomes. The new comparison separately replayed all 96 combinations
of delays, conflict behavior and build mode with the encrypted RAR fixture.

The Lab build uses `app.moro.desktop.lab` and the Keychain service
`app.moro.lab.queue`. Its default download directory is still shared.
These results support trying the candidate with a disposable queue.
The corpus deliberately concentrates on structural boundaries and cannot
predict how frequently a real protected post will be affected.

### All 415 layouts in one paste

A native test in the Lab source tree gave every expected file a unique
local address. We sent ⌘V, then ⇧⌘V on the same input before the first
reply. The uninterrupted cases showed one review. Filtering for files
behind a question selected 28 entries. Dismissing Review left the files
in Stash without starting transfers.

We repeated the paste in both directions in release and AddressSanitizer
builds. In 12 of 16 trials we killed the test process after the first,
fourteenth or last form submission, before the fixture replied. On
relaunch it checked the pending posts from the beginning. No stale
review opened. All 16 trials saved exactly 634 distinct files and
32 failed posts. A final reopen read the saved sources without making
a network request.

We also tried the 32 empty posts separately. All stayed retryable after
a second failure and another launch. On each row we removed the link,
restored it with ⌘Z and retried after the fixture restored the file.
Both builds recovered all 32 without downloading. A separate set of
56 trials exercised every intended form with a known test response,
including an image, folder selection and encrypted multipart extraction.
The outside destinations pointed at local traps.

### From ⌘V to a saved outline

One synthetic post contained 20, 200, 1,000 or 5,000 unique file links.
We used an empty Stash, a private pasteboard, a loopback server and a test
key for each paste. The release host ran the normal AppKit wakeups in a
hidden window. Timing started at the keyboard handler and ended after
the last database tick and update to the outline controls. App startup,
the next display frame and the checks after shutdown are outside the
measurement. We verified every stored destination and checked that no
downloads started.

The three native recordings cover 648 measured pastes. We used all six
reader orders three times per size in each recording. The two below let
the window settle for half a second before timing. Each column gives
the median of 18 tries in milliseconds.

| Files | libxml2 | 0.1.0 | 0.1.1 | libxml2 repeat | 0.1.0 repeat | 0.1.1 repeat |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 60.5 | 64.6 | 57.9 | 52.9 | 53.5 | 53.6 |
| 200 | 62.9 | 64.7 | 61.4 | 55.9 | 52.3 | 55.3 |
| 1,000 | 69.5 | 69.6 | 72.3 | 62.7 | 62.0 | 59.6 |
| 5,000 | 99.2 | 99.6 | 99.4 | 101.9 | 95.5 | 91.8 |

At 5,000 files, the candidate finished earlier than libxml2 in 11 of
18 trios and then 15 of 18. Subtracting elapsed times within each trio
gave median savings of 5.9 and 12.3 ms. Differences at smaller sizes were
usually a few milliseconds. Timing before launch events cleared added
considerable delay. In that recording the candidate took 102.9 ms for
20 links and 145.6 ms for 5,000. Polling controls also gave longer waits.
Those controls were excluded from the three native recordings.

These timings include fetching the page locally, finding links, sealing
and storing them and preparing the UI. The parser-only measurements
above cannot be used to predict a speedup for the whole application.

### Clean build

The original private package used `4e0483c`. With a fresh home and compiler cache, a clean Git archive of that revision passed the tests and packaging again. All 13 regular files inside the two app bundles matched byte for byte, including the executable and bundled helper. ZIP timestamps and ad hoc signatures can vary.

The December 28 review builds use `0e4985c` for Moro and `cb841e7` for Moro Lamina. The optional Moro Lab recipe starts from the latter and uses the 0.1.1 source archive from `1837ec9`, a local dependency and a new identity. All three builds passed their native and encrypted archive suites. For each, the ZIP round trip matched the bundle, the ad hoc signature and bundle ID checked out, and the executable had the expected direct library links. None is notarized.

Each of the three source snapshots passed the sanitizer, synthetic power and timeout tests, 100 mixed recovery trials with two forced kills apiece, and disposable APFS tests. The regular and tagged-reader builds also processed disposable profiles written by the old 0.5 test hosts. Starting Moro Lamina or Moro Lab normally creates or opens a separate profile. No personal data was migrated in these experiments.

## Repeat the checks

Use the [pinned development shell](../README.md#build) in a graphical macOS session. Both earlier executables in the optional commands below must be **private test hosts** from 0.5. Build them in that earlier source tree with `just native`, then `blood build desk.rig.main --release -o .work/old-probe` and `blood build desk.smoke.main --release -o .work/old-smoke`. Keep them separate from the current checkout.

```sh
export BLOOD_NO_VERDICT_CACHE=1 BLOOD_OFFLINE=1
just test
just test-rar
just test-key-refusal
just endurance-posts
just test-power
just test-volumes
just test-sanitizers
just test-timeouts
just test-restarts 100
just endurance-window 55 0
python3 -Bu tests/endurance.py .work/endurance-window "$MORO_7Z" \
    --window --cycles 360 --interval 0 --crash-every 0 --observe-every 10
just bench-stash
just bench-window
just bench-idle
just bench-batch
just bench-ranges
just preview
just package

# Optional when OLD points at the 0.5 source tree described above.
python3 -B tests/upgrade.py "$OLD/.work/old-probe" .work/probe "$MORO_7Z"
python3 -B tests/outline.py .work/smoke "$MORO_7Z" "$OLD/.work/old-smoke"
```

`BLOOD_OFFLINE` applies to the compiler. The separate RAR fixture step may fetch pinned public samples when the verified copies are absent. The preview is ad hoc signed. Packaging round-trips the ZIP, checks signatures and dependencies, and exercises the unzipped helper.

## Before relying on the preview

1. Close any earlier build. Start the new one and check a saved share. The system can ask for Keychain access again after an ad hoc rebuild. If you decline, leave the original key in place. Verify the app you opened before granting access to the saved links.
2. Try one ordinary share and one permitted encrypted multipart archive. Keep automatic Trash and password storage off initially. Check the original names, the selected files, the extracted folder and a pause across a relaunch.
3. Try a short daily window. Close the window with menu bar mode enabled and reopen it. Test sleep and wake with the actual network and drive before leaving an important queue unattended.

The isolated runs do not validate login Keychain prompts, real macOS Trash moves, notification delivery to a user, physical sleep or a live quota reset. Results on synthetic posts do not guarantee that arbitrary sites will parse the same way.
