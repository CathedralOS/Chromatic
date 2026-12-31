"""Native block geometry diagnostics, in 1/64 CSS pixel units."""
from subprocess import PIPE, run
import unittest

from ..corpus import ROOT
from . import DOCTYPE


def boxes(source, *, psi=False):
    command = ["omega", "run", "build.omg", "--"] if psi else [ROOT / "build/chromatic"]
    result = run([*command, "boxes"], cwd=ROOT, input=source.encode(), stdout=PIPE,
                 timeout=90 if psi else 10, check=True)
    if result.stdout == b"":
        return []
    if not result.stdout.endswith(b"\n"):
        raise ValueError("box diagnostic missing final LF")
    rows = []
    for line in result.stdout[:-1].decode().split("\n"):
        x, y, width, height, name = line.split(" ")
        rows.append([name, int(x), int(y), int(width), int(height)])
    return rows


class BlockTests(unittest.TestCase):
    def test_empty_body_margins(self):
        self.assertEqual(boxes("<!---->" + DOCTYPE + "<title>Hidden</title>"), [
            ["html", 0, 0, 51200, 512], ["body", 512, 512, 50176, 0],
        ])

    def test_empty_rule_has_no_box(self):
        self.assertEqual(boxes(DOCTYPE + "<style>div{}</style>"), [
            ["html", 0, 0, 51200, 512], ["body", 512, 512, 50176, 0],
        ])

    def test_metadata_links(self):
        for rel in ("help", "author", "match", "mismatch", "Canonical", " \tIcOn\n", "shortcut icon"):
            with self.subTest(rel=rel):
                self.assertEqual(boxes(DOCTYPE + f"<link rel='{rel}' href='test.html'><div>"),
                                 boxes(DOCTYPE + "<div>"))

    def test_inactive_links(self):
        for attributes in ("disabled", "disabled='DISABLED'", "type=text/css media=' Print '"):
            with self.subTest(attributes=attributes):
                self.assertEqual(boxes(DOCTYPE + f"<link rel=' StyleSheet ' href='/unused' {attributes}><div>"),
                                 boxes(DOCTYPE + "<div>"))

    def test_suppressed_boxes(self):
        self.assertEqual(boxes(DOCTYPE + "<html style='display:none'>"), [])
        self.assertEqual(boxes(DOCTYPE + "<body style='display:none'>"), [["html", 0, 0, 51200, 0]])
        self.assertEqual(boxes(DOCTYPE + "<style>main{display:none}</style>"
                               "<main>skipped<div style='display:block;height:70px'></div></main><footer>"),
                         boxes(DOCTYPE + "<footer>"))

    def test_nested(self):
        source = DOCTYPE + """
            <main style="width:120px">
              <div style="height:10.5px;width:inherit"></div>
              <section style="height:0.3px"></section>
            </main>
            <footer style="height:1.999px;width:0"></footer>"""
        expected = [
            ["html", 0, 0, 51200, 1842],
            ["body", 512, 512, 50176, 818],
            ["main", 512, 512, 7680, 691],
            ["div", 512, 512, 7680, 672],
            ["section", 512, 1184, 7680, 19],
            ["footer", 512, 1203, 0, 127],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)

    def test_fixed_height_limits_contribution(self):
        source = DOCTYPE + ("<div style='height:1px'><div style='height:100px'></div></div>"
                            "<div style='height:30px'></div>")
        self.assertEqual(boxes(source)[1:], [
            ["body", 512, 512, 50176, 1984],
            ["div", 512, 512, 50176, 64],
            ["div", 512, 512, 50176, 6400],
            ["div", 512, 576, 50176, 1920],
        ])

    def test_zero_height_with_overflow(self):
        source = DOCTYPE + "<div style=height:0><div style=height:5px>"
        self.assertEqual(boxes(source)[:2], [
            ["html", 0, 0, 51200, 1024], ["body", 512, 512, 50176, 0],
        ])

    def test_deep_subtree(self):
        source = DOCTYPE + "<div>" * 512 + "<div style=height:1px>"
        self.assertEqual(boxes(source)[2:], [["div", 512, 512, 50176, 64]] * 513)

    def test_padding_and_box_sizing(self):
        source = DOCTYPE + """
            <div style="width:100px;padding:10px 20px;box-sizing:border-box">
              <div style="height:15px"></div>
            </div>
            <div style="width:100px;height:40px;padding:2px 4px 6px 8px">
              <div style="height:10px"></div>
            </div>
            <div style="width:10px;height:10px;padding:12px 15px;box-sizing:border-box">
              <div style="height:5px"></div>
            </div>
            <div style="padding:4px 8px">
              <div style="padding:inherit;height:10px"></div>
            </div>"""
        expected = [
            ["html", 0, 0, 51200, 9536],
            ["body", 512, 512, 50176, 8512],
            ["div", 512, 512, 6400, 2240],
            ["div", 1792, 1152, 3840, 960],
            ["div", 512, 2752, 7168, 3072],
            ["div", 1024, 2880, 6400, 640],
            ["div", 512, 5824, 1920, 1536],
            ["div", 1472, 6592, 0, 320],
            ["div", 512, 7360, 50176, 1664],
            ["div", 1024, 7616, 49152, 1152],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        self.assertEqual(boxes(DOCTYPE + "<body style='padding:0 10px'>"), [
            ["html", 0, 0, 51200, 512], ["body", 512, 512, 50176, 0],
        ])
        self.assertEqual(boxes(DOCTYPE + "<body style='padding:5px 0'>"), [
            ["html", 0, 0, 51200, 1664], ["body", 512, 512, 50176, 640],
        ])
        self.assertEqual(boxes(DOCTYPE + "<html style='padding:10px'><body>"), [
            ["html", 0, 0, 51200, 1792], ["body", 1152, 1152, 48896, 0],
        ])
        self.assertEqual(boxes(DOCTYPE + "<div style='width:10px'><div style='padding:0 20px;height:5px'>"), [
            ["html", 0, 0, 51200, 1344], ["body", 512, 512, 50176, 320],
            ["div", 512, 512, 640, 320], ["div", 512, 512, 2560, 320],
        ])

    def test_borders(self):
        source = DOCTYPE + """
            <div style="width:100px;height:40px;border:5px solid red">
              <div style="height:10px"></div>
            </div>
            <div style="box-sizing:border-box;width:100px;height:40px;padding:4px 6px;border:3px solid blue">
              <div style="height:10px"></div>
            </div>
            <div style="border-top:thin solid red;border-right:medium solid red;border-bottom:thick solid red;border-left:solid red;height:10px"></div>
            <div style="border-top:0.01px solid red;border-right:0.5px solid red;border-bottom:1.5px solid red;border-left:2.999px solid red;height:10px"></div>
            <div style="border-width:10px;border-style:solid none hidden solid;height:10px"></div>"""
        expected = [
            ["html", 0, 0, 51200, 9856],
            ["body", 512, 512, 50176, 8832],
            ["div", 512, 512, 7040, 3200],
            ["div", 832, 832, 6400, 640],
            ["div", 512, 3712, 6400, 2560],
            ["div", 1088, 4160, 5248, 640],
            ["div", 512, 6272, 50176, 1024],
            ["div", 512, 7296, 50176, 768],
            ["div", 512, 8064, 50176, 1280],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        self.assertEqual(boxes(DOCTYPE + "<html style='border:5px solid red'><body><div style='height:12px'></div></body></html>"), [
            ["html", 0, 0, 51200, 2432],
            ["body", 832, 832, 49536, 768],
            ["div", 832, 832, 49536, 768],
        ])

    def test_margins_and_collapsing(self):
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              main { width: 200px; margin: 10px auto; padding-top: 5px }
              main > div { height: 20px; margin: 15px 0 }
              section { margin-top: 10px }
              section > div { height: 10px; margin-top: 25px; margin-bottom: 20px }
              footer { width: 100px; height: 10px; margin-left: auto; margin-top: 12px }
            </style>
            <main><div></div><div></div></main>
            <section><div></div></section>
            <footer></footer>"""
        expected = [
            ["html", 0, 0, 51200, 9600],
            ["body", 0, 640, 51200, 8960],
            ["main", 19200, 640, 12800, 4800],
            ["div", 19200, 1920, 12800, 1280],
            ["div", 19200, 4160, 12800, 1280],
            ["section", 0, 7040, 51200, 640],
            ["div", 0, 7040, 51200, 640],
            ["footer", 44800, 8960, 6400, 640],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Self-collapsing blocks between siblings and inside padded parents.
        self.assertEqual(boxes(DOCTYPE + "<body style='margin:0'>"
                               "<div style='height:10px;margin-bottom:15px'></div>"
                               "<div style='margin-top:30px;margin-bottom:20px'></div>"
                               "<div style='height:10px;margin-top:25px'></div></body>"), [
            ["html", 0, 0, 51200, 3200],
            ["body", 0, 0, 51200, 3200],
            ["div", 0, 0, 51200, 640],
            ["div", 0, 2560, 51200, 0],
            ["div", 0, 2560, 51200, 640],
        ])
        # Root html does not collapse margins with body; body UA 8px margin is inheritable.
        self.assertEqual(boxes(DOCTYPE + "<html style='margin:10px'><body><div style='margin:inherit;height:10px'></div></body></html>"), [
            ["html", 640, 640, 49920, 1664],
            ["body", 1152, 1152, 48896, 640],
            ["div", 1664, 1152, 47872, 640],
        ])

    def test_unsupported(self):
        for source in (DOCTYPE + "<div style='display:grid'>", DOCTYPE + "<style>head{display:block}</style>",
                       DOCTYPE + "<div style='font:20px/20px Ahem'>", DOCTYPE + "<div style='font:20px/20px Ahem'>ABC",
                       DOCTYPE + "<div style='background:url(x)'>", DOCTYPE + "<link rel='match stylesheet'>", DOCTYPE + "<link rel=preload>",
                       DOCTYPE + "<link rel='canonical preload'>", DOCTYPE + "<link rel='ICON stylesheet'>",
                       DOCTYPE + "<link rel='shortcut  icon'>", DOCTYPE + "<link rel=preconnect>",
                       DOCTYPE + "<link rel=stylesheet media='screen,print'>",
                       DOCTYPE + "<link rel=stylesheet disabled type=text/plain>",
                       DOCTYPE + "<link rel=stylesheet>", DOCTYPE + "<link>", "<div>", "<!doctype svg>", DOCTYPE + "visible text",
                       DOCTYPE + "<span>", DOCTYPE + "<div hidden>", DOCTYPE + "<style>@media print{div{}}</style>",
                       DOCTYPE + "<div style='margin:-1px'>", DOCTYPE + "<div style='margin:10%'>",
                       DOCTYPE + "<div style='margin:inherit 5px'>", DOCTYPE + "<div style='margin:1px 2px 3px 4px 5px'>",
                       DOCTYPE + "<div style='height:20%'>",
                       DOCTYPE + "<div style='padding:-1px'>", DOCTYPE + "<div style='padding:auto'>",
                       DOCTYPE + "<div style='padding:10%'>", DOCTYPE + "<div style='padding:inherit 5px'>",
                       DOCTYPE + "<div style='padding:1px 2px 3px 4px 5px'>",
                       DOCTYPE + "<div style='box-sizing:padding-box'>",
                       DOCTYPE + "<div style='border-style:dashed'>",
                       DOCTYPE + "<div style='border-width:-1px'>",
                       DOCTYPE + "<div style='border:1px 2px solid red'>",
                       DOCTYPE + "<div style='border-top:solid solid'>"):
            with self.subTest(source=source):
                result = run([ROOT / "build/chromatic", "boxes"], cwd=ROOT,
                             input=source.encode(), stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))


if __name__ == "__main__":
    unittest.main()
