"""An independent TLS 1.3, HTTP/2 and WebSocket peer for the profile grant."""
from pathlib import Path
import select
import socket
import ssl
import subprocess
import time

from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, RequestReceived
from h2.settings import Settings, SettingCodes
from websockets.frames import Opcode
from websockets.protocol import Protocol, Side


def alternate_identity(directory):
    key = directory / "other.key"
    cert = directory / "other.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
                    "-nodes", "-subj", "/CN=browser.invalid", "-addext", "subjectAltName=DNS:browser.invalid",
                    "-days", "1", "-keyout", key, "-out", cert], check=True, timeout=10)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    context.set_alpn_protocols(["h2"])
    return context


class Peer:
    def __init__(self, test, mode, authority, credentials):
        self.credentials = credentials
        self.test = test
        self.mode = mode
        self.authority = authority
        self.seen = []
        self.messages = []
        self.closed = False
        self.parts = 0
        self.rounds = 0

    def headers(self, connection, event, upgrade):
        headers = dict(event.headers)
        self.test.assertEqual(headers[":authority"], self.authority)
        self.test.assertEqual(headers[":scheme"], "https")
        for field in ("authorization", "proxy-authorization"):
            self.test.assertNotIn(field, headers)
        method = headers[":method"]
        path = headers[":path"]
        cookies = [field for field in event.headers if field[0] == "cookie"]
        if self.credentials == "same-origin" and upgrade:
            self.test.assertEqual(cookies, [("cookie", "session=page")])
            self.test.assertFalse(cookies[0].indexable)
        elif self.credentials == "same-origin" and path == "/check":
            self.test.assertEqual(headers["cookie"], "page=only; session=chat")
        else:
            self.test.assertEqual(cookies, [])
        self.seen.append((method, path))
        if not upgrade:
            self.test.assertEqual(method, "GET")
            connection.send_headers(event.stream_id, [
                (":status", "200"), ("content-type", "text/html"),
                ("set-cookie", "session=page; Path=/; Secure; HttpOnly"),
                ("set-cookie", "page=only; Path=/check; Secure"),
            ])
            connection.send_data(event.stream_id, b"<p>Active</p>", end_stream=True)
            return
        self.test.assertNotEqual(self.mode, "disabled")
        self.test.assertEqual((method, path), ("CONNECT", "/chat?id=1"))
        self.test.assertEqual(headers[":protocol"], "websocket")
        self.test.assertEqual(headers["origin"], "https://" + self.authority)
        self.test.assertEqual(headers["sec-websocket-version"], "13")
        for field in ("connection", "upgrade", "sec-websocket-key", "sec-websocket-extensions"):
            self.test.assertNotIn(field, headers)
        offered = [field for field in event.headers if field[0] == "sec-websocket-protocol"]
        named = self.mode in ("negotiated", "mismatch", "missing")
        self.test.assertEqual(offered, [("sec-websocket-protocol", "chat.v2")] if named else [])
        if named:
            self.test.assertFalse(offered[0].indexable)
        choice = {"negotiated": "chat.v2", "mismatch": "Chat.v2"}.get(self.mode)
        if self.mode == "redirect":
            connection.send_headers(event.stream_id, [(":status", "307"), ("location", "/never")], end_stream=True)
        else:
            connection.send_headers(event.stream_id, [
                (":status", "200"), ("set-cookie", "session=chat; Path=/; Secure; HttpOnly"),
                *([("sec-websocket-protocol", choice)] if choice else []),
            ])

    def frames(self, websocket, connection, event):
        self.parts += 1
        if self.mode == "stalled":
            self.test.assertEqual((self.parts, bytes(event.data)), (1, b"\x81"))
            websocket.send_text(b"before-credit")
            connection.send_data(event.stream_id, b"".join(websocket.data_to_send()))
            return
        connection.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
        websocket.receive_data(event.data)
        for frame in websocket.events_received():
            if frame.opcode == Opcode.TEXT:
                self.messages.append(bytes(frame.data))
                if self.mode == "oversize":
                    websocket.send_binary(b"x" * 4097)
                else:
                    # A UTF-8 scalar spans two fragments.
                    websocket.send_text(frame.data[:2], fin=False)
                    websocket.send_continuation(frame.data[2:], fin=True)
            elif frame.opcode == Opcode.BINARY:
                if self.mode == "sustained" and len(self.messages) == 2:
                    self.test.assertEqual(frame.data, self.rounds.to_bytes(4, "big") + b"Z" * 4092)
                    self.rounds += 1
                else:
                    self.messages.append(bytes(frame.data))
                websocket.send_binary(frame.data)
            elif frame.opcode == Opcode.CLOSE:
                self.test.assertEqual(frame.data[:2], b"\x03\xe8")
                self.closed = True
            else:
                self.test.fail(f"Unexpected client opcode {frame.opcode}")
        outgoing = b"".join(websocket.data_to_send())
        if self.closed:
            # Keep the stream quiet for several idle polls before the close acknowledgement.
            time.sleep(.08)
            if self.mode == "going-away":
                outgoing = bytes.fromhex("880203e9")  # FIN, Close, code 1001
        if outgoing:
            connection.send_data(event.stream_id, outgoing, end_stream=self.closed)

    def serve(self, channel, upgrade):
        self.test.assertEqual(channel.selected_alpn_protocol(), "h2")
        self.test.assertEqual(channel.version(), "TLSv1.3")
        connection = H2Connection(config=H2Configuration(client_side=False, header_encoding="utf-8", normalize_inbound_headers=not upgrade))
        enabled = upgrade and self.mode != "disabled"
        credit = {"stalled": 1, "sustained": 1024}.get(self.mode, 65535)
        connection.local_settings = Settings(client=False, initial_values={
            SettingCodes.INITIAL_WINDOW_SIZE: credit if upgrade else 65535,
            SettingCodes.ENABLE_CONNECT_PROTOCOL: int(enabled),
        })
        connection.initiate_connection()
        channel.sendall(connection.data_to_send())
        websocket = Protocol(Side.SERVER, max_size=4096)
        while True:
            try:
                data = channel.recv(65536)
            except (ConnectionResetError, BrokenPipeError, ssl.SSLEOFError):
                return
            if not data:
                return
            for event in connection.receive_data(data):
                if isinstance(event, RequestReceived):
                    self.headers(connection, event, upgrade)
                elif isinstance(event, DataReceived) and event.data:
                    self.test.assertTrue(upgrade)
                    self.frames(websocket, connection, event)
            pending = connection.data_to_send()
            if pending:
                channel.sendall(pending)


def check(test, mode, peer="127.0.0.1", credentials="omit"):
    test.context.set_alpn_protocols(["h2"])
    root = Path(__file__).resolve().parents[1]
    alternate = alternate_identity(test.ca.parent) if mode == "untrusted" else None
    with socket.socket(socket.AF_INET6 if peer == "::1" else socket.AF_INET) as listener:
        listener.bind((peer, 0))
        listener.listen()
        listener.settimeout(7)
        authority = "browser.invalid:" + str(listener.getsockname()[1])
        origin = "https://" + authority
        lab = Peer(test, mode, authority, credentials)
        command = ["node", "tests/extended_socket.mjs", origin, peer, test.ca, mode, "h2", credentials]
        with subprocess.Popen(command, cwd=root, stderr=subprocess.PIPE) as child:
            try:
                for contact in range(3 if mode in ("echo", "sustained", "negotiated") else 2):
                    with listener.accept()[0] as channel:
                        channel.settimeout(6)
                        upgrade = contact == 1
                        if upgrade and alternate:
                            with test.assertRaises((ssl.SSLError, ConnectionResetError)):
                                alternate.wrap_socket(channel, server_side=True)
                        elif upgrade and mode == "alpn":
                            test.context.set_alpn_protocols(["http/1.1"])
                            # A TLS 1.3 client can abort on the ALPN result before sending Finished.
                            try:
                                with test.context.wrap_socket(channel, server_side=True) as fallback:
                                    test.assertIsNone(fallback.selected_alpn_protocol())
                                    test.assertEqual(fallback.recv(1), b"")
                            except (ConnectionResetError, BrokenPipeError, ssl.SSLEOFError):
                                pass
                        else:
                            with test.context.wrap_socket(channel, server_side=True) as encrypted:
                                lab.serve(encrypted, upgrade)
                _, error = child.communicate(timeout=5)
                test.assertEqual(child.returncode, 0, error[-1000:])
            finally:
                if child.poll() is None:
                    child.kill()
            test.assertEqual(select.select([listener], [], [], .1)[0], [])
        expected = [("GET", "/seed")]
        if mode not in ("untrusted", "disabled", "alpn"):
            expected.append(("CONNECT", "/chat?id=1"))
        if mode in ("echo", "sustained", "negotiated"):
            expected.append(("GET", "/check"))
            test.assertEqual(lab.messages, ["héllo 🎨".encode(), b"Z" * 4096])
            test.assertTrue(lab.closed)
        if mode == "sustained":
            test.assertEqual(lab.rounds, 256)
            test.assertGreater(lab.parts, 1024)
        if mode == "stalled":
            test.assertEqual(lab.parts, 1)
        test.assertEqual(lab.seen, expected)
