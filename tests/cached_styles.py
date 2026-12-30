"""The same anonymous HTML and stylesheet sequence on TLS and HTTP/3."""
import subprocess
from base64 import b64encode
from hashlib import sha256
from http.server import BaseHTTPRequestHandler

FIRST = b"body{background-color:navy}div{height:20px;background-color:gold}"
LAST = b"div{background-color:blue}"
DIGEST = b64encode(sha256(LAST).digest())
DOCUMENT = (b'<!doctype html><link rel="stylesheet" href="first.css">' +
            b'<link rel="stylesheet" integrity="sha256-' + DIGEST + b'" href="last.css"><body><div></div>')
FILES = {
    "/styles/page": DOCUMENT,
    "/styles/partial": DOCUMENT.replace(b"first.css", b"early.css").replace(b"last.css", b"missing.css").replace(
        b"<body>", b'<link rel=stylesheet href="tail.css"><body>'),
    "/styles/early.css": FIRST,
    "/styles/first.css": FIRST,
    "/styles/last.css": LAST,
    "/styles/damaged": DOCUMENT.replace(b'<link rel="stylesheet" href="first.css">', b"").replace(b"last.css", b"broken.css"),
    "/styles/broken.css": LAST,
    "/styles/tampered": DOCUMENT.replace(DIGEST, b64encode(sha256(FIRST).digest())),
    "/styles/ungranted": DOCUMENT.replace(b"first.css", b"never").replace(b"last.css", b"https://other.invalid/css"),
    "/styles/redirect": DOCUMENT.replace(b"first.css", b"away").replace(b"last.css", b"never"),
}
# An ordinary visit, no contacts for the repeat, then a full conditional reload.
# The wrong digest must fail on cached bytes. A bad second URL or a redirect
# must not contact the other child.
EXPECTED = [
    ("/styles/page", 200, None), ("/styles/first.css", 200, None), ("/styles/last.css", 200, None),
    ("/styles/page", 304, '"/styles/page"'), ("/styles/first.css", 304, '"/styles/first.css"'),
    ("/styles/last.css", 304, '"/styles/last.css"'),
    ("/styles/tampered", 200, None), ("/styles/ungranted", 200, None),
    ("/styles/redirect", 200, None), ("/styles/away", 307, None),
    ("/styles/damaged", 200, None), ("/styles/broken.css", 200, None),
    ("/styles/broken.css", 200, None),
]


def encode(path, content):
    frame = subprocess.check_output(["zstd", "-q", "--check", "-c"], input=content)
    if path == "/styles/broken.css":
        # Correct decoded CSS and SRI digest, wrong frame checksum.
        return frame[:-1] + bytes([frame[-1] ^ 1])
    return frame


def install(public):
    (public / "styles").mkdir()
    for path, content in FILES.items():
        (public / path[1:]).write_bytes(encode(path, content))


class Peer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    describe_revalidation = False

    def do_GET(self):
        validator = self.headers.get("If-None-Match")
        tag = f'"{self.path}"'
        if self.path == "/styles/away":
            status = 307
        elif self.path not in FILES:
            status = 404
        else:
            status = 304 if validator == tag else 200
        self.server.seen.append((self.path, status, validator, self.headers.get_all("Accept-Encoding"),
                                 self.headers.get("Cookie"), self.headers.get("Authorization")))
        self.send_response(status)
        if not self.server.keep_styles:
            self.send_header("Connection", "close")
        if status == 307:
            self.send_header("Location", "/styles/never")
        if status in (200, 304):
            self.send_header("Cache-Control", "max-age=600")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("ETag", tag)
            self.send_header("Content-Type", "text/css" if self.path.endswith(".css") else "text/html")
        if self.path == "/styles/ungranted":
            self.send_header("Set-Cookie", "blocked=1; Secure; HttpOnly; Path=/")
        body = encode(self.path, FILES[self.path]) if status == 200 else b""
        if body:
            self.send_header("Content-Encoding", "zstd")
        if status != 304:
            self.send_header("Content-Length", str(len(body)))
        elif self.describe_revalidation:
            # A 304 can advertise the encoded 200 length without a body.
            selected = encode(self.path, FILES[self.path])
            self.send_header("Content-Length", str(len(selected)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, *args):
        pass
