"""Drive the whole private AppKit workflow with simulated public hosts.

A fixture *supplies* known verification answers. No recognition or live
service is involved. These are the same controls the desktop user sees.
"""
import base64
import collections
import hashlib
import io
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs, urlsplit
import zipfile

from mega import File, SHARE, aes, attr, b64
from origin import _Handler, ThreadingHTTPServer
from rar_session import EXPECTED, SETS

PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIW2P4//8/AwAI/AL+"
    "KDvGWQAAAABJRU5ErkJggg==")
FOLDER = "https://mega.nz/folder/zzzzzzzz#" + b64(SHARE)


def archives(corpus):
    if corpus is None:
        buffer = io.BytesIO()
        data = "Tangerine 🍊\n".encode()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("Notes.txt", data)
        return {"Film.zip": buffer.getvalue()}, {"Notes.txt": hashlib.sha256(data).hexdigest()}
    name = "cmdr5_volumes_header_encrypted"
    parts = {f"Film.part{i}.rar": (corpus / name / f"{name}.part{i}.rar").read_bytes()
             for i in range(1, 4)}
    assert hashlib.sha256(b"".join(parts.values())).hexdigest() == SETS[name]
    return parts, EXPECTED


def direct_set(binary, extractor, corpus, case):
    """Repeat one pending, saved or failed direct link. Extract the complete set once."""
    parts, expected = archives(corpus)
    files = {f"node{i:04d}": File(len(data), name, data, i)
             for i, (name, data) in enumerate(parts.items())}
    lookups, tickets, gets = (collections.Counter() for _ in range(3))

    class Handler(_Handler):
        def do_POST(self):
            assert urlsplit(self.path).path == "/cs" and not self.headers.get("Cookie")
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply = []
            for item in request:
                key = item["p"]
                f = files[key]
                info = {"s": len(f.data), "at": f.attr}
                if "g" in item:
                    tickets[key] += 1
                    info["g"] = base + "/blob/" + key
                else:
                    lookups[key] += 1
                    if case == "outage" and lookups[key] <= (2 if key == "node0000" else 1):
                        info = -11
                    if case == "unavailable" and key == "node0000" and lookups[key] <= 2:
                        info = -11
                    if case == "initial" and key == "node0000" and lookups[key] == 1:
                        info = -11
                    if case == "interrupted" and key == "node0001" and lookups[key] == 1:
                        info = -11
                    if case == "miss" and key == "node0000" and lookups[key] == 1:
                        info = -9
                reply.append(info)
            self._send(200, {}, json.dumps(reply).encode())

        def do_GET(self):
            assert not self.headers.get("Cookie")
            _, route, key, span = self.path.split("/")
            f = files[key]
            assert route == "blob" and span == f"0-{len(f.data) - 1}"
            gets[key] += 1
            self._send(200, {}, f.content)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as tmp:
        base = f"http://127.0.0.1:{server.server_port}"
        root = Path(tmp).resolve()
        (root / "test-key").write_bytes(secrets.token_bytes(32))
        links = [f"https://mega.nz/file/{key}#{f.key}" for key, f in files.items()]
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            (root / "one").write_text(links[0])
            complete = "\n".join(reversed(links))
            recovering = case in ("interrupted", "initial", "unavailable", "outage")
            if case == "overlap":
                steps = [(case, complete)]
            elif recovering:
                steps = [(case, complete), ("restored", "")]
                if case in ("unavailable", "outage"):
                    steps.insert(0, ("miss", links[0]))
            else:
                steps = [(case, links[0]), ("retry" if case == "miss" else "add", complete)]
            counts = {"node0000": 1 if case in ("overlap", "interrupted") else 2,
                      "node0001": 2 if case in ("interrupted", "outage") else 1,
                      "node0002": 2 if case == "outage" else 1}
            if case in ("unavailable", "outage"):
                counts["node0000"] = 3
            for mode, value in steps:
                (root / "post").write_text(value)
                p = subprocess.run([binary, str(root), base, extractor, "outline-parts-" + mode],
                                   capture_output=True, timeout=30)
                assert p.returncode == 0, (mode, p.returncode, p.stderr[-900:], lookups, tickets, gets)
                journal = b"".join(f.read_bytes() for f in root.glob("store*"))
                for secret in ("test_password_1", *links, *(f.key for f in files.values())):
                    assert secret.encode() not in journal + p.stdout + p.stderr
                if recovering and mode == case:
                    assert lookups == counts
                    assert not tickets and not gets and not list(root.glob("Film*"))
                if mode in ("save", "miss"):
                    assert lookups == {"node0000": 1} and not tickets and not gets
                    assert not list(root.glob("Film*"))
            assert lookups == counts
            assert tickets == gets == dict.fromkeys(files, 1)
            for name, data in parts.items():
                assert (root / name).read_bytes() == data
            got = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (root / "Film").iterdir()}
            assert got == expected and not list(root.rglob(".moro-*"))
        finally:
            server.shutdown()
            thread.join()
    flow = "retry → restart → Stash" if recovering else "repeat all parts → filtered selection"
    print(f"AppKit direct MEGA part ({case}) → {flow} → RAR5 passed")


def verify(binary, extractor, corpus, mode=""):
    parts, expected = archives(corpus)
    directory_key = bytes(range(36, 52))
    nodes = [{"h": "root0000", "p": "", "t": 1, "a": attr("Set", directory_key),
              "k": "root0000:" + b64(aes(directory_key, SHARE, "ecb"))}]
    payloads = {}
    inputs = [("Omit.bin", b"unselected"), *reversed(list(parts.items()))]
    for i, (name, data) in enumerate(inputs):
        f = File(len(data), name, data, i)
        handle = f"node{i:04d}"
        nodes.append({"h": handle, "p": "root0000", "t": 0, "a": f.attr, "s": len(data),
                      "k": "root0000:" + b64(aes(f.raw, SHARE, "ecb"))})
        payloads[handle] = f
    steps = collections.Counter()
    downloads = collections.Counter()

    class Handler(_Handler):
        def do_GET(self):
            if self.path in ("/cancel", "/skip", "/unexpected"):
                steps[self.path] += 1
                return self._send(200, {}, b'<div id=content><input name=Pass1></div>')
            if self.path == "/fixture":
                steps["page"] += 1
                return self._send(200, {"Set-Cookie": "session=fixture; Path=/"},
                                  b'<div id=content><input name=Pass1><input name=security_code>'
                                  b'<img src="/CaptchaSecurityImages.php"></div>')
            if self.path == "/CaptchaSecurityImages.php":
                assert self.headers["Cookie"] == "session=fixture"
                steps["image"] += 1
                return self._send(200, {"Content-Type": "image/png"}, PIXEL)
            assert not self.headers.get("Cookie")
            _, path, handle, span = self.path.split("/")
            assert path == "data" and handle != "node0000"
            content = payloads[handle].content
            assert span == f"0-{len(content) - 1}"
            downloads[handle] += 1
            if handle == "node0001" and downloads[handle] == 1:
                return self._send(509, {"X-MEGA-Time-Left": "2"})
            return self._send(200, {}, content)

        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/fixture":
                steps["answers"] += 1
                assert self.headers["Cookie"] == "session=fixture"
                fields = parse_qs(raw.decode())
                assert fields["Pass1"] == ["fixture origin + &"] and fields["security_code"] == ["AB42"]
                encoded = base64.b64encode(FOLDER.encode()).decode()
                return self._send(200, {}, f"<div id=content><pre>{encoded}</pre></div>".encode())
            assert not self.headers.get("Cookie")
            path = urlsplit(self.path)
            assert path.path == "/cs" and parse_qs(path.query)["n"] == ["zzzzzzzz"]
            [item] = json.loads(raw)
            if item["a"] == "f":
                steps["folder"] += 1
                response = {"f": nodes}
            else:
                assert item["a"] == "g" and item["ssl"] == 2 and item["n"] != "node0000"
                f = payloads[item["n"]]
                response = {"s": len(f.data), "at": f.attr, "g": base + "/data/" + item["n"]}
            self._send(200, {"Content-Type": "application/json"}, json.dumps([response]).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                parent = root / "Set"
                parent.mkdir()
                collision = parent / "Film"
                collision.mkdir()
                (collision / "keep").write_text("belongs to someone else")
                result = subprocess.run([binary, str(root), base, extractor, mode],
                                        capture_output=True, timeout=25)
                assert result.returncode == 0, (result.returncode, result.stderr[-900:], steps, downloads)
                assert steps == {**dict.fromkeys(("page", "image", "answers", "folder"), 2 if mode else 1),
                                 "/cancel": 1, "/skip": 1}, steps
                assert downloads == {h: 2 if h == "node0001" else 1 for h in list(payloads)[1:]}
                assert not (parent / "Omit.bin").exists()
                for name, data in parts.items():
                    assert (parent / name).read_bytes() == data
                assert (parent / "Film/keep").read_text() == "belongs to someone else"
                got = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (parent / "Film-1").iterdir()}
                assert got == expected, got
                assert not list(root.rglob(".moro-*"))
                journal = b"".join(p.read_bytes() for p in root.glob("store*"))
                for value in ("fixture origin", "test_password_1", "AB42", "session=fixture", FOLDER,
                              b64(SHARE), *(f.key for f in payloads.values())):
                    assert value.encode() not in journal + result.stdout + result.stderr
        finally:
            server.shutdown()
            thread.join()
    print("AppKit protected post → folder selection → quota retry → verified",
          "encrypted multipart RAR5" if corpus else "ZIP", "extraction passed", mode)


if __name__ == "__main__":
    inputs = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    for case in (("", "split", "conflict") if inputs else ("",)):
        verify(sys.argv[1], sys.argv[2], inputs, case)
    if inputs:
        for case in ("save", "overlap", "miss", "interrupted", "initial", "unavailable", "outage"):
            direct_set(sys.argv[1], sys.argv[2], inputs, case)
