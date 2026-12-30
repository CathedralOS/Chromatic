"""Offline invariants for WPT tree framing, comparison and failure accounting."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .. import corpus
from . import trees

SUITE = {"path": "unit.dat", "cases": 3, "fragments": [2]}
DATA = (b"#data\na\r\n\nb\n#errors\n#new-errors\n(1:2) err\n#document\n| a\n\n"
        b"#data\n<b>\n#errors\n#document-fragment\ndiv\n#document\n| fragment\n\n"
        b"#data\nc\n#errors\n#document\n| c\n")


FRAGMENT = {"html": "<b>", "context": "div"}


class CorpusTests(unittest.TestCase):
    def test_independent_files_with_the_same_name(self):
        first = {"path": "a/unit.dat", "sha256": sha256(DATA).hexdigest()}
        second = {"path": "b/unit.dat", "sha256": sha256(b"other").hexdigest()}
        with TemporaryDirectory() as tmp, patch.object(corpus, "ROOT", Path(tmp)):
            legacy = Path(tmp) / "build" / f"wpt-{corpus.UPSTREAM['wpt']['commit']}-unit.dat"
            legacy.parent.mkdir()
            legacy.write_bytes(DATA)
            with patch.object(corpus, "urlopen", return_value=BytesIO(b"other")) as fetch:
                self.assertEqual(corpus.wpt_file(first), DATA)
                fetch.assert_not_called()
                self.assertEqual(corpus.wpt_file(second), b"other")
                fetch.assert_called_once()
            legacy.unlink()
            with patch.object(corpus, "urlopen", side_effect=AssertionError("unexpected download")):
                self.assertEqual(corpus.wpt_file(first), DATA)
                self.assertEqual(corpus.wpt_file(second), b"other")

    def test_reject_bad_download_and_bad_cache(self):
        entry = {"path": "unit.dat", "sha256": sha256(DATA).hexdigest()}
        with TemporaryDirectory() as tmp, patch.object(corpus, "ROOT", Path(tmp)):
            with patch.object(corpus, "urlopen", return_value=BytesIO(b"truncated")):
                with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                    corpus.wpt_file(entry)
            self.assertFalse(list(Path(tmp).rglob("*.dat")))
            with patch.object(corpus, "urlopen", return_value=BytesIO(DATA)):
                self.assertEqual(corpus.wpt_file(entry), DATA)
            cached, = Path(tmp).rglob("*.dat")
            cached.write_bytes(b"truncated")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                corpus.wpt_file(entry)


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

    def test_script_off_is_explicit_and_pinned(self):
        disabled = DATA.replace(b"#document\n| c", b"#script-off\n#document\n| c")
        suite = {**SUITE, "script_off": [3]}
        self.assertEqual(trees.documents(disabled, suite), trees.documents(DATA, SUITE))
        fragment = DATA.replace(b"div\n#document", b"div\n#script-off\n#document")
        self.assertEqual(trees.documents(fragment, {**SUITE, "script_off": [2]}),
                         trees.documents(DATA, SUITE))
        with self.assertRaises(ValueError):
            trees.documents(DATA.replace(b"#document-fragment", b"#script-off\n#document-fragment"),
                            {**SUITE, "script_off": [2]})
        for directive in (b"#script-on", b"#script-off\n#script-off", b"#script-off\nother"):
            with self.subTest(directive=directive), self.assertRaises(ValueError):
                trees.documents(disabled.replace(b"#script-off", directive), suite)
        with self.assertRaises(ValueError):
            trees.documents(disabled, SUITE)
        with self.assertRaises(ValueError):
            trees.documents(DATA, suite)

    def test_extra_terminal_separator_is_opt_in(self):
        suite = {**SUITE, "trailing_blank_line": True}
        self.assertEqual(trees.documents(DATA + b"\n", suite), trees.documents(DATA, SUITE))
        self.assertEqual(trees.documents(DATA + b"\n", SUITE)[-1][-1], "| c\n")
        for data in (DATA, DATA + b"\n\n"):
            with self.assertRaises(ValueError):
                trees.documents(data, suite)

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
