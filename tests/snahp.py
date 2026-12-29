"""Snahp session must retain cookies, limit redirects and ask a human."""
import base64
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs

from origin import _Handler, ThreadingHTTPServer


def verify(binary):
    visits = []
    secret = "s + à&="
    encoded = base64.b64encode(b"https://example.net/archive.zip").decode()

    twice = base64.b64encode(base64.b64encode(b"https://example.net/another.zip")).decode()

    class Handler(_Handler):
        def do_GET(self):
            visits.append(self.path)
            if self.path == "/both":
                return self._send(200, {"Set-Cookie": "acc=1; Path=/"},
                                  b'<div id=content><input name=Pass1><input name=security_code>'
                                  b'<img src="/done/CaptchaSecurityImages.php?q=1&amp;b=3"></div>')
            if self.path == "/jump":
                return self._send(302, {"Location": "https://example.com/refuse"})
            if self.path == "/cell":
                # Both the unwanted link and the challenge belong to the next cell.
                return self._send(200, {}, f'<table><tr><td id=content>{twice}'
                                  '<td>https://example.net/outside<input name=Pass1></table>'.encode())
            if self.path == "/spaced":
                return self._send(200, {}, b'<div id=content>'
                                  b'<a href="  https://example.net/a?x=3&amp;y=4   ">One</a>'
                                  b'<a href="&#9;//example.org/b&#10;">Two</a>'
                                  b'<a href="  notes.txt   ">Skip</a></div>')
            if self.path == "/image":
                return self._send(200, {}, b'<img src="//example.com/x"><input name=security_code>')
            if self.path == "/start":
                return self._send(302, {"Location": "/done/page",
                                        "Set-Cookie": "acc=1; Path=/"})
            assert self.headers["Cookie"] == "acc=1"
            if self.path == "/done/page":
                return self._send(200, {}, b"<div id=content><input NAME=Pass1 /></div>")
            assert self.path == "/done/CaptchaSecurityImages.php?q=1&b=3"
            self._send(200, {"Set-Cookie": "acc=2; Path=/"}, b"PNG")

        def do_POST(self):
            form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
            if self.path == "/both":
                if self.headers.get("Cookie") != "acc=2" or form.get("security_code") != ["a+b"]:
                    return self._send(400, {})
                if form.get("Pass1") == ["wrong"]:
                    return self.do_GET()
                assert form["Pass1"] == [secret]
                return self._send(200, {}, b'<div id=content>https://example.net/archive.zip</div>')
            assert self.path == "/done/page"
            if "Pass1" in form:
                assert self.headers["Cookie"] == "acc=1"
                assert form["Submit0"] == ["Submit"]
                if form["Pass1"] == ["wrong"]:
                    return self._send(200, {}, b"<input type=password>Incorrect")
                assert form["Pass1"] == [secret], "form encoding"
                self._send(200, {}, b"""
                    <a href="https://example.com/bogus">misdirection</a>
                    <div id="content">
                      <img src="/bogus">
                      <img src='CaptchaSecurityImages.php?q=1&amp;b=3'>
                      <input name="security_code">
                    </div>""")
            else:
                assert form == {"security_code": ["a+b"], "submit1": ["Submit"]}, "form encoding"
                assert self.headers["Cookie"] == "acc=2"
                self._send(200, {}, f"""
                    <p>https://example.com/ad</p>
                    <div id=content>
                      <script>https://example.com/tracking</script>
                      <nav>https://example.com/nav</nav>
                      <a href='https://example.com/a?x=3&amp;y=4'>here</a>
                      <p>https://mega.nz/file/id#fragment</p>
                      <div>{twice}</div>
                      <div>{encoded}</div>
                      <a href='https://lnk.snahp.eu/second'>Other</a>
                    </div>
                    <footer>https://example.com/footer</footer>""".encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                for path in ("/start", "/jump", "/image", "/both", "/spaced", "/cell"):
                    url = f"http://127.0.0.1:{server.server_port}" + path
                    result = subprocess.run([binary, url, tmp, "snahp"], capture_output=True, timeout=5)
                    if path == "/cell":
                        assert result.returncode == 0 and result.stdout == b"https://example.net/another.zip", result
                        continue
                    if path == "/spaced":
                        assert result.returncode == 0, result
                        assert result.stdout.splitlines() == [
                            b"https://example.net/a?x=3&y=4", b"https://example.org/b"], result
                        continue
                    if path == "/both":
                        assert result.returncode == 0 and result.stdout == b"https://example.net/archive.zip", result
                        assert visits.count("/done/CaptchaSecurityImages.php?q=1&b=3") == 3
                        continue
                    if path != "/start":
                        assert result.returncode == 1 and b"destination" in result.stderr, result
                        continue
                    assert result.returncode == 0, result
                    assert result.stdout.decode().splitlines() == [
                        "https://example.com/a?x=3&y=4", "https://mega.nz/file/id#fragment",
                        "https://example.net/another.zip", "https://example.net/archive.zip"], result
                    assert visits == ["/start", "/done/page", "/done/CaptchaSecurityImages.php?q=1&b=3"]
        finally:
            server.shutdown()
            thread.join()
    print("Snahp session checks passed")


if __name__ == "__main__":
    verify(sys.argv[1])
