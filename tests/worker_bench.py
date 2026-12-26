"""Compare single-stream workers on generated files with process-only sampling.

The optional peer requires an existing macOS JDownloader installation. Only
program resources go to the scratch directory. The headless JVM has a private
home, blank queue, disabled clipboard and a single permitted loopback origin.
"""
import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

from idle import interval

MIB = 1024**2
LENGTH = 160
RATE = 64
BLOCK = bytes(range(256)) * 4096
NAMES = [f"control-{n}.bin" for n in range(5)]


def now():
    # Match the mach_absolute_time() epoch of the rusage sampler.
    return time.clock_gettime_ns(time.CLOCK_UPTIME_RAW)


def peer(installation, work, endpoint, idle):
    root = installation.resolve()
    if root.suffix == ".app":
        root = root.parent
    bundle = root / ".install4j/jre.bundle/Contents/Home"
    if not (bundle / "bin/java").is_file() or not (root / "Core.jar").is_file():
        raise ValueError("Expected the macOS JDownloader directory with its bundled Java runtime")
    for item in ("JDownloader.jar", "Core.jar", "build.json", "libs", "jd", "themes",
                 "translations", "extensions", "licenses", "license.txt", "jre"):
        src = bundle if item == "jre" else root / item
        if src.is_symlink() or not src.resolve().is_relative_to(root):
            raise ValueError(f"Unexpected program location for {item}")
        if src.is_dir():
            shutil.copytree(src, work / item, symlinks=True)
        else:
            shutil.copy2(src, work / item)
    for directory in ("cfg", "Downloads", "tmp"):
        (work / directory).mkdir(mode=0o700)

    def preferences(key, **data):
        (work / "cfg" / f"org.jdownloader.{key}.json").write_text(json.dumps(data))

    preferences("settings.GraphicalUserInterfaceSettings",
                clipboardmonitored=False, clipboardmonitorprocesshtmlflavor=False)
    preferences("settings.GeneralSettings", defaultdownloadfolder=str(work / "Downloads"),
                maxsimultanedownloads=1, maxchunksperfile=1, maxdownloadsperhostenabled=True,
                maxsimultanedownloadsperhost=1, downloadspeedlimitenabled=False)
    for package in ("settings", "gui.views.linkgrabber.addlinksdialog"):
        preferences(package + ".LinkgrabberSettings", linkgrabberautoconfirmenabled=not idle,
                    linkgrabberautostartenabled=not idle, autoconfirmdelay=1500, autoconfirmmaxdelay=2500)
    java = work / "jre/bin/java"
    profile = Path(__file__).with_name("worker.sb").resolve()
    cmd = ["/usr/bin/sandbox-exec", "-D", f"BIN={java}", "-D", f"WORK={work}",
           "-D", f"ENDPOINT=localhost:{endpoint}", "-f", profile, java,
           "-Djava.net.preferIPv4Stack=true", f"-Duser.home={work}", f"-Djava.io.tmpdir={work}/tmp",
           "-Djava.awt.headless=true", "-Dapple.awt.UIElement=true", "-Xmx512m", "-XX:-UsePerfData",
           "-jar", "JDownloader.jar", "-norestart", "-n", "-console"]
    if not idle:
        cmd.extend(["-add-links", *(f"directhttp://http://127.0.0.1:{endpoint}/{n}" for n in NAMES)])
    env = {"HOME": str(work), "TMPDIR": str(work / "tmp"), "PATH": "/usr/bin:/bin",
           "LANG": "en_US.UTF-8", "USER": "benchmark"}
    return cmd, env, work / "Downloads"


@contextmanager
def worker(args, name, port, obs, idle=False):
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="moro-bench-") as tmp:
        work = Path(tmp)
        if name in ("Moro", "AppKit"):
            url = f"http://127.0.0.1:{port}"
            if idle or name == "AppKit":
                params = [work, url, "", "idle-long" if idle else "active"]
            else:
                params = [url, work, "warm"]
            cmd = [args.probe.resolve(), *params]
            env, dest = None, work
        else:
            cmd, env, dest = peer(args.jdownloader, work, port, idle)
        start = now()
        proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        sampler = None
        try:
            sampler = subprocess.Popen([args.sampler.resolve(), str(proc.pid), "100" if idle else "25"], stdout=obs)
            yield proc, dest, start
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if sampler is not None:
                try:
                    if sampler.wait(timeout=4):
                        raise RuntimeError("Resource sampler failed")
                finally:
                    if sampler.poll() is None:
                        sampler.kill()
                        sampler.wait()


def metrics(rows, start, end):
    a, b = [min(rows, key=lambda row: abs(timestamp - row[0])) for timestamp in (start, end)]
    if abs(start - a[0]) > 60_000_000 or abs(end - b[0]) > 60_000_000 or b[0] <= a[0]:
        raise RuntimeError("Missing or poorly aligned process samples")
    peak = max(row[5] for row in rows if a[0] <= row[0] <= b[0])
    return dict(cpu_s=round((b[1] - a[1]) / 1e9, 4), footprint_mib=round(peak / MIB, 2),
                energy_j=round((b[2] - a[2]) / 1e9, 3) if b[2] else None,
                interrupt_wakeups=b[3] - a[3], disk_write_mib=round((b[6] - a[6]) / MIB, 2),
                instructions_billion=round((b[7] - a[7]) / 1e9, 3) if b[7] else None)


def session(args, name, sequence):
    sent, saved = {}, {}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        # The headless peer closes idle keepalive sockets on shutdown.
        def handle(self):
            try:
                super().handle()
            except (ConnectionResetError, BrokenPipeError):
                return

        def do_HEAD(self):
            self.do_GET(head=True)

        def do_GET(self, head=False):
            filename = self.path[1:]
            if filename not in NAMES:
                return self.send_error(404)
            span = self.headers.get("Range", "")
            assert span in ("", "bytes=0-")
            self.send_response(206 if span else 200)
            self.send_header("Content-Length", str(LENGTH * MIB))
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("ETag", '"fixed"')
            if span:
                self.send_header("Content-Range", f"bytes 0-{LENGTH * MIB - 1}/{LENGTH * MIB}")
            self.end_headers()
            if head:
                return
            # Give the previous fsync and the sampler time to catch up.
            time.sleep(.2)
            start = now()
            for i in range(LENGTH):
                delay = (i + 1) / RATE - (now() - start) / 1e9
                if delay > 0:
                    time.sleep(delay)
                self.wfile.write(BLOCK)
            assert filename not in sent
            sent[filename] = start

    expected = hashlib.sha256()
    for _ in range(LENGTH):
        expected.update(BLOCK)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryFile() as obs:
        thread = threading.Thread(target=server.serve_forever, args=(.02,))
        thread.start()
        try:
            with worker(args, name, server.server_port, obs) as (proc, dest, began):
                while now() - began < 120 * 10**9:
                    # Only the final names count. A client can preallocate temporary files.
                    try:
                        for file in dest.rglob("control-*.bin"):
                            if file.name not in saved and file.stat().st_size == LENGTH * MIB:
                                with file.open("rb+") as stream:
                                    os.fsync(stream.fileno())
                                saved[file.name] = (now(), file)
                    except FileNotFoundError:
                        continue
                    if len(saved) == len(NAMES):
                        break
                    if proc.poll() is not None:
                        raise RuntimeError(f"{name} exited with {proc.returncode} after {len(saved)} files")
                    time.sleep(.005)
                else:
                    raise RuntimeError(f"{name} timed out after {len(sent)} responses and {len(saved)} files")
                time.sleep(.15)
                assert set(sent) == set(saved) == set(NAMES)
                for _, file in saved.values():
                    with file.open("rb") as stream:
                        actual = hashlib.sha256()
                        for chunk in iter(lambda: stream.read(MIB), b""):
                            actual.update(chunk)
                        assert actual.digest() == expected.digest()
        finally:
            server.shutdown()
            thread.join()
        obs.seek(0)
        rows = [list(map(int, line.split())) for line in obs.read().splitlines()]
        previous = began
        for position, (filename, start) in enumerate(sorted(sent.items(), key=lambda pair: pair[1]), 1):
            end = saved[filename][0]
            assert start >= previous and end > start
            previous = end
            phase = "cold" if position == 1 else "warmup" if position == 2 else "steady"
            print(json.dumps(dict(program=name, session=sequence, position=position, phase=phase, mib=LENGTH, cap=RATE,
                                  start_s=round((start - began) / 1e9, 3),
                                  mib_s=round(LENGTH * 1e9 / (end - start), 2),
                                  **metrics(rows, start, end))), flush=True)


def idle_peer(args, name):
    with tempfile.TemporaryFile() as obs:
        with worker(args, name, 1, obs, idle=True) as (proc, _, _):
            try:
                code = proc.wait(timeout=181)
                raise RuntimeError(f"Peer exited with {code}")
            except subprocess.TimeoutExpired:
                pass
        obs.seek(0)
        rows = obs.read().splitlines()
        start = int(rows[0].split()[0])
        # Fresh profiles can still be initializing after 60 seconds.
        for end in (120, 150, 180):
            before = b"\n".join(r for r in rows if int(r.split()[0]) <= start + end * 10**9)
            print(json.dumps(dict(program=name, end_s=end, **interval(before, 30))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("sampler", type=Path)
    parser.add_argument("--jdownloader", type=Path, help="opt in using the installed program files")
    parser.add_argument("--idle", action="store_true", help="measure inactive clients using the smoke executable")
    args = parser.parse_args()
    if args.idle:
        if not args.jdownloader:
            parser.error("--idle needs --jdownloader (for Moro see just bench-idle)")
        for tool in ("Moro", "JD"):
            idle_peer(args, tool)
    else:
        order = ["Moro", "JD", "JD", "Moro"] if args.jdownloader else ["Moro"]
        for sequence, tool in enumerate(order, 1):
            session(args, tool, sequence)
