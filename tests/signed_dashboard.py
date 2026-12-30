"""Page and telemetry names share a TLS host and a parent cookie domain."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event, Thread
import gzip
import signal
import ssl
import subprocess

from origin import ROOT


class Dashboard(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def respond(self, status, body, headers):
        self.server.requests.append((self.command, self.path, self.headers))
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if self.server.mode in ("abort", "short-api"):
            self.server.requests.append((self.command, self.path, self.headers))
            self.server.pending.set()
            self.close_connection = True
            self.connection.settimeout(4)
            try:
                if not self.connection.recv(1):
                    self.server.closed.set()
            except (ssl.SSLEOFError, ConnectionResetError, BrokenPipeError):
                self.server.closed.set()
            except TimeoutError:
                pass
            return
        self.respond(204, b"", [("Access-Control-Allow-Origin", self.server.source),
                                ("Access-Control-Allow-Headers", "X-Requested-With"),
                                ("Access-Control-Allow-Methods", "GET")])

    def do_GET(self):
        if self.server.mode == "lookup" and self.path == "/dashboard":
            # Pause only our local test resolver after the page DNS query.
            # The API request must wait for its own validation and stop
            # when the launcher cancels.
            self.server.forwarder.send_signal(signal.SIGSTOP)
        if self.path in ("/dashboard", "/check"):
            self.respond(200, b"<p>Outside temperature</p>", [("Content-Type", "text/html"),
                         ("Set-Cookie", "id=private; Domain=signed.example.net; Path=/; Secure; HttpOnly")])
            return
        allowed = "https://wrong.invalid" if self.server.mode == "denied" else self.server.source
        self.respond(200, gzip.compress(b"[12,19,14]"), [("Content-Type", "application/json"),
                     ("Content-Encoding", "gzip"), ("Access-Control-Allow-Origin", allowed),
                     ("Access-Control-Expose-Headers", "X-Sensor, Set-Cookie"), ("X-Sensor", "outside"),
                     ("X-Private", "hidden"), ("Set-Cookie", "id=changed; Domain=signed.example.net; Path=/; Secure")])


class SignedDashboard:
    def dashboard_port(self, backend):
        return backend

    def test_signed_cors_setup(self):
        target = "origin_quic_dnssec" if self.transport == "quic" else "origin_dnssec"
        worker = ROOT / "build/targets" / target / ("chromatic_" + target)
        args = [worker, "https://app.signed.example.net", "127.0.0.1", self.app_ca, "omit",
                "127.0.0.1", str(self.dns_port), "resolver.fixture.test", self.resolver_ca, self.anchor]
        if self.transport == "quic":
            args.append("127.0.0.1")
        for enabled, header in ((0, b"Chart"), (1, b" space"), (1, b"space "), (1, b"a\rb")):
            fields = [b"https://graph.signed.example.net/series", b"127.0.0.1", bytes([enabled]), header]
            command = b"".join(len(field).to_bytes(4) + field for field in fields)
            refused = subprocess.run([*args, "signed-cors"], input=command, capture_output=True, timeout=4)
            self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        self.assertNotIn(" A IN", self.log.read_text())

    def test_signed_cors(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.app_ca, self.directory / "app.key")
        names = []
        context.set_servername_callback(lambda connection, name, tls: names.append(name))
        self.peer = "127.0.0.1"
        server = HTTPServer((self.peer, 0), Dashboard)
        self.addCleanup(server.server_close)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.port = self.dashboard_port(server.server_port)
        server.forwarder = self.forwarder
        for mode in ("read", "other", "bogus", "zero", "denied", "expired", "abort", "short-api", "lookup"):
            with self.subTest(mode=mode):
                source = "short" if mode == "expired" else "app"
                args = self.arguments(mode, source)
                args[1] = "tests/signed_dashboard.mjs"
                server.mode, server.source = mode, args[2]
                server.requests, server.pending, server.closed = [], Event(), Event()
                names.clear()
                prior = len(self.log.read_text())
                with subprocess.Popen(args, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE) as child:
                    try:
                        if mode == "abort":
                            self.assertTrue(server.pending.wait(10))
                        stdout, stderr = child.communicate(input=b"cancel" if mode == "abort" else b"", timeout=15)
                        self.assertEqual((child.returncode, stdout), (0, b""), (stderr[-900:], names, server.requests, self.log.read_text()[prior:]))
                    finally:
                        if mode == "lookup":
                            self.forwarder.send_signal(signal.SIGCONT)
                        if child.poll() is None:
                            child.kill()
                if mode in ("abort", "short-api") and self.transport == "https":
                    self.assertTrue(server.closed.wait(2))
                expected = [("GET", "/dashboard")]
                target = "/series?hours=24"
                if mode in ("read", "denied", "abort", "short-api"):
                    expected.append(("OPTIONS", target))
                if mode in ("read", "denied"):
                    expected.append(("GET", target))
                if mode == "read":
                    expected.extend([("OPTIONS", target), ("GET", target), ("GET", "/check")])
                self.assertEqual([(method, path) for method, path, _ in server.requests], expected)
                api = mode if mode in ("other", "bogus", "zero") else "short" if mode == "short-api" else "graph"
                self.assertEqual(names, [(api if path == target else source) + ".signed.example.net"
                                         for _, path in expected])
                for method, path, headers in server.requests:
                    self.assertEqual(headers["Cookie"], "id=private" if path == "/check" else None)
                    if path == target:
                        self.assertEqual(headers["Host"], f"{api}.signed.example.net:{self.port}")
                        self.assertEqual(headers["Origin"], server.source)
                        self.assertEqual(headers["X-Requested-With"], "Chart" if method == "GET" else None)
                        self.assertEqual(headers["Access-Control-Request-Headers"],
                                         "x-requested-with" if method == "OPTIONS" else None)
                        self.assertIsNone(headers["Authorization"])
                questions = self.log.read_text()[prior:]
                self.assertEqual(questions.count(f" {source}.signed.example.net. A IN"), 2 if mode == "read" else 1)
                count = questions.count(f" {api}.signed.example.net. A IN")
                if mode == "bogus":
                    self.assertGreaterEqual(count, 1, questions)
                else:
                    self.assertEqual(count, {"read": 2, "expired": 0, "lookup": 0}.get(mode, 1), questions)
