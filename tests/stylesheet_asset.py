"""A two-origin status dashboard with one anonymous, pinned stylesheet."""
from base64 import b64encode
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Event, Thread
import gzip
import os
import socket
import ssl
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CSS = b"div{background-color:navy;height:23px}"
PIN = "sha256-" + b64encode(sha256(CSS).digest()).decode()
PAGE = "https://status.fixture.test:"
ASSET = "https://static.fixture.test:"
PAGE_PEER = "127.0.0.1"
ASSET_PEER = "127.0.0.2"
REFRESH = ("conditional", "stale", "blocked", "revoked", "retagged", "corrupt", "default")
TAG = '"sheet-1"'
FIELDS = ("Origin", "Cookie", "Authorization", "If-None-Match",
          "Access-Control-Request-Method", "Access-Control-Request-Headers")


def documents(asset):
    link = f'<link rel=stylesheet crossorigin=anonymous integrity="{PIN}" href="{asset}/status.css">'
    layout = '<link rel=stylesheet href="/layout.css">'
    theme = '<link rel=stylesheet href="/theme.css">'
    combined = layout + link + theme
    variants = {
        "first": link + layout,
        "middle": combined,
        "last": layout + theme + link,
        "refresh-mixed": combined.replace("status.css", "conditional.css"),
        "altered-mixed": combined.replace("status.css", "replaced.css"),
        "one-budget": combined.replace("layout.css", "before.css").replace("status.css", "delayed.css"),
        "failure-mixed": '<link rel=stylesheet href="/invalid-type">' + link,
        "duplicated-mixed": combined + link,
        "wrong-last": layout + link.replace(PIN, "sha256-" + b64encode(bytes(32)).decode()),
        "wrong-mixed": combined.replace(PIN, "sha256-" + b64encode(bytes(32)).decode()),
        "ungranted-mixed": combined + '<link rel=stylesheet href="https://elsewhere.invalid/late.css">',
        "oversize-mixed": combined + layout * 6,
        "mode-mixed": combined.replace("anonymous", "use-credentials"),
        "query-mixed": combined.replace("status.css", "status.css?v=2"),

        "status": link, "inactive": link.replace("rel=", "disabled rel="),
        "wrong": link.replace(PIN, "sha256-" + b64encode(bytes(32)).decode()),
        "other": link.replace(asset, "https://elsewhere.invalid"),
        "query": link.replace("status.css", "status.css?changed"),
        "mode": link.replace("anonymous", "use-credentials"),
        "implicit": link.replace("crossorigin=anonymous", ""),
        "missing": link.replace(f'integrity="{PIN}"', ""),
        "duplicate": link.replace("anonymous", "anonymous CROSSORIGIN=anonymous"),
        "mixed": '<link rel=stylesheet href="/never.css">' + link,
        "reverse": link + '<link rel=stylesheet href="/never.css">',
        "local": '<link rel=stylesheet href="/local.css">',
    }
    for name in ["private", "replaced", "wild", "moved", "absent", *REFRESH]:
        variants[name] = link.replace("status.css", name + ".css")
    sheets = {
        "/local.css": CSS, "/invalid-type": CSS, "/before.css": CSS,
        "/layout.css": b"div{background-color:red;height:15px}",
        "/theme.css": b"div{background-color:gold;height:41px}",
    }
    return sheets | {"/" + key: ("<!doctype html>" + value + "<body><div></div>").encode()
                     for key, value in variants.items()}


@contextmanager
def credentials():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        ca = root / "cert.pem"
        key = root / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-days", "1", "-subj", "/CN=status.fixture.test", "-addext",
                        "subjectAltName=DNS:status.fixture.test,DNS:static.fixture.test",
                        "-keyout", key, "-out", ca], check=True, timeout=10)
        yield root, ca, key


def check(test, quic):
    with credentials() as (root, ca, key):
        if quic:
            run_quic(test, root, ca)
        else:
            run_tcp(test, ca, key)


def raw_refusals(test, ca, origin, asset, quic):
    executable = "origin_quic" if quic else "origin"
    worker = ROOT / "build" / "targets" / executable / ("chromatic_" + executable)
    route = [PAGE_PEER] if quic else []
    url = asset + "/status.css"
    digest = sha256(CSS).digest()
    for credentials, address, peer, pin, extra in [
        ("same-origin", url, ASSET_PEER, digest, []),
        ("omit", origin + "/status.css", ASSET_PEER, digest, []),
        ("omit", url + "#changed", ASSET_PEER, digest, []),
        ("omit", url, "localhost", digest, []),
        ("omit", url, ASSET_PEER, digest[:-1], []),
        ("omit", url, ASSET_PEER, digest, ["styles"]),
    ]:
        fields = [address.encode(), peer.encode(), pin]
        startup = b"".join(len(field).to_bytes(4, "big") + field for field in fields)
        for mode in "asset-styles", "refresh-asset", "mixed-asset", "mixed-refresh":
            command = [worker, origin, PAGE_PEER, ca, credentials, *route, mode, *extra]
            attempt = subprocess.run(command, cwd=ROOT, input=startup, capture_output=True, timeout=5)
            test.assertEqual((attempt.returncode, attempt.stdout), (64, b""))


def visit(test, ca, origin, asset, quic):
    raw_refusals(test, ca, origin, asset, quic)
    command = ["node", "tests/stylesheet_asset.mjs", origin, asset, ca, PIN]
    if quic:
        command.append(PAGE_PEER)
    result = subprocess.run(command, cwd=ROOT, timeout=55, capture_output=True)
    test.assertEqual(result.returncode, 0, result.stderr[-1800:])


def transcript(origin, asset, delayed=False):
    def page(path):
        return (origin[8:], PAGE_PEER, "GET", "/" + path, "", "", "", "", "", "")

    def sheet(name, validator=""):
        return (asset[8:], ASSET_PEER, "GET", "/" + name + ".css", origin, "", "", validator, "", "")

    def preflight(name):
        return (asset[8:], ASSET_PEER, "OPTIONS", "/" + name + ".css", origin, "", "", "", "GET", "if-none-match")

    expected = [page("status"), sheet("status"), page("status")]
    expected += [page(name) for name in ("wrong", "other", "query", "mode", "implicit", "missing",
                                        "duplicate", "mixed", "reverse", "inactive", "local", "local.css", "status")]
    expected += [page("status"), sheet("status"), page("status"), sheet("status")]
    expected += [page("private"), sheet("private")] * 2
    for name in ("replaced", "wild", "moved", "absent"):
        expected += [page(name), sheet(name)]
    expected.append(page("status"))
    for name in REFRESH:
        expected += [page(name), sheet(name), page(name)]
        if name == "default":
            expected.append(sheet(name))
            continue
        if name == "conditional":
            expected.append(page(name))  # reload after the fresh hit
        expected.append(preflight(name))
        if name != "blocked":
            expected.append(sheet(name, TAG))
        if name == "conditional":
            expected.append(page(name))
        elif name != "stale":
            expected += [page(name), sheet(name)]
    layout, theme = page("layout.css"), page("theme.css")
    expected += [page("middle"), layout, sheet("status"), theme, page("first"), layout,
                 page("last"), layout, theme, page("last"), layout, theme, sheet("status")]
    expected.append(page("wrong-last"))
    expected += [page(name + "-mixed") for name in ("duplicated", "wrong", "ungranted", "oversize", "mode", "query")]
    expected += [page("failure-mixed"), page("invalid-type"),
                 page("local"), page("local.css"), page("altered-mixed"), layout, sheet("replaced")]
    expected += [page("refresh-mixed"), layout, sheet("conditional"), theme,
                 page("refresh-mixed"), layout, preflight("conditional"), sheet("conditional", TAG), theme]
    if delayed:
        expected += [page("one-budget"), page("before.css"), sheet("delayed")]
    return expected


def run_tcp(test, ca, key):
    observed = []
    closed = []
    observed_close = Event()

    class Peer(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def record(self):
            observed.append((self.headers["host"], self.server.server_address[0], self.command, self.path,
                             *(self.headers.get(name, "") for name in FIELDS)))

        def do_OPTIONS(self):
            self.record()
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            if self.path != "/blocked.css":
                self.send_header("Access-Control-Allow-Headers", "If-None-Match")
            self.end_headers()

        def validate(self):
            conditional = self.headers.get("If-None-Match") == TAG
            full = not conditional or self.path == "/corrupt.css"
            self.send_response(200 if full else 304)
            self.send_header("ETag", '"changed"' if conditional and self.path == "/retagged.css" else TAG)
            if not conditional or self.path != "/revoked.css":
                self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Expose-Headers", "ETag")
            self.send_header("Cache-Control", "max-age=300" if self.path == "/conditional.css" else "max-age=0")
            self.send_header("Vary", "Origin, Accept-Encoding")
            if full:
                body = gzip.compress(b"replacement" if conditional else CSS)
                self.send_header("Content-Type", "text/css")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if full:
                self.wfile.write(body)

        def do_GET(self):
            self.record()
            if self.server is pages:
                if self.path == "/before.css":
                    time.sleep(3.4)
                body = content.get(self.path, b"")
                self.send_response(200)
                self.send_header("Content-Type", "text/css" if self.path in ("/local.css", "/layout.css", "/theme.css", "/before.css") else "text/html")
                self.send_header("Cache-Control", "no-store")
            elif self.path == "/delayed.css":
                # Without a shared deadline the header timeout alone
                # would keep this socket open for three seconds.
                self.connection.settimeout(2.7)
                self.close_connection = True
                try:
                    closed.append(self.connection.recv(1) == b"")
                except (ConnectionResetError, BrokenPipeError):
                    closed.append(True)
                except TimeoutError:
                    closed.append(False)
                observed_close.set()
                return
            elif self.path[1:-4] in REFRESH:
                self.validate()
                return
            else:
                body = gzip.compress(b"changed" if self.path == "/replaced.css" else CSS)
                self.send_response(307 if self.path == "/moved.css" else 200)
                self.send_header("Location", "/never.css")
                self.send_header("Content-Type", "text/css")
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Cache-Control", "no-store, max-age=300" if self.path == "/private.css" else "max-age=300")
                self.send_header("Vary", "Origin, Accept-Encoding")
                if self.path != "/absent.css":
                    self.send_header("Access-Control-Allow-Origin", "*" if self.path == "/wild.css" else origin)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(ca, key)
    with HTTPServer((PAGE_PEER, 0), Peer) as pages, HTTPServer((ASSET_PEER, 0), Peer) as sheets:
        origin = PAGE + str(pages.server_port)
        asset = ASSET + str(sheets.server_port)
        content = documents(asset)
        for server in pages, sheets:
            server.socket = context.wrap_socket(server.socket, server_side=True)
            Thread(target=server.serve_forever, daemon=True).start()
        try:
            visit(test, ca, origin, asset, False)
            test.assertEqual(observed, transcript(origin, asset, delayed=True))
            test.assertTrue(observed_close.wait(3))
            test.assertEqual(closed, [True])
        finally:
            pages.shutdown()
            sheets.shutdown()


def port(peer):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind((peer, 0))
        return str(listener.getsockname()[1])


def run_quic(test, root, ca):
    page_port = port(PAGE_PEER)
    asset_port = port(ASSET_PEER)
    origin = PAGE + page_port
    asset = ASSET + asset_port
    public = root / "public"
    public.mkdir()
    for path, body in documents(asset).items():
        (public / path[1:]).write_bytes(body)
    for name in ("status", "wild", "replaced", "absent", "private", *REFRESH):
        (public / (name + ".css")).write_bytes(gzip.compress(CSS if name != "replaced" else b"changed"))
    config = (ROOT / "tests/stylesheet_asset.conf").read_text()
    (root / "peer.conf").write_text(config.replace("PAGE_PORT", page_port).replace("ASSET_PORT", asset_port))
    peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(root) + "/",
                             "-c", "peer.conf", "-e", "stderr"])
    try:
        time.sleep(.3)
        test.assertIsNone(peer.poll())
        visit(test, ca, origin, asset, True)
        lines = (root / "observed.log").read_text().splitlines()
        test.assertEqual([tuple(line.split("|")) for line in lines], transcript(origin, asset))
    finally:
        peer.terminate()
        peer.wait(timeout=5)
