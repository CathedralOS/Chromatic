"""Check the optional labelled document adapter against fixed bytes and WPT data."""
import json
import re
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

from paint import invoke as paint
from corpus import ROOT, UPSTREAM, wpt_file

EXE = ROOT / "build/targets/encoding/encoded_document"
BAD = "\ufffd"
CASES = (
    ("windows-1252", bytes(range(256)), None),
    ("windows-1252", b"\x80\x81\x8d\x8f\x90\x9d\x9f", "€\x81\x8d\x8f\x90\x9dŸ"),
    ("utf-8", b"", ""),
    ("utf-8", b"\xef\xbb", BAD),
    ("utf-8", b"\xf0\x9f\x92" + b"A\xe2\x82B", BAD + "A" + BAD + "B"),
    ("utf-8", b"\xc0\x80\xed\xa0\x80\xf4\x90\x80\x80", BAD * 9),
    ("utf-8", b"\xf4\x8f\xbf\xbf", "\U0010ffff"),
    ("utf-8", b"\x00\x00\xfe\xff", "\0\0" + BAD * 2),
    ("windows-1252", b"\xef\xbb\xbf\xef\xbb\xbf!", "\ufeff!"),
    ("windows-1252", b"\xff\xfe\0\0", "\0"),
    ("utf-16le", b"\xfe\xff\x00\x41", "A"),
    ("utf-16be", b"\xef\xbb\xbf!", "!"),
    ("utf-16le", b"\x00\xd8\x00\xdc", "\U00010000"),
    ("utf-16be", b"\xd8\x3d\xde\x80", "🚀"),
    ("utf-16le", b"\x00\xd8A\0\0\xdc", BAD + "A" + BAD),
    ("utf-16be", b"\xdc\x00\xd8\x00\x00\x41", BAD * 2 + "A"),
    ("utf-16be", b"\xd8\x00\x00", BAD),
    ("utf-16le", b"\x00\xd8A", BAD),
    ("utf-16le", b"\x00\xdcA", BAD * 2),
    ("utf-16be", b"\x00\x41\x00", "A" + BAD),
    ("utf-16be", b"\xfe", BAD),
)


def invoke(data, *args):
    with TemporaryDirectory() as cwd:
        return run([EXE, *args], input=data, cwd=cwd, env={"PATH": ""},
                   capture_output=True, timeout=15)


def decoded(label, data):
    reply = invoke(data, "decode", label)
    reply.check_returncode()
    return reply.stdout.decode("utf-8")


def windows_table():
    # Extract one data array. Never evaluate the upstream JavaScript.
    source = wpt_file(UPSTREAM["wpt"]["single_byte"]).decode()
    row, = re.findall(r'^  "windows-1252":(\[.*\]),$', source, re.M)
    points = json.loads(row)
    if len(points) != 128 or not all(type(p) is int for p in points):
        raise ValueError("Expected the 128 high bytes of the Windows-1252 index")
    return "".join(map(chr, [*range(128), *points]))


class EncodingTests(unittest.TestCase):
    def test_decoders(self):
        for label, data, expected in CASES:
            with self.subTest(label=label, size=len(data), prefix=data[:8]):
                self.assertEqual(decoded(label, data), windows_table() if expected is None else expected)

    def test_size(self):
        self.assertEqual(decoded("UtF-8", b"\x80" * 65536), BAD * 65536)
        self.assertEqual(decoded("windows-1252", b"\x80" * 65536), "€" * 65536)
        for mode in ("decode", "png"):
            result = invoke(b"x" * 65537, mode, "utf-8")
            self.assertEqual((result.returncode, result.stdout), (64, b""))

    def test_arguments(self):
        for args in ((), ("decode",), ("decode", "utf-32"), ("other", "utf-8"),
                     ("decode", "utf-8", "extra"), ("png", ""), ("png", "x" * 64)):
            with self.subTest(args=args):
                result = invoke(b"\xef\xbb\xbfOK", *args)
                self.assertEqual((result.returncode, result.stdout), (64, b""))

    def test_render(self):
        html = "<!doctype html><body title='€' style='height:10px;background-color:blue'>"
        reference = paint(html)
        reference.check_returncode()
        self.assertTrue(reference.stdout.startswith(b"\x89PNG"))
        for label, data in (("windows-1252", html.encode("cp1252")),
                            ("utf-16be", html.encode("utf-16-be")),
                            ("utf-8", b"\xff\xfe" + html.encode("utf-16-le"))):
            with self.subTest(label=label):
                reply = invoke(data, "png", label)
                reply.check_returncode()
                self.assertTrue(reply.stdout == reference.stdout)
        result = invoke(b"<div>", "png", "utf-8")
        self.assertEqual((result.returncode, result.stdout), (65, b""))


if __name__ == "__main__":
    unittest.main()
