"""Require an incremental event before another HTTPS request can finish the response."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
import subprocess
import unittest

import origin


class Peer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, media, cookie=None):
        self.send_response(status)
        self.send_header("Connection", "close")
        self.send_header("Content-Type", media)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def do_GET(self):
        last = self.headers.get("Last-Event-ID")
        self.server.requests.append((self.path, last, self.headers.get("Cookie"),
                                     self.headers.get("Accept"), self.headers.get("Host")))
        if self.path == "/begin":
            self.reply(200, "text/html", "page=private; Path=/; HttpOnly; Secure")
            self.wfile.write(b"<p>Ready</p>")
        elif self.path == "/release":
            self.server.release.set()
            self.reply(200, "text/html")
            self.wfile.write(b"<p>Released</p>")
        elif self.path == "/private?channel=1" and last is None:
            self.reply(200, "text/event-stream", "page=changed; Path=/; HttpOnly; Secure")
            self.wfile.write(b"retry: 100\nid: next\ndata: arrived\n\nid: partial\ndata: unfinished")
        elif self.path == "/private?channel=1" and last == "next":
            self.reply(204, "text/event-stream", "page=closed; Path=/; HttpOnly; Secure")
        elif self.path == "/feed" and last is None:
            self.reply(200, "text/event-stream", "events=private; Path=/; HttpOnly; Secure")
            self.wfile.write("retry: 10\nid: one\nevent: change\ndata: 雪\ndata: two\n\n".encode())
            if not self.server.release.wait(8):
                self.server.timed_out.set()
            self.wfile.write(b"id: never-committed\ndata: incomplete")
        elif self.path == "/feed" and last == "one":
            self.reply(200, "text/event-stream")
            self.wfile.write(b"id: two\ndata: resumed\n\n")
        elif self.path == "/feed" and last == "two":
            self.reply(204, "text/event-stream")
        elif self.path == "/wrong":
            self.reply(200, "text/plain")
            self.wfile.write(b"data: refuse\n\n")
        elif self.path == "/moved":
            self.send_response(302)
            self.send_header("Location", "/forbidden")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path in ("/waiting", "/early"):
            self.reply(200, "text/event-stream")
            self.wfile.write(b"data: open\n\n")
            self.connection.settimeout(5)
            try:
                if not self.connection.recv(1):
                    self.server.closed[self.path].set()
            except ConnectionResetError:
                self.server.closed[self.path].set()
        else:
            self.reply(403, "text/plain")


class Subscription(unittest.TestCase):
    setUp = origin.Origin.setUp

    def test_profile_credentials_and_revocation(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Peer) as server:
            server.socket = self.context.wrap_socket(server.socket, server_side=True)
            server.requests = []
            server.closed = {"/early": Event()}
            server.release = Event()
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            authority = f"browser.invalid:{server.server_port}"
            try:
                run = subprocess.run(["node", "tests/profile_events.mjs", "https://" + authority,
                                      "127.0.0.1", self.ca], cwd=origin.ROOT, capture_output=True, timeout=35)
                self.assertEqual(run.returncode, 0, (run.stderr[-1500:], server.requests))
                self.assertTrue(server.closed["/early"].wait(2))
            finally:
                server.shutdown()
                thread.join(3)

        self.assertEqual([(path, last, cookie) for path, last, cookie, _, _ in server.requests], [
            ("/begin", None, None), ("/private?channel=1", None, "page=private"),
            ("/private?channel=1", "next", "page=changed"), ("/release", None, "page=closed"),
            ("/begin", None, None), ("/private?channel=1", None, None),
            ("/private?channel=1", "next", None), ("/release", None, None),
            ("/begin", None, None), ("/early", None, "page=private"),
            ("/begin", None, None), ("/moved", None, "page=private"),
        ])
        for path, _, _, accept, host in server.requests:
            self.assertEqual(host, authority)
            if path not in ("/begin", "/release"):
                self.assertEqual(accept, "text/event-stream")
        self.assertTrue(all(name == "browser.invalid" for name in self.names))

    def test_incremental_delivery_and_cancellation(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Peer) as server:
            server.socket = self.context.wrap_socket(server.socket, server_side=True)
            server.release = Event()
            server.timed_out = Event()
            server.requests = []
            server.closed = {path: Event() for path in ("/waiting", "/early")}
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            authority = f"browser.invalid:{server.server_port}"
            try:
                run = subprocess.run(["node", "tests/event_source.mjs", "https://" + authority,
                                      "127.0.0.1", self.ca], cwd=origin.ROOT, capture_output=True, timeout=35)
                self.assertEqual(run.returncode, 0, (run.stderr[-1500:], server.requests))
                self.assertFalse(server.timed_out.is_set())
                for closed in server.closed.values():
                    self.assertTrue(closed.wait(2))
            finally:
                server.release.set()
                server.shutdown()
                thread.join(3)
        self.assertEqual([(path, last, cookie) for path, last, cookie, _, _ in server.requests], [
            ("/begin", None, None), ("/feed", None, None), ("/release", None, "page=private"),
            ("/feed", "one", None), ("/feed", "two", None), ("/wrong", None, None),
            ("/moved", None, None), ("/waiting", None, None), ("/early", None, None),
        ])
        for path, _, _, accept, host in server.requests:
            self.assertEqual(host, authority)
            if path not in ("/begin", "/release"):
                self.assertEqual(accept, "text/event-stream")
        self.assertTrue(all(name == "browser.invalid" for name in self.names))


if __name__ == "__main__":
    unittest.main()
