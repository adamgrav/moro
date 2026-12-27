# Moro 0.6 preview

This is a local Apple silicon preview from 27 December 2026. **Try the Stash workflow first.** Paste a folder with ⌘V, give it a name in **Organize Import**, then download one file. Clear the completed row and refresh the share. The bookmark should remain, the file should be marked as downloaded before and **Download New Files** should skip it. The [guide](../README.md#keep-a-bookmark-and-download-only-whats-new) explains the difference between clearing a row and forgetting history.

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
- The [portable core](../packages/moro) passed 114 uncached tests in developer, release, AddressSanitizer and UndefinedBehaviorSanitizer configurations on Apple silicon and x86-64 Linux. The Mac suite also checked native work with ThreadSanitizer. The [disk tests](../tests/volumes.py) exercised full APFS volumes, replacement by an identically named volume and cross-volume extraction recovery.

## Performance

The performance tests use generated data and release builds. The transfer tables report MiB/s. A MiB is 1,048,576 bytes. The GUI displays decimal units for ordinary file rates.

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

[File publication](../packages/desk/src/queue.blood) and [archive publication](../packages/desk/src/package_files.blood) now retire the owned staging area **before** the completion transaction. At that point the rename has succeeded and the earlier intent identifies the result. A failed final write still leaves a recoverable intent. The [file](../packages/desk/src/journal_checks.blood) and [archive](../packages/desk/src/archive_checks.blood) tests reject those writes. Both caught the previous ordering and passed after the change. The two controlled post-commit kills also passed on `49320e5`. Moro never scans a user's folders to remove items by name.

## Repeat the checks

Use the [pinned development shell](../README.md#build) in a graphical macOS session. Both earlier executables in the optional commands below must be **private test hosts** from 0.5. Build them in that earlier source tree with `just native`, then `blood build desk.rig.main --release -o .work/old-probe` and `blood build desk.smoke.main --release -o .work/old-smoke`. Keep them separate from the current checkout.

```sh
export BLOOD_NO_VERDICT_CACHE=1 BLOOD_OFFLINE=1
just test
just test-rar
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

The isolated runs do not validate login Keychain prompts, real macOS Trash moves, notification delivery to a user, physical sleep or a live quota reset. The HTML reader in this app is still libxml2. Fixture parity with an alternate reader is insufficient evidence about arbitrary pages.
