"""Offline invariants for WPT tree framing, comparison and failure accounting."""
from contextlib import redirect_stdout
from io import StringIO
from subprocess import TimeoutExpired
import unittest
from unittest.mock import patch

import trees

SUITE = {"path": "unit.dat", "cases": 3, "fragments": [2]}
DATA = (b"#data\na\r\n\nb\n#errors\n#new-errors\n(1:2) err\n#document\n| a\n\n"
        b"#data\nignored\n#errors\n#document-fragment\ndiv\n#document\n| fragment\n\n"
        b"#data\nc\n#errors\n#document\n| c\n")


class TreeRunnerTests(unittest.TestCase):
    def test_preserve_bytes_and_indices(self):
        self.assertEqual(trees.documents(DATA, SUITE), [(1, "a\r\n\nb", "| a"), (3, "c", "| c")])

    def test_unsupported_formats(self):
        for header in (b"#script-on", b"#script-off", b"#new-directive", b"#document-fragment"):
            with self.subTest(header=header), self.assertRaises(ValueError):
                trees.documents(DATA.replace(b"#new-errors", header), SUITE)

    def test_inventory_drift(self):
        for changes in ({"cases": 0}, {"cases": 4}, {"fragments": []}, {"fragments": [1]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                trees.documents(DATA, {**SUITE, **changes})

    def compare(self, results):
        def runner(inputs):
            self.assertEqual(inputs, ["a\r\n\nb", "c"])
            return iter(results)

        with patch.object(trees, "fixtures", return_value=trees.documents(DATA, SUITE)):
            with redirect_stdout(StringIO()):
                return trees.compare(SUITE, runner)

    def test_missing_or_extra_results(self):
        for values in (["| a"], ["| a", "| c", "| extra"]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.compare(values)

    def test_exact_mismatch_baseline(self):
        recorded = self.compare(["| a", "| wrong"])
        self.assertEqual(recorded["failures"], [3])
        self.assertEqual((recorded["total"], recorded["passed"], recorded["failed"], recorded["unrun"]),
                         (3, 1, 1, 1))
        self.assertTrue(trees.agrees(self.compare(["| a", "| wrong"]), recorded))
        for results in (["| a", "| c"], ["| a", "| changed"], ["| wrong", "| c"]):
            with self.subTest(results=results):
                self.assertFalse(trees.agrees(self.compare(results), recorded))

    def test_execution_errors_cannot_be_baselined(self):
        for error in (TimeoutExpired("tree", 5), ValueError("truncated output")):
            observed = self.compare(["| a", error])
            self.assertEqual(observed["failed"], 1)
            self.assertFalse(trees.agrees(observed, observed))


if __name__ == "__main__":
    unittest.main()
