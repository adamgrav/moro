"""Generated public file listings. No tickets, file GETs or personal state."""
import collections
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from mega import File, attr, b64
from origin import _Handler, ThreadingHTTPServer


def verify(binary):
    sample = File(111)
    handles = [b64(i.to_bytes(6, "big")) for i in range(72)]
    rows = {}
    calls = []
    observed = collections.Counter()
    for i, handle in enumerate(handles):
        part = i % 70
        name = f"Prints.part{part + 1}.rar" if part < 2 else f"Image-{i}.png"
        rows[handle] = {"s": 111, "at": attr(name, bytes(range(16)))}
    changed = {"s": 111, "at": attr("Renamed.txt", bytes(range(16)))}

    latest = {"s": 111, "at": attr("Refreshed.txt", bytes(range(16)))}

    class Handler(_Handler):
        def do_GET(self):
            calls.append("unexpected file request")
            self._send(400, {})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert all(item == {"a": "g", "p": item["p"]} for item in payload)
            calls.append([item["p"] for item in payload])
            response = []
            for key in calls[-1]:
                observed[key] += 1
                if key == handles[2] and observed[key] == 4:
                    response.append(-9)
                elif key == handles[3] and observed[key] == 4:
                    response.append(latest)
                elif key == handles[69] and observed[key] == 2:
                    response.append(-9)
                elif key == handles[17] and observed[key] >= 2:
                    response.append(changed)
                else:
                    response.append(rows[key])
            self._send(200, {}, json.dumps(response).encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as work:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        folder = Path(work)
        try:
            for name, group in [("first", handles[:70]), ("second", handles[70:])]:
                (folder/name).write_text("\n".join(f"https://mega.nz/file/{key}#{sample.key}" for key in group))
            api = f"http://127.0.0.1:{server.server_port}"
            proc = subprocess.run([binary, api, work, "recheck-files"], capture_output=True, timeout=30)
            assert not proc.returncode, (proc, len(calls))
            assert sum(calls, []) == handles * 3 + handles[2:4]
            for file in folder.glob("direct.db*"):
                assert sample.key.encode() not in file.read_bytes()
            assert not list(folder.glob(".moro-*"))
            print("MEGA direct listings, HTTP request counts", 4, len(calls) - 5, "over two refreshes")
            assert list(map(len,calls)) == [32, 32, 6, 2] * 3 + [2], len(calls)
        finally:
            server.shutdown()
            thread.join()
    print("Bulk recheck kept file IDs, rename, recovery and separate multipart sets through restart")


if __name__ == "__main__":
    verify(sys.argv[1])
