"""Compare explicitly authorized loopback HTTP/3 fixtures with offline PNGs."""
from base64 import b64encode
from hashlib import sha256, sha384
from pathlib import Path
import gzip
import os
import re
import zlib
import socket
import subprocess
import tempfile
import time
import unittest

import origin_cors
import origin_transfer

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "build/targets/quic/chromatic_quic"
OFFLINE = ROOT / "build/chromatic"
DOC = b'<!doctype html><body style="background-color:navy"><div style="height:12px;background-color:blue"></div>'
FIRST = b'body{background-color:red}div{height:40px;background-color:gold}'
LAST = b'body{background-color:navy}div{background-color:blue}'
TOKEN = b64encode(sha384(FIRST).digest())
LINKS = (b'<!doctype html><link rel=stylesheet href="../first.css?q#part" integrity="sha384-'
         + TOKEN + b'"><link href="/last.css" rel=stylesheet><body><div></div>')
INLINE = (b'<!doctype html><style>' + FIRST + b'</style><style>' + LAST
          + b'</style><body><div></div>')


def pin(data):
    return sha256(data).hexdigest()


def render(data):
    png = subprocess.check_output([OFFLINE, "png"], input=data, timeout=15)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    return png


def stop(peer):
    peer.terminate()
    try:
        peer.wait(timeout=3)
    except subprocess.TimeoutExpired:
        peer.kill()
        peer.wait()


class QuicCors(origin_cors.Cors):
    """Run the same source and destination handlers behind two QUIC listeners."""
    executable = ROOT / "build/targets/origin_quic/chromatic_origin_quic"
    interface = ("127.0.0.1",)

    def setUp(self):
        super().setUp()
        root = self.ca.parent
        config = (ROOT / "tests/origin_quic_cors.conf").read_text()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as page, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as api:
            page.bind(("127.0.0.1", 0))
            api.bind(("127.0.0.2", 0))
            page_port = page.getsockname()[1]
            api_port = api.getsockname()[1]
        config = config.replace("PAGE_PORT", str(page_port)).replace("API_PORT", str(api_port))
        config = config.replace("PAGE_BACKEND", str(self.page.server_port)).replace("API_BACKEND", str(self.api.server_port))
        (root / "nginx.conf").write_text(config)
        self.source = self.api.source = f"https://page.cors.test:{page_port}"
        self.destination = f"https://api.cors.test:{api_port}"
        peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(root) + "/",
                                 "-c", "nginx.conf", "-e", "stderr"])
        self.addCleanup(stop, peer)
        time.sleep(0.3)
        self.assertIsNone(peer.poll())

    def tearDown(self):
        for line in (self.ca.parent / "seen.log").read_text().splitlines():
            version, name, authority, method, path, cookie = line.split()
            self.assertEqual(version, "h3")
            self.assertIn(method, ("OPTIONS", "GET", "PUT"))
            self.assertNotIn("/leak", path)
            self.assertEqual(name, authority.split(":")[0])
            self.assertIn("https://" + authority, (self.source, self.destination))
            self.assertEqual(cookie, "id=private" if path == "/check" else "-")

    def check(self, mode, methods):
        super().check(mode, methods)
        if mode in ("preflight", "bad-methods", "bad-fields"):
            expected = ["h3", "api.cors.test", self.destination[8:], "OPTIONS", f"/{mode}?exact", "-"]
            rows = (self.ca.parent / "seen.log").read_text().splitlines()
            self.assertEqual([row.split() for row in rows if f"/{mode}?exact" in row], [expected])

    def test_cancellation(self):
        # The launcher terminates its worker. UDP has no close notification
        # for nginx to propagate to the pending upstream TLS connection.
        self.check("cancel", ["OPTIONS", "GET"])


class QuicTransfers(origin_transfer.Transfer):
    """Drive the same binary channel and byte witness over nginx QUIC."""
    executable = ROOT / "build/targets/origin_quic/chromatic_origin_quic"
    source = ("127.0.0.1",)

    def setUp(self):
        super().setUp()
        base = self.ca.parent
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        config = (ROOT / "tests/origin_quic_transfer.conf").read_text()
        (base / "nginx.conf").write_text(config.replace("PORT", str(port)).replace("UPSTREAM", str(self.server.server_port)))
        self.origin = f"https://stream.test:{port}"
        peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(base) + "/",
                                 "-c", "nginx.conf", "-e", "stderr"])
        self.addCleanup(stop, peer)
        time.sleep(0.3)
        self.assertIsNone(peer.poll())

    def tearDown(self):
        lines = (self.ca.parent / "seen.log").read_text().splitlines()
        for line in lines:
            self.assertTrue(line.startswith("h3 stream.test "), line)
            self.assertNotIn("/replay", line)
            self.assertNotIn("/blocked", line)

    def test_native_grant(self):
        super().test_native_grant()
        self.assertEqual((self.ca.parent / "seen.log").read_text(), "")

    def test_delivery(self):
        self.check("live", cookie="updated")
        # Without an explicit coding grant the profile still requires identity.
        self.check("compressed")

    def test_decoded_download(self):
        self.check("decode-live", cookie="updated")
        self.check("decode-gzip", cookie="updated")
        self.check("decode-cancel", cookie="source")
        for mode in ("decode-truncated", "decode-trailing", "decode-checksum"):
            with self.subTest(mode=mode):
                self.check(mode)

    def test_decoding_refuses_upload_at_startup(self):
        command = [*self.worker()[:-1], "decoded-get"]
        address = (self.origin + "/write").encode()
        for method in (2, 3):
            data = len(address).to_bytes(4) + address + bytes([method]) + (1).to_bytes(4)
            run = subprocess.run(command, input=data, capture_output=True, timeout=5)
            self.assertEqual((run.returncode, run.stdout), (64, b""))
        self.assertEqual((self.ca.parent / "seen.log").read_text(), "")

    def test_no_replay(self):
        super().test_no_replay()
        lines = (self.ca.parent / "seen.log").read_text().splitlines()
        for path in ("move", "retry"):
            self.assertEqual(lines.count(f"h3 stream.test POST /{path}?exact id=source"), 1)


class Quic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.ca = root / "cert.pem"
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-nodes", "-days", "1", "-subj", "/CN=fixture.test", "-addext",
            "subjectAltName=DNS:fixture.test", "-keyout", "key.pem", "-out", "cert.pem",
        ], cwd=root, check=True, timeout=10)
        public = root / "public"
        (public / "docs").mkdir(parents=True)
        cls.pages = {
            "/index.html": DOC, "/docs/page.html": LINKS, "/first.css": FIRST, "/last.css": LAST,
            "/quirks.html": LINKS.replace(b'<!doctype html>', b'<!doctype html PUBLIC "html">'),
            "/limited.html": LINKS.replace(b'<!doctype html>', b'<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN">'),
            "/wrong.css": DOC, "/oversize.html": b"x" * 65537, "/invalid.html": b"\xff",
            "/bad.html": LINKS.replace(TOKEN, b64encode(bytes(48))),
            "/away.html": LINKS.replace(b"/last.css", b"https://other.test/last.css"),
            "/type.html": LINKS.replace(b"/last.css", b"/index.html"),
            "/eight.html": b'<!doctype html>' + b'<link href="/first.css" rel=stylesheet>' * 7
                           + b'<link href="/last.css" rel=stylesheet><body><div></div>',
        }
        for path, data in cls.pages.items():
            (public / path[1:]).write_bytes(data)
        (root / "types").write_text("text/html\thtml\ntext/css\tcss\n")
        cls.origins = {}
        cls.logs = {}
        for family, address, mode in [(socket.AF_INET, "127.0.0.1", "ipv4"),
                                      (socket.AF_INET6, "::1", "ipv6")]:
            with socket.socket(family, socket.SOCK_DGRAM) as sock:
                sock.bind((address, 0))
                port = sock.getsockname()[1]
            cls.logs[mode] = root / mode
            with cls.logs[mode].open("wb") as log:
                peer = subprocess.Popen([
                    "gtlsserver", "--mime-types-file=types", "-d", "public",
                    address, str(port), "key.pem", "cert.pem",
                ], stdout=log, stderr=log, cwd=root)
            cls.addClassCleanup(stop, peer)
            time.sleep(0.3)
            if peer.poll() is not None:
                raise RuntimeError(cls.logs[mode].read_text(errors="replace"))
            cls.origins[mode] = f"https://fixture.test:{port}"

    def navigate(self, path, code, pins=(), mode="ipv4", grant=None, expected=None, trust=None, contacts=None):
        origin = self.origins[mode]
        digest = expected or pin(self.pages.get(path, b""))
        log = self.logs[mode]
        offset = log.stat().st_size
        result = subprocess.run([APP, grant or origin, origin + path, trust or self.ca,
                                 digest, mode, *pins], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, code, (path, result.stderr))
        if contacts is not None:
            lines = log.read_bytes()[offset:]
            requests = re.findall(rb"http: stream (0x[0-9a-f]+) \[:path: ([^\]]+)\]", lines)
            self.assertCountEqual([(int(stream, 16), path.decode()) for stream, path in requests],
                                  contacts)
        if code:
            self.assertEqual(result.stdout, b"")
        return result.stdout

    def test_alternative_grant(self):
        worker = ROOT / "build/targets/origin_quic/chromatic_origin_quic"
        origin = self.origins["ipv4"]
        granted_port = origin.rsplit(":", 1)[1]
        for invalid in ("alt=", "alt=0", "alt=00443", "alt=65536", "alt=4x", "alt=+443", "alt=" + granted_port):
            with self.subTest(option=invalid):
                result = subprocess.run([worker, origin, "127.0.0.1", self.ca, "omit", "127.0.0.1", invalid],
                                        input=b"", capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 77 if invalid == "alt=" + granted_port else 64)
                self.assertFalse(result.stdout)

    def test_alternative(self):
        config = (ROOT / "tests/origin_alternative.conf").read_text()
        for family, address in [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")]:
            with self.subTest(address=address), tempfile.TemporaryDirectory() as folder:
                base = Path(folder)
                for name in ("cert.pem", "key.pem"):
                    (base / name).write_bytes((self.ca.parent / name).read_bytes())
                with (socket.socket(family, socket.SOCK_DGRAM) as origin,
                      socket.socket(family, socket.SOCK_DGRAM) as alternate):
                    origin.bind((address, 0))
                    alternate.bind((address, 0))
                    port = origin.getsockname()[1]
                    other = alternate.getsockname()[1]
                authority = f"fixture.test:{port}"
                listener = address if family == socket.AF_INET else f"[{address}]"
                (base / "nginx.conf").write_text(config.replace("ADDRESS", listener)
                                                 .replace("PRIMARY", str(port)).replace("ALTERNATE", str(other)))
                peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", folder + "/",
                                         "-c", "nginx.conf", "-e", "stderr"])
                try:
                    time.sleep(0.3)
                    self.assertIsNone(peer.poll())
                    result = subprocess.run(["node", "tests/origin_alternative.mjs", "https://" + authority,
                                             address, self.ca, str(other)], cwd=ROOT, capture_output=True, timeout=40)
                    self.assertEqual(result.returncode, 0, result.stderr)
                finally:
                    stop(peer)
                paths = ["/seed", "/page", "/age", "/page", "/seed", "/clear", "/page", "/seed", "/wrong", "/page"]
                expected = []
                for request_index, path in enumerate(paths):
                    selected = path in ("/clear", "/wrong")
                    service = other if selected else port
                    alt_used = f"fixture.test:{other}" if selected else "-"
                    cookie = "-" if request_index in (0, 2, 3, 4) else "user=valid"
                    status = 421 if path == "/wrong" else 200
                    expected.append(f"{service} h3 fixture.test fixture.test {path} {status} {alt_used} {cookie}")
                self.assertEqual((base / "seen.log").read_text().splitlines(), expected)

    def test_coded_browser_responses(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            public = base / "public"
            (public / "docs").mkdir(parents=True)
            (public / "reject").mkdir()
            for name in ("cert.pem", "key.pem"):
                (base / name).write_bytes((self.ca.parent / name).read_bytes())
            (public / "docs/page.html").write_bytes(gzip.compress(LINKS))
            (public / "first.css").write_bytes(zlib.compress(FIRST))
            (public / "last.css").write_bytes(gzip.compress(LAST))
            (public / "reject/oversize").write_bytes(gzip.compress(b"x" * 65537))
            (public / "reject/truncated").write_bytes(gzip.compress(DOC)[:-1])
            (public / "index.html").write_bytes(DOC)
            with (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock,
                  socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other):
                sock.bind(("127.0.0.1", 0))
                other.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
                retiring = other.getsockname()[1]
            config = (ROOT / "tests/origin_coding.conf").read_text()
            (base / "nginx.conf").write_text(config.replace("PORT", str(port)))
            retirement = (ROOT / "tests/origin_retire.conf").read_text()
            (base / "retire-peer.conf").write_text(retirement.replace("RETIRE", str(retiring)))
            peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", folder + "/",
                                     "-c", "nginx.conf", "-e", "stderr"])
            try:
                time.sleep(0.3)
                self.assertIsNone(peer.poll())
                result = subprocess.run(
                    ["node", "tests/origin_coding.mjs", f"https://fixture.test:{port}", self.ca, f"https://fixture.test:{retiring}"],
                    cwd=ROOT, input=b"", timeout=45, capture_output=True)
            finally:
                stop(peer)
            observed = (base / "seen.log").read_text().splitlines()
            self.assertEqual(result.returncode, 0, (result.stderr, observed))
            self.assertEqual(result.stdout, render(INLINE))
            expected = [("/start", "-"), ("/docs/page.html", "gzip"), ("/first.css?q", "deflate"),
                        ("/last.css", "gzip"), ("/reject/oversize", "gzip"),
                        ("/reject/truncated", "gzip"), ("/index.html", "-")]
            ordered = [f"/index.html?ordered={page_index}" for page_index in range(8)]
            expected += [("/begin", "-"), ("/halt", "-"), ("/retire", "-")]
            refills = ["/begin?pool"] + [f"/index.html?refill={page_index}" for page_index in range(10)]
            expected += [(url, "-") for url in ordered + refills]
            expected += [("/index.html?release", "-"), ("/index.html?after", "-"), ("/retire?pool", "-"),
                         ("/index.html?interrupt", "-")]

            def row(path, coding):
                cookie = "-" if path in ("/start", "/begin", "/retire", "/begin?pool", "/retire?pool", "/index.html?interrupt") else "session=known"
                return f"{path} h3 fixture.test {cookie} [gzip, deflate, br] [{coding}]"
            rows = [line.rsplit(" ", 1) for line in observed]
            self.assertCountEqual([request for request, port in rows], [row(*case) for case in expected])
            pooled = {"/docs/page.html", "/first.css?q", "/last.css"}
            for group in (pooled, ordered, refills, {"/begin", "/halt"}):
                self.assertEqual(len({port for request, port in rows if request.split()[0] in group}), 1)

    def test_ordered_pipe(self):
        origin = self.origins["ipv4"]
        executable = ROOT / "build/targets/origin_quic/chromatic_origin_quic"
        command = [executable, origin, "127.0.0.1", self.ca, "omit", "127.0.0.1"]
        log = self.logs["ipv4"]
        start = log.stat().st_size

        def word(value):
            return value.to_bytes(4, "big")

        target = (origin + "/index.html").encode()
        first = word(len(target)) + target
        for body in (word(0), word(9), word(1) + word(0), word(2) + first,
                     word(2) + first + word(10) + b"short", word(2) + first + word(4364)):
            result = subprocess.run(command, input=word(65534) + body, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 64, result.stderr)
            self.assertEqual(result.stdout, b"CHO1")
        disabled = subprocess.run([*command, "styles"], input=word(65534) + word(1) + first,
                                  capture_output=True, timeout=10)
        self.assertEqual(disabled.returncode, 64)
        self.assertEqual(disabled.stdout, b"CHO2")
        for body in (word(0), word(9), word(1) + word(0), word(2) + first):
            result = subprocess.run(command, input=word(65531) + body, capture_output=True, timeout=10)
            self.assertEqual((result.returncode, result.stdout), (64, b"CHO1"))
        self.assertNotIn(b"[:method:", log.read_bytes()[start:])

    def test_live_origins(self):
        for family, peer in [("ipv4", "127.0.0.1"), ("ipv6", "::1")]:
            log = self.logs[family]
            start = log.stat().st_size
            result = subprocess.run(
                ["node", "tests/origin_quic.mjs", self.origins[family], peer, self.ca],
                cwd=ROOT, timeout=45, input=b"", capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, render(INLINE))
            requests = re.findall(rb"http: stream (0x[0-9a-f]+) \[:path: ([^\]]+)\]", log.read_bytes()[start:])
            self.assertEqual([(int(stream, 16), path.decode()) for stream, path in requests],
                             [(0, "/index.html"), (4, "/wrong.css"), (8, "/invalid.html"), (12, "/index.html?last"),
                              (0, "/index.html"), (0, "/index.html"), (4, "/oversize.html"),
                              (0, "/index.html"), (0, "/docs/page.html"), (4, "/first.css?q"), (8, "/last.css"),
                              (0, "/away.html"), (0, "/bad.html"), (4, "/first.css?q"),
                              (8, "/last.css"), (0, "/index.html"), (0, "/eight.html")]
                             + [(4 * stream_index, "/first.css") for stream_index in range(1, 8)] + [(32, "/last.css")])

    def test_document(self):
        for family in self.origins:
            self.assertEqual(self.navigate("/index.html", 0, mode=family), render(DOC))

    def test_cascade_and_integrity(self):
        for family in self.origins:
            image = self.navigate("/docs/page.html", 0, [pin(FIRST), pin(LAST)], family,
                                  contacts=[(0, "/docs/page.html"), (0, "/first.css?q"), (4, "/last.css")])
            self.assertEqual(image, render(INLINE))

    def test_eight(self):
        image = self.navigate("/eight.html", 0, [pin(FIRST)] * 7 + [pin(LAST)],
                              contacts=[(0, "/eight.html")] + [(4 * stream_index, "/first.css") for stream_index in range(7)]
                              + [(28, "/last.css")])
        self.assertEqual(image, render(INLINE))

    def test_reject(self):
        self.navigate("/index.html", 77, grant="https://other.test", contacts=[])
        self.navigate("/index.html", 69, trust="/etc/ssl/certs/ca-certificates.crt", contacts=[])
        self.navigate("/index.html", 65, expected=pin(b""))
        self.navigate("/index.html", 64, [pin(FIRST)] * 9)
        self.navigate("/oversize.html", 69)
        for path in ("/quirks.html", "/limited.html"):
            self.navigate(path, 65, [pin(FIRST), pin(LAST)], contacts=[(0, path)])
        for path in ("/invalid.html", "/missing.html", "/wrong.css"):
            self.navigate(path, 65)
        self.navigate("/docs/page.html", 65, [pin(FIRST)])
        self.navigate("/docs/page.html", 65, [pin(FIRST), pin(FIRST)])
        self.navigate("/type.html", 65, [pin(FIRST), pin(DOC)])
        self.navigate("/bad.html", 65, [pin(FIRST), pin(LAST)])
        self.navigate("/away.html", 77, [pin(FIRST), pin(LAST)], contacts=[(0, "/away.html")])
        self.navigate("/docs/page.html", 65, [pin(FIRST), pin(LAST)],
                      expected=pin(b"wrong"), contacts=[(0, "/docs/page.html")])


if __name__ == "__main__":
    unittest.main()
