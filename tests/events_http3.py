"""Exercise the same browser profile contract as tests/event_source.py."""
import asyncio
import gzip
from pathlib import Path
import subprocess
import tempfile
import unittest

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3Connection
from aioquic.h3.events import HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ProtocolNegotiated


class Peer(QuicConnectionProtocol):
    http = None

    def __init__(self, *args, trace, **kwargs):
        super().__init__(*args, **kwargs)
        self.trace = trace

    def quic_event_received(self, event):
        try:
            if isinstance(event, ProtocolNegotiated):
                assert event.alpn_protocol == "h3"
                self.trace.connections += 1
                self.http = H3Connection(self._quic)
            if self.http:
                for message in self.http.handle_event(event):
                    if isinstance(message, HeadersReceived):
                        assert message.stream_id == 0 and message.stream_ended
                        self.reply(message.headers)
        except Exception as error:
            self.trace.errors.append(error)
            self.close()

    def reply(self, headers):
        fields = dict(headers)
        assert len(fields) == len(headers)
        assert fields[b":authority"] == self.trace.authority
        assert fields[b":method"] == b"GET" and fields[b":scheme"] == b"https"
        assert not {b"authorization", b"proxy-authorization", b"origin"}.intersection(fields)
        path = fields[b":path"]
        cursor = fields.get(b"last-event-id")
        self.trace.requests.append((path, cursor, fields.get(b"cookie")))
        if path in (b"/begin", b"/release"):
            self.http.send_headers(0, [(b":status", b"200"), (b"content-type", b"text/html"),
                                       (b"set-cookie", b"page=private; Path=/; Secure; HttpOnly")])
            self.http.send_data(0, b"<p>Active</p>", end_stream=True)
            return
        assert fields[b"accept"] == b"text/event-stream" and fields[b"cache-control"] == b"no-cache"
        event = [(b":status", b"200"), (b"content-type", b"text/event-stream")]
        if path == b"/private?channel=1" and cursor is None:
            assert b"gzip" in fields[b"accept-encoding"]
            self.http.send_headers(0, [*event, (b"content-encoding", b"gzip"),
                                       (b"set-cookie", b"page=changed; Path=/; Secure; HttpOnly")])
            body = gzip.compress(b"retry: 100\nid: next\ndata: arrived\n\nid: partial\ndata: unfinished")
            self.http.send_data(0, body[:5], end_stream=False)
            self.http.send_data(0, body[5:], end_stream=True)
        elif path == b"/private?channel=1" and cursor == b"next":
            self.http.send_headers(0, [(b":status", b"204"),
                                       (b"set-cookie", b"page=closed; Path=/; Secure; HttpOnly")], end_stream=True)
        elif path == b"/moved":
            self.http.send_headers(0, [(b":status", b"307"), (b"location", b"/forbidden")], end_stream=True)
        elif path in (b"/pending", b"/early"):
            self.http.send_headers(0, event)
            # No FIN. The application must see a complete record and abort.
            body = b"data: open\n\n" if path == b"/early" else "id: π\nevent: notice\ndata: 雪\ndata: open\n\n".encode()
            self.http.send_data(0, body, end_stream=False)
        else:
            raise AssertionError(fields)


class ProfileEvents(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cert = Path(directory.name) / "cert.pem"
        key = self.cert.with_name("key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-nodes", "-subj", "/CN=browser.invalid", "-addext", "subjectAltName=DNS:browser.invalid",
                        "-days", "1", "-keyout", key, "-out", self.cert], check=True, timeout=10)
        self.config = QuicConfiguration(is_client=False, alpn_protocols=["h3"], max_stream_data=256)
        self.config.load_cert_chain(self.cert, key)

    def test_worker_refusals(self):
        worker = ["build/targets/origin_quic/chromatic_origin_quic", "https://browser.invalid",
                  "127.0.0.1", self.cert, "same-origin", "127.0.0.1", "profile-events"]
        address = b"https://browser.invalid/private"
        for url, extra, command, banner in [
            (b"https://browser.invalid.other/private", [], 65530, b""),
            (b"https://browser.invalid@other.invalid/private", [], 65530, b""),
            (b"https://browser.invalid:443/private", [], 65530, b""),
            (address, ["styles"], 65530, b""),
            (address, ["alt=4433"], 65530, b""),
            (address, ["quic-first"], 65530, b""),
            (address, [], 65530, b"CHO1"),
            (address, [], 65535, b"CHO1"),
        ]:
            with self.subTest(url=url, extra=extra, command=command):
                data = len(url).to_bytes(4, "big") + url + command.to_bytes(4, "big")
                result = subprocess.run([*worker, *extra], input=data, timeout=5, capture_output=True)
                self.assertEqual((result.returncode, result.stdout), (64, banner))

    async def exercise(self, peer):
        self.requests = []
        self.errors = []
        self.connections = 0
        server = await serve(peer, 0, configuration=self.config,
                             create_protocol=lambda *args, **kwargs: Peer(*args, trace=self, **kwargs))
        port = server._transport.get_extra_info("sockname")[1]
        self.authority = f"browser.invalid:{port}".encode()
        origin = "https://" + self.authority.decode()
        try:
            client = await asyncio.create_subprocess_exec("node", "tests/profile_events.mjs",
                                                          origin, peer, self.cert, "h3")
            try:
                status = await asyncio.wait_for(client.wait(), 30)
            finally:
                if client.returncode is None:
                    client.kill()
                    await client.wait()
        finally:
            server.close()
        self.assertEqual(self.errors, [])
        self.assertEqual(status, 0, self.requests)
        expected = []
        for private in (True, False):
            expected.extend([
                (b"/begin", None, None),
                (b"/private?channel=1", None, b"page=private" if private else None),
                (b"/private?channel=1", b"next", b"page=changed" if private else None),
                (b"/release", None, b"page=closed" if private else None),
            ])
        for path in (b"/early", b"/moved", b"/pending"):
            expected.extend([(b"/begin", None, None), (path, None, b"page=private")])
        self.assertEqual(self.requests, expected)
        self.assertEqual(self.connections, len(expected))

    async def test_profile(self):
        for peer in ("127.0.0.1", "::1"):
            with self.subTest(peer=peer):
                await self.exercise(peer)


if __name__ == "__main__":
    unittest.main()
