# Validation

This record covers the local Apple Silicon previews on 26 December 2026. The original measurements from `8bfb312` are retained below for context. The Outline runs used isolated synthetic inputs. Prior live protocol checks are identified separately.

## Reproduce

Use the [build instructions](../README.md#build) in a graphical macOS login session. Test programs write only to their own temporary directories, substitute random keys for the login Keychain and use a private pasteboard. Native controls run in an invisible AppKit window. The production app never accepts a test network endpoint.

```sh
BLOOD_NO_VERDICT_CACHE=1 just test
just test-rar
just test-sanitizers
just preview
just bench
just package
```

`just test` uses local fixtures. `just test-rar` separately downloads small test archives from two pinned projects and verifies hashes before use. The sanitizer runs can reuse that cache. The build toolchain itself needs its pinned dependencies.

| Area | Evidence |
| --- | --- |
| Portable logic | 64 uncached Blood tests, including mixed text, the overflow signal at 20,001 links, safe names, volume ordering, queue admission, [same-name roots and 20,000 nested files](../packages/moro/src/outline_tests.blood) |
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

The optional live path accepts one authorized share on standard input and requires the exact byte count of a unique file within it. Each plan spends that many provider bytes, including a single-stream plan. A failed transfer stops the run. Never put a share in arguments or shell history. Keep links, source metadata, private captures and individual sample outputs out of the repository.

On 26 December 2026 a single live pass with a 128,448,094-byte public SDK fixture produced 26.30, 47.26, 54.51 and 7.60 MiB/s in order for 4 × 4 MiB, one GET, 8 × 2 MiB and 2 × 4 MiB. All four outputs matched. The first-byte times ranged from 195 to 796 ms. Changing server, connection conditions or test order may dominate an individual run. The first attempt to compare with JDownloader returned a provider quota response before any payload arrived. Neither that wait nor a transfer that never started counts as a speed measurement.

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

Live protected posts, personal Keychain prompts, VoiceOver use with a real screen reader, external volumes, other macOS releases and a full day of unattended transfers remain outside the automated evidence. Blood is [early pre-alpha](https://github.com/anomalyco/blood/tree/v0.0.23#readme). This app relies on macOS TLS and cryptographic primitives. Tests and instrumentation cannot certify memory safety or substitute for an independent security review.

For first use, try a small authorized file in a new folder. Check a representative encrypted multipart collection, restart partway through and verify the saved and extracted contents before retiring another downloader. Public distribution also needs a project licensing decision, a redistribution review for the decoder, signing and notarization.
