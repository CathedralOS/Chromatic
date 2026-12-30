"""Two users and a guest on one private browser profile."""
from cached_styles import Peer as Shared

BASE = "/styles/first.css"
THEME = "/account/theme.css"
ALICE = "token=alice"
BOB = "token=bob"
DOCUMENT = (b'<!doctype html><link rel=stylesheet href="/styles/first.css">'
            b'<link rel=stylesheet href="/account/theme.css"><body><div></div>')
PROFILE = {
    "/account/login": "alice", "/account/rotate": "bob", "/account/logout": "; Max-Age=0",
    "/account/change.css": "bob",
}
EXPECTED = [
    # The signed-in theme bypasses the cache. The public base is fresh.
    ("/account/login", 200, None, None), (BASE, 200, None, None), (THEME, 200, None, ALICE),
    ("/account/page", 200, None, ALICE), (THEME, 200, None, ALICE),
    ("/account/page", 200, None, ALICE), (BASE, 304, '"/styles/first.css"', None), (THEME, 200, None, ALICE),
    # Each accepted Set-Cookie invalidates both bodies and validators.
    ("/account/rotate", 200, None, ALICE), (BASE, 200, None, None), (THEME, 200, None, BOB),
    ("/account/logout", 200, None, BOB), (BASE, 200, None, None), (THEME, 200, None, None),
    ("/account/page", 200, None, None),
    ("/account/login", 200, None, None), (BASE, 200, None, None), (THEME, 200, None, ALICE),
    # A cookie from the first sheet changes the second request.
    ("/account/switch", 200, None, ALICE), ("/account/change.css", 200, None, ALICE), (THEME, 200, None, BOB),
    ("/account/page", 200, None, BOB), (BASE, 200, None, None), (THEME, 200, None, BOB),
    # A fresh session must not borrow a previous cookie or validator.
    ("/account/page", 200, None, None), (BASE, 200, None, None), (THEME, 200, None, None),
]


class Peer(Shared):
    def do_GET(self):
        if self.path == BASE:
            return super().do_GET()
        cookie = self.headers.get("Cookie")
        self.server.seen.append((self.path, 200, self.headers.get("If-None-Match"), self.headers.get_all("Accept-Encoding"),
                                 cookie, self.headers.get("Authorization")))
        self.send_response(200)
        self.send_header("Connection", "close")
        if self.path in PROFILE:
            self.send_header("Set-Cookie", f"token={PROFILE[self.path]}; Path=/account; Secure; HttpOnly; SameSite=Strict")
        if self.path == THEME:
            color = {ALICE: b"red", BOB: b"blue"}.get(cookie, b"green")
            body = b"div{background-color:" + color + b"}"
            self.send_header("Content-Type", "text/css")
            self.send_header("Cache-Control", "private, max-age=300")
            self.send_header("ETag", '"' + color.decode() + '"')
        elif self.path == "/account/change.css":
            body = b"body{background-color:navy}div{height:20px}"
            self.send_header("Content-Type", "text/css")
        else:
            body = DOCUMENT.replace(BASE.encode(), b"/account/change.css") if self.path == "/account/switch" else DOCUMENT
            self.send_header("Content-Type", "text/html")
            self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
