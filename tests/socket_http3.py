"""RFC 9220 against a loopback aioquic + wsproto origin."""
import asyncio
from pathlib import Path
import subprocess
import tempfile
import unittest

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3Connection, Setting
from aioquic.h3.events import DataReceived, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ProtocolNegotiated
from wsproto.connection import Connection, ConnectionType
from wsproto.events import BytesMessage, CloseConnection, TextMessage


class Disabled(H3Connection):
    def _get_local_settings(self):
        settings = super()._get_local_settings()
        del settings[Setting.ENABLE_CONNECT_PROTOCOL]
        return settings


class Peer(QuicConnectionProtocol):
    http = None
    chat = None
    binary = b""
    text = ""

    def __init__(self, *args, trace, **kwargs):
        super().__init__(*args, **kwargs)
        self.trace = trace

    def quic_event_received(self, event):
        # asyncio normally logs and ignores errors in datagram callbacks.
        try:
            if isinstance(event, ProtocolNegotiated):
                assert event.alpn_protocol == "h3"
                self.trace.connections += 1
                protocol = Disabled if self.trace.mode == "disabled" else H3Connection
                self.http = protocol(self._quic)
            if self.http:
                for message in self.http.handle_event(event):
                    if isinstance(message, HeadersReceived):
                        self.request(message)
                    if isinstance(message, DataReceived):
                        assert message.stream_id == 0
                        self.chat.receive_data(message.data)
                        for incoming in self.chat.events():
                            self.echo(incoming)
                self.transmit()
        except Exception as error:
            self.trace.errors.append(error)
            self.close()

    def request(self, message):
        headers = dict(message.headers)
        assert message.stream_id == 0 and not self.chat
        assert headers[b":scheme"] == b"https"
        assert headers[b":authority"] == self.trace.authority
        assert not {b"authorization", b"proxy-authorization"}.intersection(headers)
        path = headers[b":path"]
        cookies = []
        if self.trace.credentials == "same-origin":
            if path == b"/chat?id=1":
                cookies = [(b"cookie", b"session=page")]
            if path == b"/check":
                cookies = [(b"cookie", b"page=only; session=chat")]
        assert [field for field in message.headers if field[0] == b"cookie"] == cookies
        self.trace.paths.append(path)
        if headers[b":method"] == b"GET":
            self.http.send_headers(0, [(b":status", b"200"), (b"content-type", b"text/html"),
                                       (b"set-cookie", b"session=page; Path=/; Secure; HttpOnly"),
                                       (b"set-cookie", b"page=only; Path=/check; Secure")])
            self.http.send_data(0, b"<p>Active</p>", end_stream=True)
            return
        assert not message.stream_ended
        named = self.trace.mode in ("negotiated", "mismatch", "missing")
        offered = [(b"sec-websocket-protocol", b"chat.v2")] if named else []
        assert message.headers == [
            (b":method", b"CONNECT"), (b":protocol", b"websocket"), (b":scheme", b"https"),
            (b":authority", self.trace.authority), (b":path", b"/chat?id=1"),
            (b"origin", b"https://" + self.trace.authority), (b"sec-websocket-version", b"13"),
        ] + cookies + offered
        if self.trace.mode == "redirect":
            self.http.send_headers(0, [(b":status", b"307"), (b"location", b"/never")], end_stream=True)
            return
        self.chat = Connection(ConnectionType.SERVER)
        choice = {"negotiated": b"chat.v2", "mismatch": b"Chat.v2"}.get(self.trace.mode)
        self.http.send_headers(0, [(b":status", b"200"),
                                   (b"set-cookie", b"session=chat; Path=/; Secure; HttpOnly"),
                                   *([(b"sec-websocket-protocol", choice)] if choice else [])])

    def echo(self, event):
        if isinstance(event, TextMessage):
            self.text += event.data
            if event.message_finished:
                self.trace.messages.append(self.text)
                payload = "!" * 4097 if self.trace.mode == "oversize" else self.text
                self.http.send_data(0, self.chat.send(TextMessage(data=payload)), end_stream=False)
                self.text = ""
        elif isinstance(event, BytesMessage):
            self.binary += event.data
            if event.message_finished:
                self.trace.messages.append(self.binary)
                self.http.send_data(0, self.chat.send(BytesMessage(data=self.binary)), end_stream=False)
                self.binary = b""
        elif isinstance(event, CloseConnection):
            self.trace.close_code = event.code
            code = 1001 if self.trace.mode == "going-away" else 1000
            self.http.send_data(0, self.chat.send(CloseConnection(code=code)), end_stream=True)
        else:
            raise AssertionError(event)


class ProfileSocket(unittest.IsolatedAsyncioTestCase):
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
                  "127.0.0.1", self.cert]
        address = b"wss://browser.invalid/chat?id=1"
        for mode, credentials, route, options, banner in [
            ("profile-h3", "same-origin", address, [], b""),
            ("profile-h3", "omit", b"wss://browser.invalid.other/chat", [], b""),
            ("profile-h3", "omit", b"wss://browser.invalid@other.invalid/chat", [], b""),
            ("profile-h3", "omit", b"wss://browser.invalid:443/chat", [], b""),
            ("profile-h3", "omit", address, ["styles"], b""),
            ("profile-h3", "omit", address, ["alt=4433"], b""),
            # An upgrade cannot initialize a profile.
            ("profile-h3", "omit", address, [], b"CHO1"),
            ("private-h3", "omit", address, [], b""),
            ("private-h3", "same-origin", b"wss://other.invalid/chat", [], b""),
            ("private-h3", "same-origin", address, ["profile-h3"], b""),
            ("private-h3", "same-origin", address, [], b"CHO1"),
        ]:
            with self.subTest(mode=mode, credentials=credentials, route=route, options=options):
                payload = len(route).to_bytes(4, "big") + route + (65535).to_bytes(4, "big")
                result = subprocess.run([*worker, credentials, "127.0.0.1", mode, *options],
                                        input=payload, timeout=5, capture_output=True)
                self.assertEqual((result.returncode, result.stdout), (64, banner))
        for token in [b"", b"a,b", b"bad token", b"z" * 129, b"\x80", b"chat\x00"]:
            with self.subTest(token=token):
                payload = len(address).to_bytes(4, "big") + address + len(token).to_bytes(4, "big") + token
                refused = subprocess.run([*worker, "same-origin", "127.0.0.1", "private-h3-sub"],
                                         input=payload, timeout=5, capture_output=True)
                self.assertEqual((refused.returncode, refused.stdout), (64, b""))

    async def exercise(self, peer, mode, credentials):
        self.credentials = credentials
        self.mode = mode
        self.paths = []
        self.messages = []
        self.errors = []
        self.connections = 0
        self.close_code = None
        server = await serve(peer, 0, configuration=self.config,
                             create_protocol=lambda *args, **kwargs: Peer(*args, trace=self, **kwargs))
        port = server._transport.get_extra_info("sockname")[1]
        self.authority = f"browser.invalid:{port}".encode()
        origin = "https://" + self.authority.decode()
        try:
            client = await asyncio.create_subprocess_exec("node", "tests/extended_socket.mjs",
                                                          origin, peer, self.cert, mode, "h3", credentials)
            try:
                status = await asyncio.wait_for(client.wait(), 12)
            finally:
                if client.returncode is None:
                    client.kill()
                    await client.wait()
        finally:
            server.close()
        self.assertEqual(self.errors, [])
        self.assertEqual(status, 0)
        expected = [b"/seed"]
        if mode != "disabled":
            expected.append(b"/chat?id=1")
        if mode in ("echo", "negotiated"):
            expected.append(b"/check")
            self.assertEqual(self.messages, ["héllo 🎨", b"Z" * 4096])
        if mode in ("echo", "going-away", "negotiated"):
            self.assertEqual(self.close_code, 1000)
        self.assertEqual(self.paths, expected)
        self.assertEqual(self.connections, 3 if mode in ("echo", "negotiated") else 2)

    async def test_profile(self):
        for peer in ("127.0.0.1", "::1"):
            for mode in ("echo", "negotiated", "mismatch", "missing", "disabled", "redirect", "going-away", "abort", "throw", "oversize"):
                for credentials in ("omit", "same-origin"):
                    with self.subTest(peer=peer, mode=mode, credentials=credentials):
                        await self.exercise(peer, mode, credentials)


if __name__ == "__main__":
    unittest.main()
