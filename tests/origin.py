"""Deterministic loopback HTTP origin fixture for download tests."""
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import time
from urllib.parse import urlsplit


DATA = bytes(range(256)) * 1024
# Exercise several full 256 KiB callback buffers with a non-aligned tail.
UNEVEN = b"".join(bytes([i]) + DATA for i in range(7)) + b"last"
ETAG = '"%s"' % hashlib.sha256(DATA).hexdigest()


def _range(value, total):
    if not value or not value.lower().startswith("bytes="):
        return None
    spec = value[6:].strip()
    if "," in spec or "-" not in spec:
        return None
    a, b = (x.strip() for x in spec.split("-", 1))
    try:
        if not a:
            n = int(b)
            if n <= 0:
                return ("bad", 0, 0)
            return ("ok", max(0, total - n), total - 1)
        start, end = int(a), total - 1 if not b else int(b)
        if start < 0 or end < 0:
            return None
        if start >= total or end < start:
            return ("bad", 0, 0)
        return ("ok", start, min(end, total - 1))
    except ValueError:
        return None


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        self._handle(True)

    def do_HEAD(self):
        self._handle(False)

    def _send(self, status, headers, body=b"", length=None, send_body=True):
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body) if length is None else length))
        self.end_headers()
        if send_body and body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _handle(self, send_body):
        path = urlsplit(self.path).path
        if path == "/uneven":
            return self._send(200, {}, UNEVEN, send_body=send_body)
        if path == "/too-big":
            self.close_connection = True
            return self._send(200, {"Connection": "close"}, b"hello", 2**60, send_body)
        if path == "/tail":
            # The prefix is complete. A single conditional byte is enough.
            if self.headers.get("Range") != "bytes=2-" or self.headers.get("If-Range") != '"stable"':
                return self._send(416, {"Content-Range": "bytes */3"}, send_body=send_body)
            return self._send(206, {"ETag": '"stable"', "Content-Range": "bytes 2-2/3"},
                              b"d", send_body=send_body)
        if path == "/redirect":
            return self._send(302, {"Location": "/file"}, send_body=send_body)
        if path == "/later":
            return self._send(503, {"Retry-After": self.date_time_string(time.time() + 3600)}, send_body=send_body)
        if path == "/earlier":
            return self._send(429, {"Retry-After": self.date_time_string(time.time() - 60)}, send_body=send_body)
        if path == "/busy-redirect":
            return self._send(302, {"Retry-After": "42", "Location": "/no-delay"}, send_body=send_body)
        if path == "/no-delay":
            return self._send(503, {}, send_body=send_body)
        if path == "/busy":
            return self._send(429, {"Retry-After": "2"}, send_body=send_body)
        if path not in ("/file", "/ignore", "/wrong", "/drop", "/named"):
            return self._send(404, {}, send_body=send_body)
        headers = {"ETag": ETAG, "Accept-Ranges": "bytes"}
        rng = self.headers.get("Range")
        if_range = self.headers.get("If-Range")
        if path == "/ignore" or (if_range is not None and if_range.strip() != ETAG):
            rng = None
        parsed = _range(rng, len(DATA)) if rng is not None else None
        if rng is not None and parsed is None:
            rng = None
        if rng is not None and parsed[0] == "bad":
            return self._send(416, {"ETag": ETAG, "Content-Range": "bytes */%d" % len(DATA)}, send_body=send_body)
        if rng is not None:
            _, start, end = parsed
            if path == "/wrong":
                start = start + 1 if start + 1 < len(DATA) else start - 1
                end = max(end, start)
            headers["Content-Range"] = "bytes %d-%d/%d" % (start, end, len(DATA))
            return self._send(206, headers, DATA[start:end + 1], send_body=send_body)
        if path == "/named":
            headers["Content-Disposition"] = 'attachment; filename="Original.part1.rar"'
        if path in ("/drop", "/named") and send_body:
            self.close_connection = True
            headers["Connection"] = "close"
            return self._send(200, headers, DATA[:len(DATA) // 2], len(DATA), send_body)
        return self._send(200, headers, DATA, send_body=send_body)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


@contextmanager
def serve(handler=_Handler):
    server = _Server(("127.0.0.1", 0), handler)
    host, port = server.server_address[:2]
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield "http://%s:%d" % (host, port)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
