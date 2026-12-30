"""Compare native block geometry with pinned Chromium CSS pixel bounds."""
import unittest

from . import DOCTYPE
from .boxes import boxes
from .reference import capture
from ..corpus import ROOT, UPSTREAM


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
        bounds = capture("boxes", inputs, root=ROOT, pin=UPSTREAM["chromium"])
        for source, expected in zip(inputs, bounds, strict=True):
            with self.subTest(source=source):
                self.assertEqual(boxes(source), expected)


if __name__ == "__main__":
    unittest.main()
