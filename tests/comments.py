"""Compare comment data with pinned Blink on a document of adjacent comments."""
from itertools import product
import json
from subprocess import PIPE, run
import unittest

from html5lib import ROOT
from tokens import tokenize


class CommentComparison(unittest.TestCase):
    def test_blink(self):
        # No '>' inside the generated payloads. Each fixture closes independently.
        payloads = ["".join(chars) for chars in product("-<!x", repeat=5)]
        source = "".join(f"<!--{data}-->" for data in payloads)
        source += "<!--雪\r\n\0--!><!DOC><!misc></1><!--unfinished"
        encoded = source.encode()
        pin = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["chromium"]
        result = run(["node", "tools/reference/chromium.mjs"], cwd=ROOT, input=encoded,
                     stdout=PIPE, timeout=30, check=True)
        reference = json.loads(result.stdout)
        self.assertEqual(reference["revision"], "@" + pin["commit"])
        self.assertEqual(reference["backend"], "chromium")
        self.assertEqual(len(reference["comments"]), len(payloads) + 5)
        run(["omega", "build", "build.omg"], cwd=ROOT, input=b"", timeout=90, check=True)
        actual, _ = tokenize(encoded)
        self.assertEqual(len(actual), len(reference["comments"]))
        for index, (token, expected) in enumerate(zip(actual, reference["comments"])):
            with self.subTest(index=index):
                self.assertEqual(token, ["Comment", expected])


if __name__ == "__main__":
    unittest.main()
