"""Compare style diagnostics to getComputedStyle on the pinned Chromium backend."""
import json
from subprocess import PIPE, run
import unittest

from styles import ROOT, styles
from corpus import UPSTREAM


def reference(inputs):
    result = run(["node", "tools/reference/styles.mjs"], cwd=ROOT,
                 input=json.dumps(inputs).encode(), stdout=PIPE, timeout=75, check=True)
    output = json.loads(result.stdout)
    pin = UPSTREAM["chromium"]
    if (output["backend"] != "chromium" or output["revision"] != "@" + pin["commit"]
            or output["version"].split("/")[1] != pin["version"]):
        raise ValueError("Chromium reference revision drift")
    return output["styles"]


class ComputedColors(unittest.TestCase):
    def compare(self, inputs):
        for source, expected in zip(inputs, reference(inputs), strict=True):
            with self.subTest(source=source[:160]):
                actual = styles(source)
                self.assertTrue(all(status == "ok" for *_, status in actual))
                self.assertEqual([list(record[:3]) for record in actual], expected)

    def test_documents(self):
        self.compare([
            "", "<html style='color:#abcdef'><title>x</title><p>one<p>two",
            "<body style='color:teal;background-color:#2345'><div style='color:initial'><em>",
            "<p style='color:RED !IMPORTANT;color:blue'><code style='background-color:currentColor'>",
            "<div style='background-color:currentColor; color:rebeccapurple'><p style='background-color:inherit'>",
            "<div style='color:#f003'><span style='color:unset; background-color:currentcolor'>",
            "<div style='color:transparent;background-color:#1230'>",
            "<div style='color:red/**/!/**/IMPORTANT;color:green!important'>",
            "<div style='color:red'><div style='color:blue'></div><span></span></div>",
            "<b style='color:red'><div style='color:blue'><span style='background-color:currentcolor'>x</span></b>y",
            "<p><b style='color:red'>bold<p>more",
            "<div style='color:blue'><table style='color:green'><span>x</span><tr><td>data</table></div>",
            "<svg style='color:blue'><lineargradient/><foreignObject><div style='color:lime'>",
            "<math style='color:fuchsia'><mi><mark style='color:inherit;background-color:transparent'>m",
            "<div style='color:red'></div><frameset><frame>",
            "<div style='color:&#35;abcdef' STYLE='color:teal'>",
        ])

    def test_legacy_rgb(self):
        self.compare([
            "<div style='color:rgb(255, 0, 0); background-color:rgba(0, 0, 255, .5)'>",
            "<div style='color:rGbA(-10, 500, 12.5); background-color:rgb(50%, 25%, 75%, 25%)'>",
            "<div style='color:rgb(100%, /*;)!*/0%, 20%)/**/! important; color:red'>",
            "<div style='color:rgba(1,2,3,0);background-color:currentcolor'>",
            "<!doctype html><style>div{background-color:rgba(500,500,500,0.5)}</style><div>",
        ])

    def test_alpha(self):
        self.compare(["".join(f"<div style='background-color:#abcdef{alpha:02x}'></div>"
                              for alpha in range(256))])


if __name__ == "__main__":
    unittest.main()
