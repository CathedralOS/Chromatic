"""Two independently pinned TLS destinations on one cookie domain."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread
import gzip
import ssl
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = ROOT / "build/targets/origin/chromatic_origin"


class Site(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, body, headers):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.server.requests.append((self.command, self.path, self.headers))
        methods = "GET, bad value" if self.path == "/bad-methods?exact" else "GET"
        fields = "X-Requested-With, bad value" if self.path == "/bad-fields?exact" else "X-Requested-With"
        headers = [("Access-Control-Allow-Origin", self.server.source), ("Access-Control-Allow-Methods", methods)]
        if self.path != "/preflight?exact":
            headers.append(("Access-Control-Allow-Headers", fields))
        self.reply(204, b"", headers)

    def do_GET(self):
        self.server.requests.append((self.command, self.path, self.headers))
        if not self.server.source:
            self.reply(200, b"<p>Source</p>", [("Content-Type", "text/html"),
                       ("Set-Cookie", "id=private; Path=/; Domain=cors.test; Secure; HttpOnly")])
            return
        if self.path == "/cancel?exact":
            self.close_connection = True
            self.server.waiting.set()
            self.connection.settimeout(5)
            try:
                if not self.connection.recv(1):
                    self.server.closed.set()
            except (ConnectionResetError, BrokenPipeError, ssl.SSLEOFError):
                self.server.closed.set()
            return
        status = 403 if self.path == "/simple?exact" else 200
        headers = [("Content-Type", "application/octet-stream"), ("X-Share", "first"), ("X-Share", "second"),
                   ("X-Private", "secret"), ("Set-Cookie", "id=overwritten; Path=/; Domain=cors.test; Secure"),
                   ("Set-Cookie2", "bad=1"), ("Access-Control-Expose-Headers", "X-Share, Set-Cookie, Set-Cookie2")]
        if self.path == "/redirect?exact":
            status = 302
            headers.append(("Location", self.server.source + "/leak"))
        if self.path == "/duplicate?exact":
            headers.append(("Access-Control-Allow-Origin", "*"))
        allowed = "https://wrong.invalid" if self.path == "/denied?exact" else self.server.source
        headers.append(("Access-Control-Allow-Origin", allowed))
        body = b"X" * 65537 if self.path in ("/large?exact", "/expansion?exact") else b"\0\xffA"
        if self.path == "/deflate?exact":
            headers.append(("Content-Encoding", "deflate"))
            body = zlib.compress(body)
        elif self.path in ("/gzip?exact", "/truncated?exact", "/trailing?exact", "/expansion?exact"):
            headers.append(("Content-Encoding", "gzip"))
            body = gzip.compress(body)
            if self.path == "/truncated?exact":
                body = body[:-1]
            elif self.path == "/trailing?exact":
                body += b"x"
        self.reply(status, body, headers)


class Cors(unittest.TestCase):
    executable = ORIGIN
    interface = ()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ca = Path(directory.name) / "ca.pem"
        key = Path(directory.name) / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-subj", "/CN=page.cors.test", "-addext",
                        "subjectAltName=DNS:page.cors.test,DNS:api.cors.test", "-days", "1",
                        "-keyout", key, "-out", self.ca], check=True, timeout=10)
        self.page = self.serve("127.0.0.1", "", key)
        self.source = f"https://page.cors.test:{self.page.server_port}"
        self.api = self.serve("127.0.0.2", self.source, key)
        self.destination = f"https://api.cors.test:{self.api.server_port}"

    def serve(self, peer, source, key):
        server = HTTPServer((peer, 0), Site)
        self.addCleanup(server.server_close)
        server.names = []
        server.requests = []
        server.source = source
        server.closed = Event()
        server.waiting = Event()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.ca, key)
        context.set_servername_callback(lambda sock, name, context: server.names.append(name))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        return server

    def check(self, mode, methods):
        self.api.names.clear()
        self.api.requests.clear()
        self.page.requests.clear()
        path = "/" + mode + "?exact"
        url = self.destination + path
        if mode == "identity":
            url = url.replace("api.cors.test", "wrong.cors.test")
        command = ["node", "tests/origin_cors.mjs", self.source, "127.0.0.1", self.ca, url, "127.0.0.2", mode, *self.interface]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, cwd=ROOT) as child:
            try:
                if mode == "cancel":
                    self.assertTrue(self.api.waiting.wait(8))
                stdout, stderr = child.communicate(input=b"cancel" if mode == "cancel" else b"", timeout=12)
                self.assertEqual((child.returncode, stdout), (0, b""), stderr[-1600:])
            finally:
                if child.poll() is None:
                    child.kill()
        page_calls = [("/seed", None)]
        if mode != "cancel":
            page_calls.append(("/check", "id=private"))
        self.assertEqual([(path, headers["Cookie"]) for _, path, headers in self.page.requests], page_calls)
        self.assertEqual([method for method, _, _ in self.api.requests], methods)
        for method, observed, headers in self.api.requests:
            self.assertEqual(observed, path)
            self.assertEqual(headers["Host"], self.destination[8:])
            self.assertEqual(headers["Origin"], self.source)
            for private in ["Referer", "Cookie", "Authorization", "Proxy-Authorization"]:
                self.assertIsNone(headers[private])
            if method == "OPTIONS":
                self.assertEqual(headers["Access-Control-Request-Method"], "GET")
                self.assertEqual(headers["Access-Control-Request-Headers"].lower(), "x-requested-with")
                self.assertIsNone(headers["X-Requested-With"])
            else:
                self.assertEqual(headers["X-Requested-With"], None if mode == "simple" else "Chromatic")
                if mode in ("gzip", "deflate", "truncated", "trailing", "expansion"):
                    self.assertEqual(headers["Accept-Encoding"], "gzip, deflate, br")
        if mode == "identity":
            self.assertEqual(self.api.names, [] if self.interface else ["wrong.cors.test"])
        else:
            self.assertEqual(self.api.names, ["api.cors.test"] * len(methods))

    def test_credential_omission_and_filtered_headers(self):
        self.check("allowed", ["OPTIONS", "GET"])
        self.check("simple", ["GET"])

    def test_bounded_decoding(self):
        for mode in ("gzip", "deflate", "truncated", "trailing", "expansion"):
            with self.subTest(mode=mode):
                self.check(mode, ["OPTIONS", "GET"])

    def test_failures(self):
        self.check("identity", [])
        self.check("no-options", [])
        for mode in ("preflight", "bad-methods", "bad-fields"):
            with self.subTest(mode=mode):
                self.check(mode, ["OPTIONS"])
        for mode in ("redirect", "denied", "duplicate", "large"):
            with self.subTest(mode=mode):
                self.check(mode, ["OPTIONS", "GET"])

    def test_cancellation(self):
        self.check("cancel", ["OPTIONS", "GET"])
        self.assertTrue(self.api.closed.wait(2))

    def test_native_scope(self):
        def field(value):
            return len(value).to_bytes(4) + value

        command = (65533).to_bytes(4)
        address = (self.destination + "/item").encode()
        tail = field(b"127.0.0.2") + field(b"\x00") + bytes(4)
        for data, expected in [(field(self.source.encode() + b"/") + tail, b""),
                               (field(address + b"#frag") + tail, b""),
                               (field(address) + tail[:-1], b""),
                               (field(address) + tail + command, b"CHO1")]:
            run = subprocess.run([self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, "cors"],
                                 input=data, capture_output=True, timeout=5)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(run.stdout, expected)
        self.assertEqual(self.page.names + self.api.names, [])


if __name__ == "__main__":
    unittest.main()
