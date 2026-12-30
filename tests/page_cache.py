"""Independent HTTP/1.1 peer for the pinned navigation cache."""
import gzip
from http.server import BaseHTTPRequestHandler


EXPECTED = [
    ("/item", None, None), ("/item", '"item"', None),
    ("/item?q=1", None, None), ("/item?q=1", '"item"', None),
    ("/star", None, None), ("/star", None, None),
    ("/sensitive", None, None), ("/sensitive", None, None),
    ("/change", None, None), ("/change", '"item"', None), ("/change", None, None),
    ("/replace", None, None), ("/replace", '"item"', None),
    ("/private", None, None), ("/private", None, None),
    ("/sign-in", None, None), ("/item", None, "login=yes"),
    ("/item", None, "login=yes"), ("/item", None, None),
]


class CachePeer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        validator = self.headers.get("If-None-Match")
        cookie = self.headers.get("Cookie")
        self.server.seen.append((self.path, validator, cookie, self.headers.get_all("Accept-Encoding")))
        unchanged = (self.path.startswith("/item") or self.path == "/change") and validator == '"item"' and cookie is None
        self.send_response(304 if unchanged else 200)
        if self.path == "/sign-in":
            self.send_header("Set-Cookie", "login=yes; Secure; HttpOnly; Path=/")
        policy = {"/item?q=1": "no-cache", "/private": "no-store"}.get(self.path, "max-age=600")
        updated = self.path == "/replace" and validator == '"item"'
        if self.path == "/replace" and not updated:
            policy = "no-cache"
        self.send_header("Cache-Control", policy)
        self.send_header("Vary", "Accept-Encoding")
        extra = {"/star": "*", "/sensitive": "Accept-Encoding, Cookie"}.get(self.path, "ACCEPT-encoding, accept-encoding")
        self.send_header("Vary", "Accept-Language" if self.path == "/change" and unchanged else extra)
        self.send_header("ETag", '"after"' if updated else '"item"')
        self.send_header("Content-Type", "text/html")
        self.send_header("Connection", "close")
        content = b"<p>member</p>" if cookie else b"<p>visitor</p>"
        body = gzip.compress(b"<p>updated</p>" if updated else content)
        if not unchanged:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not unchanged:
            self.wfile.write(body)

    def log_message(self, *args):
        pass
