"""Check bounded Script framing, response validation and non-overlapping counts."""
from contextlib import redirect_stdout
from io import StringIO
import unittest

from .native import BATCH, LIMIT, RESPONSE, pack, sample, summarize, unpack


class NativeTests(unittest.TestCase):
    def test_frames(self):
        self.assertEqual(pack([b"", b"x"]), b"\0\0\0\2\0\0\0\0\0\0\0\1x")
        for cases in ([], [b"a"] * (BATCH + 1), [b"a" * (LIMIT + 1)]):
            with self.assertRaises(ValueError):
                pack(cases)

    def test_offsets(self):
        self.assertEqual(list(unpack([b"x"], RESPONSE.pack(1, 1))), [(None, 1)])
        for bad in (b"", b"\0" * 6, RESPONSE.pack(1, 0), RESPONSE.pack(0, 2), RESPONSE.pack(3, 0)):
            with self.assertRaises(ValueError):
                list(unpack([b"x"], bad))

    def test_outcomes(self):
        cases = [("a", "strict", "SyntaxError", ""), ("b", "strict", "SyntaxError", ""),
                 ("c", "sloppy", "SyntaxError", ""), ("d", "sloppy", None, "")]
        results = [("SyntaxError", 0), ("unsupported", 0), (None, 0), (None, 0)]
        output = StringIO()
        with redirect_stdout(output):
            report = summarize(cases, results, 5)
        self.assertEqual(len(output.getvalue().splitlines()), 4)
        self.assertEqual(report["negatives"], {"total": 5, "passed": 1, "unsupported": 1, "failed": 1,
                                               "skipped": 0, "unrun": 2})
        self.assertEqual(report["controls"]["passed"], 1)
        self.assertEqual(report["failures"], [["c", "sloppy", "SyntaxError", None, 0]])

    def test_sample(self):
        cases = [(str(n), "strict", "SyntaxError" if n < 12 else None, "") for n in range(24)]
        results = [(("SyntaxError", "unsupported", None)[n % 3], 0) for n in range(24)]
        indices = sample(cases, results)
        self.assertEqual(len(set(indices)), 12)
        self.assertEqual(indices, sample(cases, results))
        self.assertEqual(len({(cases[i][2], results[i][0]) for i in indices}), 6)


if __name__ == "__main__":
    unittest.main()
