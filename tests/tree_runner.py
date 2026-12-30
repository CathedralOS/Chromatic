"""Offline invariants for WPT tree framing, comparison and failure accounting."""
from contextlib import redirect_stdout
from io import StringIO
from subprocess import TimeoutExpired
import unittest
from unittest.mock import patch

import trees

SUITE = {"path": "unit.dat", "cases": 3, "fragments": [2]}
DATA = (b"#data\na\r\n\nb\n#errors\n#new-errors\n(1:2) err\n#document\n| a\n\n"
        b"#data\n<b>\n#errors\n#document-fragment\ndiv\n#document\n| fragment\n\n"
        b"#data\nc\n#errors\n#document\n| c\n")


FRAGMENT = {"html": "<b>", "context": "div"}


class TreeRunnerTests(unittest.TestCase):
    def test_preserve_bytes_and_indices(self):
        self.assertEqual(trees.documents(DATA, SUITE), [
            (1, "a\r\n\nb", "| a"), (2, FRAGMENT, "| fragment"), (3, "c", "| c")
        ])

    def test_empty_fragment_data(self):
        data = DATA.replace(b"<b>\n#errors", b"#errors")
        self.assertEqual(trees.documents(data, SUITE)[1], (2, {"html": "", "context": "div"}, "| fragment"))

    def test_unsupported_fragment_counted(self):
        cases = trees.documents(DATA.replace(b"\ndiv\n", b"\nsvg g\n"), SUITE)
        with patch.object(trees, "fixtures", return_value=cases), redirect_stdout(StringIO()):
            observed = trees.compare(SUITE, lambda inputs: iter(["| a", "| c"]))
        self.assertEqual(observed, {"total": 3, "passed": 2, "failed": 0, "unrun": 1})

    def test_fragment_framing(self):
        with patch.object(trees, "run") as cli:
            cli.return_value.stdout = b"\n"
            self.assertEqual(trees.tree(FRAGMENT), "")
            self.assertEqual(cli.call_args.args[0][-2:], ["tree", "div"])
            cli.return_value.stdout = b""
            with self.assertRaises(ValueError):
                trees.tree(FRAGMENT)
            with self.assertRaises(ValueError):
                trees.tree("")
            cli.return_value.stdout = b"\n"
            self.assertEqual(trees.tree({"context": "table", "html": ""}), "")
            self.assertEqual(cli.call_args.args[0][-2:], ["tree", "table"])
            with self.assertRaises(ValueError):
                trees.tree({"context": "table x", "html": ""})

    def test_descriptions_preserve_case_numbers(self):
        descriptions = DATA.replace(b"#data\n", b"#description\nline one\nline two\n#data\n")
        self.assertEqual(trees.documents(descriptions, SUITE), trees.documents(DATA, SUITE))
        with self.assertRaises(ValueError):
            trees.documents(DATA + b"\n#description\nmissing data", SUITE)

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
            self.assertEqual(inputs, ["a\r\n\nb", FRAGMENT, "c"])
            return iter(results)

        with patch.object(trees, "fixtures", return_value=trees.documents(DATA, SUITE)):
            with redirect_stdout(StringIO()):
                return trees.compare(SUITE, runner)

    def test_missing_or_extra_results(self):
        for values in (["| a"], ["| a", "| fragment", "| c", "| extra"]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.compare(values)

    def test_exact_mismatch_baseline(self):
        recorded = self.compare(["| a", "| fragment", "| wrong"])
        self.assertEqual(recorded["failures"], [3])
        self.assertEqual((recorded["total"], recorded["passed"], recorded["failed"], recorded["unrun"]),
                         (3, 2, 1, 0))
        self.assertTrue(trees.agrees(self.compare(["| a", "| fragment", "| wrong"]), recorded))
        for results in (["| a", "| fragment", "| c"], ["| a", "| fragment", "| changed"],
                        ["| a", "| wrong", "| c"]):
            with self.subTest(results=results):
                self.assertFalse(trees.agrees(self.compare(results), recorded))

    def test_execution_errors_cannot_be_baselined(self):
        for error in (TimeoutExpired("tree", 5), ValueError("truncated output")):
            observed = self.compare(["| a", error, "| c"])
            self.assertEqual(observed["failed"], 1)
            self.assertFalse(trees.agrees(observed, observed))


if __name__ == "__main__":
    unittest.main()
