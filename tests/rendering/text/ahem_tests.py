"""Check controlled fixture layout limits and isolation from ordinary output."""
from subprocess import PIPE, run
import unittest

from ..png import decode
from ...corpus import ROOT

DOCUMENT = "<!doctype html>"
FONT = "font:20px/20px Ahem"


class TextTests(unittest.TestCase):
    def render(self, source, mode="boxes-ahem", *, status=0):
        result = run([ROOT / "build/chromatic", mode], input=(DOCUMENT + source).encode(),
                     env={"PATH": ""}, stdout=PIPE, timeout=10)
        self.assertEqual(result.returncode, status)
        if status:
            self.assertEqual(result.stdout, b"")
        return result.stdout

    def test_requires_explicit_face_and_mode(self):
        for mode in ("boxes", "png"):
            self.render(f'<div style="{FONT}">ABC', mode, status=65)
        for mode in ("boxes-ahem", "png-ahem"):
            for source in ("<div>ABC", "<div style='font:16px/16px Ahem'>A",
                           f'<div style="{FONT}">A<div>B</div>',
                           f'<div style="{FONT}">A🌐', f'<div style="{FONT}">X\'X',
                           f'<div style="{FONT};color:#1238">X'):
                with self.subTest(mode=mode, source=source):
                    self.render(source, mode, status=65)

    def test_cascaded_face_requires_the_matching_renderer(self):
        latin = "font:20px/20px DejaVuSans"
        for mode in ("boxes", "png", "boxes-ahem", "png-ahem"):
            with self.subTest(mode=mode):
                self.render(f'<div style="{latin}">ABC', mode, status=65)
                self.render(f'<style>div{{{latin}!important}}</style><div style="{FONT}">ABC',
                            mode, status=65)
        for mode in ("boxes-ahem", "png-ahem"):
            expected = self.render(f'<div style="{FONT}">ABC', mode)
            self.assertEqual(self.render(f'<style>div{{{latin}}}</style><div style="{FONT}">ABC',
                                         mode), expected)
            self.assertEqual(self.render(f'<div style="{FONT}!important;{latin}">ABC', mode),
                             expected)

    def test_word_split_by_comment(self):
        start = f'<main style="{FONT};width:40px">'
        for mode in ("boxes-ahem", "png-ahem"):
            self.assertEqual(self.render(start + "A<!-- -->BC", mode), self.render(start + "ABC", mode))
            self.assertEqual(self.render(start + "A <!-- --> B", mode), self.render(start + "A B", mode))

    def test_document_budget(self):
        start = f'<main style="{FONT}"><div style="width:0">'
        many = start + (" X" * 4096)
        self.assertIn(b"512 512 0 5242880 div\n", self.render(many))
        self.render(many + "</div><div>p", "png-ahem", status=65)
        self.assertEqual(self.render(many, "png-ahem"), self.render(start + " X" * 30, "png-ahem"))

    def test_two_runs_and_hidden_text(self):
        source = (f"<style>main{{{FONT};color:red}}section{{color:blue}}</style>"
                  "<main><div>X</div><div style='display:none'>ignored!</div><section>p")
        pixels = decode(self.render(source, "png-ahem"), 800, 600)
        for y, expected in ((8, "ff0000"), (27, "ff0000"), (28, "ffffff"),
                            (43, "ffffff"), (44, "0000ff"), (47, "0000ff"), (48, "ffffff")):
            start = (y * 800 + 8) * 3
            self.assertEqual(pixels[start:start + 3], bytes.fromhex(expected))

    def test_fractional_origin(self):
        self.render(f'<div style="height:0.5px"></div><div style="{FONT}">X', status=65)
        self.render(f'<div style="{FONT};padding-left:0.5px">X', status=65)
        self.render(f'<div style="{FONT};padding-top:0.5px">X', status=65)

    def test_padded_text_wrapping_and_offset(self):
        # 60px border-box with 10px left/right padding leaves 40px content width,
        # so "A B" (3 * 20px = 60px) wraps to two 20px lines (40px + 10px top/bottom = 60px).
        source = f'<div style="{FONT};box-sizing:border-box;width:60px;padding:10px;background:#eeeeee;color:red">A B</div>'
        self.assertIn(b"512 512 3840 3840 div\n", self.render(source))
        pixels = decode(self.render(source, "png-ahem"), 800, 600)
        # Padding area at (8, 8) is background #eeeeee; glyph A starts at (18, 18) in red.
        self.assertEqual(pixels[(8 * 800 + 8) * 3:(8 * 800 + 8) * 3 + 3], bytes.fromhex("eeeeee"))
        self.assertEqual(pixels[(18 * 800 + 18) * 3:(18 * 800 + 18) * 3 + 3], bytes.fromhex("ff0000"))
        # Second line glyph B starts at (18, 38) in red.
        self.assertEqual(pixels[(38 * 800 + 18) * 3:(38 * 800 + 18) * 3 + 3], bytes.fromhex("ff0000"))


if __name__ == "__main__":
    unittest.main()
