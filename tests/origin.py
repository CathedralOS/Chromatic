"""Live browser sessions with explicit loopback destinations and no DNS."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread
from concurrent.futures import ThreadPoolExecutor
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import RequestReceived
from websockets.sync.server import serve as websocket_server
from websockets.extensions.permessage_deflate import ServerPerMessageDeflateFactory
from websockets.exceptions import ConnectionClosed
from http import HTTPStatus
from base64 import b64encode
from hashlib import sha256
import gzip
import socket
import select
import ssl
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = ROOT / "build/targets/origin/chromatic_origin"


FIRST = b"body{background-color:navy}div{height:40px;background-color:gold}"
LAST = b"div{height:20px;background-color:blue}"
DIGEST = b64encode(sha256(LAST).digest())
LINK = b'<link rel=stylesheet href="/assets/first">'
SECOND = b'<link href="/assets/last" rel=stylesheet integrity="sha256-' + DIGEST + b'">'
LAYOUT = b'<!doctype html>' + LINK + b'<style>div{background-color:lime}</style>' + SECOND + b'<body><div></div>'
SITES = {
    "/layout": LAYOUT.replace(LINK, b'<link rel=canonical href="https://other.invalid/copy">' +
                              b'<link href="/unused" rel=" ICON " sizes="32x32">' * 8 + LINK +
                              b'<link rel="shortcut icon" href="/favicon.ico">'),
    "/screen": LAYOUT.replace(
        LINK, b'<link rel=" StyleSheet " media=" Screen " type=" TEXT/CSS " href="/assets/first">'
        b'<link href="/unused" rel=stylesheet disabled><link rel="stylesheet" disabled="DISABLED" href="/disabled">'
        b'<link rel=stylesheet media=" print " href="/print.css">'
    ).replace(SECOND, SECOND.replace(b'rel=stylesheet', b'rel=STYLESHEET type=text/css media=all')),
    "/conflict": LAYOUT.replace(SECOND, b'<link rel=stylesheet media=screen MEDIA=print href="/never">'),
    "/retype": LAYOUT.replace(SECOND, b'<link rel=stylesheet type=text/css TYPE=text/plain href="/never">'),
    "/twice": LAYOUT.replace(SECOND, b'<link rel=stylesheet href="/never" HREF="/other">'),
    "/unsupported": LAYOUT.replace(SECOND, b'<link rel=stylesheet type=text/plain href="/never">'),
    "/combination": LAYOUT.replace(SECOND, b'<link rel="stylesheet preload" href="/never">'),
    "/query-list": LAYOUT.replace(SECOND, b'<link rel=stylesheet media="screen, print" href="/never">'),
    "/inactive-url": LAYOUT.replace(SECOND, b'<link rel=stylesheet disabled href="data:text/css,div{}">'),
    "/print-peer": LAYOUT.replace(SECOND, b'<link rel=stylesheet media=print href="https://other.invalid/x">'),
    "/mixed": LAYOUT.replace(SECOND, b'<link rel="icon stylesheet" href="/never">'),
    "/preload": LAYOUT.replace(SECOND, b'<link rel=preload as=style href="/never">'),
    "/legacy": LAYOUT, "/repeat": LAYOUT, "/duplicate": LAYOUT,
    "/css-label": LAYOUT.replace(b"/assets/last", b"/assets/legacy"),
    "/assets/legacy": LAST,
    "/bare": b"<!doctype html><p>No linked styles</p>",
    "/waiting-style": LAYOUT.replace(b"/assets/first", b"/waiting"),
    "/cross": LAYOUT.replace(b"/assets/last", b"https://other.invalid/last"),
    "/tampered": LAYOUT.replace(DIGEST, b64encode(sha256(FIRST).digest())),
    "/css-type": LAYOUT.replace(b"/assets/last", b"/assets/plain"),
    "/css-limit": LAYOUT.replace(b"/assets/last", b"/assets/large"),
    "/sheet-away": LAYOUT.replace(b"/assets/last", b"/assets/away"),
    "/many": LAYOUT.replace(LINK, LINK * 8),
    "/assets/first": FIRST, "/assets/last": LAST, "/assets/plain": LAST,
    "/assets/large": b" " * 65537, "/assets/away": b"",
}


class Peer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.server.seen.append((self.path, self.headers.get("Host"), self.headers.get("Cookie")))
        if self.path in SITES:
            self.send_response(302 if self.path == "/assets/away" else 200)
            if self.path == "/assets/away":
                self.send_header("Location", "https://other.invalid/last")
            if self.path == "/layout":
                self.send_header("Set-Cookie", "sheet=yes; Path=/assets; Secure; HttpOnly")
            media = {
                "/layout": 'Text/HTML;Charset="UTF-8"',
                "/assets/last": "text/CSS;charset=UTF-8",
                "/assets/legacy": "text/css;charset=windows-1252",
                "/assets/plain": "text/plain",
                "/legacy": "text/html; charset=shift_jis",
                "/repeat": "text/html; charset=utf-8; CHARSET=UTF-8",
            }.get(self.path, "text/css" if self.path.startswith("/assets/") else "text/html")
            self.send_header("Content-Type", media)
            if self.path == "/duplicate":
                self.send_header("Content-Type", media)
            body = gzip.compress(SITES[self.path])
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            if not self.server.keep_styles:
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/waiting":
            self.server.waiting.set()
            self.connection.settimeout(6)
            try:
                if self.connection.recv(1) == b"":
                    self.server.closed.set()
            except (ConnectionResetError, BrokenPipeError):
                self.server.closed.set()
            return
        moved = self.path in ("/start", "/away", "/loop", "/sheet-start")
        self.send_response(302 if moved else 200)
        body = b'<input type=checkbox aria-label="Done">'
        if self.path == "/sheet-start":
            self.send_header("Location", "/layout")
        if self.path == "/docs/seed":
            self.send_header("Set-Cookie", "session=ordered; Path=/docs; Secure; HttpOnly")
        if self.path == "/start":
            self.send_header("Location", "/docs/index")
            self.send_header("Set-Cookie", "id=alpha; Path=/docs; Secure; HttpOnly")
        if self.path == "/away":
            self.send_header("Location", "https://wrong.invalid:12345/denied")
        if self.path == "/loop":
            self.send_header("Location", "/loop")
        if self.path == "/docs/index" and getattr(self.server, "cache_index", False):
            self.send_header("Cache-Control", "max-age=600")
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


class GrantPolicy(unittest.TestCase):
    def test_worker_selection(self):
        subprocess.run(["node", "tests/origin_grant.mjs"], cwd=ROOT, check=True, timeout=10)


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

    def serve(self, peer, keep_styles=False, handler=Peer, cache_index=False):
        server = (Six if ":" in peer else HTTPServer)((peer, 0), handler)
        self.addCleanup(server.server_close)
        server.socket = self.context.wrap_socket(server.socket, server_side=True)
        self.waiting = server.waiting = Event()
        self.closed = server.closed = Event()
        server.seen = []
        server.keep_styles = keep_styles
        server.cache_index = cache_index
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.seen = server.seen
        self.authority = f"browser.invalid:{server.server_port}"
        self.origin = "https://" + self.authority
        self.peer = peer

    def run_agent(self, mode, *args):
        run = subprocess.run(["node", "tests/origin.mjs", self.origin, self.peer, self.ca, mode, *args],
                             cwd=ROOT, timeout=50, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertTrue(all(host == self.authority for _, host, _ in self.seen))
        self.assertTrue(all(name == "browser.invalid" for name in self.names))

    def check_ordered(self, mode, *args):
        self.run_agent(mode, *args)
        self.assertEqual([(path, cookie) for path, _, cookie in self.seen], [
            ("/docs/seed", None),
            *((f"/docs/page{page_index}", "session=ordered") for page_index in range(7)),
            ("/docs/second", "session=ordered"), ("/start", None),
        ])
        self.assertEqual(self.names, ["browser.invalid"] * 2)

    def test_cached_site_sheets(self):
        import site_sheets
        site_sheets.tcp(self)

    def test_granted_destinations(self):
        ports = []

        class Linked(Peer):
            def do_GET(self):
                if self.path in ("/linked", "/assets/first"):
                    ports.append(self.client_address[1])
                if self.path not in ("/inline", "/linked", "/other-site"):
                    return super().do_GET()
                self.server.seen.append((self.path, self.headers.get("Host"), self.headers.get("Cookie")))
                source = first_origin if self.path == "/other-site" else ""
                sheet = (b"<style>" + FIRST + b"</style>" if self.path == "/inline"
                         else f'<link rel="stylesheet" href="{source}/assets/first">'.encode())
                body = b"<!doctype html>" + sheet + b"<body><div></div>"
                self.send_response(200)
                self.send_header("Cache-Control", "max-age=600")
                self.send_header("Set-Cookie", "private=yes; Path=/; Secure")
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.serve("::1", keep_styles=True, handler=Linked, cache_index=True)
        next_origin, next_seen, next_authority = self.origin, self.seen, self.authority

        class Depart(Linked):
            def do_GET(self):
                if self.path not in ("/depart", "/styled"):
                    return super().do_GET()
                self.server.seen.append((self.path, self.headers.get("Host"), self.headers.get("Cookie")))
                self.send_response(302)
                self.send_header("Location", next_origin + ("/start" if self.path == "/depart" else "/linked"))
                self.send_header("Set-Cookie", "ignored=yes; Secure; Path=/")
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.serve("127.0.0.1", handler=Depart)
        first_origin = self.origin
        run = subprocess.run(["node", "tests/destinations.mjs", self.origin, self.peer, self.ca, next_origin],
                             cwd=ROOT, timeout=35, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen, next_seen))
        self.assertEqual(self.seen, [(path, self.authority, None)
                                    for path in ["/home", "/depart", "/home", "/away", "/inline", "/styled", "/inline"]])
        self.assertEqual(next_seen, [(path, next_authority, None) for path in [
            "/start", "/docs/index", "/docs/form?x=1", "/docs/index", "/docs/index",
            "/linked", "/assets/first", "/other-site", "/linked", "/assets/first"]])
        self.assertEqual(self.names, ["browser.invalid"] * 15)
        self.assertEqual(ports, [ports[0], ports[0], ports[2], ports[2]])
        for mode, extra in [("same-origin", [next_origin, "::1"]), ("omit", []), ("omit", [next_origin]),
                            ("omit", [next_origin, "::1", "page-cache"])]:
            refused = subprocess.run([ORIGIN, self.origin, self.peer, self.ca, mode, "site-styles", *extra],
                                     input=b"", capture_output=True, timeout=5)
            self.assertIn(refused.returncode, [64, 77])
            self.assertFalse(refused.stdout)
        for mode, extra in [("omit", []), ("omit", [next_origin]), ("omit", [self.origin, self.peer]),
                            ("same-origin", [next_origin, "::1"]), ("omit", [next_origin, "localhost"])]:
            refused = subprocess.run([ORIGIN, self.origin, self.peer, self.ca, mode, "sites", *extra],
                                     input=b"", capture_output=True, timeout=5)
            self.assertIn(refused.returncode, [64, 77])
            self.assertFalse(refused.stdout)

    def test_pinned_cache(self):
        from page_cache import CachePeer, EXPECTED
        self.serve("127.0.0.1", handler=CachePeer)
        run = subprocess.run(["node", "tests/page_cache.mjs", self.origin, self.peer, self.ca],
                             cwd=ROOT, timeout=35, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertEqual(self.seen, [(*request, ["gzip, deflate, br, zstd"]) for request in EXPECTED])
        self.assertEqual(self.names, ["browser.invalid"] * len(self.seen))

    def test_stylesheet_expiry(self):
        import stylesheet_expiry
        stylesheet_expiry.check(self, False)

    def test_stylesheet_asset(self):
        import stylesheet_asset
        stylesheet_asset.check(self, False)

    def test_private_styles(self):
        import private_styles
        self.serve("127.0.0.1", handler=private_styles.Peer)
        run = subprocess.run(["node", "tests/private_styles.mjs", self.origin, self.peer, self.ca],
                             cwd=ROOT, timeout=40, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertEqual(self.seen, [(path, status, tag, ["gzip, deflate, br, zstd"], cookie, None)
                                     for path, status, tag, cookie in private_styles.EXPECTED])
        self.assertEqual(self.names, ["browser.invalid"] * len(self.seen))

    def test_cached_styles(self):
        import cached_styles
        self.serve("127.0.0.1", handler=cached_styles.Peer)
        worker = [ORIGIN, self.origin, self.peer, self.ca]
        for options in [["same-origin", "cached-styles"], ["omit", "cached-styles", "sites"],
                        ["omit", "private-styles"], ["same-origin", "private-styles", "sites"]]:
            refused = subprocess.run([*worker, *options], input=b"", capture_output=True, timeout=5)
            self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        run = subprocess.run(["node", "tests/cached_styles.mjs", self.origin, self.peer, self.ca],
                             cwd=ROOT, timeout=40, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertEqual(self.seen, [(*entry, ["gzip, deflate, br, zstd"], None, None) for entry in cached_styles.EXPECTED])
        self.assertEqual(self.names, ["browser.invalid"] * len(self.seen))
        print("HTTP/1.1 page and sheets (ms)", run.stdout.decode().strip())

    def test_linked_pool(self):
        self.serve("127.0.0.1", keep_styles=True)
        run = subprocess.run(["node", "tests/linked_pool.mjs", self.origin, self.peer, self.ca, "session"],
                             cwd=ROOT, timeout=40, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertEqual([row[0] for row in self.seen], [
            "/bare", "/layout", "/assets/first", "/assets/last", "/bare", "/layout", "/assets/first", "/assets/last",
            "/cross", "/tampered", "/assets/first", "/assets/last",
            "/css-type", "/assets/first", "/assets/plain",
            "/sheet-away", "/assets/first", "/assets/away", "/away", "/large", "/bare",
        ])
        self.assertEqual([row[0] for row in self.seen if row[2]], ["/assets/first", "/assets/last"] * 2)
        self.assertEqual({row[2] for row in self.seen if row[2]}, {"sheet=yes"})
        self.assertEqual(self.names, ["browser.invalid"] * 10)

    def test_linked_markers(self):
        self.serve("127.0.0.1")
        marker = (65529).to_bytes(4, "big")
        for suffix, payload, protocol, exit_code in (
                ([], marker, b"CHO1", 64),
                (["styles"], marker, b"CHO2", 64),
                (["page-cache"], marker, b"CHC1", 64),
                (["cached-styles"], marker * 2, b"CHC2", 74),
                (["cached-styles"], marker + bytes(4), b"CHC2", 74),
                (["cached-styles"], (65531).to_bytes(4, "big"), b"CHC2", 64)):
            result = subprocess.run([ORIGIN, self.origin, self.peer, self.ca, "omit", *suffix],
                                    input=payload, timeout=5, capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (exit_code, protocol))
        self.assertFalse(self.names)
        self.assertFalse(self.seen)

    def test_linked_cancel(self):
        self.check_cancellation("cancel", ["/bare", "/waiting-style", "/waiting"], linked=True)

    def test_linked_timeout(self):
        self.serve("127.0.0.1", keep_styles=True)
        run = subprocess.run(["node", "tests/linked_pool.mjs", self.origin, self.peer, self.ca, "timeout"],
                             cwd=ROOT, timeout=12, capture_output=True)
        self.assertEqual(run.returncode, 0, (run.stderr[-1500:], self.seen))
        self.assertTrue(self.closed.wait(2))
        self.assertEqual([row[0] for row in self.seen], ["/bare", "/waiting-style", "/waiting"])
        self.assertEqual(self.names, ["browser.invalid"])

    def test_pool_protocol(self):
        self.serve("127.0.0.1")

        def word(count):
            return count.to_bytes(4, "big")

        def target(url):
            address = url.encode()
            return word(len(address)) + address

        def submit(request):
            return subprocess.run([ORIGIN, self.origin, self.peer, self.ca, "omit"],
                                  input=request, timeout=12, capture_output=True)

        start = word(65531) + word(1) + target(self.origin + "/docs/seed")
        for suffix in (b"", bytes(3), word(9), word(1) + word(5) + b"x"):
            result = submit(start + suffix)
            self.assertEqual(result.returncode, 74)
            self.assertEqual(result.stdout[:5], b"CHO1\x00")
            self.assertEqual(result.stdout[-1:], b"\x01")

        # Leave eight URLs in the profile. A group of seven after the
        # seed exhausts that budget. The next command must not reach TLS.
        denied = word(65534) + word(8) + target("https://other.invalid/") * 8
        refill = word(7) + target(self.origin + "/docs/next") * 7
        extra = target(self.origin + "/never")
        result = submit(denied * 127 + start + refill + word(0) + extra + word(0))
        self.assertEqual(result.returncode, 64)
        self.assertTrue(result.stdout.endswith(b"\x01\x00"))
        self.assertEqual(self.names, ["browser.invalid"] * 5)
        self.assertEqual([row[0] for row in self.seen], ["/docs/seed"] * 5 + ["/docs/next"] * 7)

    def test_pool(self):
        self.serve("127.0.0.1")
        self.run_agent("pool")
        self.assertEqual([(path, cookie) for path, _, cookie in self.seen], [
            ("/docs/seed", None), ("/docs/second", "session=ordered"),
            ("/docs/last", "session=ordered"), ("/docs/again", "session=ordered"),
            ("/docs/after", "session=ordered"),
        ])
        self.assertEqual(self.names, ["browser.invalid"] * 3)

    def test_ordered(self):
        self.serve("127.0.0.1")
        self.check_ordered("ordered")

    def test_connect_proxy(self):
        self.serve("127.0.0.1", keep_styles=True)
        authority = self.authority
        destination = (self.peer, int(authority.split(":")[1]))
        attempts = []

        class Tunnel(BaseHTTPRequestHandler):
            # Only the synthetic peer can receive bytes. The request never
            # supplies a socket address, even when checking the authority.
            def do_CONNECT(self):
                attempts.append((self.path, self.headers.get("Cookie"),
                                 self.headers.get("Authorization"), self.headers.get("Proxy-Authorization")))
                if self.path != authority or self.server.deny:
                    self.send_error(407)
                    return
                with socket.create_connection(destination, timeout=4) as upstream:
                    self.send_response_only(200, "Connection Established")
                    self.end_headers()
                    self.connection.settimeout(4)
                    routes = {self.connection: upstream, upstream: self.connection}
                    while ready := select.select(list(routes), [], [], 6)[0]:
                        for source in ready:
                            data = source.recv(16384)
                            if not data:
                                return
                            routes[source].sendall(data)

            def log_message(self, *args):
                pass

        proxy = HTTPServer((self.peer, 0), Tunnel)
        self.addCleanup(proxy.server_close)
        proxy.deny = False
        thread = Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(proxy.shutdown)
        endpoint = f"http://127.0.0.1:{proxy.server_port}"
        self.run_agent("tunnel", endpoint)
        self.assertEqual(attempts, [(authority, None, None, None)] * 4)
        proxy.deny = True
        self.run_agent("denied-proxy", endpoint)
        self.assertEqual(attempts, [(authority, None, None, None)] * 5)
        self.assertEqual([(path, cookie) for path, _, cookie in self.seen], [
            ("/start", None), ("/docs/index", "id=alpha"), ("/away", None),
            ("/docs/form?x=1", "id=alpha"),
        ])
        self.assertEqual(self.names, ["browser.invalid"] * 4)
        proxy.deny = False
        self.seen.clear()
        self.names.clear()
        self.check_ordered("ordered-proxy", endpoint)
        self.assertEqual(attempts, [(authority, None, None, None)] * 7)

        for mode, cookie in (("styled-tunnel", "sheet=yes"), ("anonymous-tunnel", None)):
            attempts.clear()
            self.seen.clear()
            self.names.clear()
            self.run_agent(mode, endpoint)
            self.assertEqual(attempts, [(authority, None, None, None)] * 3)
            self.assertEqual(self.names, ["browser.invalid"] * 3)
            self.assertEqual([(path, sent) for path, _, sent in self.seen], [
                ("/layout", None), ("/assets/first", cookie), ("/assets/last", cookie),
                ("/cross", None),
                ("/tampered", None), ("/assets/first", cookie), ("/assets/last", cookie),
            ])

    def test_http2_socket_grant(self):
        self.serve("127.0.0.1")
        worker = [ORIGIN, self.origin, self.peer, self.ca]
        address = b"wss://" + self.origin[8:].encode() + b"/chat?id=1"
        for mode, credentials, route, extra, status, banner in [
            ("profile-h2", "same-origin", address, [], 64, b""),
            ("profile-h2", "omit", b"wss://other.invalid/chat?id=1", [], 64, b""),
            ("profile-h2", "omit", address, ["styles"], 64, b""),
            # UPGRADE requires a successfully loaded page.
            ("profile-h2", "omit", address, [], 74, b"CHO1"),
            ("private-h2", "omit", address, [], 64, b""),
            ("private-h2", "same-origin", b"wss://other.invalid/chat?id=1", [], 64, b""),
            ("private-h2", "same-origin", address, ["profile-h2"], 64, b""),
            ("private-h2", "same-origin", address, [], 74, b"CHO1"),
        ]:
            payload = len(route).to_bytes(4, "big") + route + (65535).to_bytes(4, "big")
            refused = subprocess.run([*worker, credentials, mode, *extra],
                                     input=payload, timeout=5, capture_output=True)
            self.assertEqual((refused.returncode, refused.stdout), (status, banner))
        for token in [b"", b"a,b", b"bad token", b"z" * 129, b"\x80", b"chat\x00"]:
            with self.subTest(token=token):
                payload = len(address).to_bytes(4, "big") + address + len(token).to_bytes(4, "big") + token
                refused = subprocess.run([*worker, "same-origin", "private-h2-sub"],
                                         input=payload, timeout=5, capture_output=True)
                self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        self.assertEqual((self.names, self.seen), ([], []))

    def test_http2_socket(self):
        import socket_http2
        for peer in ("127.0.0.1", "::1"):
            for credentials in ("omit", "same-origin"):
                with self.subTest(peer=peer, credentials=credentials):
                    socket_http2.check(self, "echo", peer, credentials)
                    socket_http2.check(self, "negotiated", peer, credentials)

    def test_http2_flow_control(self):
        import socket_http2
        for peer, credentials in [("127.0.0.1", "omit"), ("::1", "same-origin")]:
            for mode in ("sustained", "stalled"):
                with self.subTest(peer=peer, mode=mode):
                    socket_http2.check(self, mode, peer, credentials)

    def test_http2_refusal(self):
        import socket_http2
        for mode in ("disabled", "alpn", "redirect", "oversize", "untrusted", "abort", "throw", "going-away", "missing", "mismatch"):
            for credentials in ("omit", "same-origin"):
                with self.subTest(mode=mode, credentials=credentials):
                    socket_http2.check(self, mode, credentials=credentials)

    def test_profile_socket(self):
        self.peer = "127.0.0.1"
        self.seen = []
        origins = []
        closed = Event()
        close_codes = []

        def on_request(connection, request):
            self.seen.append((request.path, request.headers["Host"], request.headers.get("Cookie")))
            if request.path == "/chat?id=1":
                origins.append(request.headers["Origin"])
                return None
            response = connection.respond(HTTPStatus.OK, "<p>Account</p>")
            del response.headers["Content-Type"]
            response.headers["Content-Type"] = "text/html"
            if request.path == "/seed":
                response.headers["Set-Cookie"] = "session=first; Path=/; Secure; HttpOnly"
            return response

        def on_response(connection, request, response):
            if response.status_code == 101:
                response.headers["Set-Cookie"] = "session=second; Path=/; Secure; HttpOnly"

        def echo(socket):
            try:
                for message in socket:
                    socket.send(message)
            except ConnectionClosed:
                pass
            finally:
                close_codes.append(socket.close_code)
                if len(close_codes) == 5:
                    closed.set()

        with websocket_server(echo, self.peer, 0, ssl=self.context, compression=None,
                              process_request=on_request, process_response=on_response, close_timeout=3) as server:
            self.authority = f"browser.invalid:{server.socket.getsockname()[1]}"
            self.origin = "https://" + self.authority
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.run_agent("shared")
                self.run_agent("anonymous")
                self.run_agent("cancel-shared")
                self.assertTrue(closed.wait(3))
                self.assertCountEqual(close_codes, [1000] * 4 + [1006])
            finally:
                server.shutdown()
                thread.join(5)
        self.assertEqual(origins, [self.origin] * 5)
        self.assertEqual([path for path, _, _ in self.seen],
                         ["/seed", "/chat?id=1", "/check", "/chat?id=1", "/check"] * 2 + ["/seed", "/chat?id=1"])
        self.assertEqual([cookie for _, _, cookie in self.seen],
                         [None, "session=first"] + ["session=second"] * 3 + [None] * 7)

    def test_required_protocol(self):
        self.peer = "::1"
        self.seen = []
        offers = []
        delivered = []

        def on_request(connection, request):
            fields = request.headers
            self.seen.append((request.path, fields["Host"], fields.get("Cookie")))
            offers.append((fields.get_all("Sec-WebSocket-Protocol"), fields.get_all("Sec-WebSocket-Extensions")))

        def on_response(connection, request, response):
            if request.path in ("/missing", "/changed"):
                del response.headers["Sec-WebSocket-Protocol"]
            if request.path == "/changed":
                response.headers["Sec-WebSocket-Protocol"] = "Chat.v2"
            if request.path == "/duplicate":
                response.headers["Sec-WebSocket-Protocol"] = "chat.v2"
            return response

        def echo(connection):
            try:
                for message in connection:
                    delivered.append((connection.request.path, connection.subprotocol, message))
                    connection.send(message)
            except ConnectionClosed:
                pass

        listener = socket.create_server((self.peer, 0), family=socket.AF_INET6)
        self.addCleanup(listener.close)
        with websocket_server(echo, sock=listener, ssl=self.context, subprotocols=["chat.v2"],
                              process_request=on_request, process_response=on_response, close_timeout=2) as server:
            self.authority = f"browser.invalid:{server.socket.getsockname()[1]}"
            self.origin = "https://" + self.authority
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.run_agent("protocol")
            finally:
                server.shutdown()
                thread.join(3)
        self.assertEqual(self.seen, [(path, self.authority, None) for path in
                                     ("/missing", "/changed", "/duplicate", "/ok")])
        self.assertEqual(offers, [(["chat.v2"], [])] * 4)
        self.assertEqual(delivered, [("/ok", "chat.v2", "hello Ω")])

    def test_socket_compression(self):
        self.peer = "127.0.0.1"
        self.seen = []
        offers = []
        delivered = []
        frames = []

        class Observe(ServerPerMessageDeflateFactory):
            def process_request_params(self, params, accepted_extensions):
                response, extension = super().process_request_params(params, accepted_extensions)
                decode = extension.decode

                def observe(frame, **options):
                    if frame.opcode in (1, 2):
                        frames.append((frame.opcode, frame.rsv1, len(frame.data)))
                    return decode(frame, **options)

                extension.decode = observe
                return response, extension

        def on_request(connection, request):
            fields = request.headers
            self.seen.append((request.path, fields["Host"], fields.get("Cookie")))
            offers.append(fields.get_all("Sec-WebSocket-Extensions"))

        def on_response(connection, request, response):
            if request.path in ("/declined", "/context"):
                del response.headers["Sec-WebSocket-Extensions"]
                if request.path == "/context":
                    response.headers["Sec-WebSocket-Extensions"] = "permessage-deflate"
            return response

        def echo(connection):
            try:
                if connection.request.path == "/large":
                    connection.send("X" * 16385)
                for message in connection:
                    delivered.append((connection.request.path, connection.subprotocol, message))
                    connection.send([message[:1001], message[1001:]])
            except ConnectionClosed:
                pass

        extension = Observe(server_no_context_takeover=True, client_no_context_takeover=True)
        for protocol in (None, "chat.v2"):
            with websocket_server(echo, self.peer, 0, ssl=self.context, compression=None, extensions=[extension],
                                  subprotocols=[protocol] if protocol else None, process_request=on_request,
                                  process_response=on_response, close_timeout=2) as server:
                self.seen = []
                self.authority = f"browser.invalid:{server.socket.getsockname()[1]}"
                self.origin = "https://" + self.authority
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    self.run_agent("compressed-protocol" if protocol else "compressed")
                finally:
                    server.shutdown()
                    thread.join(3)
            self.assertEqual(self.seen, [(path, self.authority, None) for path in
                                         ("/declined", "/context", "/compressed", "/large")])
        self.assertEqual(len(offers), 8)
        self.assertTrue(all(len(values) == 1 and values[0].split(";")[0] == "permessage-deflate" for values in offers))
        self.assertEqual(delivered, [("/compressed", protocol, value) for protocol in (None, "chat.v2")
                                     for value in ("hello Ω" * 2048, bytes([241]) * 8192)])
        self.assertEqual([(opcode, compressed) for opcode, compressed, size in frames], [(1, True), (2, True)] * 2)
        self.assertTrue(all(size < 256 for opcode, compressed, size in frames))

    def test_websocket(self):
        self.peer = "127.0.0.1"
        self.seen = []
        self.closes = []
        done = Event()
        messages = []
        origins = []

        def on_request(connection, request):
            self.seen.append((request.path, request.headers["Host"], request.headers.get("Cookie")))
            if request.path == "/doc":
                response = connection.respond(HTTPStatus.OK, "<input type=checkbox aria-label=Done>")
                del response.headers["Content-Type"]
                response.headers["Content-Type"] = "text/html"
                response.headers["Set-Cookie"] = "session=private; Path=/; Secure"
                return response
            origins.append(request.headers["Origin"])

        def handler(ws):
            try:
                if ws.request.path == "/chat?cursor=1":
                    ws.send(["hello", " 🌍"])
                    for message in ws:
                        messages.append(message)
                        ws.send(message)
                else:
                    ws.send("ready")
                    ws.recv(timeout=6)
            except ConnectionClosed:
                pass
            finally:
                self.closes.append(ws.close_code)
                if len(self.closes) == 6:
                    done.set()

        with websocket_server(handler, self.peer, 0, ssl=self.context, compression=None,
                              process_request=on_request, close_timeout=3) as server:
            self.authority = f"browser.invalid:{server.socket.getsockname()[1]}"
            self.origin = "https://" + self.authority
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.run_agent("socket")
                self.assertTrue(done.wait(4))
            finally:
                server.shutdown()
                thread.join(5)
        self.assertEqual(origins, [self.origin] * 6)
        self.assertEqual(messages, ["café", b"\0\xff\x01", b"x" * 16384, ""])
        self.assertEqual(self.seen, [(p, self.authority, c) for p, c in [
            ("/doc", None), ("/chat?cursor=1", None), ("/doc", "session=private"),
            *[("/concurrent", None)] * 4, ("/idle", None)]])
        self.assertCountEqual(self.closes, [1000] * 5 + [1006])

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
        self.check_cancellation("cancel", ["/form", "/waiting"])

    def test_cancel_cached_styles(self):
        self.check_cancellation("cancel-styles", ["/bare", "/waiting-style", "/waiting"])

    def check_cancellation(self, mode, expected, linked=False):
        self.serve("127.0.0.1", keep_styles=linked)
        script = "tests/linked_pool.mjs" if linked else "tests/origin.mjs"
        with subprocess.Popen(["node", script, self.origin, self.peer, self.ca, mode],
                              cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            try:
                self.assertTrue(self.waiting.wait(8))
                stdout, stderr = child.communicate(input=b"cancel", timeout=8)
                self.assertEqual((child.returncode, stdout), (0, b""), stderr[-1200:])
            finally:
                if child.poll() is None:
                    child.kill()
        self.assertTrue(self.closed.wait(2))
        self.assertEqual([row[0] for row in self.seen], expected)

    def serve_h2(self, mode):
        self.context.set_alpn_protocols(["h2"])
        self.peer = "127.0.0.1"
        self.seen = []

        def serve(listener):
            for _ in range(2 if mode == "h2" else 1):
                pending = {}
                streams = []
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
                                streams.append(request.stream_id)
                                if mode == "styled-h2":
                                    path = headers[":path"]
                                    grouped = len(streams) > 1
                                    pending[path] = request.stream_id
                                    if grouped and len(pending) < 2:
                                        continue
                                    self.assertEqual(set(pending), {"/assets/first", "/assets/last"} if grouped else {"/layout"})
                                    for name in (["/assets/last", "/assets/first"] if grouped else ["/layout"]):
                                        media = 'TEXT/CSS ; CHARSET="unicode11utf8"' if grouped else "text/html;charset=utf8"
                                        conn.send_headers(pending[name], [(":status", "200"), ("content-type", media),
                                                                         ("set-cookie", "ignored=1; Secure")])
                                        conn.send_data(pending[name], SITES[name], end_stream=True)
                                    pending.clear()
                                else:
                                    conn.send_headers(request.stream_id, [(":status", "200"), ("content-type", "text/html"),
                                                       ("strict-transport-security", "max-age=600")])
                                    conn.send_data(request.stream_id, b"<p>Secure</p>", end_stream=True)
                        sock.sendall(conn.data_to_send())
                    if mode in ("styled-h2", "pool-h2"):
                        self.assertEqual(streams, [1, 3, 5])
                    if mode == "ordered-h2":
                        self.assertEqual(streams, list(range(1, 16, 2)))

        with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
            listener.bind((self.peer, 0))
            listener.listen(2)
            listener.settimeout(8)
            self.authority = f"browser.invalid:{listener.getsockname()[1]}"
            self.origin = "https://" + self.authority
            work = pool.submit(serve, listener)
            self.run_agent(mode)
            work.result(timeout=10)

    def test_hsts_and_utf8_over_h2(self):
        self.serve_h2("h2")
        self.assertEqual([p for p, _, _ in self.seen], ["/secure", "/caf%C3%A9?q=%E9%9B%AA"])

    def test_pool_h2(self):
        self.serve_h2("pool-h2")
        self.assertEqual(self.names, ["browser.invalid"])
        self.assertEqual(self.seen, [("/docs/" + name, self.authority, None)
                                     for name in ("seed", "second", "last")])

    def test_ordered_h2(self):
        self.serve_h2("ordered-h2")
        self.assertEqual(self.names, ["browser.invalid"])
        self.assertEqual(self.seen, [(f"/docs/h2-{page_index}", self.authority, None)
                                     for page_index in range(8)])

    def test_default_ignores_links(self):
        self.serve("127.0.0.1")
        self.run_agent("plain")
        self.assertEqual(self.seen, [("/layout", self.authority, None)])

    def test_multiplexed_styles(self):
        self.serve_h2("styled-h2")
        self.assertCountEqual(self.seen, [(path, self.authority, None)
                                         for path in ("/layout", "/assets/first", "/assets/last")])

    def test_linked_styles(self):
        self.serve("127.0.0.1")
        self.run_agent("styled")
        paths = [p for p, _, _ in self.seen]
        self.assertEqual(paths.pop(0), "/sheet-start")
        self.assertEqual(paths.pop(), "/bare")
        self.assertEqual(paths[0], "/layout")
        self.assertCountEqual(paths[1:3], ["/assets/first", "/assets/last"])
        self.assertEqual(paths[3:5], ["/cross", "/tampered"])
        self.assertCountEqual(paths, ["/layout", "/cross", "/tampered", "/css-type", "/css-limit",
                                      "/sheet-away", "/many", "/legacy", "/repeat", "/duplicate",
                                      "/css-label", "/mixed", "/preload", "/conflict", "/retype", "/twice",
                                      "/unsupported", "/combination", "/query-list", "/inactive-url", "/print-peer", "/screen"] +
                              ["/assets/first"] * 7 + ["/assets/last"] * 3 +
                              ["/assets/plain", "/assets/large", "/assets/away", "/assets/legacy"])
        for path, _, cookie in self.seen:
            self.assertEqual(cookie, "sheet=yes" if path.startswith("/assets/") else None)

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
        for target in ["ws://" + self.authority, "wss://wrong.invalid/", "wss://" + self.authority + "/#frag"]:
            address = target.encode()
            r = subprocess.run([ORIGIN, self.origin, self.peer, self.ca, "socket"],
                               input=len(address).to_bytes(4) + address, capture_output=True, timeout=5)
            self.assertEqual((r.returncode, r.stdout), (77, b""))
        for frame in [(4364).to_bytes(4), (4).to_bytes(4) + b"abc"]:
            r = subprocess.run([ORIGIN, self.origin, self.peer, self.ca, "omit"], input=frame,
                               capture_output=True, timeout=5)
            self.assertEqual((r.returncode, r.stdout), (64, b"CHO1"))
        self.assertEqual(self.names, [])
        self.assertEqual(self.seen, [])


if __name__ == "__main__":
    unittest.main()
