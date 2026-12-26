import http.client
import unittest
from urllib.parse import urlsplit
import origin


class OriginTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._ctx = origin.serve()
        cls.base = cls._ctx.__enter__()
        parts = urlsplit(cls.base)
        cls.host, cls.port = parts.hostname, parts.port

    @classmethod
    def tearDownClass(cls):
        cls._ctx.__exit__(None, None, None)

    def request(self, method, path, headers=None):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request(method, path, headers=headers or {})
            response = conn.getresponse()
            return response, response.read()
        finally:
            conn.close()

    def test_file_and_head(self):
        self.assertEqual((self.host, self.port > 0), ("127.0.0.1", True))
        self.assertEqual(origin.DATA, bytes(range(256)) * 1024)
        response, body = self.request("GET", "/file")
        self.assertEqual((response.status, body), (200, origin.DATA))
        self.assertEqual(response.getheader("Content-Length"), str(len(origin.DATA)))
        etag = response.getheader("ETag")
        self.assertTrue(etag.startswith('"') and etag.endswith('"'))
        response, body = self.request("HEAD", "/file")
        self.assertEqual((response.status, body), (200, b""))
        self.assertEqual(response.getheader("Content-Length"), str(len(origin.DATA)))
        self.assertEqual(response.getheader("ETag"), etag)

    def test_ranges(self):
        n = len(origin.DATA)
        response, body = self.request("GET", "/file", {"Range": "bytes=100-"})
        self.assertEqual((response.status, body), (206, origin.DATA[100:]))
        self.assertEqual(response.getheader("Content-Range"), "bytes 100-%d/%d" % (n - 1, n))
        etag = response.getheader("ETag")
        response, body = self.request("GET", "/file", {"Range": "bytes=5-9", "If-Range": etag})
        self.assertEqual((response.status, body), (206, origin.DATA[5:10]))
        response, body = self.request("GET", "/file", {"Range": "bytes=5-9", "If-Range": '"other"'})
        self.assertEqual((response.status, body), (200, origin.DATA))
        response, body = self.request("GET", "/file", {"Range": "bytes=%d-" % n})
        self.assertEqual((response.status, body), (416, b""))
        self.assertEqual(response.getheader("Content-Range"), "bytes */%d" % n)

    def test_ignore_wrong_drop(self):
        n = len(origin.DATA)
        response, body = self.request("GET", "/ignore", {"Range": "bytes=100-"})
        self.assertEqual((response.status, body), (200, origin.DATA))
        self.assertEqual(response.getheader("ETag"), origin.ETAG)
        response, body = self.request("GET", "/wrong", {"Range": "bytes=100-"})
        self.assertEqual(response.status, 206)
        span, total = response.getheader("Content-Range")[6:].split("/")
        start, end = (int(x) for x in span.split("-"))
        self.assertEqual((int(total), start != 100), (n, True))
        self.assertEqual(body, origin.DATA[start:end + 1])
        conn = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            conn.request("GET", "/drop")
            response = conn.getresponse()
            self.assertEqual(response.getheader("Content-Length"), str(n))
            self.assertEqual(response.getheader("ETag"), origin.ETAG)
            with self.assertRaises(http.client.IncompleteRead) as caught:
                response.read()
            self.assertEqual(caught.exception.partial, origin.DATA[:n // 2])
        finally:
            conn.close()
        response, body = self.request("GET", "/drop", {"Range": "bytes=%d-" % (n // 2)})
        self.assertEqual((response.status, body), (206, origin.DATA[n // 2:]))

    def test_redirect_busy_missing(self):
        response, body = self.request("GET", "/redirect")
        self.assertEqual((response.status, response.getheader("Location"), body), (302, "/file", b""))
        response, body = self.request("GET", "/busy")
        self.assertEqual((response.status, response.getheader("Retry-After"), body), (429, "2", b""))
        response, body = self.request("GET", "/missing")
        self.assertEqual((response.status, body), (404, b""))
