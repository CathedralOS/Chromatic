"""Native session framing and lifetime tests, with no reference browser."""
import os
from select import select
from struct import pack, unpack
from subprocess import PIPE, Popen, run
import time
import unittest

from encoder import decode
from wpt import ROOT

COMMAND = [ROOT / "build/chromatic", "session"]
READY = bytes(5)
UNSUPPORTED = pack(">BI", 65, 0)
DOCUMENT = b'<!doctype html><!--PQ\x00P--><body style="background-color:#005580">'


def opening(document):
    return pack(">I", len(document)) + document


def exact(stream, length):
    deadline = time.monotonic() + 15
    data = bytearray()
    while len(data) < length:
        if not select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
            raise TimeoutError("No session response")
        part = os.read(stream.fileno(), length - len(data))
        if not part:
            raise EOFError("Truncated response")
        data.extend(part)
    return bytes(data)


class SessionTests(unittest.TestCase):
    def test_command_boundaries(self):
        with Popen(COMMAND, stdin=PIPE, stdout=PIPE, bufsize=0) as child:
            try:
                # Fragments of the header and HTML can arrive on separate reads.
                for byte in opening(DOCUMENT):
                    child.stdin.write(bytes([byte]))
                self.assertEqual(exact(child.stdout, 5), READY)
                for _ in range(2):
                    child.stdin.write(b"P")
                    status, size = unpack(">BI", exact(child.stdout, 5))
                    self.assertEqual((status, size), (0, 1443663))
                    self.assertEqual(decode(exact(child.stdout, size), 800, 600),
                                     bytes.fromhex("005580") * 800 * 600)
                child.stdin.write(b"Q")
                self.assertEqual(child.wait(timeout=5), 0)
                self.assertEqual(child.stdout.read(), b"")
            finally:
                if child.poll() is None:
                    child.kill()

    def test_coalesced_commands(self):
        source = b"<!doctype html><!--" + b"Q\r\nP" * 2050 + b"-->"
        png = run([COMMAND[0], "png"], input=source, stdout=PIPE, timeout=10, check=True).stdout
        response = run(COMMAND, input=opening(source) + b"PPQ", stdout=PIPE,
                       timeout=15, check=True).stdout
        self.assertEqual(response, READY + 2 * (pack(">BI", 0, len(png)) + png))

    def test_unsupported_is_recoverable(self):
        for source in (b"", b"<input>", b"<!doctype html>text"):
            with self.subTest(source=source):
                result = run(COMMAND, input=opening(source) + b"PP", stdout=PIPE,
                             timeout=10, check=True)
                self.assertEqual(result.stdout, READY + UNSUPPORTED * 2)

    def test_control_records(self):
        source = '<input aria-label="A &amp; B" value="雪"><input checked type=checkbox>'.encode()
        result = run(COMMAND, input=opening(source) + b"SPSQ", stdout=PIPE, timeout=5, check=True)
        label, value = b"A & B", "雪".encode()
        first = pack(">IBII", 4, 0, len(label), len(value)) + label + value
        second = pack(">IBII", 5, 3, 0, 0)
        response = pack(">BI", 0, len(first + second)) + first + second
        self.assertEqual(result.stdout, READY + response + UNSUPPORTED + response)

    def test_opening_errors(self):
        for data in (b"", bytes(1), bytes(2), bytes(3), pack(">I", 1),
                     pack(">I", 4097) + b" " * 4096, pack(">I", 1048577), b"\xff" * 4):
            with self.subTest(prefix=data[:4], size=len(data)):
                result = run(COMMAND, input=data, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_maximum_document(self):
        result = run(COMMAND, input=opening(b" " * 1048576), stdout=PIPE, timeout=10, check=True)
        self.assertEqual(result.stdout, READY)

    def test_unknown_opcode_stops_session(self):
        result = run(COMMAND, input=opening(DOCUMENT) + b"XP", stdout=PIPE, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_extra_argument(self):
        result = run([*COMMAND, "extra"], input=b"", stdout=PIPE, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (64, b""))


if __name__ == "__main__":
    unittest.main()
