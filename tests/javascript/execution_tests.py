"""Prevent phase confusion and accidental execution credit for unrun inputs."""
import unittest

from .execution import select, summarize
from .values import RESPONSE, decode


class RawScriptTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(path="test/a.js", modes=["raw"], flags=["raw"], includes=[])
        self.case = ("test/a.js", "raw", None, "1")

    def test_selection(self):
        rows = [self.row, dict(self.row, modes=["module"], flags=["module", "raw"]),
                dict(self.row, modes=["strict"]), dict(self.row, modes=["sloppy", "strict"])]
        rows.extend(dict(self.row, negative={"phase": phase, "type": "SyntaxError"})
                    for phase in ("parse", "resolution", "runtime"))
        self.assertEqual(list(select(rows)), [(self.row, "raw", None)])

    def test_unexpected_harness_requirements(self):
        for change in ({"flags": ["raw", "async"]}, {"includes": ["assert.js"]}):
            with self.assertRaises(ValueError):
                list(select([dict(self.row, **change)]))

    def test_only_normal_completions_pass(self):
        results = ["undefined", "false", "s:", ["unsupported", 5], ["invalid", 2], ["limit", 0]]
        counts = summarize([self.case] * len(results), results, 100)
        self.assertEqual((counts["passed"], counts["unsupported"], counts["failed"]), (3, 1, 2))
        self.assertEqual(counts["unrun"], 94)
        self.assertEqual(counts["unsupported_sources"], [["test/a.js", 5]])
        self.assertEqual(counts["failures"], [["test/a.js", "invalid", 2], ["test/a.js", "limit", 0]])

    def test_throw_frames(self):
        def frame(tag, payload=0):
            return RESPONSE.pack(tag, payload.to_bytes(8, "big"))

        self.assertEqual(decode(frame(16) + frame(24, 1) + b"\xd8\x00" + frame(3),
                                [b"throw undefined", b"throw '\\ud800'", b"true"], script=True),
                         [["throw", "undefined"], ["throw", "s:d800"], "true"])
        with self.assertRaises(ValueError):
            decode(frame(16), [b"undefined"])
        for bad in [frame(16, 1), frame(21), frame(22), frame(23), frame(24, 1), frame(25), frame(48)]:
            with self.subTest(response=bad), self.assertRaises(ValueError):
                decode(bad, [b"throw 1"], script=True)

    def test_positive_throw_fails(self):
        counts = summarize([self.case], [["throw", "undefined"]], 1)
        self.assertEqual((counts["passed"], counts["failed"]), (0, 1))
        self.assertEqual(counts["failures"], [["test/a.js", "throw", "undefined"]])

    def test_incomplete_samples(self):
        for cases, results, total in [([], [], 100), ([self.case], [], 100), ([self.case], ["1"], 0),
                                      ([("a", "module", None, "")], ["undefined"], 1),
                                      ([("a", "raw", "SyntaxError", "")], ["undefined"], 1)]:
            with self.assertRaises(ValueError):
                summarize(cases, results, total)


if __name__ == "__main__":
    unittest.main()
