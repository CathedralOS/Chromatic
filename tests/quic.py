"""Compare explicitly authorized loopback HTTP/3 fixtures with offline PNGs."""
from base64 import b64encode
from hashlib import sha256, sha384
from pathlib import Path
import gzip
import json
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
    """Run the same source and destination handlers behind three QUIC listeners."""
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
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as relay:
            relay.bind(("127.0.0.3", 0))
            relay_port = relay.getsockname()[1]
        self.next_origin = f"https://relay.cors.test:{relay_port}"
        config = config.replace("RELAY_PORT", str(relay_port)).replace("RELAY_BACKEND", str(self.relay.server_port))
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
            self.assertIn("https://" + authority, (self.source, self.destination, self.next_origin))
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

    def navigate(self, path, code, pins=(), mode="ipv4", grant=None, expected=None, trust=None, contacts=None,
                 timeline=False):
        origin = self.origins[mode]
        digest = expected or pin(self.pages.get(path, b""))
        log = self.logs[mode]
        offset = log.stat().st_size
        result = subprocess.run([APP, grant or origin, origin + path, trust or self.ca,
                                 digest, "timeline" + mode[-1] if timeline else mode, *pins], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, code, (path, result.stderr))
        if contacts is not None:
            lines = log.read_bytes()[offset:]
            requests = re.findall(rb"http: stream (0x[0-9a-f]+) \[:path: ([^\]]+)\]", lines)
            self.assertCountEqual([(int(stream, 16), path.decode()) for stream, path in requests],
                                  contacts)
        if code:
            self.assertEqual(result.stdout, b"")
        return result.stdout

    def test_cached_site_sheets(self):
        import site_sheets
        site_sheets.nginx(self, 3)

    def test_navigation_grants(self):
        worker = ROOT / "build/targets/origin_quic/chromatic_origin_quic"
        origin = self.origins["ipv4"]
        address = "127.0.0.1"
        second = "https://other.test"
        for mode, tail, expected in [
            ("same-origin", ["site-cache", second, address], 64),
            ("omit", ["site-cache", second, "::1"], 77),
            ("omit", ["site-cache", second, address, "styles"], 77),
            ("omit", ["site-cache"], 77),
            ("omit", ["sites"], 77), ("omit", ["site-styles", second], 77),
            ("same-origin", ["sites", second, address], 64),
            ("same-origin", ["site-styles", second, address], 64),
            ("omit", ["sites", origin, address], 77),
            ("omit", ["sites", second, "::1"], 77),
            ("omit", ["sites", second, address, ""], 77),
            ("omit", ["site-styles", second, address, "transfer"], 77),
            ("omit", ["sites", *[field for site_index in range(8)
                                 for field in (f"https://site{site_index}.test", address)]], 77),
        ]:
            with self.subTest(mode=mode, tail=tail):
                result = subprocess.run([worker, origin, address, self.ca, mode, address, *tail],
                                        input=b"", capture_output=True, timeout=5)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertFalse(result.stdout)
        for command in range(65530, 65536):
            with self.subTest(command=command):
                result = subprocess.run([worker, origin, address, self.ca, "omit", address, "sites", second, address],
                                        input=command.to_bytes(4, "big"), capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertEqual(result.stdout, b"CHO1")

    def test_navigation(self):
        config = (ROOT / "tests/destinations_quic.conf").read_text()
        nginx = os.environ.get("NGINX_BIN", "nginx")
        debug = b"--with-debug" in subprocess.check_output([nginx, "-V"], stderr=subprocess.STDOUT, timeout=5)
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                "-nodes", "-days", "1", "-subj", "/CN=fixture.test", "-addext",
                "subjectAltName=DNS:fixture.test,DNS:other.test", "-keyout", "key.pem", "-out", "cert.pem",
            ], cwd=base, check=True, timeout=10)
            with (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as primary,
                  socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as secondary):
                primary.bind(("127.0.0.1", 0))
                secondary.bind(("127.0.0.1", 0))
                first = primary.getsockname()[1]
                second = secondary.getsockname()[1]
            (base / "nginx.conf").write_text(config.replace("PRIMARY", str(first)).replace("SECONDARY", str(second)))
            peer = subprocess.Popen([nginx, "-p", folder + "/", "-c", "nginx.conf", "-e", "stderr"])
            try:
                time.sleep(0.3)
                self.assertIsNone(peer.poll())
                result = subprocess.run(["node", "tests/destinations_quic.mjs", f"https://fixture.test:{first}",
                                         "127.0.0.1", base / "cert.pem", f"https://other.test:{second}", "127.0.0.2"],
                                        cwd=ROOT, capture_output=True, timeout=45)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, render(b'<!doctype html><style>' + FIRST + b'</style><body><div></div>'))
            finally:
                stop(peer)
            self.verify_cache_switches(base / "paired.log", first, second)
            paths = ["/docs/page", "/home", "/depart", "/middle", "/docs/page", "/docs/sheet.css",
                     "/blocked", "/cross", "/inactive", "/conflict", "/broken", "/home", "/home",
                     "/docs/page", "/docs/sheet.css",
                     "/return", "/home"]
            records = [line.split() for line in (base / "seen.log").read_text().splitlines()]
            self.assertEqual([record[6] for record in records], paths)
            for request_index, record in enumerate(records):
                address, name, port = ("127.0.0.1", "fixture.test", first) if request_index in (1, 2, 6, 12, 16) else (
                    "127.0.0.2", "other.test", second)
                self.assertEqual(record[2:6], [address, "h3", name, f"{name}:{port}"])
                self.assertEqual(record[8:], ["-"] * 4)
            children = (5, 11, 14)
            for request_index in children:
                self.assertEqual(records[request_index][1], records[request_index - 1][1])
            if debug:
                self.verify_navigation_streams(base / "debug.log", records, children)

    def verify_cache_switches(self, path, first, second):
        primary = f"127.0.0.1 h3 fixture.test fixture.test:{first} GET /paired"
        secondary = f"127.0.0.2 h3 other.test other.test:{second} GET /paired"
        # Cookie, Authorization, Alt-Used and Referer must remain absent.
        # Only local reloads carry a validator, always from the same origin.
        self.assertEqual(path.read_text().splitlines(), [
            f"{primary}/item?q=1 200 [] [] [] [] [] []",
            f'{primary}/item?q=1 304 ["alpha"] [] [] [] [] []',
            f"{primary}/to-b 302 [] [] [] [] [] []",
            f"{secondary}/item?q=1 200 [] [] [] [] [] []",
            f'{secondary}/item?q=1 304 ["beta"] [] [] [] [] []',
            f"{secondary}/to-a 307 [] [] [] [] [] []",
            f"{primary}/item?q=1 200 [] [] [] [] [] []",
            f"{primary}/denied 302 [] [] [] [] [] []",
            f"{secondary}/broken 302 [] [] [] [] [] []",
            f"{primary}/item?q=1 200 [] [] [] [] [] []",
        ])

    def verify_navigation_streams(self, path, records, children):
        # nginx assigns each HTTP/3 request its own log ID. Correlate
        # the stream receive event with its parent connection.
        owner = {}
        received = {}
        for line in path.read_text(errors="replace").splitlines():
            fields = line.split()
            if len(fields) < 9 or fields[5:7] != ["quic", "stream"]:
                continue
            request, stream = fields[4], fields[7]
            if stream not in ("id:0x0", "id:0x4"):
                continue
            if fields[8] == "create":
                owner[stream] = request
            if len(fields) >= 10 and fields[8] == "recv" and fields[9].startswith("len:"):
                received[request] = (owner[stream], stream)
        documents = set()
        for request_index, record in enumerate(records):
            connection, stream = received["*" + record[0]]
            if request_index in children:
                self.assertEqual(stream, "id:0x4")
                self.assertEqual(connection, received["*" + records[request_index - 1][0]][0])
            else:
                self.assertEqual(stream, "id:0x0")
                self.assertNotIn(connection, documents)
                documents.add(connection)

    def test_page_cache_commands(self):
        worker = ROOT / "build/targets/origin_quic/chromatic_origin_quic"
        address = "127.0.0.1"
        args = [worker, self.origins["ipv4"], address, self.ca, "omit", address, "page-cache"]
        for credentials, mode, extra in [("same-origin", "cached-styles", []), ("omit", "cached-styles", ["styles"]),
                                         ("omit", "private-styles", []), ("same-origin", "private-styles", ["sites"])]:
            refused = subprocess.run([*args[:4], credentials, address, mode, *extra],
                                     input=b"", capture_output=True, timeout=5)
            self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        for option in ("styles", "sites", "alt=443", "transfer", "cors-stream"):
            with self.subTest(option=option):
                result = subprocess.run([*args, option], input=b"", capture_output=True, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (64, b""))
        for command in [65530, 65531, 65532, 65533, 65534, 65535, 65536, 69900]:
            with self.subTest(command=command):
                result = subprocess.run(args, input=command.to_bytes(4, "big"), capture_output=True, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (64, b"CHC1"))

    def test_pinned_cache(self):
        from page_cache import EXPECTED
        observed = [(path, 304 if tag and path != "/replace" else 200, tag, cookie)
                    for path, tag, cookie in EXPECTED]
        self.check_cache("page_cache", observed)

    def test_stylesheet_expiry(self):
        import stylesheet_expiry
        stylesheet_expiry.check(self, True)

    def test_stylesheet_asset(self):
        import stylesheet_asset
        stylesheet_asset.check(self, True)

    def test_private_styles(self):
        from private_styles import EXPECTED
        self.check_cache("private_styles", EXPECTED)

    def test_cache_scope(self):
        from cache_journey import limits
        limits(self, 3)

    def test_cache_journey(self):
        from cache_journey import journey, expected
        self.assertEqual(journey(self, 3), expected())
        self.assertEqual(journey(self, 3, pooled=True), expected())

    def test_cached_styles(self):
        from cached_styles import EXPECTED
        self.check_cache("cached_styles", [(*entry, None) for entry in EXPECTED])

    def check_cache(self, script, expected):
        import cached_styles
        config = (ROOT / "tests/origin_quic_cache.conf").read_text()
        for family, address in [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")]:
            with self.subTest(address=address), tempfile.TemporaryDirectory() as folder:
                base = Path(folder)
                for name in ("cert.pem", "key.pem"):
                    (base / name).write_bytes((self.ca.parent / name).read_bytes())
                (base / "public").mkdir()
                (base / "public/item").write_bytes(gzip.compress(b"<p>visitor</p>"))
                cached_styles.install(base / "public")
                with socket.socket(family, socket.SOCK_DGRAM) as listener:
                    listener.bind((address, 0))
                    port = listener.getsockname()[1]
                authority = f"fixture.test:{port}"
                host = address if family == socket.AF_INET else f"[{address}]"
                (base / "nginx.conf").write_text(config.replace("ADDRESS", host).replace("PORT", str(port)))
                peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", folder + "/",
                                         "-c", "nginx.conf", "-e", "stderr"])
                try:
                    time.sleep(0.3)
                    self.assertIsNone(peer.poll())
                    result = subprocess.run(["node", f"tests/{script}.mjs", "https://" + authority, address,
                                             self.ca, address], cwd=ROOT, timeout=35, capture_output=True)
                finally:
                    stop(peer)
                seen = (base / "seen.log").read_text().splitlines()
                self.assertEqual(result.returncode, 0, (result.stderr[-1500:], seen))
                self.assertEqual(seen, [
                    f"h3 fixture.test {authority} GET {path} {status} [{tag or ''}] [{cookie or ''}] [] [] [gzip, deflate, br, zstd]"
                    for path, status, tag, cookie in expected
                ])
                if script == "cached_styles":
                    print("HTTP/3 page and sheets (ms)", address, result.stdout.decode().strip())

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
                return f"{path} h3 fixture.test {cookie} [gzip, deflate, br, zstd] [{coding}]"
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

    def test_timeline(self):
        for family in self.origins:
            for path, pins, sheets in [
                ("/index.html", [], []),
                ("/docs/page.html", [pin(FIRST), pin(LAST)], ["/first.css?q", "/last.css"]),
                ("/eight.html", [pin(FIRST)] * 7 + [pin(LAST)], ["/first.css"] * 7 + ["/last.css"]),
            ]:
                requests = [(0, path)] + [(4 * sheet_index, sheet) for sheet_index, sheet in enumerate(sheets)]
                framed = self.navigate(path, 0, pins, family, contacts=requests, timeline=True)
                reply = subprocess.check_output(["node", "tests/quic_timeline.mjs", str(len(pins))],
                                                input=framed, timeout=10)
                decoded = json.loads(reply)
                self.assertEqual(decoded["digest"], pin(render(INLINE if pins else DOC)))
                connections = decoded["timeline"]
                self.assertEqual([batch["kind"] for batch in connections],
                                 ["document", "stylesheets"] if pins else ["document"])
                observed = [stream["streamId"] for batch in connections for stream in batch["streams"]]
                self.assertEqual(observed, [stream_id for stream_id, _ in requests])
            self.navigate("/index.html", 65, mode=family, expected=pin(b""), timeline=True)
            self.navigate("/docs/page.html", 65, [pin(FIRST), pin(FIRST)], family, timeline=True)
            self.navigate("/away.html", 77, [pin(FIRST), pin(LAST)], family, timeline=True,
                          contacts=[(0, "/away.html")])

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
