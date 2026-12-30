"""Authenticated DNS over TLS with a signed zone and a separate HTTPS peer."""
from pathlib import Path
from threading import Thread
import select
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
import unittest

import origin
import cached_styles
from signed_dashboard import SignedDashboard


ZONE = """$ORIGIN signed.example.net.
$TTL 300
@ IN SOA ns hostmaster 1 7200 3600 604800 120
@ IN NS ns
ns IN A 192.0.2.1
app IN CNAME edge
graph IN A 127.0.0.1
short 2 IN CNAME edge
zero 0 IN A 127.0.0.1
edge IN A 127.0.0.1
edge IN AAAA ::1
other IN A 127.0.0.2
bogus IN A 192.0.2.66
"""

FORWARDER = """server:
    interface: 127.0.0.1@{port}
    tls-port: {port}
    tls-service-key: "resolver.key"
    tls-service-pem: "resolver.pem"
    do-udp: no
    chroot: ""
    username: ""
    directory: "."
    pidfile: ""
    use-syslog: no
    log-queries: yes
    module-config: "iterator"
    local-zone: "." refuse
    local-zone: "signed.example.net." transparent
auth-zone:
    name: signed.example.net.
    zonefile: zone.signed
    for-downstream: yes
    for-upstream: no
    fallback-enabled: no
"""


class SignedZone(SignedDashboard):
    transport = 'https'
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.app_ca = self.certificate("app", "*.signed.example.net")
        self.resolver_ca = self.certificate("resolver", "resolver.fixture.test")
        self.serve_dns()

    def command(self, *args):
        return subprocess.run(args, cwd=self.directory, timeout=10, check=True, capture_output=True, text=True).stdout

    def certificate(self, name, identity):
        self.command("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                     "-nodes", "-subj", "/CN=fixture.test", "-addext", "subjectAltName=DNS:" + identity,
                     "-days", "1", "-keyout", name + ".key", "-out", name + ".pem")
        return self.directory / (name + ".pem")

    def serve_dns(self):
        (self.directory / "zone").write_text(ZONE)
        key = self.command("ldns-keygen", "-a", "ECDSAP256SHA256", "-k", "signed.example.net.").strip()
        self.anchor = self.directory / (key + ".key")
        self.command("ldns-signzone", "zone", key)
        self.command("ldns-verify-zone", "zone.signed")
        # Corrupt the address after signing, making the bogus RR match our grant.
        signed = self.directory / "zone.signed"
        signed.write_text(signed.read_text().replace("192.0.2.66", "127.0.0.1"))
        with self.assertRaises(subprocess.CalledProcessError):
            self.command("ldns-verify-zone", "zone.signed")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            self.dns_port = reservation.getsockname()[1]
        (self.directory / "unbound.conf").write_text(FORWARDER.format(port=self.dns_port))
        self.log = self.directory / "unbound.log"
        with self.log.open("wb") as log:
            server = subprocess.Popen([shutil.which("unbound") or "/usr/sbin/unbound", "-d", "-c", "unbound.conf"],
                                      cwd=self.directory, stdout=log, stderr=log)
        self.forwarder = server
        self.addCleanup(server.wait, 5)
        self.addCleanup(server.kill)
        for _ in range(100):
            if server.poll() is not None:
                self.fail(self.log.read_text())
            if "start of service" in self.log.read_text():
                return
            time.sleep(.03)
        self.fail(self.log.read_text())

    def arguments(self, mode, name="app", identity="resolver.fixture.test", resolver_ca=None, ca=None, port=None):
        site = f"https://{name}.signed.example.net:{self.port}"
        return ["node", "tests/origin_dnssec.mjs", site, self.peer, ca or self.app_ca, str(port or self.dns_port),
                identity, resolver_ca or self.resolver_ca, self.anchor, mode, self.transport]

    def launch(self, *args, **options):
        result = subprocess.run(self.arguments(*args, **options), cwd=origin.ROOT, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, (result.stderr[-900:], self.log.read_text()[-900:]))
        return result.stdout

    def check_cached_styles(self):
        self.launch("cache-styles")
        self.launch("cache-styles-expired", name="short")
        questions = self.log.read_text()
        # Recheck both the HTML and the complete CSS group even when
        # fresh. The rejected origin fails before any child lookup.
        self.assertEqual(questions.count(" app.signed.example.net. A IN"), 11, questions)
        self.assertEqual(questions.count(" short.signed.example.net. A IN"), 4, questions)
        self.assertNotIn("other.invalid", questions)
        cold = cached_styles.EXPECTED[:3]
        return cached_styles.EXPECTED[:6] + [
            ("/styles/ungranted", 200, None),
            ("/styles/partial", 200, None), ("/styles/early.css", 200, None),
            ("/styles/missing.css", 404, None),
        ] + cold * 3

    def check_sheet_connections(self, expected, ports, allow_conditional_close=False):
        # The two CSS reads must share a socket within each signed group.
        # A released UDP port can be assigned again to a later connection.
        self.assertEqual(len(ports), len(expected))
        groups = 0
        reconnected = False
        for request_index, (path, status, validator) in enumerate(expected):
            if path in ("/styles/first.css", "/styles/early.css"):
                same_port = ports[request_index] == ports[request_index + 1]
                if allow_conditional_close and status == 304:
                    reconnected = not same_port
                else:
                    self.assertTrue(same_port, (path, status, validator))
                groups += 1
        self.assertEqual(groups, 6)
        return reconnected

    def check_cached_pages(self):
        self.launch("cache")
        self.launch("cache-expired", name="short")
        for name in ("zero", "other", "bogus"):
            self.launch("cache-denied", name=name)
        questions = self.log.read_text()
        # The middle app request is a hit, but still needs a fresh validation.
        for name, expected in (("app", 3), ("short", 2), ("zero", 1), ("other", 1)):
            self.assertEqual(questions.count(f" {name}.signed.example.net. A IN"), expected, questions)
        self.assertIn(" bogus.signed.example.net. A IN", questions)

    def check_pools(self):
        self.launch("pool")
        self.launch("expired", name="short")
        for name in ("zero", "other", "bogus"):
            self.launch("denied", name=name)
        questions = self.log.read_text()
        for name, queries in (("app", 1), ("short", 2), ("zero", 1), ("other", 1)):
            self.assertEqual(questions.count(f" {name}.signed.example.net. A IN"), queries, questions)
        self.assertIn(" bogus.signed.example.net. A IN", questions)
        self.assertNotIn("wrong.invalid", questions)

    def cancel_during_lookup(self):
        with socket.socket() as silent:
            silent.bind(("127.0.0.1", 0))
            silent.listen()
            silent.settimeout(5)
            command = self.arguments("abort", port=silent.getsockname()[1])
            with subprocess.Popen(command, cwd=origin.ROOT, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    with silent.accept()[0] as connection:
                        connection.settimeout(4)
                        self.assertTrue(connection.recv(4096))
                        _, error = child.communicate(b"cancel", timeout=4)
                        self.assertEqual(child.returncode, 0, error[-900:])
                        self.assertEqual(connection.recv(4096), b"")
                finally:
                    child.kill()


    def test_cancel_after_question(self):
        for peer in ("127.0.0.1", "::1"):
            for mode in ("abort", "abort-pool"):
                with self.subTest(peer=peer, mode=mode):
                    self.cancel_after_question(peer, mode)
        self.assertNotIn(" app.signed.example.net.", self.log.read_text())

    def cancel_after_question(self, peer, mode):
        # Bind a passive socket in place of the origin. Even a TLS
        # handshake or a single QUIC Initial would make it readable.
        family = socket.AF_INET6 if peer == "::1" else socket.AF_INET
        kind = socket.SOCK_DGRAM if self.transport == "quic" else socket.SOCK_STREAM
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.resolver_ca, self.directory / "resolver.key")
        with socket.socket(family, kind) as destination, socket.socket() as resolver:
            destination.bind((peer, 0))
            if kind == socket.SOCK_STREAM:
                destination.listen()
            self.peer = peer
            self.port = destination.getsockname()[1]
            resolver.bind(("127.0.0.1", 0))
            resolver.listen()
            resolver.settimeout(6)
            command = self.arguments(mode, port=resolver.getsockname()[1])
            with subprocess.Popen(command, cwd=origin.ROOT, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    with resolver.accept()[0] as connection:
                        connection.settimeout(4)
                        with context.wrap_socket(connection, server_side=True) as encrypted:
                            self.check_question(encrypted, 28 if family == socket.AF_INET6 else 1)
                            # Withhold the DNS answer. Trigger cancellation
                            # only after a complete authenticated question.
                            self.abort_waiting(child, encrypted)
                    self.assertEqual(select.select([destination, resolver], [], [], .1)[0], [])
                finally:
                    if child.poll() is None:
                        child.kill()

    def cancel_cached_lookup(self):
        # Forward the initial encrypted session intact so the worker can fill
        # its cache. The same address then withholds the next signed answer.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.resolver_ca, self.directory / "resolver.key")
        with socket.socket() as resolver:
            resolver.bind(("127.0.0.1", 0))
            resolver.listen()
            resolver.settimeout(7)
            command = self.arguments("abort-cache", port=resolver.getsockname()[1])
            with subprocess.Popen(command, cwd=origin.ROOT, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                try:
                    with resolver.accept()[0] as client, socket.create_connection(("127.0.0.1", self.dns_port), 5) as peer:
                        client.settimeout(5)
                        while True:
                            ready, _, _ = select.select([client, peer], [], [], 5)
                            self.assertTrue(ready, "DNS relay stalled")
                            source = ready[0]
                            try:
                                data = source.recv(16384)
                            except ConnectionResetError:
                                if source is not client:
                                    raise
                                # A client closing with unread TLS records may
                                # reset its socket. Require page delivery below.
                                break
                            if not data:
                                break
                            destination = peer if source is client else client
                            destination.sendall(data)
                    self.assertTrue(select.select([child.stdout], [], [], 6)[0], "first page stalled")
                    self.assertEqual(child.stdout.read(1), b"1", "first page was not delivered")
                    with resolver.accept()[0] as connection:
                        connection.settimeout(5)
                        with context.wrap_socket(connection, server_side=True) as encrypted:
                            self.check_question(encrypted, 1)
                            self.abort_waiting(child, encrypted)
                    self.assertEqual(select.select([resolver], [], [], .1)[0], [])
                finally:
                    if child.poll() is None:
                        child.kill()
        self.assertEqual(self.log.read_text().count(" app.signed.example.net. A IN"), 1)

    def abort_waiting(self, child, encrypted):
        _, error = child.communicate(b"cancel", timeout=4)
        self.assertEqual(child.returncode, 0, error[-1200:])
        try:
            self.assertEqual(encrypted.recv(1), b"")
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
            pass

    def check_question(self, encrypted, query_type):
        with encrypted.makefile("rb", buffering=0) as wire:
            def exact(length):
                received = bytearray()
                while len(received) < length:
                    part = wire.read(length - len(received))
                    self.assertTrue(part)
                    received.extend(part)
                return bytes(received)

            size = int.from_bytes(exact(2))
            self.assertGreaterEqual(size, 12)
            question = exact(size)
        self.assertEqual(question[2] & 0xF8, 0)
        self.assertEqual(question[4:10], bytes.fromhex("0001 0000 0000"))
        name = b"\x03app\x06signed\x07example\x03net\0"
        expected = name + query_type.to_bytes(2) + b"\x00\x01"
        self.assertEqual(question[12:12 + len(expected)].lower(), expected)


class SignedSheets(cached_styles.Peer):
    def do_GET(self):
        self.server.ports.append(self.client_address[1])
        super().do_GET()


class SizedSheets(SignedSheets):
    describe_revalidation = True


class Validated(SignedZone, unittest.TestCase):
    def serve_https(self, peer="127.0.0.1", handler=origin.Peer, keep_styles=False):
        self.peer = peer
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.app_ca, self.directory / "app.key")
        self.names = []
        context.set_servername_callback(lambda sock, name, context: self.names.append(name))
        server_type = origin.Six if self.peer == "::1" else origin.HTTPServer
        server = server_type((self.peer, 0), handler)
        self.addCleanup(server.server_close)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        self.requests = server.seen = []
        self.ports = server.ports = []
        server.keep_styles = keep_styles
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def test_validated_navigation(self):
        self.serve_https()
        self.launch("pages")
        authority = f"app.signed.example.net:{self.port}"
        self.assertEqual(self.requests[:5], [
            ("/start", authority, None), ("/docs/index", authority, "id=alpha"),
            ("/away", authority, None), ("/plain", authority, None), ("/layout", authority, None)])
        self.assertCountEqual(self.requests[5:], [(path, authority, "sheet=yes") for path in ("/assets/first", "/assets/last")])
        self.assertEqual(set(self.names), {"app.signed.example.net"})
        questions = self.log.read_text()
        # Five page requests (including a redirect) plus one independent CSS batch.
        self.assertEqual(questions.count(" app.signed.example.net. A IN"), 6, questions)
        self.assertNotIn("wrong.invalid", questions)
        self.assertNotIn(" AAAA IN", questions)

    def check_sheet_peer(self, handler, keep_styles):
        self.serve_https(handler=handler, keep_styles=keep_styles)
        expected = self.check_cached_styles()
        self.assertEqual(self.requests, [(*entry, ["gzip, deflate, br, zstd"], None, None) for entry in expected])
        # Count handshakes independently, including the two-second alias
        # before and after expiry. The document never lends its connection.
        app_connections = 13
        if keep_styles:
            reconnected = self.check_sheet_connections(expected, self.ports, not handler.describe_revalidation)
            app_connections = 10 if reconnected else 9
        self.assertEqual(self.names, ["app.signed.example.net"] * app_connections +
                         ["short.signed.example.net"] * (4 if keep_styles else 6))

    def test_cached_styles(self):
        self.check_sheet_peer(SignedSheets, False)

    def test_cached_styles_keep_alive(self):
        self.check_sheet_peer(SizedSheets, True)

    def test_cached_styles_unsized_304(self):
        # Some HTTP/1.1 providers retire a connection on a 304 without
        # Content-Length. Only this one response may split a CSS pair.
        self.check_sheet_peer(SignedSheets, True)

    def test_cancel_cached_lookup(self):
        from page_cache import CachePeer
        self.serve_https(handler=CachePeer)
        self.cancel_cached_lookup()
        self.assertEqual(self.requests, [("/item", None, None, ["gzip, deflate, br, zstd"])])
        self.assertEqual(self.names, ["app.signed.example.net"])

    def test_cached_pages(self):
        from page_cache import CachePeer
        self.serve_https(handler=CachePeer)
        self.check_cached_pages()
        self.assertEqual(self.requests, [
            ("/item", validator, None, ["gzip, deflate, br, zstd"]) for validator in (None, '"item"', None, None)
        ])
        self.assertEqual(self.names, ["app.signed.example.net"] * 2 + ["short.signed.example.net"] * 2)

    def test_page_pools(self):
        self.serve_https()
        self.check_pools()
        app = f"app.signed.example.net:{self.port}"
        short = f"short.signed.example.net:{self.port}"
        self.assertEqual(self.requests, [
            ("/docs/seed", app, None), ("/docs/index", app, "session=ordered"),
            ("/docs/seed", short, None), ("/docs/seed", short, None)])
        self.assertEqual(self.names, ["app.signed.example.net", "short.signed.example.net", "short.signed.example.net"])

    def test_ipv6(self):
        self.serve_https("::1")
        self.launch("ipv6")
        self.assertEqual(self.requests, [("/docs/index", f"app.signed.example.net:{self.port}", None)])
        self.assertIn(" app.signed.example.net. AAAA IN", self.log.read_text())
        self.assertNotIn(" A IN", self.log.read_text())

    def test_native_grants(self):
        self.serve_https()
        worker = origin.ROOT / "build/targets/origin_dnssec/chromatic_origin_dnssec"
        grant = [f"https://app.signed.example.net:{self.port}", self.peer, self.app_ca, "omit", self.peer,
                 str(self.dns_port), "resolver.fixture.test", self.resolver_ca, self.anchor]
        cached = [worker, *grant]
        for credentials, extra in [("same-origin", []), ("omit", ["styles"])]:
            for policy in ("signed-cache", "signed-styles"):
                refused = subprocess.run([*cached[:4], credentials, *cached[5:], policy, *extra],
                                         input=bytes(4), timeout=4, capture_output=True)
                self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        for mode in ("cors-put", "cors-stream", "cors-follow", "signed-cors", "sites", "site-styles", "page-cache", "cached-styles"):
            result = subprocess.run([worker, *grant, mode], input=bytes(4), timeout=4, capture_output=True)
            self.assertEqual((result.returncode, result.stdout), (64, b""))
        for argument_index, value in [(3, "socket"), (4, "localhost"), (4, "127.1"), (4, "::"), (5, "0"), (5, "65536"),
                             (6, "resolver.fixture.test."), (7, "./trust"), (8, "relative")]:
            with self.subTest(argument_index=argument_index, value=value):
                command = [worker, *grant[:argument_index], value, *grant[argument_index+1:]]
                result = subprocess.run(command, input=bytes(4), timeout=4, capture_output=True)
                self.assertEqual((result.returncode, result.stdout), (64, b""))
        self.assertNotIn(" A IN", self.log.read_text())
        self.assertEqual(self.names, [])

    def test_no_fallback(self):
        self.serve_https()
        self.launch("invalid")
        self.launch("refuse", identity="wrong.invalid")
        self.launch("refuse", resolver_ca=self.app_ca)
        self.assertNotIn(" A IN", self.log.read_text())
        self.launch("refuse", name="other")
        self.launch("refuse", name="bogus")
        self.assertIn(" other.signed.example.net. A IN", self.log.read_text())
        self.assertIn(" bogus.signed.example.net. A IN", self.log.read_text())
        self.assertEqual(self.names, [])
        self.launch("refuse", ca=self.resolver_ca)
        self.assertEqual(self.names, ["app.signed.example.net"])
        self.assertEqual(self.requests, [])

    def test_cancel_during_lookup(self):
        self.serve_https()
        self.cancel_during_lookup()
        self.assertEqual(self.names, [])
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
