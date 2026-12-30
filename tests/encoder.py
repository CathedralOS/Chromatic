"""Check the stored RGB PNG format against the Python standard library."""
import struct
from subprocess import PIPE, run
import unittest

from corpus import ROOT
from rendering.png import decode


def render(width, height, *, psi=False):
    command = ["omega", "run", "--profile", "png", "tests/omega/build.omg", "--"] if psi else [ROOT / "build/tests/png/encoder"]
    return run(command, cwd=ROOT, input=struct.pack(">HH", width, height),
               stdout=PIPE, timeout=90, check=True).stdout


class EncoderTests(unittest.TestCase):
    def test_samples(self):
        pattern = bytes((i * 37 + 29) % 256 for i in range(256))
        for width, height in ((1, 1), (2, 2), (17, 9), (85, 3), (86, 3),
                              (4096, 1), (1, 4096), (800, 600)):
            with self.subTest(width=width, height=height):
                size = width * height * 3
                expected = (pattern * ((size + 255) // 256))[:size]
                png = render(width, height)
                self.assertEqual(decode(png, width, height), expected)
                if width <= 17 and height <= 9:
                    self.assertEqual(render(width, height, psi=True), png)


if __name__ == "__main__":
    unittest.main()
