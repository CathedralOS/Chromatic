"""Independently pinned TLS destinations on one cookie domain."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread
import gzip
import select
import socket
import ssl
import subprocess
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = ROOT / "build/targets/origin/chromatic_origin"
FIRST_BYTE = 2 ** 32 + 3


def field(value):
    return len(value).to_bytes(4) + value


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
        if self.command == "GET" and self.path == "/stream-stop-head?exact":
            # Keep the entire body pending. A stopped consumer must
            # release its socket without waiting for an idle deadline.
            self.watch_close(2)
            return
        if self.command == "GET" and self.path == "/stream-prefix?exact":
            self.wfile.write(body[:65536])
            if self.server.release.wait(5):
                self.wfile.write(body[65536:])
            else:
                self.close_connection = True
            return
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
            if self.path not in ("/stream-stop-data?exact", "/stream-error?exact", "/stream-abort?exact",
                                 "/stream-denied?exact", "/stream-permit-break?exact",
                                 "/put-break?exact", "/put-error?exact", "/put-abort?exact", "/range-stop?exact", "/range-abort?exact"):
                raise
            self.close_connection = True

    def watch_close(self, seconds):
        self.close_connection = True
        self.server.waiting.set()
        self.connection.settimeout(seconds)
        try:
            if not self.connection.recv(1):
                self.server.closed.set()
        except (ConnectionResetError, BrokenPipeError, ssl.SSLEOFError):
            self.server.closed.set()
        except TimeoutError:
            # The UDP client can disappear before nginx learns of it.
            pass

    def do_OPTIONS(self):
        self.server.requests.append((self.command, self.path, self.headers))
        if self.path.startswith("/dashboard/"):
            fields = "X-Other" if self.path == "/dashboard/denied?exact" else "If-None-Match"
            self.reply(204, b"", [("Access-Control-Allow-Origin", self.server.source),
                                  ("Access-Control-Allow-Headers", fields), ("Access-Control-Max-Age", "600")])
            return
        if self.path == "/jump/preflight":
            self.reply(307, b"", [("Location", self.server.relay + "/middle/preflight"),
                                  ("Access-Control-Allow-Origin", self.server.source),
                                  ("Access-Control-Allow-Headers", "X-Requested-With")])
            return
        if self.path.startswith("/range-"):
            fields = "X-Other" if self.path == "/range-denied?exact" else "If-Range"
            self.reply(204, b"", [("Access-Control-Allow-Origin", self.server.source),
                                  ("Access-Control-Allow-Methods", "GET"), ("Access-Control-Allow-Headers", fields)])
            return
        if self.path.startswith("/put-"):
            methods = "GET" if self.path == "/put-method?exact" else "PUT"
            fields = "X-Requested-With" if self.path == "/put-field?exact" else "Content-Type"
            self.reply(204, b"", [("Access-Control-Allow-Origin", self.server.source),
                                  ("Access-Control-Allow-Methods", methods), ("Access-Control-Allow-Headers", fields)])
            return
        methods = "GET, bad value" if self.path == "/bad-methods?exact" else "GET"
        fields = "X-Requested-With, bad value" if self.path == "/bad-fields?exact" else "X-Requested-With"
        headers = [("Access-Control-Allow-Origin", self.server.source), ("Access-Control-Allow-Methods", methods)]
        if self.path not in ("/preflight?exact", "/stream-preflight?exact"):
            headers.append(("Access-Control-Allow-Headers", fields))
        headers.append(("Access-Control-Max-Age", "0" if self.path == "/stream-permit-zero?exact" else "120"))
        self.reply(204, b"", headers)

    def do_PUT(self):
        self.close_connection = True
        self.server.requests.append((self.command, self.path, self.headers))
        length = int(self.headers["Content-Length"])
        self.server.uploads.append(self.rfile.read(length))
        allowed = "https://unrelated.test" if self.path == "/put-denied?exact" else self.server.source
        headers = [("Access-Control-Allow-Origin", allowed), ("Access-Control-Expose-Headers", "X-Share, Set-Cookie"),
                   ("X-Share", "saved"), ("X-Private", "secret"),
                   ("Set-Cookie", "id=overwritten; Path=/; Domain=cors.test; Secure")]
        if self.path in ("/put-307?exact", "/put-308?exact", "/put-421?exact"):
            self.reply(int(self.path[5:8]), b"refused", headers + [("Location", self.server.source + "/leak")])
            return
        self.reply(200, gzip.compress(bytes(range(256)) * 513), headers + [("Content-Encoding", "gzip")])

    def events(self):
        resumed = "Last-Event-ID" in self.headers
        rejected = self.path == "/events-denied?exact" or (resumed and self.path == "/events-revoked?exact")
        media = "application/json" if self.path == "/events-mime?exact" else "text/event-stream; charset=utf-8"
        headers = [("Content-Type", media), ("Access-Control-Allow-Origin", "*" if not rejected else "https://wrong.invalid"),
                   ("Set-Cookie", "id=overwritten; Path=/; Domain=cors.test; Secure")]
        if self.path == "/events-redirect?exact":
            self.reply(307, b"", headers + [("Location", self.server.source + "/leak")])
            return
        if self.path == "/events-empty?exact" or (resumed and not rejected):
            self.reply(204, b"", headers)
            return
        data = "retry: 100\nid: 海\nevent: update\ndata:first\ndata: second\n\n".encode()
        tail = b"id: pending\ndata: partial"
        if rejected:
            self.reply(200, b"data: secret\n\n", headers)
            return
        if self.path == "/events-live?exact":
            self.send_response(200)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(data) + len(tail)))
            self.end_headers()
            self.wfile.write(data)
            if self.server.release.wait(5):
                self.wfile.write(tail)
            else:
                self.close_connection = True
            return
        self.reply(200, gzip.compress(data + tail), headers + [("Content-Encoding", "gzip")])

    def selected(self):
        first, last = (int(value) for value in self.headers["Range"].removeprefix("bytes=").split("-"))
        mode = self.path.removesuffix("?exact")
        resumed = "If-Range" in self.headers
        total = FIRST_BYTE + 8501
        fields = [("Access-Control-Allow-Origin", self.server.source)]
        if mode == "/range-416":
            self.reply(416, b"private", fields + [("Content-Range", "bytes */1")])
            return
        if resumed and mode == "/range-ignored":
            self.reply(200, b"wrong representation", fields)
            return
        if resumed and mode == "/range-resized":
            total += 1
        last = min(last, total - 1)
        expose = "ETag" if mode == "/range-hidden" else "Content-Range, ETag"
        if resumed and mode == "/range-private":
            expose = "Content-Range"
        tag = 'W/"version"' if mode == "/range-weak" else '"version"'
        if resumed and mode == "/range-changed":
            tag = '"different"'
        if mode != "/range-no-tag":
            fields.append(("ETag", tag))
        media = "multipart/byteranges" if resumed and mode == "/range-multipart" else "application/octet-stream"
        fields.extend([("Content-Range", f"bytes {first}-{last}/{total}"), ("Content-Type", media),
                       ("Access-Control-Expose-Headers", expose), ("X-Private", "secret"),
                       ("Set-Cookie", "id=overwritten; Path=/; Domain=cors.test; Secure")])
        if resumed and mode == "/range-coding":
            fields.append(("Content-Encoding", "gzip"))
        self.reply(206, bytes(offset % 256 for offset in range(first, last + 1)), fields)

    def redirect_response(self):
        if self.path == "/middle/abort":
            self.watch_close(3)
            return
        allowed = "https://wrong.invalid" if self.path in ("/jump/denied", "/middle/private") else self.server.source
        headers = [("Access-Control-Allow-Origin", allowed), ("Access-Control-Expose-Headers", "X-Share, Set-Cookie"),
                   ("Set-Cookie", "id=leaked; Domain=cors.test; Path=/; Secure"), ("X-Secret", "hidden")]
        if self.path == "/final":
            self.reply(200, gzip.compress(b"shared payload"), headers + [("Content-Encoding", "gzip"), ("X-Share", "final")])
            return
        target = "/final"
        if self.path.startswith("/jump/"):
            target = self.server.relay + "/middle/" + self.path.split("/")[-1]
            if self.path == "/jump/forbidden":
                target += "?never"
            if self.path == "/jump/source":
                target = self.server.source + "/check"
        self.reply(302, b"private hop", headers + [("Location", target), ("X-Share", "intermediate")])

    def versioned(self):
        _, stage, mode = self.path.split("/")
        endpoint = "redirect" if mode == "redirect" else "steady"
        destination = f"/dashboard/{endpoint}?exact"
        initial = stage == "current"
        fields = [("ETag", '"intermediate"'), ("Access-Control-Expose-Headers", "ETag")]
        if initial or mode != "hidden":
            fields.append(("Access-Control-Allow-Origin", self.server.source))
        if mode == "early":
            self.reply(200, b"not a dashboard", fields)
        elif mode == "spoof":
            self.reply(304, b"", fields)
        else:
            if initial and mode != "skip":
                destination = f"/version/{mode}"
            elif mode == "changed":
                destination += "2"
            self.reply(301 if initial else 307, b"", fields + [("Location", destination)])

    def dashboard(self):
        scenario = self.path.split("/")[-1].split("?")[0]
        validator = self.headers["If-None-Match"]
        status = 304 if validator or scenario == "unsolicited" else 200
        if validator and scenario == "redirect":
            self.reply(307, b"", [("Location", self.server.source + "/leak"),
                                  ("Access-Control-Allow-Origin", self.server.source)])
            return
        version = 1
        if validator and scenario in ("changed", "replace"):
            version = 2
            if scenario == "replace" and validator == '"r1"':
                status = 200
        vary = "Origin" if validator and scenario == "vary" else "Origin, Accept-Encoding"
        never = scenario == "never" or (validator and scenario == "no-store")
        headers = [("Vary", vary), ("Cache-Control", "no-store" if never else "max-age=600"),
                   ("X-Private", "secret"), ("Content-Type", "application/json")]
        if not (validator and scenario == "missing"):
            headers.append(("ETag", f'"r{version}"'))
        if not (validator and scenario == "revoked"):
            headers.append(("Access-Control-Allow-Origin", self.server.source))
        if scenario != "private" and not (validator and scenario == "hidden"):
            headers.append(("Access-Control-Expose-Headers", "ETag"))
        payload = b""
        if status == 200:
            payload = gzip.compress(b'{"version":%d,"active":%d}' % (version, 17 if version == 1 else 29))
            headers.append(("Content-Encoding", "gzip"))
        self.reply(status, payload, headers)

    def do_GET(self):
        self.server.requests.append((self.command, self.path, self.headers))
        if not self.server.source:
            self.reply(200, b"<p>Source</p>", [("Content-Type", "text/html"),
                       ("Set-Cookie", "id=private; Path=/; Domain=cors.test; Secure; HttpOnly")])
            return
        if self.path.startswith(("/current/", "/version/")):
            self.versioned()
            return
        if self.path.startswith("/dashboard/"):
            self.dashboard()
            return
        if self.path.startswith(("/jump/", "/middle/")) or self.path == "/final":
            self.redirect_response()
            return
        if self.path.startswith("/range-"):
            self.selected()
            return
        if self.path.startswith("/events-"):
            self.events()
            return
        if self.path == "/stream-permit-lost?exact" and sum(method == "GET" for method, _, _ in self.server.requests) == 2:
            self.reply(200, b"secret", [("Access-Control-Allow-Origin", "https://wrong.invalid")])
            return
        if self.path == "/cancel?exact":
            self.watch_close(5)
            return
        status = 403 if self.path in ("/simple?exact", "/stream-simple?exact") else 200
        headers = [("Content-Type", "application/octet-stream"), ("X-Share", "first"), ("X-Share", "second"),
                   ("X-Private", "secret"), ("Set-Cookie", "id=overwritten; Path=/; Domain=cors.test; Secure"),
                   ("Set-Cookie2", "bad=1"), ("Access-Control-Expose-Headers", "X-Share, Set-Cookie, Set-Cookie2")]
        if self.path in ("/redirect?exact", "/stream-redirect?exact"):
            status = 302
            headers.append(("Location", self.server.source + "/leak"))
        if self.path == "/duplicate?exact":
            headers.append(("Access-Control-Allow-Origin", "*"))
        allowed = "https://wrong.invalid" if self.path in ("/denied?exact", "/stream-denied?exact") else self.server.source
        headers.append(("Access-Control-Allow-Origin", allowed))
        body = b"X" * 65537 if self.path in ("/large?exact", "/expansion?exact") else b"\0\xffA"
        if self.path.startswith("/stream-") and self.path not in ("/stream-redirect?exact", "/stream-denied?exact"):
            body = bytes(range(256)) * 513
        if self.path == "/deflate?exact":
            headers.append(("Content-Encoding", "deflate"))
            body = zlib.compress(body)
        elif self.path in ("/gzip?exact", "/truncated?exact", "/trailing?exact", "/expansion?exact",
                           "/stream-gzip?exact", "/stream-trailing?exact"):
            headers.append(("Content-Encoding", "gzip"))
            body = gzip.compress(body)
            if self.path == "/truncated?exact":
                body = body[:-1]
            elif self.path in ("/trailing?exact", "/stream-trailing?exact"):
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
                        "subjectAltName=DNS:page.cors.test,DNS:api.cors.test,DNS:relay.cors.test", "-days", "1",
                        "-keyout", key, "-out", self.ca], check=True, timeout=10)
        self.page = self.serve("127.0.0.1", "", key)
        self.source = f"https://page.cors.test:{self.page.server_port}"
        self.api = self.serve("127.0.0.2", self.source, key)
        self.api.uploads = []
        self.relay = self.serve("127.0.0.3", "null", key)
        self.next_origin = f"https://relay.cors.test:{self.relay.server_port}"
        self.destination = f"https://api.cors.test:{self.api.server_port}"

    def serve(self, peer, source, key):
        server = HTTPServer((peer, 0), Site)
        self.addCleanup(server.server_close)
        server.names = []
        server.requests = []
        server.source = source
        server.closed = Event()
        server.release = Event()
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
        self.api.uploads.clear()
        self.page.requests.clear()
        path = "/" + mode + "?exact"
        url = self.destination + path
        if mode in ("identity", "stream-identity"):
            url = url.replace("api.cors.test", "wrong.cors.test")
        command = ["node", "tests/origin_cors.mjs", self.source, "127.0.0.1", self.ca, url, "127.0.0.2", mode, *self.interface]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, cwd=ROOT) as child:
            try:
                if mode == "cancel":
                    self.assertTrue(self.api.waiting.wait(8))
                if mode in ("stream-prefix", "events-live"):
                    # The peer withholds most of the body until the script
                    # confirms it has actually read a decoded span.
                    self.assertTrue(select.select([child.stdout], [], [], 8)[0])
                    self.assertEqual(child.stdout.read(1), b"!")
                    self.api.release.set()
                stdout, stderr = child.communicate(input=b"cancel" if mode == "cancel" else b"", timeout=12)
                self.assertEqual((child.returncode, stdout), (0, b""), stderr[-1600:])
            finally:
                if child.poll() is None:
                    child.kill()
        if mode == "stream-stop-head" and not self.interface:
            self.assertTrue(self.api.closed.wait(2))
        page_calls = [("/seed", None)]
        interrupted = mode.startswith("events-") and mode not in ("events-live", "events-resume", "events-empty")
        if not interrupted and mode not in ("put-error", "put-abort", "range-abort", "cancel", "stream-abort", "stream-error", "stream-trailing"):
            page_calls.append(("/check", "id=private"))
        self.assertEqual([(path, headers["Cookie"]) for _, path, headers in self.page.requests], page_calls)
        self.assertEqual([method for method, _, _ in self.api.requests], methods)
        if "PUT" in methods:
            length = 65536 if mode == "put-max" else 3
            self.assertEqual(self.api.uploads, [bytes((offset * 127) % 256 for offset in range(length))])
        else:
            self.assertEqual(self.api.uploads, [])
        for request_index, (method, observed, headers) in enumerate(self.api.requests):
            self.assertEqual(observed, path)
            self.assertEqual(headers["Host"], self.destination[8:])
            self.assertEqual(headers["Origin"], self.source)
            for private in ["Referer", "Cookie", "Authorization", "Proxy-Authorization"]:
                self.assertIsNone(headers[private])
            if mode.startswith("range-"):
                self.assertEqual(headers["Accept-Encoding"], "identity")
                self.assertIsNone(headers["X-Requested-With"])
                if method == "OPTIONS":
                    self.assertEqual(headers["Access-Control-Request-Method"], "GET")
                    self.assertEqual(headers["Access-Control-Request-Headers"], "if-range")
                    self.assertIsNone(headers["Range"])
                    self.assertIsNone(headers["If-Range"])
                else:
                    first = FIRST_BYTE + (request_index // 2) * 4096
                    last = first + (510 if mode == "range-single" else 4095)
                    self.assertEqual(headers["Range"], f"bytes={first}-{min(last, FIRST_BYTE + 9999)}")
                    self.assertEqual(headers["If-Range"], '"version"' if request_index else None)
            elif mode.startswith("events-"):
                self.assertEqual(headers["Accept"], "text/event-stream")
                self.assertEqual(headers["Cache-Control"], "no-cache")
                self.assertEqual(headers["Accept-Encoding"], "gzip, deflate, br, zstd")
                self.assertIsNone(headers["X-Requested-With"])
                if request_index:
                    self.assertEqual(headers["Last-Event-ID"].encode("latin1").decode("utf-8"), "海")
                else:
                    self.assertIsNone(headers["Last-Event-ID"])
            elif mode.startswith("put-"):
                self.assertIsNone(headers["X-Requested-With"])
                if method == "OPTIONS":
                    self.assertEqual(headers["Access-Control-Request-Method"], "PUT")
                    self.assertEqual(headers["Access-Control-Request-Headers"], "content-type")
                    self.assertIsNone(headers["Content-Type"])
                    self.assertIn(headers["Content-Length"], (None, "0"))
                else:
                    self.assertEqual(headers["Content-Type"], "application/octet-stream")
                    self.assertEqual(headers["Accept-Encoding"], "gzip, deflate, br, zstd")
            elif method == "OPTIONS":
                self.assertEqual(headers["Access-Control-Request-Method"], "GET")
                self.assertEqual(headers["Access-Control-Request-Headers"].lower(), "x-requested-with")
                self.assertIsNone(headers["X-Requested-With"])
            else:
                self.assertEqual(headers["X-Requested-With"], None if mode in ("simple", "stream-simple") else "Chromatic")
                if mode in ("gzip", "deflate", "truncated", "trailing", "expansion", "stream-gzip", "stream-trailing"):
                    self.assertEqual(headers["Accept-Encoding"], "gzip, deflate, br, zstd")
        if mode in ("identity", "stream-identity"):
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

    def test_streaming(self):
        self.check("stream-no-options", [])
        self.check("stream-identity", [])
        self.check("stream-simple", ["GET"])
        self.check("stream-preflight", ["OPTIONS"])
        self.check("stream-redirect", ["OPTIONS", "GET"])
        for mode in ("gzip", "prefix", "denied", "stop-head", "stop-data", "error", "abort", "trailing"):
            with self.subTest(mode=mode):
                self.check("stream-" + mode, ["OPTIONS", "GET"] * (2 if mode == "stop-data" else 1))

    def test_conditional_intervals(self):
        self.check("range-ok", ["GET", "OPTIONS", "GET", "OPTIONS", "GET"])
        self.check("range-denied", ["GET", "OPTIONS"])
        for mode in ("single", "416", "hidden", "weak", "no-tag", "stop", "abort", "navigate"):
            with self.subTest(mode=mode):
                self.check("range-" + mode, ["GET"])
        for mode in ("ignored", "resized", "changed", "private", "multipart", "coding"):
            with self.subTest(mode=mode):
                self.check("range-" + mode, ["GET", "OPTIONS", "GET"])

    def test_single_put(self):
        self.check("put-method", ["OPTIONS"])
        self.check("put-field", ["OPTIONS"])
        for mode in ("ok", "max", "denied", "307", "308", "421", "break", "error", "abort"):
            with self.subTest(mode=mode):
                self.check("put-" + mode, ["OPTIONS", "PUT"])

    def test_preflight_cache(self):
        self.check("stream-permit", ["OPTIONS", "GET", "GET"])
        self.check("stream-permit-zero", ["OPTIONS", "GET"] * 2)
        self.check("stream-permit-lost", ["OPTIONS", "GET", "GET", "OPTIONS", "GET"])
        self.check("stream-permit-break", ["OPTIONS", "GET", "GET", "OPTIONS", "GET"])
        self.check("stream-fresh", ["OPTIONS", "GET"] * 2)

    def test_event_streams(self):
        for mode in ("live", "resume", "empty", "revoked", "denied", "redirect", "mime", "break", "error", "abort"):
            with self.subTest(mode=mode):
                self.check("events-" + mode, ["GET"] * (2 if mode in ("live", "resume", "revoked") else 1))

    def test_stream_framing(self):
        command = [self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, "cors-stream"]
        setup = field((self.destination + "/allowed?exact").encode()) + field(b"127.0.0.2") + field(b"\0") + field(b"")
        launcher, worker = socket.socketpair()
        with launcher, worker:
            launcher.settimeout(5)
            with subprocess.Popen(command, stdin=worker, stdout=worker, stderr=subprocess.PIPE) as child:
                worker.close()
                try:
                    with launcher.makefile("rb") as reader:
                        launcher.sendall(setup)
                        self.assertEqual(reader.read(4), b"CHO1")
                        launcher.sendall(field((self.source + "/seed").encode()))
                        self.assertEqual(reader.read(1), b"\0")
                        size = int.from_bytes(reader.read(4))
                        self.assertTrue(0 < size < 70000)
                        self.assertEqual(len(reader.read(size)), size)
                        launcher.sendall((65533).to_bytes(4))
                        self.assertEqual(reader.read(1), b"\x01")
                        metadata = reader.read(int.from_bytes(reader.read(2)))
                        self.assertEqual(metadata[:4], (200).to_bytes(4))
                        self.assertNotIn(b"secret", metadata)
                        self.assertNotIn(b"overwritten", metadata)
                        # Neither a second callback nor another operation
                        # can follow a malformed acknowledgement.
                        self.assertFalse(select.select([launcher], [], [], .1)[0])
                        launcher.sendall(b"\x02" + (65533).to_bytes(4))
                        self.assertEqual(child.wait(5), 74)
                finally:
                    if child.poll() is None:
                        child.kill()
        self.assertEqual([(method, path) for method, path, _ in self.api.requests], [("GET", "/allowed?exact")])

    @contextmanager
    def native_page(self, executable, setup, page):
        launcher, worker = socket.socketpair()
        with launcher, worker:
            launcher.settimeout(5)
            with subprocess.Popen(executable, stdin=worker, stdout=worker, stderr=subprocess.PIPE) as child:
                worker.close()
                try:
                    with launcher.makefile("rb") as reader:
                        launcher.sendall(setup + page)
                        self.assertEqual(reader.read(4), b"CHO1")
                        self.read_page(reader)
                        yield launcher, reader, child
                finally:
                    if child.poll() is None:
                        child.kill()

    def read_page(self, reader):
        self.assertEqual(reader.read(1), bytes([0]))
        size = int.from_bytes(reader.read(4))
        self.assertTrue(0 < size < 70000)
        self.assertEqual(len(reader.read(size)), size)

    def test_native_range_commands(self):
        executable = [self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, "cors-range"]
        destination = field((self.destination + "/range-ok?exact").encode()) + field(b"127.0.0.2")

        def startup(options, first, last, size):
            window = first.to_bytes(8) + last.to_bytes(8) + size.to_bytes(4)
            return destination + field(bytes([options])) + field(b"") + window

        for invalid in [(0, 0, 8, 8), (1, 4, 3, 2), (1, 0, 1023, 1), (1, 0, 1, 0),
                        (1, 0, 1, 16777217), (1, 0, 268435456, 16777216), (1, 2 ** 53, 2 ** 53, 1)]:
            run = subprocess.run(executable, input=startup(*invalid), capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        self.assertEqual(self.page.names + self.api.names, [])
        setup = startup(1, FIRST_BYTE, FIRST_BYTE + 8191, 4096)
        page = field((self.source + "/seed").encode())
        command = (65533).to_bytes(4)
        for cancel in [False, True]:
            self.api.requests.clear()
            with self.native_page(executable, setup, page) as (launcher, reader, child):
                launcher.sendall(command)
                self.assertEqual(reader.read(1), bytes([1]))
                size = int.from_bytes(reader.read(2))
                self.assertEqual(reader.read(size)[:4], (206).to_bytes(4))
                if cancel:
                    launcher.sendall(bytes([0]))
                    self.assertEqual(reader.read(3), bytes([6, 0, 0]))
                else:
                    received = 0
                    while True:
                        launcher.sendall(bytes([1]))
                        tag = reader.read(1)
                        length = int.from_bytes(reader.read(2))
                        if tag == bytes([7]):
                            self.assertEqual((received, length), (4096, 0))
                            break
                        self.assertEqual(tag, bytes([2]))
                        self.assertTrue(0 < length <= 2048)
                        received += len(reader.read(length))
                        self.assertLessEqual(received, 4096)
                    launcher.sendall(page)
                    self.read_page(reader)
                # A malicious launcher cannot resume after cancellation
                # or after invalidating a complete part by navigation.
                launcher.sendall(command)
                self.assertEqual(child.wait(5), 64)
            self.assertEqual([method for method, _, _ in self.api.requests], ["GET"])

    def test_native_put_commands(self):
        executable = [self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, "cors-put"]
        destination = field((self.destination + "/put-ok?exact").encode()) + field(b"127.0.0.2")
        for options, author, limit in [(0, b"", 3), (1, b"x", 3), (1, b"", 0), (1, b"", 65537)]:
            setup = destination + field(bytes([options])) + field(author) + limit.to_bytes(4)
            run = subprocess.run(executable, input=setup, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        self.assertEqual(self.page.names + self.api.names, [])

        setup = destination + field(bytes([1])) + field(b"") + (3).to_bytes(4)
        if self.interface:
            for modes in [["alt=8443", "cors-put"], ["cors-put", "alt=8443"]]:
                run = subprocess.run([*executable[:-1], *modes], input=setup, capture_output=True, timeout=5)
                self.assertEqual((run.returncode, run.stdout), (64, b""))
        page = field((self.source + "/seed").encode())
        command = (65533).to_bytes(4)
        for malformed in [field(b""), field(b"four"), field(b"abc")[:-1]]:
            run = subprocess.run(executable, input=setup + page + command + malformed, capture_output=True, timeout=8)
            self.assertEqual(run.returncode, 64)
            self.assertEqual(run.stdout[:5], b"CHO1" + bytes([0]))
            self.assertEqual(len(run.stdout), 9 + int.from_bytes(run.stdout[5:9]))
        self.assertEqual(self.api.requests, [])

        # Raw command replay after a normal cancellation and navigation
        # fails even if a launcher ignores its own one-shot grant.
        write = command + field(b"abc")
        with self.native_page(executable, setup, page) as (launcher, reader, child):
            launcher.sendall(write)
            self.assertEqual(reader.read(1), bytes([1]))
            size = int.from_bytes(reader.read(2))
            self.assertEqual(reader.read(size)[:4], (200).to_bytes(4))
            launcher.sendall(bytes([0]) + page)
            self.assertEqual(reader.read(3), bytes([6, 0, 0]))
            self.read_page(reader)
            launcher.sendall(write)
            self.assertEqual(child.wait(5), 64)
        self.assertEqual([method for method, _, _ in self.api.requests], ["OPTIONS", "PUT"])
        self.assertEqual(self.api.uploads, [b"abc"])

    def test_revalidate_controls(self):
        executable = [self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, "cors-refresh"]
        setup = field((self.destination + "/dashboard/steady?exact").encode()) + field(b"127.0.0.2") + field(bytes([1])) + field(b"")
        command = (65533).to_bytes(4)
        for invalid in (bytes(4), bytes(3), (3).to_bytes(4)):
            with self.native_page(executable, setup, field((self.source + "/seed").encode())) as (launcher, reader, child):
                launcher.sendall(command + invalid)
                launcher.shutdown(socket.SHUT_WR)
                self.assertEqual(reader.read(), b"")
                self.assertEqual(child.wait(5), 64)
        self.assertEqual(self.api.names + self.api.requests, [])

    def test_revalidate(self):
        run = subprocess.run(["node", "tests/origin_refresh.mjs", self.source, self.ca, self.destination,
                              *self.interface], cwd=ROOT, capture_output=True, timeout=50)
        self.assertEqual((run.returncode, run.stdout), (0, b""), run.stderr[-1600:])
        scenarios = ("steady", "replace", "cancel", "clear", "page", "redirect", "private", "never", "hidden", "changed",
                     "missing", "vary", "no-store", "revoked", "denied", "unsolicited")
        expected = []
        pages = []
        for scenario in scenarios:
            pages.extend([("/seed", None), ("/check", "id=private")])
            if scenario == "page":
                pages.append(("/check", "id=private"))
            path = "/dashboard/" + scenario + "?exact"
            expected.append(("GET", path, None))
            if scenario == "unsolicited":
                continue
            if scenario not in ("never", "private", "clear", "page"):
                expected.append(("OPTIONS", path, None))
                if scenario != "denied":
                    expected.append(("GET", path, '"r1"'))
            if scenario in ("steady", "replace"):
                expected.append(("OPTIONS", path, None))
                expected.append(("GET", path, '"r2"' if scenario == "replace" else '"r1"'))
            else:
                expected.append(("GET", path, None))
        self.assertEqual([(method, path, headers["If-None-Match"]) for method, path, headers in self.api.requests], expected)
        self.assertEqual([(path, headers["Cookie"]) for _, path, headers in self.page.requests],
                         pages)
        for method, _, headers in self.api.requests:
            self.assertEqual(headers["Origin"], self.source)
            self.assertEqual(headers["Host"], self.destination[8:])
            self.assertEqual(headers["Access-Control-Request-Method"], "GET" if method == "OPTIONS" else None)
            self.assertEqual(headers["Access-Control-Request-Headers"], "if-none-match" if method == "OPTIONS" else None)
            for name in ("Cookie", "Authorization", "X-Requested-With"):
                self.assertIsNone(headers[name])

    def test_redirects(self):
        for mode in ("shared", "forbidden", "source", "denied", "private", "preflight", "abort"):
            with self.subTest(mode=mode):
                for server in (self.page, self.api, self.relay):
                    server.requests.clear()
                    server.names.clear()
                self.api.relay = self.next_origin
                command = ["node", "tests/origin_redirects.mjs", self.source, self.ca,
                           self.destination, self.next_origin, mode, *self.interface]
                with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, cwd=ROOT) as child:
                    try:
                        if mode == "abort":
                            self.assertTrue(self.relay.waiting.wait(10))
                        stdout, stderr = child.communicate(input=b"stop" if mode == "abort" else b"", timeout=15)
                        self.assertEqual((child.returncode, stdout), (0, b""), stderr[-1600:])
                    finally:
                        if child.poll() is None:
                            child.kill()
                if mode == "abort" and not self.interface:
                    self.assertTrue(self.relay.closed.wait(2))
                page_calls = [("/seed", None)]
                if mode != "abort":
                    page_calls.append(("/check", "id=private"))
                self.assertEqual([(path, headers["Cookie"]) for _, path, headers in self.page.requests], page_calls)
                first = [("OPTIONS", "/jump/" + mode)]
                if mode != "preflight":
                    first.append(("GET", "/jump/" + mode))
                later = []
                if mode in ("shared", "private", "abort"):
                    later.extend([("OPTIONS", "/middle/" + mode), ("GET", "/middle/" + mode)])
                if mode == "shared":
                    later.extend([("OPTIONS", "/final"), ("GET", "/final")])
                for server, origin, expected, marker in [(self.api, self.destination, first, self.source),
                                                         (self.relay, self.next_origin, later, "null")]:
                    self.assertEqual([(method, path) for method, path, _ in server.requests], expected)
                    self.assertEqual(server.names, [origin[8:].split(":")[0]] * len(expected))
                    for method, _, headers in server.requests:
                        self.assertEqual(headers["Host"], origin[8:])
                        self.assertEqual(headers["Origin"], marker)
                        self.assertEqual(headers["X-Requested-With"], "Chromatic" if method == "GET" else None)
                        self.assertEqual(headers["Access-Control-Request-Headers"],
                                         "x-requested-with" if method == "OPTIONS" else None)
                        for name in ("Authorization", "Proxy-Authorization", "Cookie", "Referer"):
                            self.assertIsNone(headers[name])

    def test_final_validator(self):
        run = subprocess.run(["node", "tests/origin_final_validator.mjs", self.source, self.ca, self.destination,
                              self.next_origin, *self.interface], cwd=ROOT, capture_output=True, timeout=35)
        self.assertEqual((run.returncode, run.stdout), (0, b""), run.stderr[-1200:])
        expected = []
        for mode in ("current", "redirect", "early", "skip", "hidden", "changed", "spoof"):
            chain = [("GET", "/current/" + mode, None)]
            if mode not in ("early", "skip", "spoof"):
                chain.append(("GET", "/version/" + mode, None))
            expected.extend(chain)
            if mode in ("current", "redirect"):
                final = "/dashboard/" + ("redirect" if mode == "redirect" else "steady") + "?exact"
                expected.extend([("GET", final, None), *chain, ("OPTIONS", final, None), ("GET", final, '"r1"')])
                if mode == "current":
                    expected.extend([*chain, ("GET", final, None)])
        self.assertEqual([(method, path, headers["If-None-Match"]) for method, path, headers in self.api.requests], expected)
        self.assertEqual(self.relay.requests + self.relay.names, [])
        self.assertEqual([(path, headers["Cookie"]) for _, path, headers in self.page.requests],
                         [("/seed", None), ("/check", "id=private")] * 7)
        for method, _, headers in self.api.requests:
            self.assertEqual(headers["Origin"], self.source)
            self.assertEqual(headers["Access-Control-Request-Headers"], "if-none-match" if method == "OPTIONS" else None)
            for name in ("Cookie", "Authorization", "X-Requested-With"):
                self.assertIsNone(headers[name])

    def test_native_redirect_grants(self):
        first = (self.destination + "/jump").encode()
        target = (self.next_origin + "/final").encode()
        header = field(first) + field(b"127.0.0.2") + field(b"\x01") + field(b"Chromatic")
        count = (1).to_bytes(4)
        peer = field(b"127.0.0.3")
        valid = field(target) + peer + field(b"\x01")
        malformed = [bytes(4), (6).to_bytes(4), count + valid[:-1], (2).to_bytes(4) + valid + valid,
                     count + field(first) + peer + field(b"\x01"),
                     count + field((self.source + "/check").encode()) + peer + field(b"\x01"),
                     count + field(target) + peer + field(b"\x00")]
        if self.interface:
            malformed.append(count + field(target) + field(b"::1") + field(b"\x01"))
        for suffix in malformed:
            run = subprocess.run([self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, "cors-follow"],
                                 input=header + suffix, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        conditional = field(first) + field(b"127.0.0.2") + field(bytes(1)) + field(b"")
        missing = field((self.destination + "/final").encode()) + peer + field(bytes(1))
        for suffix in (count + valid, count + missing):
            run = subprocess.run([self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface,
                                  "cors-follow-tag"], input=conditional + suffix, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        for server in (self.page, self.api, self.relay):
            self.assertEqual(server.names, [])
            self.assertEqual(server.requests, [])

    def test_native_scope(self):
        command = (65533).to_bytes(4)
        address = (self.destination + "/item").encode()
        tail = field(b"127.0.0.2") + field(b"\x00") + bytes(4)
        for data, expected in [(field(self.source.encode() + b"/") + tail, b""),
                               (field(address + b"#frag") + tail, b""),
                               (field(address) + tail[:-1], b""),
                               (field(address) + tail + command, b"CHO1")]:
            for profile in ("cors", "cors-stream", "cors-events"):
                run = subprocess.run([self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, profile],
                                     input=data, capture_output=True, timeout=5)
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(run.stdout, expected)
        for profile, allowed, requested in [("cors-events", 1, b""), ("cors-events", 0, b"NotAllowed"),
                                            ("cors-refresh", 0, b""), ("cors-refresh", 1, b"Chromatic"),
                                            ("cors-permit", 0, b"Chromatic"), ("cors-permit", 1, b"")]:
            data = field(address) + field(b"127.0.0.2") + field(bytes([allowed])) + field(requested)
            run = subprocess.run([self.executable, self.source, "127.0.0.1", self.ca, "omit", *self.interface, profile],
                                 input=data, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        self.assertEqual(self.page.names + self.api.names, [])


if __name__ == "__main__":
    unittest.main()
