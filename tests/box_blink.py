"""Compare native block geometry with pinned Chromium CSS pixel bounds."""
import json
from subprocess import PIPE, run
import unittest

from boxes import DOCTYPE, boxes
from corpus import ROOT, UPSTREAM


class BlockComparison(unittest.TestCase):
    def test_geometry(self):
        inputs = [DOCTYPE + html for html in [
            "", "<div></div>", "<body style='height:0'>",
            "<!--a--><title>Title</title><div style='height:0.5px'></div>",
            "<section style='width:3px;height:4.875px'>",
            "<body style='width:300px'><div><div style=height:4px></div></div>",
            "<main style='height:10px'><div style='height:20px'></div></main><footer style='height:15px'>",
            "<article style='width:15px'><aside style='width:45px;height:9px'>",
            "<div style='width:15px;height:0'><div style='height:5px'></div></div>",
            "<div style='width:34px;height:10.1px'><header style='width:inherit;height:inherit'>",
            "<nav style='height:17px!important;height:100px'></nav><main style='height:auto'>",
            "<body style='height:0.1px'><div style='height:10px'></div>",
            "<body style='height:initial;width:0'><div style='height:3px'>",
            "<div style='width:10px'><div style='height:2px'></div><div style='height:3px'></div></div>",
            "<body style='color:blue'><div style='background-color:currentcolor;height:3px'>",
            '<div style=height:0></div>',
            '<div style=height:0><div style=height:0>',
            '<div style=height:.001px>',
            '<div style=height:0><div style=height:0><div style=height:5px>',
            '<div style=height:0><div style=height:5px></div></div><div style=height:0>',
            '<body style=height:0><div>',
            '<body style=width:0><div style=height:0>',
            "".join(f"<div style='width:{n}px;height:{n}px'></div>"
                    for n in ("0", ".015624", ".015625", ".1", ".3", "1.999", "10.125", "25.875")),
        ]]
        result = run(["node", "tools/reference/boxes.mjs"], cwd=ROOT,
                     input=json.dumps(inputs).encode(), stdout=PIPE, timeout=75, check=True)
        output = json.loads(result.stdout)
        pin = UPSTREAM["chromium"]
        self.assertEqual(output["backend"], "chromium")
        self.assertEqual(output["version"].split("/")[1], pin["version"])
        self.assertEqual(output["revision"], "@" + pin["commit"])
        for source, expected in zip(inputs, output["boxes"], strict=True):
            with self.subTest(source=source):
                self.assertEqual(boxes(source), expected)


if __name__ == "__main__":
    unittest.main()
