"""Compare first-contact grants against independent TLS and UDP listeners."""
import asyncio
from pathlib import Path
import ssl
import subprocess
import tempfile
import unittest

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3Connection
from aioquic.h3.events import HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ProtocolNegotiated

DOCUMENT = b'<!doctype html><body style="background-color:navy"><div style="height:12px;background-color:blue"></div>'
PATHS = [b"/start", b"/document", b"/again"]
WORKER = Path("build/targets/origin_selection/chromatic_origin_selection")


class Silent(asyncio.DatagramProtocol):
    def __init__(self, mode):
        self.mode = mode
        self.ports = set()
        self.started = asyncio.Event()

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, address):
        self.ports.add(address[1])
        self.started.set()
        if self.mode == "noise":
            self.transport.sendto(b"?", address)


class Quic(QuicConnectionProtocol):
    http = None

    def __init__(self, *args, trace, **kwargs):
        super().__init__(*args, **kwargs)
        self.trace = trace

    def quic_event_received(self, event):
        if isinstance(event, ProtocolNegotiated):
            self.http = H3Connection(self._quic)
        if not self.http:
            return
        for request in self.http.handle_event(event):
            if isinstance(request, HeadersReceived):
                headers = dict(request.headers)
                path = headers[b":path"]
                self.trace.quic.append((headers[b":method"], headers[b":authority"], path,
                                        headers.get(b"cookie"), headers.get(b"authorization")))
                if self.trace.mode == "stall":
                    continue
                if path == b"/start":
                    self.http.send_headers(request.stream_id, [(b":status", b"302"),
                                           (b"location", b"/document")], end_stream=True)
                else:
                    self.http.send_headers(request.stream_id, [(b":status", b"200"),
                                           (b"content-type", b"text/html"), (b"set-cookie", b"test=1; Secure")])
                    self.http.send_data(request.stream_id, DOCUMENT, end_stream=True)
        self.transmit()


class Selection(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for name in ("leaf", "other"):
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                            "-nodes", "-subj", "/CN=browser.invalid", "-addext", "subjectAltName=DNS:browser.invalid",
                            "-days", "1", "-keyout", root / (name + ".key"), "-out", root / (name + ".pem")],
                           check=True, timeout=10)
        self.cert = root / "leaf.pem"
        self.other = root / "other.pem"
        self.config = QuicConfiguration(is_client=False, alpn_protocols=["h3"])
        self.config.load_cert_chain(self.cert, root / "leaf.key")
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(self.cert, root / "leaf.key")
        self.context.set_alpn_protocols(["http/1.1"])

    async def page(self, reader, writer):
        self.connections += 1
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 4)
            lines = head.split(b"\r\n")
            method, path, version = lines[0].split()
            fields = dict(line.lower().split(b": ", 1) for line in lines[1:] if line)
            self.tcp.append((method, fields[b"host"], path, fields.get(b"cookie"), fields.get(b"authorization")))
            self.assertEqual(version, b"HTTP/1.1")
            if path == b"/start":
                writer.write(b"HTTP/1.1 302 Found\r\nLocation: /document\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            else:
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nSet-Cookie: test=1; Secure\r\n"
                             b"Connection: close\r\nContent-Length: %d\r\n\r\n" % len(DOCUMENT) + DOCUMENT)
            await writer.drain()
        except Exception as error:
            self.errors.append(error)
        finally:
            writer.close()

    async def scenario(self, peer, mode):
        self.mode = mode
        self.errors = []
        self.tcp = []
        self.quic = []
        self.connections = 0
        silent = Silent(mode)
        async with await asyncio.start_server(self.page, peer, 0, ssl=self.context) as server:
            port = server.sockets[0].getsockname()[1]
            authority = f"browser.invalid:{port}"
            if mode in ("quic", "untrusted", "stall"):
                listener = await serve(peer, port, configuration=self.config,
                                       create_protocol=lambda *args, **kwargs: Quic(*args, trace=self, **kwargs))
            else:
                listener, _ = await asyncio.get_running_loop().create_datagram_endpoint(
                    lambda: silent, local_addr=(peer, port))
            try:
                trust = self.other if mode == "untrusted" else self.cert
                client = await asyncio.create_subprocess_exec("node", "tests/quic_selection.mjs",
                                                              "https://" + authority, peer, trust, mode, stdin=asyncio.subprocess.PIPE)
                try:
                    if mode == "abort":
                        await asyncio.wait_for(silent.started.wait(), 5)
                        client.stdin.write(b"abort")
                        await client.stdin.drain()
                        client.stdin.close()
                    self.assertEqual(await asyncio.wait_for(client.wait(), 14), 0)
                finally:
                    if client.returncode is None:
                        client.kill()
                        await client.wait()
            finally:
                listener.close()
        expected = [(b"GET", authority.encode(), path, None, None) for path in PATHS]
        self.assertEqual(self.errors, [])
        self.assertEqual(self.tcp, expected if mode == "silent" else [])
        self.assertEqual(self.connections, len(self.tcp))
        self.assertEqual(self.quic, expected if mode == "quic" else expected[:1] if mode == "stall" else [])
        if mode in ("silent", "strict", "noise", "abort"):
            self.assertEqual(len(silent.ports), 1)

    async def test_selection(self):
        for peer in ("127.0.0.1", "::1"):
            for mode in ("quic", "silent", "untrusted", "abort", "noise", "stall", "strict"):
                with self.subTest(peer=peer, mode=mode):
                    await self.scenario(peer, mode)

    def test_direct_worker(self):
        base = [WORKER, "https://browser.invalid", "127.0.0.1", self.cert]
        for credentials, options in [("same-origin", ["quic-first"]), ("omit", []), ("omit", ["styles"]),
                                     ("omit", ["quic-first", "styles"]), ("omit", ["alt=1234"])]:
            result = subprocess.run([*base, credentials, "127.0.0.1", *options], capture_output=True,
                                    timeout=4, input=b"")
            self.assertEqual((result.returncode, result.stdout), (64, b""))
        for word in (65530, 65531, 65532, 65533, 65534, 65535):
            result = subprocess.run([*base, "omit", "127.0.0.1", "quic-first"], capture_output=True,
                                    timeout=4, input=word.to_bytes(4, "big"))
            self.assertEqual((result.returncode, result.stdout), (64, b"CHO1"))


if __name__ == "__main__":
    unittest.main()
