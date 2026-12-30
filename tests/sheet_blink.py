"""Check each embedded stylesheet at style, layout and paint boundaries."""
import json
from subprocess import PIPE, run
import unittest

from PIL import ImageChops

from boxes import DOCTYPE, boxes
from paint_blink import decode, reference as screenshots
from style_blink import reference as colors
from styles import styles
from wpt import ROOT, UPSTREAM

CASES = [
    "<style>div{}</style>",
    "<style>body{background-color:teal}div{height:10px;background-color:gold}</style><div>",
    "<style>*{color:navy}.x{color:red}div{color:blue;height:12px;background-color:currentColor}</style><div class=x>",
    "<style>#a{width:3px;height:7px}.x.x{width:8px;background-color:tomato}</style><div id=a class=x>",
    "<style>div.x#y{color:purple}.x{color:red!important}div{background-color:currentColor;height:20px}</style><div id=y class=x style='color:lime'>",
    "<style>#a{color:red!important;height:10px}div{background-color:currentColor}</style><div id=a style='color:blue!important;height:15px'>",
    "<style>.a{color:navy}.a{color:olive}</style><main class=a><div style='height:17px;background-color:currentColor'>",
    "<style>#missing, .a, div{color:red} div.a{color:teal;height:4px;background-color:currentColor}</style><div class=a>",
    "<style>#b, .a{color:lime}div.a{color:blue;background-color:currentColor;height:5px}</style><div id=b class=a>",
    "<style>.x{width:1px;height:4px;color:red}</style><div class=x></div><style>.x{width:19px;background-color:currentColor;color:blue}</style>",
    "<style>/* } */ DIV/**/.A {height:7.5px; background-color: /* { */ teal}</style><div class='B A'></div><div class=a>",
    "<style>div{height:10px;color:navy}.x{color:initial;background-color:currentColor}</style><body style='color:teal'><div class=x>",
    "<style>main{width:88px;color:olive}footer,section{width:inherit;height:3px;background-color:currentColor}</style><main><section></section><footer>",
    "<style>#a{width:6px!important}.x{height:9px!important;background-color:navy}</style><div class=x id=a style='height:1px;width:11px'>",
    "<style>div{height:4px;background-color:red} .A{background-color:blue}</style><div class='AA A-B'></div><div class='A&#9;B'>",
    "<style>main{height:12px;color:#aabbcc}div{height:inherit;background-color:currentColor}</style><main><div>",
]


class Sheets(unittest.TestCase):
    def test_all_stages(self):
        inputs = [DOCTYPE + case for case in CASES]
        result = run(["node", "tools/reference/boxes.mjs"], cwd=ROOT, input=json.dumps(inputs).encode(),
                     stdout=PIPE, timeout=75, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["backend"], "chromium")
        self.assertEqual(data["revision"], "@" + UPSTREAM["chromium"]["commit"])
        self.assertEqual(data["version"].split("/")[1], UPSTREAM["chromium"]["version"])
        for html, expected, bounds, png in zip(inputs, colors(inputs), data["boxes"], screenshots(inputs), strict=True):
            with self.subTest(html=html):
                actual = styles(html)
                self.assertEqual([list(row[:3]) for row in actual], expected)
                self.assertTrue(all(row[3] == "ok" for row in actual))
                self.assertEqual(boxes(html), bounds)
                result = run([ROOT / "build/chromatic", "png"], input=html.encode(), stdout=PIPE,
                             cwd=ROOT, timeout=10, check=True)
                self.assertIsNone(ImageChops.difference(decode(png), decode(result.stdout)).getbbox())


if __name__ == "__main__":
    unittest.main()
