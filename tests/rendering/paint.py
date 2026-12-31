"""Exercise native HTML to PNG with an empty PATH and working directory."""
from subprocess import PIPE, run
from tempfile import TemporaryDirectory
import unittest

from . import DOCTYPE
from .png import decode
from ..corpus import ROOT

WHITE = b"\xff" * 3
BLUE = b"\x00\x00\xff"
RED = b"\xff\x00\x00"
WIDTH, HEIGHT = 800, 600


def invoke(source, *args):
    with TemporaryDirectory() as cwd:
        return run([ROOT / "build/chromatic", "png", *args], cwd=cwd, env={"PATH": ""},
                   input=source.encode(), stdout=PIPE, timeout=10)


def paint(html):
    result = invoke(DOCTYPE + html)
    result.check_returncode()
    return decode(result.stdout, WIDTH, HEIGHT)


class BackgroundTests(unittest.TestCase):
    def test_empty_document(self):
        self.assertEqual(paint(""), WHITE * WIDTH * HEIGHT)

    def test_template_paint_isolation(self):
        visible = '<div style="height:9px;background-color:blue"></div>'
        inert = ('<template><style>body{background-color:red}</style>'
                 '<div style="height:40px;background-color:red"></div></template>')
        self.assertEqual(paint('<body>' + inert + visible), paint(visible))

    def test_body_propagates_once(self):
        pixels = paint("<body style='background-color:#00f8;height:10px'>")
        self.assertEqual(pixels, b"\x77\x77\xff" * WIDTH * HEIGHT)

    def test_root_and_body(self):
        pixels = paint("<html style='height:1px;background-color:red'>"
                       "<body style='height:1px;background-color:blue'>")
        row = RED * WIDTH
        expected = row * 8 + RED * 8 + BLUE * (WIDTH - 16) + RED * 8 + row * (HEIGHT - 9)
        self.assertEqual(pixels, expected)

    def test_clip_and_overlap(self):
        pixels = paint("<main style='height:0;width:0'>"
                       "<div style='width:999999px;height:999999px;background-color:blue'></div>"
                       "</main><footer style='height:1px;width:1px;background-color:red'>")
        row = WHITE * 8 + BLUE * (WIDTH - 8)
        self.assertEqual(pixels, WHITE * WIDTH * 8 + WHITE * 8 + RED + BLUE * (WIDTH - 9)
                         + row * (HEIGHT - 9))

    def test_fractional_paint(self):
        pixels = paint("<div style=height:0.5px></div>"
                       "<div style='height:0.75px;width:0.078125px;background-color:blue'>")
        i = WIDTH * 9 + 8
        self.assertEqual(pixels, WHITE * i + BLUE + WHITE * (WIDTH * HEIGHT - i - 1))

    def test_padding_and_box_sizing_paint(self):
        pixels = paint("<div style='box-sizing:border-box;width:10px;height:8px;"
                       "padding:2px 3px 1px 4px;background-color:blue'>"
                       "<div style='height:3px;background-color:red'></div></div>")
        # Outer blue box: x=[8,18), y=[8,16). Inner red box: x=[12,15), y=[10,13).
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(8, 16):
            for x in range(8, 18):
                color = RED if 10 <= y < 13 and 12 <= x < 15 else BLUE
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = color
        self.assertEqual(pixels, bytes(expected))

    def test_reject_without_output(self):
        for source in ("", "<div>", DOCTYPE + "text", DOCTYPE + "<div style='width:50%'>",
                       DOCTYPE + "<div style='padding:-2px'>",
                       DOCTYPE + "<div style='box-sizing:invalid'>"):
            with self.subTest(source=source):
                result = invoke(source)
                self.assertEqual((result.returncode, result.stdout), (65, b""))
        result = invoke(DOCTYPE, "ignored")
        self.assertEqual((result.returncode, result.stdout), (64, b""))


if __name__ == "__main__":
    unittest.main()
