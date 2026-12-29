"""Compare comment and processing instruction data with pinned Blink on a document of adjacent comments."""
from itertools import product
import json
from subprocess import PIPE, run
import unittest

from html5lib import ROOT
from tokens import tokenize


class BlinkComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run(["omega", "build", "build.omg"], cwd=ROOT, input=b"", timeout=90, check=True)

    def capture(self, encoded):
        pin = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["chromium"]
        result = run(["node", "tools/reference/chromium.mjs"], cwd=ROOT, input=encoded,
                     stdout=PIPE, timeout=30, check=True)
        reference = json.loads(result.stdout)
        self.assertEqual(reference["revision"], "@" + pin["commit"])
        self.assertEqual(reference["backend"], "chromium")
        self.assertEqual(reference["version"].split("/")[1], pin["version"])
        return reference

    def test_comments(self):
        # No '>' inside the generated payloads. Each fixture closes independently.
        payloads = ["".join(chars) for chars in product("-<!x", repeat=5)]
        source = "".join(f"<!--{data}-->" for data in payloads)
        source += "<!--雪\r\n\0--!><!DOC><!misc></1><!--unfinished"
        encoded = source.encode()
        reference = self.capture(encoded)
        self.assertEqual(len(reference["comments"]), len(payloads) + 5)
        actual, _ = tokenize(encoded)
        self.assertEqual(len(actual), len(reference["comments"]))
        for index, (token, expected) in enumerate(zip(actual, reference["comments"])):
            with self.subTest(index=index):
                self.assertEqual(token, ["Comment", expected])


    def test_doctype(self):
        source = """<!DocType HtMl PuBLiC 'Case & 雪' "a\r\nb">""".encode()
        reference = self.capture(source)
        actual, errors = tokenize(source)
        self.assertFalse(errors)
        self.assertEqual(len(actual), 1)
        kind, name, public, system, correct = actual[0]
        self.assertEqual((kind, correct), ("DOCTYPE", True))
        self.assertEqual(reference["doctype"], {
            "name": name, "publicId": public, "systemId": system,
        })

    def test_instructions(self):
        source = "<?pi><?Pi foo??><?_9-Z\r\n\t雪?&<z?><?xml?><?XML-stylesheet?><?x:y><?1?><?unfinished".encode()
        reference = self.capture(source)
        self.assertEqual(len(reference["instructions"]), 3)
        self.assertEqual(len(reference["comments"]), 4)
        expected = [["ProcessingInstruction", item["target"], item["data"]]
                    for item in reference["instructions"]]
        expected.extend(["Comment", data] for data in reference["comments"])
        self.assertEqual(tokenize(source)[0], expected)

    def test_instruction_null_boundary(self):
        # HTML 13.2.5.75 appends this code point to the token. Blink exposes
        # U+FFFD in the DOM. Keep the two observations distinct until tree building.
        source = b"<?a x\x00y>"
        reference = self.capture(source)
        self.assertEqual(reference["instructions"], [{"target": "a", "data": "x�y"}])
        self.assertEqual(tokenize(source), ([["ProcessingInstruction", "a", "x\x00y"]], []))


if __name__ == "__main__":
    unittest.main()
