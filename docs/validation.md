# Validation

This record covers the local Apple Silicon preview on 26 December 2026. Runtime measurements below are from `d30b74e`. They are samples on one machine.

## Reproduce

Use the [build instructions](../README.md#build) in a graphical macOS login session. Test programs write only to their own temporary directories, substitute random keys for the login Keychain and use a private pasteboard. Native controls run in an invisible AppKit window. The production app never accepts a test network endpoint.

```sh
BLOOD_NO_VERDICT_CACHE=1 just test
just test-rar
just test-sanitizers
just bench
just package
```

`just test` uses local fixtures. `just test-rar` separately downloads small test archives from two pinned projects and verifies hashes before use. The sanitizer runs can reuse that cache. The build toolchain itself needs its pinned dependencies.

| Area | Evidence |
| --- | --- |
| Portable logic | Blood tests for mixed text, base64, BBCode, modern and legacy shares, safe names, disposition, partial responses, volume numbering, ordering and queue admission |
| HTTP | [Loopback tests](../tests/transfer.py) for changed entities, ignored or malformed ranges, redirects, dropped connections, a previously written last byte, resumed filename, space checks, unrelated files and exchanged staging files |
| Public-share protocol | [Independent OpenSSL fixtures](../tests/mega.py) for key and attribute interoperability, integrity boundaries, tampered bytes, repeated short reads, quota responses, mixed metadata, folder selection and interruption |
| Shared quota | Simulate a MEGA API delay, complete a web download, restart with the saved deadline, then return HTTP 509 on the first storage request. Check the elapsed time for both delays. Confirm only one MEGA file retries until data arrives and check all three files byte for byte |
| Restart | Kill a subprocess after 777,777 bytes, reopen its queue without the original link, resume from byte 777,776, verify output and count one folder listing across both processes |
| Archive publication | [Force exit](../tests/archive_restart.py) before and after the output move and after a user moves the folder. Reopen twice. Never replace the unrelated directory. Avoid automatically extracting again if the original output disappeared after publication |
| Worker lifecycle | [Session tests](../tests/session.py) for pause, priority, retry, removal and quit, including a silent connection while a site challenge awaits an answer |
| Archive formats | [Generated and public fixtures](../tests/extract.py) for ZIP, encrypted split 7z, RAR3/5 and encrypted headers. [Multipart downloads](../tests/rar_session.py) cover three RAR4/5 sets split into three volumes each, out-of-order parts, collisions, missing or incorrect passwords, a correct answer on the first try, and SHA-256 checks of the contents |
| Desktop | A long paste, settings, selection, keyboard dispatch, pause and Finder-independent disk checks. [Full workflow](../tests/workflow.py) from ⌘V through a synthetic Snahp form and image question, base64 link, encrypted folder metadata, filtered review, quota wait, file verification and automatic extraction. Check cancel versus skip on protected batches, then select parts across two imports, exclude duplicates from totals and handle matching or conflicting passwords |
| Bundle | [Unpack and check](../scripts/package.sh) the app, its signature, architecture, minimum OS, dependencies, notices and resources. Run a private desktop workflow against the unpacked decoder and profile |

RAR test inputs are from [rarfile v4.2](https://github.com/markokr/rarfile/tree/v4.2/test/files) and [Cmdr’s synthetic fixtures](https://github.com/getcmdr/cmdr/tree/13ac3658af3a01cfe14dbc2302c292b3a06c8b67/crates/cmdr-archive/test-fixtures/rar). No user archives or site credentials are needed.

## Measurements

| Workload | Observed |
| --- | ---: |
| 10,000 synthetic MEGA rows, seal and commit | 96 ms |
| Reopen and load 10,000 rows | 10 ms |
| Pause all / resume all | 70 / 67 ms |
| Remove 5,000 completed rows from history | 26 ms |
| 10,000 rows, minimum-size window, initial list layout | 19 ms, 9 reusable cells |
| Search and name sort, visible transfer update, median / p95 | 1.12 / 1.71 ms |
| Same list, one row completing, median / p95 | 0.22 / 0.50 ms |
| 128 MiB simulated MEGA transfer, median | 746.7 MiB/s |
| 8 and 128 MiB simulated MEGA transfers, maximum worker RSS | 12.2 MiB |
| 128 MiB direct HTTP, median | 1,014.9 MiB/s |
| Same endpoint and payload, system curl, median | 551.9 MiB/s |

[Queue timing](../packages/desk/src/measure.blood) includes actual SQLite operations, with a temporary key already available. [UI samples](../packages/desk/src/example.blood) use synthetic rows and offscreen AppKit redraws. The 100 progress updates and 60 completion updates time the UI pass only. They exclude network, database work, the window server and physical display latency.

[HTTP measurements](../tests/throughput.py) alternate the order of curl and Moro after warm-up. [MEGA measurements](../tests/mega_time.py) prepare independent encrypted fixtures before starting the timer. Both report five complete loopback saves including process startup and disk sync, followed by a separate hash check. The memory measurement belongs to a single transfer process. The origin, fixture generation and desktop are separate. Loopback throughput is sensitive to buffering, disk cache, process startup and scheduling. It cannot predict internet throughput or establish a general advantage over curl.

## Live coverage and release limits

The [public SDK integration dataset](https://github.com/meganz/sdk/blob/v10.23.0/tests/integration/SdkTest_test.cpp#L12214-L12233) supplied a real-world compatibility check. A development transfer listed 1,615 files, downloaded a 638,933-byte sample, verified the provider integrity tag and discarded the sample. The later signed app independently verified the same listing through its metadata diagnostic in 1.11 seconds. No production quota was intentionally exhausted. The [SDK’s handling of transfer waits](https://github.com/meganz/sdk/blob/v10.23.0/src/transfer.cpp#L512-L540) informed the retry policy.

A live protected Snahp post, a personal Keychain prompt, other macOS releases, external volumes and a full day of unattended transfers remain outside that evidence. Blood is [early pre-alpha](https://github.com/anomalyco/blood/tree/v0.0.23#readme). This app relies on macOS TLS and cryptographic primitives. Tests and instrumentation cannot certify memory safety or substitute for an independent security review.

For first use, try a small authorized file in a new folder. Check a representative encrypted multipart collection, restart partway through and verify the saved and extracted contents before retiring another downloader. Public distribution also needs a project licensing decision, a redistribution review for the decoder, signing and notarization.
