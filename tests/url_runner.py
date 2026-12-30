"""Native constructor transport, capacity and field boundary regressions."""
from struct import pack
from subprocess import PIPE, run
import unittest

from urls import decode, frame, native
from wpt import ROOT


class URLBatch(unittest.TestCase):
    def test_truncated_records(self):
        for payload in (b"x", b"xxx", pack(">HH", 65535, 65535),
                        pack(">HH", 2, 65535) + b"a", pack(">HH", 2, 5) + b"abc"):
            with self.subTest(payload=payload):
                result = run([ROOT / "build/url/url_tests"], input=payload, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_bad_response(self):
        for payload in (b"", b"!", b"UI", b"R" + bytes(12),
                        b"R" + pack(">6H", 7, 8, 8, 9, 9, 9) + b"http://a"):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                list(decode(payload, 1))

    def test_capacity_is_not_invalid_syntax(self):
        with self.assertRaisesRegex(ValueError, "capacity"):
            native("native", [("https://a/" + "x" * 4096, None)])
        with self.assertRaisesRegex(ValueError, "batch"):
            frame([("x" * 32768, None)])

    def test_base_presence(self):
        source = "https://a"
        valid, empty, base, invalid = native("native", [
            (source, None), (source, ""), ("/x", source), ("https://a b", None)])
        self.assertEqual(valid["href"], source + "/")
        self.assertIsNone(empty)
        self.assertIsNone(base)
        self.assertEqual(invalid, {"failure": True})

    def test_field_spans(self):
        source = " \0hTt\nps://ExAmple.org:00080/a/b/%2e%2E/雪?x='a'#b c"
        row, empty, absent = native("native", [(source, None), ("http:a?#", None), ("http:a", None)])
        self.assertEqual(row, dict(
            href="https://example.org:80/a/%E9%9B%AA?x=%27a%27#b%20c",
            protocol="https:", host="example.org:80", port="80", hostname="example.org",
            username="", password="", origin="https://example.org:80",
            pathname="/a/%E9%9B%AA", search="?x=%27a%27", hash="#b%20c"))
        self.assertEqual(empty.pop("href"), "http://a/?#")
        self.assertEqual(absent.pop("href"), "http://a/")
        self.assertEqual(empty, absent)


if __name__ == "__main__":
    unittest.main()
