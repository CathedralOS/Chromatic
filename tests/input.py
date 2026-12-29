"""Exercise the Linux executable and Psi interpreter against the same bytes."""
from itertools import product
from pathlib import Path
from subprocess import PIPE, run
from tempfile import TemporaryFile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ["build/chromatic", "preprocess"]
PSI = ["omega", "run", "build.omg", "--", "preprocess"]


def execute(command, data):
    # A regular file makes the first 4096-byte native read deterministic.
    with TemporaryFile() as stream:
        stream.write(data)
        stream.seek(0)
        result = run(command, cwd=ROOT, stdin=stream, stdout=PIPE, timeout=60, check=True)
    return result.stdout


class InputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run(["omega", "build", "build.omg"], cwd=ROOT, input=b"", timeout=90, check=True)

    def test_streams(self):
        cases = {
            "empty": (b"", b""),
            "consecutive": (b"\r\r\n\nX\rY\r", b"\n\n\nX\nY\n"),
            "boundary": (b"a" * 4095 + b"\r\n", b"a" * 4095 + b"\n"),
            "utf8": ("雪\r\n🌐\0\t".encode(), "雪\n🌐\0\t".encode()),
            "unchanged_markup": (b"<p>&#13;</p>", b"<p>&#13;</p>"),
        }
        for name, (data, expected) in cases.items():
            for command in (NATIVE, PSI):
                with self.subTest(case=name, command=command):
                    self.assertEqual(execute(command, data), expected)

    def test_native_sequences(self):
        for length in range(1, 6):
            for sequence in product(b"x\r\n", repeat=length):
                data = bytes(sequence)
                with self.subTest(data=data):
                    self.assertEqual(execute(NATIVE, data), data.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))

    def test_long_stream(self):
        block = b"x" * 4095 + b"\r\n"
        expected = (block[:-2] + b"\n") * 4096
        actual = execute(NATIVE, block * 4096)
        self.assertEqual(len(actual), len(expected))
        self.assertTrue(actual == expected, "long stream content differs")


if __name__ == "__main__":
    unittest.main()
