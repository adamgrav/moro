"""Queue four independently encrypted files through the normal transfer workers."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import tempfile
import time
from types import SimpleNamespace

from mega import File, switches
from range_matrix import MIB, PROFILES, Origin, digest_file, local_origin, process_usage, run_worker, verify_spans


def fixture(mib, index):
    # Vary sizes by a few bytes to exercise uneven final ranges. Keep only
    # hashes of the plaintext between trials to bound the origin's memory.
    file = File(mib * MIB + index, f"sample-{index}.bin", index=index)
    return SimpleNamespace(name=file.name, attr=file.attr, key=file.key, content=file.content,
                           digest=hashlib.sha256(file.data).digest())


def peak(spans):
    events = [(start, 1) for start, _ in spans] + [(end, -1) for _, end in spans]
    busy = high = 0
    for _, delta in sorted(events):
        busy += delta
        high = max(busy, high)
    return high


def sample(binary, meter, files, limit, profile, *, change_route=False):
    net = Origin(files, profile)
    with tempfile.TemporaryDirectory() as tmp, local_origin(net) as base:
        folder = Path(tmp)
        links = [f"/file/{name}#{obj.key}" for name, obj in files.items()]
        if change_route:
            links[1] += "\n"  # warm-mega simulates a route change on a blank line
        (folder / "links").write_text("\n".join(links))
        (folder / "limit").write_text(str(limit))
        begin = time.monotonic()
        result = run_worker([meter, "--run", binary, base, tmp, "warm-mega"], b"", timeout=120)
        elapsed = time.monotonic() - begin
        assert result.returncode == 0, (result.returncode, result.stderr[-400:])
        metrics = process_usage(result.stderr.decode(errors="replace"), meter)
        metrics.update(net.verify())
        intervals, streams, windows = [], [], []
        for name, file in files.items():
            assert digest_file(folder / file.name) == file.digest
            req = net.requests[name]
            size = len(file.content)
            width = req[0][1] + 1
            if size < 16 * MIB:
                assert len(req) == 1
            elif len(req) == 2 and size >= 64 * MIB:
                assert width in (2 * MIB, 4 * MIB)
                # An early switch needs an earlier, complete long suffix.
                assert any(finish <= net.tickets[name] and hi-lo+1 >= 16*MIB
                           for other in net.requests.values() if len(other) > 2
                           for lo, hi, _, _, finish in other)
            else:
                # A final job admitted by itself can take the solo window.
                solo = size >= 64 * MIB and width == 2 * MIB
                assert width == 4 * MIB or solo
                if limit == 1 and size >= 64 * MIB:
                    assert solo
            verify_spans(req, size, width, size >= 64 * MIB, recheck=True)
            spans = [(r[3], r[4]) for r in req]
            streams.extend(spans)
            windows.append(peak(spans))
            intervals.append((net.tickets[name], max(end for _, end in spans)))
        if change_route:
            counts = [len(net.requests[name]) for name in files]
            assert counts[0] > 2 and counts[1] == 2 and counts[2] > 2 and counts[3] == 2, counts
            ports = [{span[2] for span in net.requests[name]} for name in files]
            assert len(ports[0]) < counts[0] and len(ports[2]) < counts[2]
            assert (ports[0] | ports[1]).isdisjoint(ports[2] | ports[3])
        if profile == "recovered" and limit == 1 and min(len(f.content) for f in files.values()) >= 64 * MIB:
            assert all(len(net.requests[name]) > 2 for name in files)
        assert not list(folder.glob(".moro-*"))
        busy = peak(intervals)
        assert busy <= limit, (limit, busy)
        size = sum(len(file.content) for file in files.values())
        return dict(limit=limit, profile=profile, size=size, seconds=round(elapsed, 4),
                    mib_s=round(size / MIB / elapsed, 2), active=busy, streams=peak(streams),
                    windows=windows, **metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary")
    parser.add_argument("meter")
    parser.add_argument("--mib", type=int, default=64)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=["shared", "lanes"])
    parser.add_argument("--check-route", action="store_true", help="verify adaptation to a new route and a recovered server")
    args = parser.parse_args()
    if not 1 <= args.mib <= 128 or args.rounds < 1:
        parser.error("Use 1–128 MiB per file and at least one round.")
    if args.check_route:
        if args.mib < 64:
            parser.error("Use --mib 64 or larger with --check-route.")
        switches(args.binary)
    files = {f"node{i:04d}": fixture(args.mib, i) for i in range(4)}
    if args.check_route:
        sample(args.binary, args.meter, files, 1, "slow-reuse", change_route=True)
        sample(args.binary, args.meter, files, 1, "recovered")
        print("MEGA repeated origin, route reset and server recovery verified")
    order = [1, 2, 3, 4]
    random.Random(305).shuffle(order)
    for trial in range(1, args.rounds + 1):
        for profile in args.profiles:
            for limit in order:
                row = sample(args.binary, args.meter, files, limit, profile)
                print(json.dumps(dict(trial=trial, **row)), flush=True)
        order.append(order.pop(0))
