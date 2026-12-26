"""Benchmark the release range reader, never the application or its database.

By default every byte stays on loopback. Live mode requires --live-size and
a single authorized link on stdin. Each configuration performs a complete
transfer and uses provider quota. Stop on the first failure or quota reply.
"""
import argparse
import collections
import contextlib
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from mega import File, assert_coverage
from origin import _Handler, ThreadingHTTPServer

MIB = 1024 ** 2
BLOCK = 65536
# MiB/s on each socket, shared MiB/s, ms time to responding, slow first response
PROFILES = {
    "local": (0, 0, 0, False),
    "lanes": (18, 0, 35, False),
    "shared": (0, 60, 35, False),
    "skew": (24, 0, 35, True),
    "wan": (16, 75, 65, False),
    "cold-lanes": (18, 0, 60, False),
    "cold-shared": (0, 100, 60, False),
    "slow-reply": (64, 0, 930, False),
    "slow-reuse": (64, 0, 740, False),
    "slow-first": (64, 0, 350, True),
    "recovered": (30, 0, 740, False),
}
# Model two extra round trips per new storage socket. This also applies
# to the first GET when a loopback connection served its ticket earlier.
SETUP_MS = {"cold-lanes": 120, "cold-shared": 120}


class Origin:
    def __init__(self, files, profile):
        self.files = files
        self.recovered = profile == "recovered"
        self.lane, self.shared, self.latency, self.slow = PROFILES[profile]
        # A storage server can start a fresh socket quickly and stall refills.
        self.first_ms = 104 if profile == "slow-reuse" else self.latency + SETUP_MS.get(profile, 0)
        self.lock = threading.Lock()
        self.target = 0
        self.requests = collections.defaultdict(list)
        self.tickets = {}

    def pace(self, due, count):
        # Account for the next block on both bottlenecks before sending it.
        if self.shared:
            with self.lock:
                self.target = max(time.monotonic(), self.target) + count/(self.shared*MIB)
                due = max(due, self.target)
        if due > 0:
            left = due - time.monotonic()
            if left > 0:
                time.sleep(left)

    def verify(self):
        assert self.files.keys() == self.requests.keys() == self.tickets.keys()
        requests = []
        for name, file in self.files.items():
            spans = self.requests[name]
            assert spans[0][0] == 0
            assert_coverage([r[:2] for r in spans], 0, len(file.content))
            requests.extend(spans)
        requests.sort(key=lambda r: r[3])
        elapsed = max(r[4] for r in requests) - min(r[3] for r in requests)
        if self.shared:
            size = sum(len(file.content) for file in self.files.values())
            assert elapsed >= size / (self.shared*MIB) - .01
        sockets = collections.defaultdict(list)
        for start, end, port, begin, finish in requests:
            sockets[port].append((begin, finish))
        gaps = [b[0]-a[1] for spans in sockets.values() for a, b in zip(spans, spans[1:])]
        return dict(gets=len(requests), sockets=len(sockets),
                    reuse_gap_ms=round(1000*statistics.mean(gaps), 2) if gaps else None)


class RangeServer(ThreadingHTTPServer):
    request_queue_size = 24


@contextlib.contextmanager
def local_origin(origin):
    class Handler(_Handler):
        def do_POST(self):
            item, = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            name = item["p"]
            assert item["g"] == 1 and name not in origin.tickets
            origin.tickets[name] = time.monotonic()
            file = origin.files[name]
            reply = {"s": len(file.content), "at": file.attr, "g": base + "/" + name}
            self._send(200, {}, json.dumps([reply]).encode())

        def do_GET(self):
            begin = time.monotonic()
            _, name, span = self.path.split("/")
            assert name in origin.tickets
            file = origin.files[name]
            lo, hi = map(int, span.split("-"))
            assert 0 <= lo <= hi < len(file.content)
            record = [lo, hi, self.client_address[1], begin, begin]
            origin.requests[name].append(record)
            delay = origin.latency
            if not getattr(self, "started", False):
                delay = origin.first_ms
                self.started = True
            if origin.recovered and name != next(iter(origin.files)):
                delay = 15
            if delay:
                time.sleep(delay/1000)
            self.send_response(200)
            self.send_header("Content-Length", str(hi-lo+1))
            self.end_headers()
            lane = origin.lane
            if origin.slow and lo == 0:
                lane /= 4
            start = time.monotonic()
            body = memoryview(file.content)
            for pos in range(lo, hi+1, BLOCK):
                end = min(hi+1, pos+BLOCK)
                due = start + (end-lo)/(lane*MIB) if lane else 0
                origin.pace(due, end-pos)
                record[4] = time.monotonic()
                self.wfile.write(body[pos:end])

    with RangeServer(("127.0.0.1", 0), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            yield base
        finally:
            server.shutdown()
            thread.join()


def digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(MIB), b""):
            digest.update(chunk)
    return digest.digest()


def run_worker(cmd, link, timeout=300):
    # The meter owns the process that reads the share. Stop both together
    # before removing the output directory, including on Ctrl-C.
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, start_new_session=True) as process:
        try:
            out, err = process.communicate(link, timeout=timeout)
        except (KeyboardInterrupt, subprocess.TimeoutExpired) as exc:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise SystemExit("Benchmark timed out. No further requests will be made.") from None
        return subprocess.CompletedProcess(cmd, process.returncode, out, err)


def process_usage(stats, meter):
    extra = {}
    if meter:
        fields = re.search(r"^usage ([0-9 ]+)$", stats, re.M)
        assert fields, "Missing worker resource counters"
        ns, energy, wakes, idle, peak, footprint, instructions = map(int, fields[1].split())
        cpu = ns / 1e9
        extra = dict(energy_j=round(energy / 1e9, 4) if energy else None,
                     interrupt_wakeups=wakes, idle_wakeups=idle,
                     footprint_mib=round(footprint/MIB, 2),
                     instructions_billion=round(instructions / 1e9, 4) if instructions else None)
    else:
        cpu = sum(float(re.search(rf"^{label}\s+([\d.]+)", stats, re.M)[1]) for label in ("user", "sys"))
        peak = int(re.search(r"(\d+) +maximum resident set size", stats)[1])
    return dict(rss_mib=round(peak/MIB, 1), cpu_s=round(cpu, 5), **extra)


def sample(binary, link, api, size, plan, expected=None, meter=None):
    count, width, buffer = plan
    with tempfile.TemporaryDirectory() as tmp:
        wrapper = [meter, "--run"] if meter else ["/usr/bin/time", "-lp"]
        cmd = [*wrapper, binary, api, tmp, str(count or "auto"), str(width), str(buffer), str(size)]
        result = run_worker(cmd, link)
        stats = result.stderr.decode(errors="replace")
        if result.returncode:
            if "quota" in stats.lower():
                raise SystemExit("Provider quota reached. Stopping.")
            raise SystemExit(f"Benchmark worker exited {result.returncode}. No further requests will be made.")
        status, length, verified, finished = result.stdout.split()
        assert status == b"done" and int(length) == size
        seconds = int(finished) / 1e9
        digest = digest_file(Path(tmp) / "sample.bin")
        if expected is not None:
            assert digest == expected, "different output bytes"
        assert not list(Path(tmp).glob(".moro-*"))
        events = [(int(n), int(t)/1e9) for n, t in re.findall(r"^read (\d+) (\d+)$", stats, re.M)]
        assert events and events[0][0] == 0
        # The worker emits contiguous committed progress, at most eight samples per second.
        steady = [(n,t) for n,t in events if .1*size <= n <= .9*size]
        sustained = None
        if len(steady) >= 3 and steady[-1][1]-steady[0][1] >= .5:
            sustained = round((steady[-1][0]-steady[0][0])/MIB/(steady[-1][1]-steady[0][1]), 2)
        name = f"{count}x{width}/{buffer}" if count else "auto"
        return digest, dict(plan=name, size=size, seconds=round(seconds, 4),
                            mib_s=round(size/MIB/seconds, 2), steady_mib_s=sustained,
                            first_ms=round(events[0][1]*1000, 1),
                            publish_ms=round((int(finished)-int(verified))/1e6, 2),
                            **process_usage(stats, meter))


def verify_spans(requests, size, width, adaptive, *, recheck=False):
    """Origin.verify already checked for holes and overlap, including the tail."""
    spans = sorted(requests)
    assert spans[0][1] + 1 == width
    assert all(hi-lo+1 == width for lo, hi, *_ in spans[:-1])
    start, end, *_ = spans[-1]
    assert end == size - 1
    if end - start + 1 > width:
        assert adaptive and (len(spans) >= 4 or (recheck and len(spans) == 2))


def config(text):
    if text == "auto":
        return 0, 0, 0  # Run the production solo-file policy, including buffer capacity.
    # count x range in MiB / receive capacity in KiB
    m = re.fullmatch(r"([1248])x(1|2|4|8|16)(?:/(\d+))?", text)
    if not m:
        raise argparse.ArgumentTypeError(text)
    count, width = int(m[1]), int(m[2])
    capacity = int(m[3] or min(width*1024, 8192))
    if not 64 <= capacity <= 8192:
        raise argparse.ArgumentTypeError("64–8192 KiB buffer")
    return count, width, capacity


def run(args):
    plans = args.plans or [config(f"{n}x4") for n in (1, 2, 4, 8)]
    if args.rounds < 1:
        raise SystemExit("Use at least one round.")
    size = args.live_size or args.mib*MIB
    if not 1 <= size <= 2**31 or any(c > 1 and c*w*MIB > size for c,w,b in plans):
        raise SystemExit("The file must have at least one range per connection and be at most 2 GiB.")
    live = bool(args.live_size)
    if live:
        if args.baseline:
            raise SystemExit("Use --baseline only with a generated input.")
        print(f"Live test will download {size*len(plans)*args.rounds:,} bytes.", file=sys.stderr)
        link = sys.stdin.buffer.read(8193).strip()
        if not link or len(link) > 8192:
            raise SystemExit("Expected a single share link on stdin.")
        expected = None
    else:
        file = File(size)
        expected = hashlib.sha256(file.data).digest()
        link = ("https://mega.nz/file/xxxxxxxx#" + file.key).encode()
    rng = random.Random(45)
    for profile in (["live"] if live else args.profiles):
        for i in range(args.rounds):
            order = list(plans)
            if args.rounds > 1:
                rng.shuffle(order)
            # Keep each pair adjacent and reverse the first runner on
            # alternating rounds. Both builds see the same encrypted bytes.
            builds = [("current", args.binary)]
            if args.baseline:
                builds.append(("baseline", args.baseline))
                if i % 2:
                    builds.reverse()
            for plan, (label, binary) in itertools.product(order, builds):
                if live:
                    expected, row = sample(args.binary, link, "live", size, plan, expected, args.meter)
                else:
                    origin = Origin({"xxxxxxxx": file}, profile)
                    with local_origin(origin) as base:
                        _, row = sample(binary, link, base, size, plan, expected, args.meter)
                    row.update(origin.verify())
                    streams, width, _ = plan
                    adaptive = not streams and size >= 64*MIB
                    if not streams:
                        streams, width = (1, 0) if size < 16*MIB else (4, 4) if size < 64*MIB else (8, 2)
                    span = width*MIB if streams > 1 else size
                    verify_spans(origin.requests["xxxxxxxx"], size, span, adaptive)
                    assert 1 <= row["sockets"] <= streams
                if args.baseline:
                    row["build"] = label
                print(json.dumps(dict(profile=profile, trial=i+1, **row)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("--baseline", help="alternate a second worker on the same generated input")
    parser.add_argument("--meter", help="path to the optional macOS process meter built from tests/usage.c")
    parser.add_argument("--mib", type=int, default=64)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=["lanes", "shared"])
    parser.add_argument("--plans", nargs="+", type=config, help="auto (production solo file) or streams x MiB[/KiB], e.g. 4x4 8x2 4x4/512. One stream requests the whole file.")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--live-size", type=int, default=0, help="opt into a live file with this exact byte count")
    run(parser.parse_args())
