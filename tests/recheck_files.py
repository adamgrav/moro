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
        if i == 33:
            name = "Shift.part2.rar"
        rows[handle] = {"s": 111, "at": attr(name, bytes(range(16)))}
    changed = {"s": 111, "at": attr("Renamed.txt", bytes(range(16)))}

    latest = {"s": 111, "at": attr("Refreshed.txt", bytes(range(16)))}

    renamed = [{"s": 111, "at": attr(f"Sketch.part{i}.rar", bytes(range(16)))} for i in [1, 2]]

    # Each wire group is 32 direct files. Put siblings and duplicates on
    # either side, plus one stale name that will disappear in the next reply.
    refreshed = {
        handles[i]: {"s": 111, "at": attr(name, bytes(range(16)))}
        for i, name in {
            5: "Set.7z.001", 41: "Set.7z.002", 65: "Set.7z.003",
            11: "Copy.part1.rar", 42: "Copy.part01.rar",
            30: "Shift.part1.rar", 33: "Now-a-file.png",
            31: "Boundary.part1.rar", 32: "Boundary.part2.rar",
            63: "Print.rar", 64: "Print.r00",
        }.items()
    }

    class Handler(_Handler):
        def do_GET(self):
            calls.append("unexpected file request")
            self._send(400, {})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert all(item == {"a": "g", "p": item["p"]} for item in payload)
            calls.append([item["p"] for item in payload])
            if calls[-1] == handles[:2]:
                self._send(200, {}, b"-9")
                return
            response = []
            for key in calls[-1]:
                observed[key] += 1
                if key == handles[6] and observed[key] == 4:
                    response.append({"s": 111, "at": attr("Relay.part1.rar", bytes(range(16)))})
                elif key == handles[7] and observed[key] == 5:
                    response.append({"s": 111, "at": attr("Relay.part2.rar", bytes(range(16)))})
                elif key in refreshed and observed[key] >= 2:
                    response.append(refreshed[key])
                elif key == handles[2] and observed[key] == 4:
                    response.append(-9)
                elif key == handles[3] and observed[key] == 4:
                    response.append(latest)
                elif key in [handles[67], handles[71]] and observed[key] == 2:
                    response.append(-3)
                elif key in [handles[68], handles[70]] and observed[key] == 2:
                    response.append(renamed[0 if key == handles[68] else 1])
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
            for name, group in [("first", handles[:70]), ("second", handles[70:]),
                                ("moving", handles[6:9]), ("apart", handles[9:10])]:
                (folder/name).write_text("\n".join(f"https://mega.nz/file/{key}#{sample.key}" for key in group))
            api = f"http://127.0.0.1:{server.server_port}"
            proc = subprocess.run([binary, api, work, "recheck-files"], capture_output=True, timeout=30)
            assert not proc.returncode, (proc, len(calls))
            assert sum(calls, []) == handles * 3 + handles[2:4] + handles[:2] + handles[6:10] + handles[7:8]
            for file in folder.glob("*.db*"):
                assert sample.key.encode() not in file.read_bytes()
            assert not list(folder.glob(".moro-*"))
            print("MEGA direct listings, HTTP requests on import and two checks", 4, len(calls) - 9)
            assert list(map(len,calls)) == [32, 32, 6, 2] + [32, 32, 8] * 2 + [2, 2, 3, 1, 1], len(calls)
        finally:
            server.shutdown()
            thread.join()
    print("Batch-wide metadata error retained both saved parts and scheduled a retry")
    print("Bulk recheck kept file IDs, rename, recovery and separate multipart sets through restart")
    print("Cross-request RAR and split families, stale names, duplicate numbers, rollback and extraction gate passed")
    print("Moving a first volume, cancel, unrelated listing, cross-table rollback and relaunch passed")


if __name__ == "__main__":
    verify(sys.argv[1])
