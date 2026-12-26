"""Save a backlog of distinct tiny files and check both disk and journal."""
import collections
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time

from origin import _Handler
from range_matrix import RangeServer, run_worker, process_usage


def sample(binary, meter, count=3000):
    requests = collections.Counter()
    files = {f"/control-{i}.bin": hashlib.sha256(f"file-{i}".encode()).digest() for i in range(count)}
    lock = threading.Lock()

    class Handler(_Handler):
        def do_GET(self):
            with lock:
                requests[self.path] += 1
            self._send(200, {}, files[self.path])

    with RangeServer(("127.0.0.1", 0), Handler) as server:
        server.daemon_threads = True
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(.025,))
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder / "count").write_text(str(count))
                start = time.monotonic()
                result = run_worker([meter, "--run", binary, base, tmp, "warm"], b"", timeout=180)
                elapsed = time.monotonic() - start
                assert result.returncode == 0, (result.returncode, result.stderr[-400:])
                metrics = process_usage(result.stderr.decode(errors="replace"), meter)
                assert requests == collections.Counter(files.keys())
                for name, body in files.items():
                    assert (folder / name[1:]).read_bytes() == body
                assert not list(folder.glob(".moro-*"))
                with sqlite3.connect(folder / "store") as db:
                    assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                    rows = [json.loads(row[0]) for row in db.execute("SELECT payload FROM queue WHERE id > 0")]
                db.close()
                assert len(rows) == count
                assert all(not job.get("sealed") and job.get("finished") and not job.get("issue") for job in rows)
                assert {Path(job["target"]).name for job in rows} == {name[1:] for name in files}
                print(json.dumps(dict(program=Path(binary).name, files=count, seconds=round(elapsed, 4),
                                      files_s=round(count/elapsed, 1), **metrics)), flush=True)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    sample(*sys.argv[1:])
