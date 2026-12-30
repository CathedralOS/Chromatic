"""Both active sites use identical paths. Validators must not migrate."""
from http.server import BaseHTTPRequestHandler
import socket
import subprocess
import unittest

from cache_journey import ROOT, server

PRIMARY, SECONDARY = "127.0.0.1", "127.0.0.2"


def expected():
    def pair(peer, site, status=200):
        return [(peer, path, status, f'"{site}-{path}"' if status == 304 else "")
                for path in ("/docs/page", "/docs/theme.css")]

    return [
        *pair(PRIMARY, "primary"), *pair(PRIMARY, "primary", 304),
        (PRIMARY, "/move", 302, ""),
        *pair(SECONDARY, "secondary"), *pair(SECONDARY, "secondary", 304),
        *((SECONDARY, path, 200, "") for path in ("/cross", "/wrong-type", "/bad-child", "/wrong-type")),
        *pair(PRIMARY, "primary"), *pair(SECONDARY, "secondary"),
    ]


def visit(test, origin, other, ca, version):
    quic = version == 3
    name = "origin_quic" if quic else "origin"
    worker = ROOT / "build/targets" / name / ("chromatic_" + name)
    local = [PRIMARY] if quic else []
    for mode, extra in [("same-origin", [other, SECONDARY]), ("omit", []), ("omit", [other]),
                        ("omit", [other, SECONDARY, "asset-styles"]), ("omit", [origin, PRIMARY])]:
        denied = subprocess.run([worker, origin, PRIMARY, ca, mode, *local, "site-cache-css", *extra],
                                input=b"", timeout=5, capture_output=True)
        test.assertIn(denied.returncode, (64, 77))
        test.assertFalse(denied.stdout)
    process = subprocess.run(["node", "tests/site_sheets.mjs", origin, PRIMARY, ca, other, SECONDARY, str(version)],
                             cwd=ROOT, capture_output=True, timeout=40)
    test.assertEqual(process.returncode, 0, process.stderr[-1500:])


def tcp(test):
    seen = []

    class Peer(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            address = self.server.server_address[0]
            site, color = ("primary", "blue") if address == PRIMARY else ("secondary", "gold")
            page = '<!doctype html><link rel=stylesheet href="theme.css"><body><div></div>'
            content = {
                "/docs/page": page,
                "/docs/theme.css": "div{height:25px;background-color:" + color + "}",
                "/move": "",
                "/cross": '<!doctype html><link rel=stylesheet href="/never">' +
                          f'<link rel=stylesheet href="{origin}/docs/theme.css">',
                "/wrong-type": '<!doctype html><link rel=stylesheet href="/never">',
                "/bad-child": '<!doctype html><link rel=stylesheet href="/wrong-type">',
            }
            validator = self.headers.get("If-None-Match", "")
            tag = f'"{site}-{self.path}"'
            status = 302 if self.path == "/move" else 304 if tag == validator else 200
            seen.append((address, self.path, status, validator, self.headers["Host"],
                         *(self.headers.get(name) for name in ("Cookie", "Authorization", "Referer"))))
            self.send_response(status)
            self.send_header("Connection", "close")
            if self.path == "/move":
                self.send_header("Location", other + "/docs/page")
                self.send_header("Set-Cookie", "id=private; Secure; HttpOnly; Path=/")
            if self.path.startswith("/docs/"):
                self.send_header("ETag", tag)
                self.send_header("Cache-Control", "max-age=600")
            body = content.get(self.path, "").encode()
            if status != 304:
                media = {"/docs/theme.css": "text/css", "/wrong-type": "text/plain"}
                self.send_header("Content-Type", media.get(self.path, "text/html"))
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if status != 304:
                self.wfile.write(body)

    test.serve(PRIMARY, handler=Peer)
    origin = test.origin
    test.serve(SECONDARY, handler=Peer)
    other = test.origin
    visit(test, origin, other, test.ca, 1)
    test.assertEqual(seen, [(*row, (origin if row[0] == PRIMARY else other)[8:], None, None, None) for row in expected()])
    test.assertEqual(test.names, ["browser.invalid"] * len(seen))


def configure(root, version):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-nodes", "-days", "1", "-subj", "/CN=fixture.test", "-addext",
                    "subjectAltName=DNS:fixture.test,DNS:other.test", "-keyout", "key.pem", "-out", "cert.pem"],
                   cwd=root, capture_output=True, check=True, timeout=10)
    kind = socket.SOCK_DGRAM if version == 3 else socket.SOCK_STREAM
    with socket.socket(socket.AF_INET, kind) as primary, socket.socket(socket.AF_INET, kind) as secondary:
        primary.bind((PRIMARY, 0))
        secondary.bind((SECONDARY, 0))
        first, second = primary.getsockname()[1], secondary.getsockname()[1]
    transport = "quic reuseport" if version == 3 else "ssl"
    directives = f"listen {PRIMARY}:{first} {transport}; listen {SECONDARY}:{second} {transport};"
    if version == 2:
        directives += " http2 on;"
    config = (ROOT / "tests/site_sheets.conf").read_text()
    (root / "peer.conf").write_text(config.replace("LISTENERS", directives).replace("PRIMARY", str(first))
                                   .replace("SECONDARY", str(second)))
    return first, second


def nginx(test, version):
    with server(version, configure) as (root, ports):
        names = {PRIMARY: "fixture.test", SECONDARY: "other.test"}
        hosts = {PRIMARY: f"fixture.test:{ports[0]}", SECONDARY: f"other.test:{ports[1]}"}
        visit(test, "https://" + hosts[PRIMARY], "https://" + hosts[SECONDARY], root / "cert.pem", version)
        seen = []
        for line in (root / "seen.log").read_text().splitlines():
            protocol, peer, name, host, method, path, status, tag, cookie, auth, referer = line.split("|")
            test.assertEqual((protocol, name, host), (f"HTTP/{version}.0", names[peer], hosts[peer]))
            test.assertEqual((method, cookie, auth, referer), ("GET", "", "", ""))
            seen.append((peer, path, int(status), tag))
        test.assertEqual(seen, expected())


class PairedSites(unittest.TestCase):
    def test_http2(self):
        nginx(self, 2)


if __name__ == "__main__":
    unittest.main()
