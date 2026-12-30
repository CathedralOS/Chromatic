"""Stop an OPTIONS or 304 exchange before it can publish cached bytes."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event, Thread
import gzip
import os
import select
import socket
import ssl
import subprocess
import time

from stylesheet_asset import ASSET, ASSET_PEER, PAGE, PAGE_PEER, PIN, CSS, ROOT, TAG, credentials, port

OPTIONS = "OPTIONS /stale.css 204 []"
VALIDATION = f"GET /stale.css 304 [{TAG}]"
RETRY = "GET /retry 200 []"


def check(test, quic):
    for mode in ("preflight", "validator", "expiry"):
        with test.subTest(mode=mode), credentials() as (root, ca, key):
            if quic:
                via_nginx(test, mode, root, ca)
            else:
                via_tls(test, mode, ca, key)


def content(asset):
    first = (f'<!doctype html><link rel=stylesheet crossorigin=anonymous integrity="{PIN}" '
             f'href="{asset}/stale.css"><body><div></div>').encode()
    next_page = first + b'<div></div>'
    return {"/start": first, "/next": next_page, "/retry": next_page}


def transcript(mode):
    expected = ["GET /start 200 []", "GET /stale.css 200 []", "GET /next 200 []", OPTIONS]
    if mode != "preflight":
        expected.append(VALIDATION)
    if mode == "expiry":
        expected.extend([RETRY, "GET /stale.css 200 []"])
    return expected


def visit(test, mode, ca, origin, asset, stalled, quic):
    command = ["node", "tests/stylesheet_expiry.mjs", mode, origin, asset, ca, PIN]
    if quic:
        command.append(PAGE_PEER)
    with subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as client:
        try:
            test.assertTrue(stalled.wait(9), "client did not reach the pending response")
            start = time.monotonic()
            _, error = client.communicate(b"cancel" if mode != "expiry" else b"", timeout=11)
            elapsed = time.monotonic() - start
            test.assertEqual(client.returncode, 0, error[-1400:])
            if mode == "expiry":
                test.assertGreater(elapsed, 1.5)
            else:
                test.assertLess(elapsed, 2.5)
        finally:
            if client.poll() is None:
                client.kill()


def via_tls(test, mode, ca, key):
    stalled, closed = Event(), Event()
    seen = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def send(self, status, body=b""):
            validator = self.headers.get("If-None-Match", "")
            seen.append(f"{self.command} {self.path} {status} [{validator}]")
            self.send_response(status)
            if self.server is pages:
                self.send_header("Content-Type", "text/html")
                self.send_header("Cache-Control", "no-store")
            else:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "If-None-Match")
                self.send_header("Access-Control-Expose-Headers", "ETag")
                self.send_header("ETag", TAG)
                self.send_header("Cache-Control", "max-age=0")
                self.send_header("Vary", "Origin")
                if body:
                    self.send_header("Content-Type", "text/css")
            if body:
                self.send_header("Content-Length", str(len(body)))
            if seen[-1] == (OPTIONS if mode == "preflight" else VALIDATION):
                # Flush even the final validator field. The empty line that
                # commits the header block is deliberately absent.
                self.flush_headers()
                stalled.set()
                self.connection.settimeout(7)
                try:
                    if self.connection.recv(1) == b"":
                        closed.set()
                except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
                    closed.set()
                self.close_connection = True
                return
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_OPTIONS(self):
            self.send(204)

        def do_GET(self):
            if self.server is pages:
                self.send(200, documents.get(self.path, b""))
            elif self.headers.get("If-None-Match"):
                self.send(304)
            else:
                self.send(200, CSS)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(ca, key)
    with HTTPServer((PAGE_PEER, 0), Handler) as pages, HTTPServer((ASSET_PEER, 0), Handler) as sheets:
        origin = PAGE + str(pages.server_port)
        asset = ASSET + str(sheets.server_port)
        documents = content(asset)
        for server in pages, sheets:
            server.socket = context.wrap_socket(server.socket, server_side=True)
            Thread(target=server.serve_forever, args=(.03,), daemon=True).start()
        try:
            visit(test, mode, ca, origin, asset, stalled, False)
            test.assertTrue(closed.wait(1), "pending HTTP stream remained open")
            test.assertEqual(seen, transcript(mode))
        finally:
            pages.shutdown()
            sheets.shutdown()


def forward(listener, upstream, log, target, stalled, finish):
    # Use an independent backend socket per client. The relay never
    # decrypts QUIC. nginx logs completion as the last flight is queued.
    clients = {}
    owners = {}
    try:
        while not finish.is_set():
            ready, _, _ = select.select([listener, *owners], [], [], .03)
            for source in ready:
                if source is listener:
                    packet, sender = listener.recvfrom(65536)
                    if sender not in clients:
                        backend = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        backend.connect((ASSET_PEER, upstream))
                        clients[sender] = backend
                        owners[backend] = sender
                    clients[sender].send(packet)
                else:
                    packet = source.recv(65536)
                    # Let the local server complete its access-log write.
                    time.sleep(.015)
                    entries = log.read_text().splitlines()
                    if target in entries and RETRY not in entries:
                        stalled.set()
                        continue
                    listener.sendto(packet, owners[source])
    finally:
        for backend in owners:
            backend.close()


def via_nginx(test, mode, root, ca):
    stalled, finish = Event(), Event()
    page_port = port(PAGE_PEER)
    origin = PAGE + page_port
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind((ASSET_PEER, 0))
        asset = ASSET + str(listener.getsockname()[1])
        public = root / "public"
        public.mkdir()
        for path, body in content(asset).items():
            (public / path[1:]).write_bytes(body)

        (public / "stale.css").write_bytes(gzip.compress(CSS))
        upstream = port(ASSET_PEER)
        log = root / "progress.log"
        config = (ROOT / "tests/stylesheet_asset.conf").read_text()
        (root / "peer.conf").write_text(config.replace("PAGE_PORT", page_port).replace("ASSET_PORT", upstream))
        peer = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(root) + "/",
                                 "-c", "peer.conf", "-e", "stderr"])
        target = OPTIONS if mode == "preflight" else VALIDATION
        relay = Thread(target=forward, args=(listener, int(upstream), log, target, stalled, finish), daemon=True)
        relay.start()
        try:
            time.sleep(.25)
            test.assertIsNone(peer.poll())
            visit(test, mode, ca, origin, asset, stalled, True)
            test.assertEqual(log.read_text().splitlines(), transcript(mode))
        finally:
            finish.set()
            relay.join(timeout=2)
            peer.terminate()
            peer.wait(timeout=5)
