"""Live browser sessions with explicit loopback destinations and no DNS."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread
from concurrent.futures import ThreadPoolExecutor
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import RequestReceived
import gzip
import socket
import ssl
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = ROOT / "build/targets/origin/chromatic_origin"


class Peer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.server.seen.append((self.path, self.headers.get("Host"), self.headers.get("Cookie")))
        if self.path == "/waiting":
            self.server.waiting.set()
            self.connection.settimeout(6)
            try:
                if self.connection.recv(1) == b"":
                    self.server.closed.set()
            except ConnectionResetError:
                self.server.closed.set()
            return
        moved = self.path in ("/start", "/away", "/loop")
        self.send_response(302 if moved else 200)
        body = b'<input type=checkbox aria-label="Done">'
        if self.path == "/start":
            self.send_header("Location", "/docs/index")
            self.send_header("Set-Cookie", "id=alpha; Path=/docs; Secure; HttpOnly")
        if self.path == "/away":
            self.send_header("Location", "https://wrong.invalid:12345/denied")
        if self.path == "/loop":
            self.send_header("Location", "/loop")
        if self.path == "/docs/index":
            body = gzip.compress(b'<nav><a href="form?x=1#notes">Form</a>'
                                 b'<a href="//other.invalid/">Other</a></nav>')
            self.send_header("Content-Encoding", "gzip")
        if self.path == "/docs/bad":
            body = b"\xff"
        if self.path == "/large":
            body = b" " * 65537
        self.send_header("Content-Type", "text/plain" if self.path == "/plain" else "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Six(HTTPServer):
    address_family = socket.AF_INET6


class Origin(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ca = Path(temp.name) / "root.pem"
        key = Path(temp.name) / "leaf.key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-subj", "/CN=browser.invalid", "-addext", "subjectAltName=DNS:browser.invalid",
                        "-days", "1", "-keyout", key, "-out", self.ca], check=True, timeout=10)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(self.ca, key)
        self.names = []
        self.context.set_servername_callback(lambda sock, name, context: self.names.append(name))

    def serve(self, peer):
        server = (Six if ":" in peer else HTTPServer)((peer, 0), Peer)
        self.addCleanup(server.server_close)
        server.socket = self.context.wrap_socket(server.socket, server_side=True)
        self.waiting = server.waiting = Event()
        self.closed = server.closed = Event()
        server.seen = []
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.seen = server.seen
        self.authority = f"browser.invalid:{server.server_port}"
        self.origin = "https://" + self.authority
        self.peer = peer

    def run_agent(self, mode):
        run = subprocess.run(["node", "tests/origin.mjs", self.origin, self.peer, self.ca, mode],
                             cwd=ROOT, timeout=50, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertTrue(all(host == self.authority for _, host, _ in self.seen))
        self.assertTrue(all(name == "browser.invalid" for name in self.names))

    def test_private_pages(self):
        self.serve("127.0.0.1")
        self.run_agent("pages")
        self.assertEqual([(path, cookie) for path, _, cookie in self.seen], [
            ("/start", None), ("/docs/index", "id=alpha"), ("/away", None),
            ("/plain", None), ("/docs/bad", "id=alpha"), ("/large", None),
            ("/docs/form?x=1", "id=alpha"), ("/docs/next", "id=alpha"),
            ("/docs/first", "id=alpha"), ("/docs/second", "id=alpha"),
            ("/docs/new-profile", None),
        ])

    def test_ipv6_omit(self):
        self.serve("::1")
        self.run_agent("omit")
        self.assertEqual([(path, cookie) for path, _, cookie in self.seen],
                         [("/start", None), ("/docs/index", None), ("/docs/form?x=1", None)])

    def test_cancellation(self):
        self.serve("127.0.0.1")
        with subprocess.Popen(["node", "tests/origin.mjs", self.origin, self.peer, self.ca, "cancel"],
                              cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            try:
                self.assertTrue(self.waiting.wait(8))
                stdout, stderr = child.communicate(input=b"cancel", timeout=8)
                self.assertEqual((child.returncode, stdout), (0, b""), stderr[-1200:])
            finally:
                if child.poll() is None:
                    child.kill()
        self.assertTrue(self.closed.wait(2))
        self.assertEqual([row[0] for row in self.seen], ["/form", "/waiting"])

    def test_hsts_and_utf8_over_h2(self):
        self.context.set_alpn_protocols(["h2"])
        self.peer = "127.0.0.1"
        self.seen = []

        def serve(listener):
            for _ in range(2):
                raw, _ = listener.accept()
                raw.settimeout(6)
                with self.context.wrap_socket(raw, server_side=True) as sock:
                    self.assertEqual(sock.selected_alpn_protocol(), "h2")
                    conn = H2Connection(config=H2Configuration(client_side=False, header_encoding="utf-8"))
                    conn.initiate_connection()
                    sock.sendall(conn.data_to_send())
                    while data := sock.recv(65536):
                        for request in conn.receive_data(data):
                            if isinstance(request, RequestReceived):
                                headers = dict(request.headers)
                                self.assertEqual(headers[":scheme"], "https")
                                self.assertEqual(headers[":method"], "GET")
                                self.seen.append((headers[":path"], headers[":authority"], headers.get("cookie")))
                                conn.send_headers(request.stream_id, [(":status", "200"), ("content-type", "text/html"),
                                                   ("strict-transport-security", "max-age=600")])
                                conn.send_data(request.stream_id, b"<p>Secure</p>", end_stream=True)
                        sock.sendall(conn.data_to_send())

        with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
            listener.bind((self.peer, 0))
            listener.listen(2)
            listener.settimeout(8)
            self.authority = f"browser.invalid:{listener.getsockname()[1]}"
            self.origin = "https://" + self.authority
            work = pool.submit(serve, listener)
            self.run_agent("h2")
            work.result(timeout=10)
        self.assertEqual([p for p, _, _ in self.seen], ["/secure", "/caf%C3%A9?q=%E9%9B%AA"])

    def test_history(self):
        self.serve("127.0.0.1")
        self.run_agent("history")
        self.assertEqual([p for p, _, _ in self.seen], [
            "/start", "/docs/index", "/form", "/docs/index", "/form", "/form",
            "/docs/index", "/plain", "/next",
        ])

    def test_limits(self):
        self.serve("127.0.0.1")
        self.run_agent("limits")
        self.assertEqual([path for path, _, _ in self.seen], ["/loop"] * 6)

    def test_wrong_tls_name(self):
        self.serve("127.0.0.1")
        wrong = self.origin.replace("browser", "other")
        address = (wrong + "/").encode()
        r = subprocess.run([ORIGIN, wrong, self.peer, self.ca, "omit"],
                           input=len(address).to_bytes(4) + address + bytes(4), capture_output=True, timeout=10)
        self.assertEqual((r.returncode, r.stdout), (0, b"CHO1\x02" + bytes(4)))
        self.assertEqual(self.names, ["other.invalid"])
        self.assertEqual(self.seen, [])

    def test_native_refusal(self):
        self.serve("127.0.0.1")
        for peer in ["localhost", "127.1", "::", "224.0.0.1"]:
            r = subprocess.run([ORIGIN, self.origin, peer, self.ca, "omit"], input=bytes(4),
                               capture_output=True, timeout=5)
            self.assertEqual((r.returncode, r.stdout), (77, b""))
        for frame in [(4364).to_bytes(4), (4).to_bytes(4) + b"abc"]:
            r = subprocess.run([ORIGIN, self.origin, self.peer, self.ca, "omit"], input=frame,
                               capture_output=True, timeout=5)
            self.assertEqual((r.returncode, r.stdout), (64, b"CHO1"))
        self.assertEqual(self.names, [])
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
