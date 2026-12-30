"""Offline regressions for the explicitly selected native ICU constructor."""
from subprocess import PIPE, run
import unittest

from ..corpus import ROOT
from .transport import native


class International(unittest.TestCase):
    def test_authority_and_base(self):
        inherited, replaced, bad_base, separate = native("icu", [
            ("#f", "https://u:p@faß.de:400/a?q"),
            ("//é.test/path", "http://u:p@faß"),
            ("https://faß.test", "http://a\u200cb"),
            ("ws://fa%C3%9F:80/p", "https://é.test"),
        ])
        self.assertEqual(inherited["href"], "https://u:p@xn--fa-hia.de:400/a?q#f")
        self.assertEqual(inherited["origin"], "https://xn--fa-hia.de:400")
        self.assertEqual(replaced["href"], "http://xn--9ca.test/path")
        self.assertEqual(bad_base, {"failure": True})
        self.assertEqual(separate["href"], "ws://xn--fa-hia/p")

    def test_opaque_and_blob(self):
        opaque, blob, invalid, nested = native("icu", [
            ("sc://faß/a", None),
            ("blob:https://faß:42/id", None),
            ("blob:https://a\u200cb/id", None),
            ("blob:blob:https://faß/id", None),
        ])
        self.assertEqual(opaque["href"], "sc://fa%C3%9F/a")
        self.assertEqual(blob["href"], "blob:https://fa%C3%9F:42/id")
        self.assertEqual(blob["origin"], "https://xn--fa-hia:42")
        self.assertEqual(invalid["origin"], "null")
        self.assertEqual(nested["origin"], "null")

    def test_post_mapping(self):
        rows = native("icu", [(url, None) for url in (
            "file://loca\u00adLHOST/C|", "https://１２７.１:443/x",
            "http://＜\u0338", "http://xn--", "http://xn--.é",
            "https://a%EF%BC%9A80/", "https://a＠b/", "https://a／b/",
            "https://a\u00a0b/", "https://a％41/", "https://\u00ad/",
        )])
        self.assertEqual([row["href"] for row in rows[:4]], [
            "file:///C:", "https://127.0.0.1/x", "http://xn--gdh/", "http://xn--/",
        ])
        self.assertEqual(rows[4:], [{"failure": True}] * 7)

    def test_framing_and_capacity(self):
        for data in (b"\0", b"\0\1\xff\xff", b"\0\0\0\1", bytes(32768)):
            result = run([ROOT / "build/targets/url-icu/url_icu"], input=data, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b""))
        with self.assertRaisesRegex(ValueError, "capacity"):
            native("icu", [("https://faß/" + "x" * 4096, None)])


if __name__ == "__main__":
    unittest.main()
