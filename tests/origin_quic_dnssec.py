"""Validate the signed origin before a QUIC document or resource batch."""
import gzip
import os
import socket
import subprocess
import time
import unittest
import zlib

import cached_styles
from origin_dnssec import SignedZone
from quic import DOC, FIRST, INLINE, LAST, LINKS, ROOT, render, stop


class ValidatedQuic(SignedZone, unittest.TestCase):
    transport = "quic"

    def dashboard_port(self, backend):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as local:
            local.bind((self.peer, 0))
            port = local.getsockname()[1]
        config = (ROOT / "tests/signed_dashboard.conf").read_text()
        config = config.replace("PORT", str(port)).replace("BACKEND", str(backend))
        (self.directory / "dashboard.conf").write_text(config)
        server = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(self.directory) + "/",
                                   "-c", "dashboard.conf", "-e", "stderr"])
        self.addCleanup(stop, server)
        time.sleep(.3)
        self.assertIsNone(server.poll())
        return port

    def serve(self, peer="127.0.0.1"):
        self.peer = peer
        public = self.directory / "public"
        (public / "docs").mkdir(parents=True)
        cached_styles.install(public)
        (public / "reject").mkdir()
        (public / "docs/page.html").write_bytes(gzip.compress(LINKS))
        (public / "first.css").write_bytes(zlib.compress(FIRST))
        (public / "last.css").write_bytes(gzip.compress(LAST))
        (public / "reject/truncated").write_bytes(gzip.compress(DOC)[:-1])
        address = "[::1]" if peer == "::1" else peer
        family = socket.AF_INET6 if peer == "::1" else socket.AF_INET
        with socket.socket(family, socket.SOCK_DGRAM) as local:
            local.bind((peer, 0))
            self.port = local.getsockname()[1]
        config = (ROOT / "tests/origin_coding.conf").read_text()
        config = config.replace("127.0.0.1:PORT", address + ":PORT").replace("PORT", str(self.port))
        config = config.replace("fixture.test", "app.signed.example.net")
        config = config.replace("cert.pem", "app.pem").replace("key.pem", "app.key")
        (self.directory / "nginx.conf").write_text(config)
        server = subprocess.Popen([os.environ.get("NGINX_BIN", "nginx"), "-p", str(self.directory) + "/",
                                   "-c", "nginx.conf", "-e", "stderr"])
        self.addCleanup(stop, server)
        time.sleep(.3)
        self.assertIsNone(server.poll())
        self.observed = self.directory / "seen.log"

    def check_page(self, peer, family):
        self.serve(peer)
        self.assertEqual(self.launch("quic"), render(INLINE))
        lines = [line.split() for line in self.observed.read_text().splitlines()]
        self.assertEqual([line[0] for line in lines[:2]], ["/start", "/docs/page.html"])
        self.assertCountEqual([line[0] for line in lines[2:4]], ["/first.css?q", "/last.css"])
        self.assertEqual([line[0] for line in lines[4:]], ["/reject/truncated"])
        for request_index, line in enumerate(lines):
            self.assertEqual(line[1:4], ["h3", "app.signed.example.net", "session=known" if request_index else "-"])
        questions = self.log.read_text()
        # Two page hops, one multiplexed group and the malformed response.
        self.assertEqual(questions.count(f" app.signed.example.net. {family} IN"), 4)
        self.assertNotIn("wrong.invalid", questions)

    def test_ipv4(self):
        self.check_page("127.0.0.1", "A")

    def test_ipv6(self):
        self.check_page("::1", "AAAA")

    def test_cached_styles(self):
        self.serve()
        expected = self.check_cached_styles()
        # nginx logs missing request headers as '-' and escapes quotes by default.
        observed = (self.directory / "styles.log").read_text().replace(r"\x22", '"')
        rows = [line.split(" ", 1) for line in observed.splitlines()]
        self.assertEqual([request for port, request in rows], [
            f"{path} {status} [{tag or '-'}] [-] [-]" for path, status, tag in expected
        ])
        self.check_sheet_connections(expected, [int(port) for port, request in rows])

    def test_cancel_cached_lookup(self):
        self.serve()
        self.cancel_cached_lookup()
        self.assertEqual([line.split()[0] for line in self.observed.read_text().splitlines()], ["/item"])

    def test_cached_pages(self):
        self.serve()
        self.check_cached_pages()
        lines = [line.split() for line in self.observed.read_text().splitlines()]
        self.assertEqual([line[:4] for line in lines], [
            ["/item", "h3", name + ".signed.example.net", "-"] for name in ("app", "app", "short", "short")
        ])

    def test_page_pools(self):
        self.serve()
        self.check_pools()
        lines = [line.split() for line in self.observed.read_text().splitlines()]
        self.assertEqual([line[:4] for line in lines], [
            ["/begin", "h3", "app.signed.example.net", "-"],
            ["/docs/page.html", "h3", "app.signed.example.net", "session=known"],
            ["/begin", "h3", "short.signed.example.net", "-"],
            ["/begin", "h3", "short.signed.example.net", "-"]])
        self.assertEqual(lines[0][-1], lines[1][-1])

    def test_cancel(self):
        self.serve()
        self.cancel_during_lookup()
        self.assertEqual(self.observed.read_text(), "")

    def test_refusals(self):
        self.serve()
        worker = ROOT / "build/targets/origin_quic_dnssec/chromatic_origin_quic_dnssec"
        args = [worker, f"https://app.signed.example.net:{self.port}", self.peer, self.app_ca, "omit", self.peer,
                str(self.dns_port), "resolver.fixture.test", self.resolver_ca, self.anchor, self.peer]
        cached = args
        for credentials, extra in [("same-origin", []), ("omit", ["styles"])]:
            for policy in ("signed-cache", "signed-styles"):
                refused = subprocess.run([*cached[:4], credentials, *cached[5:], policy, *extra],
                                         input=bytes(4), timeout=4, capture_output=True)
                self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        for mode in ["transfer", "cors-put", "cors-stream", "cors-follow", "signed-cors", "sites", "site-styles", "page-cache", "site-cache", "cached-styles"]:
            refused = subprocess.run([*args, mode], input=bytes(4), timeout=4, capture_output=True)
            self.assertEqual((refused.returncode, refused.stdout), (64, b""))
        self.launch("invalid")
        self.launch("refuse", resolver_ca=self.app_ca)
        self.launch("refuse", identity="wrong.invalid")
        self.assertNotIn(" A IN", self.log.read_text())
        self.launch("refuse", name="other")
        self.launch("refuse", name="bogus")
        self.launch("refuse", ca=self.resolver_ca)
        questions = self.log.read_text()
        for name in ("other", "bogus", "app"):
            self.assertIn(f" {name}.signed.example.net. A IN", questions)
        self.assertEqual(self.observed.read_text(), "")


if __name__ == "__main__":
    unittest.main()
