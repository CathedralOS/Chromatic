"""Exercise opt-in HTTPS navigation on ephemeral loopback only."""

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256, sha384, sha512
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import socket
import ssl
from struct import pack, unpack_from
import subprocess
import tempfile
from threading import Thread
import unittest

from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import RequestReceived

ROOT = Path(__file__).resolve().parents[1]
OFFLINE = ROOT / "build/chromatic"
HOSTED = ROOT / "build/targets/hosted/chromatic_hosted"
HTML = (b'<!doctype html>\r\n<body style="background-color:navy">'
        b'<div style="height:40px;background-color:gold"></div>')
CONTROLS = b'<!doctype html><input type=checkbox aria-label="Done">'
LINKS = (b'<nav><a href="controls">Form</a><a href="page">Bad pin</a>'
         b'<a href="/controls?extra">Extra</a><a href="//127.0.0.1:1/forbidden">Away</a>'
         b'<a href="/controls#heading">Fragment</a></nav>')
PIN = sha256(HTML).hexdigest()
CSS = b'body{background-color:navy}div{height:40px;background-color:gold}'
LINK = b'<link rel=stylesheet href="../assets/site.css?test#part">'
STYLED = (b'<!doctype html><style>body{background-color:red}</style>' + LINK +
          b'<style>div{background-color:lime}</style><body><div></div>')
LAST = b'<link href="/assets/last.css" rel=stylesheet>'
LAST_CSS = b'div{height:20px;background-color:blue}'
LAST_PIN = sha256(LAST_CSS).hexdigest()
MULTI = STYLED.replace(b'<body>', LAST + b'<body>')
SHEETS = {
    "/docs/multi": MULTI,
    "/docs/parallel-redirect": STYLED.replace(b"../assets/site.css?test#part", b"/sheet-start"),
    "/docs/parallel-away": STYLED.replace(b"../assets/site.css?test#part", b"/away"),
    "/docs/eight": STYLED.replace(LINK, LINK * 8),
    "/docs/nine": STYLED.replace(LINK, LINK * 9),
    "/docs/late-denial": MULTI.replace(b'/assets/last.css', b'https://127.0.0.1:1/forbidden'),
    "/docs/index": STYLED,
    "/docs/quirks": STYLED.replace(b'<!doctype html>', b'<!doctype html PUBLIC "html">'),
    "/docs/limited": STYLED.replace(b'<!doctype html>', b'<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN">'),
    "/docs/metadata": STYLED.replace(LINK, b'<link rel="canonical" href="/never">' + LINK),
    "/docs/base": STYLED.replace(LINK, b'<base href="/">' + LINK),
    "/docs/two": STYLED.replace(LINK, LINK + LINK),
    "/docs/external": STYLED.replace(LINK, b'<link href="https://127.0.0.1:1/style" rel=stylesheet>'),
    "/docs/typed": STYLED.replace(b'rel=stylesheet', b'rel=stylesheet type=text/css'),
    "/docs/screen": STYLED.replace(b'rel=stylesheet', b'rel=stylesheet media=screen'),
    "/docs/print": STYLED.replace(b'rel=stylesheet', b'rel=stylesheet media=print'),
    "/docs/text": STYLED.replace(LINK, b'<link href="/text" rel=stylesheet>'),
    "/docs/comment": STYLED.replace(LINK, b'<!--' + LINK + b'-->'),
}
CSS_PIN = sha256(CSS).hexdigest()
INVALID = b"<body>\xff"
OVERSIZE = b" " * (256 * 1024 + 1)


class Peer(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append(self.path)
        if self.path == "/misdirected":
            self.protocol_version = "HTTP/1.1"
            self.send_response(421)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            return
        location = {
            "/sub/start": "/index",
            "/sheet-start": "/assets/site.css?test",
            "/styled": "/docs/index#fragment",
            "/from/start": "../page?q=1#section",
            "/away": "https://127.0.0.1:1/forbidden",
            "/loop": "/loop",
            **{f"/hop/{i}": f"/hop/{i + 1}" for i in range(1, 5)},
            "/hop/5": "/packed",
            "/downgrade": "http://127.0.0.1:1/forbidden",
        }.get(self.path)
        if location:
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path in ("/assets/site.css?test", "/assets/last.css"):
            sheet = CSS if self.path.endswith("?test") else LAST_CSS
            self.send_response(200 if self.headers.get("Cookie") == "sheet=ok" else 403)
            self.send_header("Content-Type", "text/css")
            self.send_header("Content-Length", str(len(sheet)))
            self.end_headers()
            self.wfile.write(sheet)
            return
        body = {**SHEETS, "/index": LINKS, "/invalid": INVALID, "/oversize": OVERSIZE, "/controls": CONTROLS}.get(self.path, HTML)
        self.send_response(404 if self.path == "/missing" else 200)
        if self.path in SHEETS:
            self.send_header("Set-Cookie", "sheet=ok; Secure; HttpOnly; Path=/assets")
        if self.path == "/packed":
            body = gzip.compress(body, mtime=0)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", "text/plain" if self.path == "/text" else "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Navigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.cert = Path(folder.name) / "peer.pem"
        key = Path(folder.name) / "peer.key"
        cls.key = key
        cls.untrusted = Path(folder.name) / "other.pem"
        for cert, private in ((cls.cert, key), (cls.untrusted, Path(folder.name) / "other.key")):
            subprocess.run([
                "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt",
                "ec_paramgen_curve:P-256", "-nodes", "-subj", "/CN=fixture.test",
                "-addext", "subjectAltName=IP:127.0.0.1", "-days", "1",
                "-keyout", private, "-out", cert,
            ], check=True, timeout=10)
        server = HTTPServer(("127.0.0.1", 0), Peer)
        cls.addClassCleanup(server.server_close)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cls.cert, key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        server.seen = []
        cls.seen = server.seen
        cls.origin = f"https://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 3)
        cls.addClassCleanup(server.shutdown)

    def navigate(self, url, code, paths, pin=PIN, ca=None, args=()):
        self.seen.clear()
        result = subprocess.run([HOSTED, self.origin, url, ca or self.cert, pin, *args],
                                input=b"", stdout=subprocess.PIPE, timeout=15)
        self.assertEqual(result.returncode, code)
        self.assertEqual(self.seen, paths)
        if code:
            self.assertEqual(result.stdout, b"")
        return result.stdout

    def test_linked_stylesheet_and_order(self):
        inline = STYLED.replace(LINK, b'<style>' + CSS + b'</style>')
        expected = subprocess.check_output([OFFLINE, "png"], input=inline, timeout=15)
        unstyled = subprocess.check_output([OFFLINE, "png"], input=STYLED.replace(LINK, b""), timeout=15)
        self.assertNotEqual(expected, unstyled)
        image = self.navigate(self.origin + "/styled", 0, ["/styled", "/docs/index", "/assets/site.css?test"],
                              sha256(STYLED).hexdigest(), args=("stylesheet", CSS_PIN))
        self.assertEqual(image, expected)
        self.navigate(self.origin + "/docs/index", 65, ["/docs/index"], sha256(STYLED).hexdigest())

    def test_subresource_integrity(self):
        def token(algorithm, data=CSS):
            return algorithm().name.encode() + b"-" + b64encode(algorithm(data).digest())

        def check(metadata, code, fetch=True, pin=CSS_PIN):
            path = "/docs/sri"
            link = LINK.replace(b"<link ", b'<link integrity="' + metadata + b'" ')
            doc = STYLED.replace(LINK, link)
            SHEETS[path] = doc
            paths = [path, "/assets/site.css?test"] if fetch else [path]
            return self.navigate(self.origin + path, code, paths, sha256(doc).hexdigest(),
                                 args=("stylesheet", pin))

        self.addCleanup(SHEETS.pop, "/docs/sri", None)
        expected = subprocess.check_output([OFFLINE, "png"], timeout=15,
                                           input=STYLED.replace(LINK, b"<style>" + CSS + b"</style>"))
        for algorithm in (sha256, sha384, sha512):
            self.assertEqual(check(token(algorithm), 0), expected)
            check(token(algorithm, LAST_CSS), 65)
        good = token(sha512)
        bad = token(sha512, LAST_CSS)
        alternatives = b" \t" + bad + b"\n" + good + b" "
        self.assertEqual(check(alternatives, 0), expected)
        self.assertEqual(check(good + b" " + token(sha384, LAST_CSS), 0), expected)
        check(token(sha256) + b" " + bad, 65)
        check(bad + b" " + token(sha384), 65)
        check(good, 65, pin=LAST_PIN)
        for invalid in (b"", b"  ", b"sha1-AAAA", good[:-1], good[:-3] + b"B==",
                        good + b" ?", good + b" " + good.replace(b"sha512-", b"sha512-!"),
                        b" ".join([good] * 9), b" " * 1024 + good):
            with self.subTest(invalid=invalid[:16]):
                check(invalid, 65, fetch=False)

    def test_multiple_stylesheets(self):
        args = ("stylesheet", CSS_PIN, LAST_PIN)
        path = "/docs/multi"
        pin = sha256(MULTI).hexdigest()
        first = "/assets/site.css?test"
        last = "/assets/last.css"
        image = self.navigate(self.origin + path, 0, [path, first, last], pin, args=args)
        inline = MULTI.replace(LINK, b'<style>' + CSS + b'</style>').replace(
            LAST, b'<style>' + LAST_CSS + b'</style>')
        self.assertEqual(image, subprocess.check_output([OFFLINE, "png"], input=inline, timeout=15))
        self.assertNotEqual(image, subprocess.check_output(
            [OFFLINE, "png"], input=inline.replace(LAST_CSS, b""), timeout=15))
        self.navigate(self.origin + path, 65, [path, first], pin, args=("stylesheet", LAST_PIN, CSS_PIN))
        self.navigate(self.origin + path, 65, [path, first, last], pin, args=("stylesheet", CSS_PIN, CSS_PIN))
        blocked = "/docs/late-denial"
        self.navigate(self.origin + blocked, 77, [blocked], sha256(SHEETS[blocked]).hexdigest(), args=args)

    def test_parallel_authorization(self):
        for route, code, extra in (("parallel-redirect", 0, ["/sheet-start", "/assets/site.css?test"]),
                                   ("parallel-away", 77, ["/away"]), ("external", 77, [])):
            path = "/docs/" + route
            self.navigate(self.origin + path, code, [path, *extra], sha256(SHEETS[path]).hexdigest(),
                          args=("parallel", CSS_PIN))
        path = "/docs/late-denial"
        self.navigate(self.origin + path, 77, [path], sha256(SHEETS[path]).hexdigest(),
                      args=("parallel", CSS_PIN, LAST_PIN))

    def test_parallel_h2(self):
        # Hold both streams until all headers arrive, then reply in reverse DOM order.
        # A client issuing serial GETs or using separate connections cannot pass.
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.cert, self.key)
        ctx.set_alpn_protocols(["h2"])

        def serve(listener):
            for count in (1, 2):
                raw, _ = listener.accept()
                raw.settimeout(8)
                with ctx.wrap_socket(raw, server_side=True) as peer:
                    self.assertEqual(peer.selected_alpn_protocol(), "h2")
                    conn = H2Connection(config=H2Configuration(client_side=False, header_encoding="utf-8"))
                    conn.initiate_connection()
                    peer.sendall(conn.data_to_send())
                    pending = {}
                    while len(pending) < count:
                        data = peer.recv(65536)
                        self.assertTrue(data)
                        for event in conn.receive_data(data):
                            if isinstance(event, RequestReceived):
                                headers = dict(event.headers)
                                self.assertEqual(headers[":method"], "GET")
                                path = headers[":path"]
                                if count == 2:
                                    self.assertEqual(headers.get("cookie"), "sheet=ok")
                                pending[path] = event.stream_id
                        peer.sendall(conn.data_to_send())
                    if count == 1:
                        self.assertEqual(list(pending), ["/docs/page"])
                        stream = pending["/docs/page"]
                        conn.send_headers(stream, [(":status", "200"), ("content-type", "text/html"),
                                                   ("set-cookie", "sheet=ok; Secure; HttpOnly; Path=/assets")])
                        conn.send_data(stream, MULTI, end_stream=True)
                    else:
                        self.assertEqual(set(pending), {"/assets/site.css?test", "/assets/last.css"})
                        for path, sheet in (("/assets/last.css", LAST_CSS), ("/assets/site.css?test", CSS)):
                            stream = pending[path]
                            conn.send_headers(stream, [(":status", "200"), ("content-type", "text/css"),
                                                       ("content-encoding", "gzip")])
                            conn.send_data(stream, gzip.compress(sheet), end_stream=True)
                    peer.sendall(conn.data_to_send())
                    # Drain SETTINGS acknowledgements before closing the TLS socket.
                    while peer.recv(65536):
                        pass

        inline = MULTI.replace(LINK, b"<style>" + CSS + b"</style>").replace(
            LAST, b"<style>" + LAST_CSS + b"</style>")
        expected = subprocess.check_output([OFFLINE, "png"], input=inline, timeout=15)
        with socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool:
            listener.bind(("127.0.0.1", 0))
            listener.settimeout(8)
            listener.listen(2)
            origin = f"https://127.0.0.1:{listener.getsockname()[1]}"
            for pin, code in ((CSS_PIN, 0), (LAST_PIN, 65)):
                work = pool.submit(serve, listener)
                result = subprocess.run([HOSTED, origin, origin + "/docs/page", self.cert,
                                         sha256(MULTI).hexdigest(), "parallel", pin, LAST_PIN],
                                        input=b"", stdout=subprocess.PIPE, timeout=15)
                work.result(timeout=10)
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stdout, expected if code == 0 else b"")

    def test_stylesheet_count_limit(self):
        first = "/assets/site.css?test"
        path = "/docs/eight"
        args = ("stylesheet",) + (CSS_PIN,) * 8
        pin = sha256(SHEETS[path]).hexdigest()
        image = self.navigate(self.origin + path, 0, [path] + [first] * 8, pin, args=args)
        inline = SHEETS[path].replace(LINK, b'<style>' + CSS + b'</style>')
        self.assertEqual(image, subprocess.check_output([OFFLINE, "png"], input=inline, timeout=15))
        self.navigate(self.origin + path, 64, [], pin, args=(*args, CSS_PIN))
        path = "/docs/nine"
        self.navigate(self.origin + path, 65, [path], sha256(SHEETS[path]).hexdigest(), args=args)

    def test_linked_stylesheet_refusal(self):
        mode = ("stylesheet", CSS_PIN)
        start = "/docs/index"
        self.navigate(self.origin + start, 64, [], args=("stylesheet",))
        self.navigate(self.origin + start, 64, [], args=(*mode, "extra"))
        self.navigate(self.origin + start, 65, [start], "0" * 64, args=mode)
        self.navigate(self.origin + start, 65, [start, "/assets/site.css?test"],
                      sha256(STYLED).hexdigest(), args=("stylesheet", "0" * 64))
        for path, data in SHEETS.items():
            if path in (start, "/docs/parallel-redirect", "/docs/parallel-away"):
                continue
            with self.subTest(path=path):
                requested = [path, "/text"] if path == "/docs/text" else [path]
                self.navigate(self.origin + path, 77 if path == "/docs/external" else 65,
                              requested, sha256(data).hexdigest(), args=mode)

    def test_redirect_and_pixels(self):
        offline = subprocess.check_output([OFFLINE, "png"], input=HTML, timeout=15)
        self.assertTrue(offline.startswith(b"\x89PNG\r\n\x1a\n"))
        image = self.navigate(self.origin + "/from/start", 0, ["/from/start", "/page?q=1"])
        self.assertEqual(image, offline)

    def test_policy_before_contact(self):
        for url in ("https://127.0.0.1:1/", self.origin.replace("//", "//user@") + "/"):
            self.navigate(url, 77, [])

    def test_redirect_policy(self):
        for path in ("/away", "/downgrade"):
            self.navigate(self.origin + path, 77, [path])
        self.navigate(self.origin + "/loop", 65, ["/loop"] * 6)

    def test_verified_document(self):
        for url, paths, target in (
            ("/page#frag", ["/page"], "/page"),
            ("/from/start", ["/from/start", "/page?q=1"], "/page?q=1"),
        ):
            with self.subTest(url=url):
                response = self.navigate(self.origin + url, 0, paths, args=("document",))
                request = (self.origin + target).encode()
                self.assertEqual(response, b"CHD1" + pack(">BI", len(paths) - 1, len(request)) +
                                 request + pack(">BI", 0, len(HTML)) + HTML)

    def test_full_timeline(self):
        paths = [f"/hop/{i}" for i in range(1, 6)] + ["/packed"]
        response = self.navigate(self.origin + paths[0], 0, paths, args=("timeline",))
        self.assertEqual(response[:9], b"CHN1" + pack(">BI", 6, 55))
        for i, status in enumerate([302] * 5 + [200]):
            base = 9 + 55 * i
            self.assertEqual(unpack_from(">BI", response, base), (0, status))
            self.assertEqual(unpack_from(">I", response, base + 6)[0], len(HTML) if i == 5 else 0)
            wire = len(gzip.compress(HTML, mtime=0)) if i == 5 else 0
            self.assertEqual(unpack_from(">BI", response, base + 20), (0, wire))
        url = (self.origin + "/packed").encode()
        self.assertEqual(response[339:], b"CHD1" + pack(">BI", 5, len(url)) + url +
                         pack(">BI", 0, len(HTML)) + HTML)
        self.navigate(self.origin + "/loop", 65, ["/loop"] * 6, args=("timeline",))

    def test_document_mode_refusal(self):
        for args in (("unknown",), ("document", "extra"), ("documents",)):
            self.navigate(self.origin, 64, [], args=args)
        self.navigate(self.origin, 64, [], args=("timeline", "extra"))
        self.navigate(self.origin + "/page", 65, ["/page"], "0" * 64, args=("timeline",))
        self.navigate(self.origin + "/away", 77, ["/away"], args=("timeline",))
        self.navigate(self.origin + "/page", 69, [], ca=self.untrusted, args=("timeline",))
        mode = ("document",)
        self.navigate(self.origin + "/page", 65, ["/page"], "0" * 64, args=mode)
        self.navigate(self.origin + "/text", 65, ["/text"], args=mode)
        self.navigate(self.origin + "/away", 77, ["/away"], args=mode)
        self.navigate(self.origin + "/invalid", 65, ["/invalid"], sha256(INVALID).hexdigest(), args=mode)
        self.navigate(self.origin + "/page", 69, [], ca=self.untrusted, args=mode)

    def test_agent_navigation(self):
        self.seen.clear()
        result = subprocess.run(["node", "tests/hosted.mjs", self.origin, self.cert, PIN,
                                 sha256(CONTROLS).hexdigest()], cwd=ROOT, stdout=subprocess.PIPE,
                                input=b"", timeout=60, check=True)
        self.assertEqual(self.seen, ["/from/start", "/page?q=1", "/page",
                                    "/controls", "/away", "/page", "/from/start", "/page?q=1",
                                    "/controls"])
        offline = subprocess.check_output([OFFLINE, "png"], input=HTML, timeout=15)
        self.assertEqual(result.stdout, offline)

    def test_follow_approved_link(self):
        self.seen.clear()
        subprocess.run(["node", "tests/follow.mjs", self.origin, self.cert,
                        sha256(LINKS).hexdigest(), sha256(CONTROLS).hexdigest()],
                       cwd=ROOT, input=b"", timeout=60, check=True)
        self.assertEqual(self.seen, ["/sub/start", "/index", "/sub/start", "/index",
                                    "/page", "/controls"])

    def test_tls_trust(self):
        self.navigate(self.origin + "/page", 69, [], ca=self.untrusted)

    def test_no_replay_on_misdirection(self):
        self.navigate(self.origin + "/misdirected", 69, ["/misdirected"])

    def test_body_limits(self):
        # Supply matching pins to exercise each document check independently.
        self.navigate(self.origin + "/missing", 65, ["/missing"])
        self.navigate(self.origin + "/invalid", 65, ["/invalid"], sha256(INVALID).hexdigest())
        self.navigate(self.origin + "/oversize", 69, ["/oversize"], sha256(OVERSIZE).hexdigest())

    def test_document_refusal(self):
        self.navigate(self.origin + "/page", 65, ["/page"], "0" * 64)
        self.navigate(self.origin + "/text", 65, ["/text"])


if __name__ == "__main__":
    unittest.main()
