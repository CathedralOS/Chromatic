"""Live, binary, bounded and single-use operations on one trusted profile."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
PAYLOAD = bytes(position % 251 for position in range(131091))


class Peer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests.append((self.command, self.path, self.headers))
        try:
            self.reply()
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
            self.close_connection = True

    do_POST = do_GET
    do_PUT = do_GET

    def reply(self):
        self.connection.settimeout(6)
        if self.command != "GET":
            length = int(self.headers["Content-Length"])
            self.server.uploads.append(self.rfile.read(length))
        page = self.path in ("/seed", "/check")
        body = b"<p>Page</p>" if page else PAYLOAD
        mode = self.path[1:].split("?")[0]
        status = {"move": 307, "retry": 421}.get(mode, 200)
        self.send_response(status)
        if mode == "move":
            self.send_header("Location", "/replay")
        if mode == "decode-live":
            body = zlib.compress(body, 0)
            self.send_header("Content-Encoding", "deflate")
        if mode in ("compressed", "decode-gzip", "decode-cancel", "decode-truncated", "decode-trailing", "decode-checksum"):
            body = gzip.compress(body)
            if mode == "decode-truncated":
                body = body[:-1]
            if mode == "decode-checksum":
                body = body[:-8] + bytes([body[-8] ^ 1]) + body[-7:]
            if mode == "decode-trailing":
                body += b"X"
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", "text/html" if page else "application/octet-stream")
        if mode == "duplicate":
            self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Private", "hidden")
        cookie = "source" if page else "updated"
        self.send_header("Set-Cookie", f"id={cookie}; Path=/; Secure; HttpOnly")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body[:8192])
        if mode in ("live", "decode-live") and not self.server.release.wait(5):
            return
        if mode != "truncated":
            self.wfile.write(body[8192:])


class Transfer(unittest.TestCase):
    executable = ORIGIN
    source = ()

    def worker(self):
        return [self.executable, self.origin, "127.0.0.1", self.ca, "omit", *self.source, "transfer"]

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.ca = Path(directory.name) / "ca.pem"
        key = Path(directory.name) / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-subj", "/CN=stream.test", "-addext", "subjectAltName=DNS:stream.test",
                        "-days", "1", "-keyout", key, "-out", self.ca], check=True, timeout=10)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
        self.addCleanup(self.server.server_close)
        self.server.release = Event()
        self.server.requests = []
        self.server.uploads = []
        self.origin = f"https://stream.test:{self.server.server_port}"
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.ca, key)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        thread = Thread(target=self.server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.server.shutdown)

    def check(self, mode, method="GET", *, cookie=None):
        self.server.requests.clear()
        self.server.uploads.clear()
        self.server.release.clear()
        command = ["node", "tests/origin_transfer.mjs", self.origin, self.ca, method, mode, *self.source]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT) as child:
            try:
                first = None
                if mode in ("live", "decode-live"):
                    self.assertTrue(select.select([child.stdout], [], [], 8)[0])
                    first = child.stdout.readline()
                    self.server.release.set()
                stdout, stderr = child.communicate(timeout=18)
                self.assertEqual((child.returncode, stdout), (0, b""), (stderr[-1600:], self.server.requests))
                if mode in ("live", "decode-live"):
                    self.assertEqual(first, b"ready\n")
            finally:
                if child.poll() is None:
                    child.kill()
        requests = self.server.requests
        self.assertEqual((requests[0][0], requests[0][1]), ("GET", "/seed"))
        if mode in ("bad-source", "overflow"):
            self.assertLessEqual(len(requests), 2)
            return
        self.assertEqual(len(requests), 3 if cookie is not None else 2)
        self.assertEqual(requests[1][:2], (method, "/" + mode + "?exact"))
        self.assertEqual(requests[1][2]["Cookie"], None if mode == "omit" else "id=source")
        if self.source:
            coding = "gzip, deflate, br, zstd" if mode.startswith("decode-") else "identity"
            self.assertEqual(requests[1][2].get_all("Accept-Encoding"), [coding])
        if method != "GET":
            self.assertEqual(requests[1][2]["Origin"], self.origin)
            self.assertEqual(requests[1][2]["Content-Type"], "application/octet-stream")
            self.assertEqual(self.server.uploads, [PAYLOAD])
        if cookie is not None:
            self.assertEqual(requests[-1][:2], ("GET", "/check"))
            self.assertEqual(requests[-1][2]["Cookie"], "id=" + cookie if cookie else None)

    def test_native_grant(self):
        def setup(address, method, length):
            url = address.encode()
            return len(url).to_bytes(4) + url + bytes([method]) + length.to_bytes(4)
        target = self.origin + "/resource"
        direct = self.worker()
        for data in [setup(target, 0, 0), setup(target, 1, 5), setup(target, 2, 0), setup(target, 3, 16777217),
                     setup(target + "#frag", 1, 0), setup(target + "/../other", 2, 3),
                     setup("https://other.test/resource", 1, 0), setup(target, 2, 4)[:-1]]:
            run = subprocess.run(direct, input=data, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        for command in (65531, 65532, 65534):
            data = setup(target, 1, 0) + command.to_bytes(4)
            run = subprocess.run(direct, input=data, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b"CHO1"))
        self.assertEqual(self.server.requests, [])

    def test_native_single_use(self):
        def field(path):
            address = (self.origin + path).encode()
            return len(address).to_bytes(4) + address
        transfer = (65532).to_bytes(4)
        command = self.worker()
        for acknowledgment, status in [(0, 64), (2, 74)]:
            launcher, worker = socket.socketpair()
            with launcher, worker:
                launcher.settimeout(5)
                with subprocess.Popen(command, stdin=worker, stdout=worker, stderr=subprocess.PIPE) as child:
                    worker.close()
                    try:
                        with launcher.makefile("rb") as reader:
                            launcher.sendall(field("/head?exact") + bytes([1]) + bytes(4))
                            self.assertEqual(reader.read(4), b"CHO1")
                            launcher.sendall(field("/seed"))
                            self.assertEqual(reader.read(1), b"\0")
                            size = int.from_bytes(reader.read(4))
                            self.assertTrue(0 < size < 70000)
                            self.assertEqual(len(reader.read(size)), size)
                            launcher.sendall(transfer)
                            self.assertEqual(reader.read(1), b"\x01")
                            metadata = reader.read(int.from_bytes(reader.read(2)))
                            self.assertEqual(metadata, (200).to_bytes(4) + b"application/octet-stream")
                            launcher.sendall(bytes([acknowledgment]))
                            if acknowledgment == 0:
                                self.assertEqual(reader.read(3), b"\x06\0\0")
                                launcher.sendall(transfer)
                            self.assertEqual(child.wait(5), status)
                    finally:
                        if child.poll() is None:
                            child.kill()
        self.assertEqual([path for _, path, _ in self.server.requests], ["/seed", "/head?exact"] * 2)

    def test_delivery(self):
        self.check("live", cookie="updated")
        self.check("compressed", cookie="updated")

    def test_upload(self):
        self.check("roundtrip", "POST", cookie="updated")
        self.check("roundtrip", "PUT", cookie="updated")
        self.check("omit", "POST", cookie="")

    def test_callback_lifetime(self):
        for mode in ("head", "cancel"):
            with self.subTest(mode=mode):
                self.check(mode, cookie="source")
        for mode in ("failure", "abort", "pending"):
            with self.subTest(mode=mode):
                self.check(mode)

    def test_no_replay(self):
        for mode in ("retry", "move", "bad-source", "overflow"):
            with self.subTest(mode=mode):
                self.check(mode, "POST")

    def test_response_failures(self):
        for mode in ("duplicate", "truncated"):
            with self.subTest(mode=mode):
                self.check(mode)


if __name__ == "__main__":
    unittest.main()
