"""Test262 reference selection, Script semantics and result accounting."""
import json
from subprocess import CompletedProcess
import unittest
from unittest.mock import patch

from . import compile as probe
from . import reference


class ScriptTests(unittest.TestCase):
    def test_modes(self):
        raw = "\ufeff#! comment\nthrow 1;"
        for mode in ("raw", "sloppy"):
            self.assertEqual(probe.script_source(raw, mode), raw)
        self.assertEqual(probe.script_source("a", "strict"), '"use strict";\na')
        with self.assertRaises(ValueError):
            probe.script_source(raw, "module")

    def test_selection(self):
        row = {"path": "test/language/comments/a.js", "modes": ["raw"]}
        syntax = {"phase": "parse", "type": "SyntaxError"}
        runtime = {"phase": "runtime", "type": "SyntaxError"}
        other = dict(row, path="test/language/eval-code/b.js")
        selected = list(probe.select([
            row, other, dict(row, modes=["module"], negative=syntax),
            dict(row, negative=runtime), dict(other, negative=runtime),
            dict(other, modes=["sloppy", "strict"], negative=syntax),
        ]))
        self.assertEqual([(mode, expected) for _, mode, expected in selected],
                         [("raw", None), ("raw", None), ("sloppy", "SyntaxError"), ("strict", "SyntaxError")])

    def test_counts(self):
        cases = [("a", "raw", None, ""), ("b", "strict", "SyntaxError", ";-->"),
                 ("c", "sloppy", "SyntaxError", "/*")]
        result = probe.summarize(cases, ["SyntaxError", "TypeError", "SyntaxError"], 5)
        self.assertEqual(result["failures"], [["a", "raw", None, "SyntaxError"],
                                              ["b", "strict", "SyntaxError", "TypeError"]])
        self.assertEqual(result["negatives"], {"total": 5, "passed": 1, "failed": 1, "skipped": 0, "unrun": 3})
        self.assertEqual(result["controls"]["failed"], 1)
        for rows, outcomes in [(cases, []), ([], []), (cases[:1], [None])]:
            with self.assertRaises(ValueError):
                probe.summarize(rows, outcomes, 5)

    def test_identity_and_batch(self):
        pin = probe.UPSTREAM["chromium"]
        good = dict(backend="chromium", revision="@" + pin["commit"],
                    version="Chrome/" + pin["version"], outcomes=[None])
        with patch.object(reference, "run") as run:
            for changes in [{"revision": ""}, {"version": "Chrome/0"}, {"backend": "native"},
                            {"outcomes": []}, {"outcomes": [False]}]:
                run.return_value = CompletedProcess([], 0, json.dumps({**good, **changes}))
                with self.assertRaises(ValueError):
                    reference.capture(["throw 1"])
            run.return_value = CompletedProcess([], 0, json.dumps(good))
            self.assertEqual(reference.capture(["throw 1"]), [None])


if __name__ == "__main__":
    unittest.main()
