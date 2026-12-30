"""Separate silent-busy polling from payload delivery, without GUI automation."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time

from worker_bench import MIB, NAMES, metrics, now, worker

BLOCK = bytes(range(256)) * 16384
LENGTH = 96 * MIB
CAP = 64 * MIB
SILENCE = 3
# Rotate the batch size through every position in a four-session run.
SIZES = [64, 256, 4096, 1024]


def trial(probe, meter, name, sequence):
    shift = sequence % len(SIZES)
    sizes = [4096, *SIZES[shift:], *SIZES[:shift]]
    issued = []
    windows = []
    expected = hashlib.sha256()
    for _ in range(LENGTH // len(BLOCK)):
        expected.update(BLOCK)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def do_GET(self):
            index = len(issued)
            assert self.path[1:] == NAMES[index] and not self.headers.get("Range")
            issued.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", str(LENGTH))
            self.send_header("ETag", '"control"')
            self.end_headers()
            if index:
                # The worker is Busy. No payload, quota, progress messages
                # or further network activity until this interval ends.
                begin = now()
                time.sleep(SILENCE)
                windows.append((index, "silent", begin, now()))
            start = now()
            chunk = memoryview(BLOCK)[:sizes[index]*1024]
            for i in range(0, LENGTH, len(chunk)):
                if index:
                    delay = (i+len(chunk)) / CAP - (now()-start)/1e9
                    if delay > 0:
                        time.sleep(delay)
                self.wfile.write(chunk)
            if index:
                windows.append((index, "body", start, now()))

    args = argparse.Namespace(probe=probe, sampler=meter)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryFile() as obs:
        thread = threading.Thread(target=server.serve_forever, args=(.02,))
        thread.start()
        try:
            with worker(args, name, server.server_port, obs) as (proc, dest, began):
                assert proc.wait(timeout=55) == 0
                assert len(windows) == 8 and len(issued) == 5
                for file in NAMES:
                    with (dest / file).open("rb") as f:
                        assert hashlib.file_digest(f, "sha256").digest() == expected.digest()
        finally:
            server.shutdown()
            thread.join()
        obs.seek(0)
        rows = [list(map(int, line.split())) for line in obs.read().splitlines()]
    for index, phase, start, end in windows:
        # Exclude both edges so that final fsync, queue handoffs and startup
        # are not charged to the stalled socket or to steady body receipt.
        pad = 200_000_000
        secs = (end - start - 2*pad)/1e9
        assert start > began and secs > 1
        data = metrics(rows, start+pad, end-pad)
        print(json.dumps(dict(program=name, session=sequence+1, phase=phase, batch_kib=sizes[index],
                              cap_mib_s=64, sample_s=round(secs,3), elapsed_s=round((end-start)/1e9,3),
                              wakeups_s=round(data["interrupt_wakeups"]/secs,2),
                              cpu_pct=round(100*data["cpu_s"]/secs,2), **data)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", type=Path)
    parser.add_argument("smoke", type=Path)
    parser.add_argument("meter", type=Path)
    parser.add_argument("--rounds", default=4, type=int, choices=range(1,13))
    args = parser.parse_args()
    pair = [(args.rig,"Moro"), (args.smoke,"AppKit")]
    for j in range(args.rounds):
        for binary, program in pair[::(-1 if j % 2 else 1)]:
            trial(binary, args.meter, program, j)
