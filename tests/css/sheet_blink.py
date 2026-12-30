"""Check each embedded stylesheet at style, layout and paint boundaries."""
from subprocess import PIPE, run
import unittest

from PIL import ImageChops

from ..rendering import DOCTYPE
from ..rendering.boxes import boxes
from ..rendering.reference import capture, decode
from .style_blink import reference as colors
from .styles import styles
from ..corpus import INVENTORY, ROOT, UPSTREAM

CASES = [
    "<style>:is(.a,#missing){height:9px;background:red}div.a{height:3px;background:teal}</style><div class=a>",
    "<style>div{height:6px;background:navy}:where(#a){height:12px;background:lime}</style><div id=a>",
    "<style>div:not(#missing,.b){height:8px;background:olive}div.a{height:7px;background:red}</style>"
    "<div class=a></div><div class='a b'>",
    "<style>div:is(div){height:10px;background:teal}div{height:5px;background:purple}</style><div>",
    r"<style>div:\69 s(:where(#a),#missing){height:20px;background:red}.x{height:3px;background:teal}</style>"
    "<div id=a class=x>",
    "<style>div:is(.a, #missing):not(:where(.b)){height:4px;background:navy}div{height:8px;background:red}</style>"
    "<div class=a></div><div class='a b'>",
    "<style>:is(,div,){height:5px;background:red}:where(){background:navy!important}</style><div>",
    "<style>:is(#missing),.x{height:7px;background:lime}div.x{height:3px;background:teal}</style><div class=x>",
    r"""<style>[data\:key=\31 \ a]{height:13px;background:teal}</style><div data:key="1 a">""",
    r"""<style>[x\]y=a\,b]{color:red;height:6px;background:currentColor}div{color:green}</style><div x]y="a,b">""",
    r"""<style>[a\|b=x\=y]{height:8px;background:red}[\74 ype=a\62 c]{background:lime}</style><div a|b=x=y type=ABC>""",
    r"""<style>[a\+b=\}]{height:9px;background:navy}[\31 st=a\]b]{width:20px}</style><div a+b="}" 1st="a]b">""",
    r"""<style>[x='\61']{height:12px;background:red}#a\{b.x\}y{background:lime}</style><div x=a id="a{b" class="x}y">""",
    r"""<style>[title='a\'},@/*']{height:9px;background:purple}.b\,c{height:5px;background:teal}</style><div title="a'},@/*"></div><div class="b,c">""",
    "<style>[title='},@/*{']{height:12px;background:lime}div{color:red}</style><div title='},@/*{'>",
    '<style>[data-x=""]{height:6px;background:red}[id*="A B" i]{background:navy}</style><div data-x id="a b">',
    "<style>[id|=a][class~=Y i]{height:18px;background:teal}.x{background:red}</style><div id=a-b class='x y'>",
    "<style>[id^=ab][id$=ef][id*=CD i]{height:9px;background:lime}</style><div id=abcdef></div><div id=abef>",
    "<style>div[DATA-x=one i]{height:11px;background:blue}.a{background:red}</style><div class=a data-x=ONE>",
    "<style>[type=FOO]{height:20px;background:lime}[id=x]{display:none}</style><div id=X type=foo>",
    "<style>[DATA-x]{height:12px;background:red}.a{background:teal}</style><div class=a data-x></div><div class=a>",
    "<style>div[ /**/id ]{height:6px;background:blue}.a{background:red}</style><div id='' class=a>",
    "<style>[class][data-x]{background:lime;height:7px}div.a{background:teal}</style><div class=a data-x=''>",
    "<style>html{display:none;background:red}</style><body style='background:blue'>",
    "<style>body{display:none;background:red}</style><div style='background:teal;height:10px'>",
    "<style>html{background:lime}body{display:none;background:navy}</style>",
    "<style>div{height:15px;background:orange}.off{display:none}</style><div class=off></div><div>",
    "<style>#x{display:none}.x{display:block!important;background:blue;height:20px}</style><div class=x id=x>",
    "<style>.x{display:none!important}</style><main class=x style='display:block'>hidden</main><footer>",
    "<style>main{display:none}div{display:block;height:10px;background:teal}</style><main><div></div></main>",
    "<style>body{background:red!important;background-color:lime}</style><div>",
    "<style>body{background:navy}div{color:teal;background:currentColor;height:3px}</style><div>",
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
    def test_inventory(self):
        expected = next(unit["baseline"] for unit in INVENTORY["units"] if unit["id"] == "compare.embedded")
        self.assertEqual(expected, {"documents": len(CASES), "pixels": len(CASES) * 800 * 600,
                                    "passed": len(CASES), "failed": 0, "unrun": 0})

    def test_all_stages(self):
        inputs = [DOCTYPE + case for case in CASES]
        geometry = capture("boxes", inputs, root=ROOT, pin=UPSTREAM["chromium"])
        screenshots = capture("pixels", inputs, root=ROOT, pin=UPSTREAM["chromium"])
        for html, expected, bounds, png in zip(inputs, colors(inputs), geometry, screenshots, strict=True):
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
