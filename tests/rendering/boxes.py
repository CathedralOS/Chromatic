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

    def test_relative_and_viewport_units(self):
        source = DOCTYPE + """
            <style>
              html { height: 100% }
              body { margin: 0; height: 50% }
              main { width: 50%; height: 50%; margin: 5% auto; padding: 2vw; box-sizing: border-box; border: 4px solid red }
              main > div { width: 50%; height: 50% }
              section { width: 33.33%; height: 10vh; padding: 5% }
              section > div { padding: inherit; height: 50% }
              section > div > div { height: 20px }
            </style>
            <main><div></div></main>
            <section><div><div></div></div></section>"""
        # Viewport is 800x600 (51200x38400).
        # html: 800x600; body: 800x300, y=40 (main 5% of 800px = 40px top margin collapses with body).
        # main: x=200, y=40, w=400 (border-box), h=150 (50% of 300), content_w=400-32-8=360, content_h=150-32-8=110.
        # main>div: x=220, y=60, w=180 (50% of 360), h=55 (50% of 110).
        # section: x=0, y=230 (40+150+40), w=floor(33.33%*800)=266.625 (17064) + 2*40px (5% of 800) = 346.625 (22184),
        #          h=60 (10vh) + 80 (padding) = 140 (8960), content_w=17064, content_h=3840.
        # section>div: x=40 (2560), y=270 (17280), padding=5% of 17064=853 subpx, w=17064,
        #              h=50% of 3840 (1920) + 2*853 (1706) = 3626.
        # section>div>div: x=2560+853=3413, y=17280+853=18133, w=17064-1706=15358, h=1280.
        expected = [
            ["html", 0, 0, 51200, 38400],
            ["body", 0, 2560, 51200, 19200],
            ["main", 12800, 2560, 25600, 9600],
            ["div", 14080, 3840, 11520, 3520],
            ["section", 0, 14720, 22184, 8960],
            ["div", 2560, 17280, 17064, 3626],
            ["div", 3413, 18133, 15358, 1280],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Percentage height inside an auto-height parent behaves as auto, including bottom margin collapsing.
        self.assertEqual(boxes(DOCTYPE + "<body style='margin:0'>"
                               "<div style='height:50%'><div style='height:20px;margin-bottom:30px'></div></div>"
                               "<div style='height:10px;margin-top:10px'></div></body>"), [
            ["html", 0, 0, 51200, 3840],
            ["body", 0, 0, 51200, 3840],
            ["div", 0, 0, 51200, 1280],
            ["div", 0, 0, 51200, 1280],
            ["div", 0, 3200, 51200, 640],
        ])

    def test_min_max_sizing(self):
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              main { max-width: 400px; min-height: 50px; margin: 10px auto }
              main > div { height: 20px; margin-bottom: 30px }
              section { width: 200px; min-width: 300px; max-width: 250px; max-height: 15px; margin-top: 10px }
              section > div { height: 20px; margin-bottom: 30px }
              footer { height: 10px; margin-top: 10px }
            </style>
            <main><div></div></main>
            <section><div></div></section>
            <footer></footer>"""
        # main: max-width 400px centered at x=200 (12800), y=10 (640), min-height 50px (3200) prevents bottom margin collapse.
        # section: min-width 300px beats max-width 250px -> w=300 (19200), y=10+50+10=70 (4480), max-height 15px (960) clamps auto 20px and prevents bottom margin collapse.
        # footer: y=70+15+10=95 (6080), h=10 (640). html/body: body y=10, h=95; html h=105 (6720).
        expected = [
            ["html", 0, 0, 51200, 6720],
            ["body", 0, 640, 51200, 6080],
            ["main", 12800, 640, 25600, 3200],
            ["div", 12800, 640, 25600, 1280],
            ["section", 0, 4480, 19200, 960],
            ["div", 0, 4480, 19200, 1280],
            ["footer", 0, 6080, 51200, 640],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Nonzero min-height prevents empty block self-collapsing; min-height: 0 allows it.
        self.assertEqual(boxes(DOCTYPE + "<body style='margin:0'>"
                               "<div style='height:10px;margin-bottom:15px'></div>"
                               "<div style='min-height:50px;margin-top:20px;margin-bottom:25px'></div>"
                               "<div style='height:10px;margin-top:10px'></div></body>"), [
            ["html", 0, 0, 51200, 7360],
            ["body", 0, 0, 51200, 7360],
            ["div", 0, 0, 51200, 640],
            ["div", 0, 1920, 51200, 3200],
            ["div", 0, 6720, 51200, 640],
        ])
        # Clamped definite parent height propagates to child percentage height.
        self.assertEqual(boxes(DOCTYPE + "<body style='margin:0'>"
                               "<div style='height:200px;max-height:100px'><div style='height:50%'></div></div></body>"), [
            ["html", 0, 0, 51200, 6400],
            ["body", 0, 0, 51200, 6400],
            ["div", 0, 0, 51200, 6400],
            ["div", 0, 0, 51200, 3200],
        ])

    def test_flexbox_row_and_alignment(self):
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              #r1 { display: flex; width: 100px; gap: 10px }
              #r1 > div { flex: 1; height: 20px }
              #r2 { display: flex; width: 150px }
              #r2a { flex: 0 1 100px; padding: 10px; border: 5px solid red; box-sizing: border-box; height: 30px }
              #r2b { flex: 0 2 100px; height: 30px }
              #r3 { display: flex; flex-direction: row-reverse; width: 200px; height: 60px; align-items: center }
              #r3a { width: 40px; align-self: stretch }
              #r3b { width: 50px; height: 20px; margin-left: auto }
              #r3c { width: 30px; height: 30px; align-self: flex-end }
            </style>
            <div id=r1><div></div><div></div><div></div></div>
            <div id=r2><div id=r2a></div><div id=r2b></div></div>
            <div id=r3><div id=r3a></div><div id=r3b></div><div id=r3c></div></div>"""
        expected = [
            ["html", 0, 0, 51200, 7040],
            ["body", 0, 0, 51200, 7040],
            ["div", 0, 0, 6400, 1280],
            ["div", 0, 0, 1706, 1280],
            ["div", 2346, 0, 1707, 1280],
            ["div", 4693, 0, 1707, 1280],
            ["div", 0, 1280, 9600, 1920],
            ["div", 0, 1280, 5570, 1920],
            ["div", 5570, 1280, 4030, 1920],
            ["div", 0, 3200, 12800, 3840],
            ["div", 10240, 3200, 2560, 3840],
            ["div", 7040, 4480, 3200, 1280],
            ["div", 0, 5120, 1920, 1920],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Verify all six justify-content distribution modes.
        self.assertEqual(boxes(DOCTYPE + "<style>body{margin:0}.c{display:flex;width:200px;height:10px}"
                               ".c>div{width:40px;height:10px}#a{justify-content:space-between}"
                               "#b{justify-content:space-around}#c{justify-content:space-evenly}</style>"
                               "<div id=a class=c><div></div><div></div><div></div></div>"
                               "<div id=b class=c><div></div><div></div><div></div></div>"
                               "<div id=c class=c><div></div><div></div><div></div></div>")[2:], [
            ["div", 0, 0, 12800, 640],
            ["div", 0, 0, 2560, 640],
            ["div", 5120, 0, 2560, 640],
            ["div", 10240, 0, 2560, 640],
            ["div", 0, 640, 12800, 640],
            ["div", 853, 640, 2560, 640],
            ["div", 5120, 640, 2560, 640],
            ["div", 9386, 640, 2560, 640],
            ["div", 0, 1280, 12800, 640],
            ["div", 1280, 1280, 2560, 640],
            ["div", 5120, 1280, 2560, 640],
            ["div", 8960, 1280, 2560, 640],
        ])

    def test_flexbox_column_and_nested_shell(self):
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              #shell { display: flex; flex-direction: column; width: 400px; height: 300px; row-gap: 10px }
              #hdr { height: 40px }
              #mid { display: flex; flex: 1; column-gap: 20px }
              #side { width: 100px; padding: 10px; box-sizing: border-box }
              #nav { width: 80px; height: 50px }
              #main { flex: 1 }
              #ftr { height: 30px }
              #empty { display: flex; margin-top: 20px; margin-bottom: 30px }
              #after { height: 10px; margin-top: 10px }
            </style>
            <div id=shell>
              <div id=hdr></div>
              <div id=mid><div id=side><div id=nav></div></div><div id=main></div></div>
              <div id=ftr></div>
            </div>
            <div id=empty></div>
            <div id=after></div>"""
        expected = [
            ["html", 0, 0, 51200, 23040],
            ["body", 0, 0, 51200, 23040],
            ["div", 0, 0, 25600, 19200],
            ["div", 0, 0, 25600, 2560],
            ["div", 0, 3200, 25600, 13440],
            ["div", 0, 3200, 6400, 13440],
            ["div", 640, 3840, 5120, 3200],
            ["div", 7680, 3200, 17920, 13440],
            ["div", 0, 17280, 25600, 1920],
            ["div", 0, 20480, 51200, 0],
            ["div", 0, 22400, 51200, 640],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)

    def test_overflow_bfc_and_propagation(self):
        # overflow: hidden establishes a BFC (contains child margins and stops empty self-collapse);
        # overflow: clip does not establish a BFC; overflow: hidden clip establishes a BFC.
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              #h { overflow: hidden }
              #h > div { margin-top: 20px; height: 10px }
              #c { overflow: clip }
              #c > div { margin-top: 20px; height: 10px }
              #eh { margin-top: 30px; margin-bottom: 10px; overflow: hidden }
              #after_eh { height: 10px }
              #ec { margin-top: 30px; margin-bottom: 10px; overflow: clip }
              #after_ec { height: 10px }
              #hc { overflow: hidden clip }
              #hc > div { margin-top: 15px; height: 10px }
            </style>
            <div id=h><div></div></div>
            <div id=c><div></div></div>
            <div id=eh></div><div id=after_eh></div>
            <div id=ec></div><div id=after_ec></div>
            <div id=hc><div></div></div>"""
        expected = [
            ["html", 0, 0, 51200, 11200],
            ["body", 0, 0, 51200, 11200],
            ["div", 0, 0, 51200, 1920],
            ["div", 0, 1280, 51200, 640],
            ["div", 0, 3200, 51200, 640],
            ["div", 0, 3200, 51200, 640],
            ["div", 0, 5760, 51200, 0],
            ["div", 0, 6400, 51200, 640],
            ["div", 0, 8960, 51200, 0],
            ["div", 0, 8960, 51200, 640],
            ["div", 0, 9600, 51200, 1600],
            ["div", 0, 10560, 51200, 640],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Body overflow propagates to viewport when html is visible (so body does NOT establish a BFC),
        # but establishes a BFC on body when html has non-visible overflow.
        self.assertEqual(boxes(DOCTYPE + "<style>html{margin:0}body{margin:0;overflow:hidden}</style>"
                               "<div style='margin-top:20px;height:10px'></div>"), [
            ["html", 0, 0, 51200, 1920],
            ["body", 0, 1280, 51200, 640],
            ["div", 0, 1280, 51200, 640],
        ])
        self.assertEqual(boxes(DOCTYPE + "<style>html{margin:0;overflow:hidden}body{margin:0;overflow:hidden}</style>"
                               "<div style='margin-top:20px;height:10px'></div>"), [
            ["html", 0, 0, 51200, 1920],
            ["body", 0, 0, 51200, 1920],
            ["div", 0, 1280, 51200, 640],
        ])

    def test_positioning_relative_absolute_fixed(self):
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              #rel_wrap { position: relative; left: 10px; top: 5px; width: 100px; height: 40px }
              #rel_child { width: 20px; height: 10px }
              #after_rel { height: 20px }
              #cb { position: relative; width: 200px; padding: 10px; border: 5px solid black }
              #flow { height: 60px }
              #abs_inset { position: absolute; inset: 10px 20px }
              #abs_center { position: absolute; inset: 0; width: 40px; height: 20px; margin: auto }
              #abs_pct_auto_cb { position: absolute; top: 25%; left: 0; width: 50%; height: 50% }
              #fix { position: fixed; right: 10px; bottom: 20px; width: 50px; height: 30px }
              #flex_cb { display: flex; position: relative; width: 200px; height: 80px; justify-content: center; align-items: flex-end }
              #flex_abs { position: absolute; width: 40px; height: 20px }
            </style>
            <div id=rel_wrap><div id=rel_child></div></div>
            <div id=after_rel></div>
            <div id=cb>
              <div id=flow></div>
              <div id=abs_inset></div>
              <div id=abs_center></div>
              <div id=abs_pct_auto_cb></div>
              <div id=fix></div>
            </div>
            <div id=flex_cb><div id=flex_abs></div></div>"""
        # #rel_wrap: border-box shifted by (+10, +5) -> (640, 320, 6400, 2560); child shifted too -> (640, 320, 1280, 640)
        # #after_rel: unaffected by #rel_wrap's relative shift -> y = 40px (2560)
        # #cb: border-box at y=60px (3840), width=230px (14720), height=90px (5760); padding-box at (5, 65) size 220x80
        # #abs_inset: inset 10px 20px inside 220x80 padding-box -> (25, 75, 180, 60) -> (1600, 4800, 11520, 3840)
        # #abs_center: centered 40x20 inside 220x80 padding-box -> (95, 95, 40, 20) -> (6080, 6080, 2560, 1280)
        # #abs_pct_auto_cb: 25% of 80 = 20 -> y=85; 50% of 220=110, 50% of 80=40 -> (5, 85, 110, 40) -> (320, 5440, 7040, 2560)
        # #fix: viewport 800x600, right 10, bottom 20, 50x30 -> (740, 550, 50, 30) -> (47360, 35200, 3200, 1920)
        # #flex_cb: y = 60 + 90 = 150px (9600), 200x80; #flex_abs static pos centered horiz (80px), flex-end vert (60px) -> (80, 210, 40, 20)
        expected = [
            ["html", 0, 0, 51200, 14720],
            ["body", 0, 0, 51200, 14720],
            ["div", 640, 320, 6400, 2560],
            ["div", 640, 320, 1280, 640],
            ["div", 0, 2560, 51200, 1280],
            ["div", 0, 3840, 14720, 5760],
            ["div", 960, 4800, 12800, 3840],
            ["div", 1600, 4800, 11520, 3840],
            ["div", 6080, 6080, 2560, 1280],
            ["div", 320, 5440, 7040, 2560],
            ["div", 47360, 35200, 3200, 1920],
            ["div", 0, 9600, 12800, 5120],
            ["div", 5120, 13440, 2560, 1280],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)

    def test_unsupported(self):
        for source in (DOCTYPE + "<div style='display:inline-grid'>", DOCTYPE + "<style>head{display:block}</style>",
                       DOCTYPE + "<div style='font:20px/20px Ahem'>", DOCTYPE + "<div style='font:20px/20px Ahem'>ABC",
                       DOCTYPE + "<div style='background:url(x)'>", DOCTYPE + "<link rel='match stylesheet'>", DOCTYPE + "<link rel=preload>",
                       DOCTYPE + "<link rel='canonical preload'>", DOCTYPE + "<link rel='ICON stylesheet'>",
                       DOCTYPE + "<link rel='shortcut  icon'>", DOCTYPE + "<link rel=preconnect>",
                       DOCTYPE + "<link rel=stylesheet media='screen,print'>",
                       DOCTYPE + "<link rel=stylesheet disabled type=text/plain>",
                       DOCTYPE + "<link rel=stylesheet>", DOCTYPE + "<link>", "<div>", "<!doctype svg>", DOCTYPE + "visible text",
                       DOCTYPE + "<span>", DOCTYPE + "<div hidden>",
                       DOCTYPE + "<style>@keyframes k{}</style>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:repeat(auto-fill,1fr)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-areas:\"a a\" \"a b\"'>",
                       DOCTYPE + "<div style='display:grid;grid-template-areas:\"a b\"'><div style='grid-area:missing'></div></div>",
                       DOCTYPE + "<style>@media (prefers-color-scheme:dark){div{}}</style>",
                       DOCTYPE + "<div style='aspect-ratio:-1'>",
                       DOCTYPE + "<div style='aspect-ratio:16px / 9px'>",
                       DOCTYPE + "<div style='aspect-ratio:auto auto'>",
                       DOCTYPE + "<div style='margin:-1px'>", DOCTYPE + "<div style='margin:10ch'>",
                       DOCTYPE + "<div style='margin:inherit 5px'>", DOCTYPE + "<div style='margin:1px 2px 3px 4px 5px'>",
                       DOCTYPE + "<div style='height:20ex'>", DOCTYPE + "<div style='width:5000%'>",
                       DOCTYPE + "<div style='width:-5vw'>", DOCTYPE + "<div style='height:calc(10px+5px)'>",
                       DOCTYPE + "<div style='width:calc(10px * 2px)'>", DOCTYPE + "<div style='width:calc(10px / 0)'>",
                       DOCTYPE + "<div style='width:calc(42)'>", DOCTYPE + "<div style='width:calc(10px + 1ch)'>",
                       DOCTYPE + "<div style='margin:calc(5px - 20px)'>",
                       DOCTYPE + "<div style='font-size:20px;margin:calc(10px - 1em)'>",
                       DOCTYPE + "<div style='font-size:-4px'>",
                       DOCTYPE + "<div style='font-size:10vw'>",
                       DOCTYPE + "<div style='visibility:collapse'>",
                       DOCTYPE + "<div style='border:calc(10% + 2px) solid red'>",
                       DOCTYPE + "<div style='max-width:auto'>", DOCTYPE + "<div style='min-height:none'>",
                       DOCTYPE + "<div style='min-width:-1px'>", DOCTYPE + "<div style='max-height:-1px'>",
                       DOCTYPE + "<div style='padding:-1px'>", DOCTYPE + "<div style='padding:auto'>",
                       DOCTYPE + "<div style='padding:10lh'>", DOCTYPE + "<div style='padding:inherit 5px'>",
                       DOCTYPE + "<div style='padding:1px 2px 3px 4px 5px'>",
                       DOCTYPE + "<div style='box-sizing:padding-box'>",
                       DOCTYPE + "<div style='border-style:wavy'>",
                       DOCTYPE + "<div style='border-width:-1px'>",
                       DOCTYPE + "<div style='border-width:10%'>",
                       DOCTYPE + "<div style='border:1px 2px solid red'>",
                       DOCTYPE + "<div style='border-top:solid solid'>",
                       DOCTYPE + "<div style='overflow:scroll'>",
                       DOCTYPE + "<div style='overflow:auto'>",
                       DOCTYPE + "<div style='overflow:hidden visible'>",
                       DOCTYPE + "<div style='overflow:visible hidden'>",
                       DOCTYPE + "<div style='overflow-x:hidden'>",
                       DOCTYPE + "<div style='overflow-y:hidden'>",
                       DOCTYPE + "<div style='overflow:inherit clip'>",
                       DOCTYPE + "<div style='display:flex;flex-wrap:sideways'>",
                       DOCTYPE + "<div style='display:flex;flex-flow:row column'>",
                       DOCTYPE + "<div style='display:flex;flex-flow:wrap wrap'>",
                       DOCTYPE + "<div style='display:flex;align-content:baseline'>",
                       DOCTYPE + "<div style='display:flex;align-items:baseline'>",
                       DOCTYPE + "<div style='order:1.5'>",
                       DOCTYPE + "<div style='order:auto'>",
                       DOCTYPE + "<div style='display:flex;flex-direction:sideways'>",
                       DOCTYPE + "<div style='display:flex;gap:-5px'>",
                       DOCTYPE + "<div style='flex-grow:-1'>",
                       DOCTYPE + "<div style='flex-shrink:-1'>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;width:100px;justify-content:center'><div style='flex:0 0 80px;height:20px'></div><div style='flex:0 0 50px;height:20px'></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;width:100px;justify-content:space-around'><div style='flex:0 0 80px;height:20px'></div><div style='flex:0 0 50px;height:20px'></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;width:100px;flex-direction:row-reverse'><div style='flex:0 0 80px;height:20px'></div><div style='flex:0 0 50px;height:20px'></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;width:200px;height:50px;align-items:center'><div style='width:50px;height:80px'></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;flex-wrap:wrap-reverse;width:100px;height:50px'><div style='width:80px;height:40px'></div><div style='width:80px;height:40px'></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;flex-wrap:wrap;align-content:flex-end;width:100px;height:50px'><div style='width:80px;height:40px'></div><div style='width:80px;height:40px'></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;flex-direction:column;flex-wrap:wrap;width:200px;height:80px'><div style='width:50px'><div style='height:30px'></div></div></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;flex-direction:column;width:200px;align-items:flex-start'><div><div style='height:20px'></div></div></div></body>",
                       DOCTYPE + "<div style='position:center'>",
                       DOCTYPE + "<div style='top:-5px'>",
                       DOCTYPE + "<div style='inset:1px 2px 3px 4px 5px'>",
                       DOCTYPE + "<div style='z-index:1.5'>",
                       DOCTYPE + "<div style='opacity:50px'>",
                       DOCTYPE + "<div style='opacity:auto'>",
                       DOCTYPE + "<body style='margin:0'><div style='position:relative;right:20px;width:40px;height:20px'></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='position:absolute;top:0;left:0'><div style='width:20px;height:20px'></div></div></body>"):
            with self.subTest(source=source):
                result = run([ROOT / "build/chromatic", "boxes"], cwd=ROOT,
                             input=source.encode(), stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_flexbox_multiline_and_order(self):
        source = DOCTYPE + """
            <style>
              body { margin: 0 }
              #w1 { display: flex; flex-wrap: wrap; width: 200px; height: 120px }
              #w1 > div { width: 80px; height: 30px }
              #w2 { display: flex; flex-flow: row wrap-reverse; align-content: flex-start; align-items: flex-start; width: 200px; height: 120px }
              #w2a { width: 80px; height: 20px }
              #w2b { width: 80px; height: 40px }
              #w2c { width: 80px; height: 30px }
              #w3 { display: flex; flex-flow: column wrap; width: 200px; height: 80px; row-gap: 10px; column-gap: 15px }
              #w3 > div { width: 80px; height: 30px }
              #w4 { display: flex; flex-wrap: wrap; width: 120px }
              #w4a { order: 3; width: 60px; height: 20px }
              #w4b { order: 1; width: 60px; height: 30px }
              #w4c { order: 2; width: 60px; height: 25px }
            </style>
            <div id=w1><div></div><div></div><div></div></div>
            <div id=w2><div id=w2a></div><div id=w2b></div><div id=w2c></div></div>
            <div id=w3><div></div><div></div><div></div></div>
            <div id=w4><div id=w4a></div><div id=w4b></div><div id=w4c></div></div>
        """
        # Total body height = 120 + 120 + 80 + 50 = 370px = 23680.
        expected = [
            ["html", 0, 0, 51200, 23680],
            ["body", 0, 0, 51200, 23680],
            ["div", 0, 0, 12800, 7680],
            ["div", 0, 0, 5120, 1920],
            ["div", 5120, 0, 5120, 1920],
            ["div", 0, 3840, 5120, 1920],
            ["div", 0, 7680, 12800, 7680],
            ["div", 0, 14080, 5120, 1280],
            ["div", 5120, 12800, 5120, 2560],
            ["div", 0, 10880, 5120, 1920],
            ["div", 0, 15360, 12800, 5120],
            ["div", 0, 15360, 5120, 1920],
            ["div", 0, 17920, 5120, 1920],
            ["div", 6880, 15360, 5120, 1920],
            ["div", 0, 20480, 7680, 3200],
            ["div", 0, 22400, 3840, 1280],
            ["div", 0, 20480, 3840, 1920],
            ["div", 3840, 20480, 3840, 1600],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Verify all 6 non-stretch align-content distribution modes.
        ac_doc = DOCTYPE + (
            "<style>body{margin:0}.c{display:flex;flex-wrap:wrap;width:200px;height:120px}"
            ".c>div{width:80px;height:30px}"
            "#s{align-content:flex-start}#e{align-content:flex-end}#m{align-content:center}"
            "#b{align-content:space-between}#a{align-content:space-around}#v{align-content:space-evenly}"
            "</style>"
            "<div id=s class=c><div></div><div></div><div></div></div>"
            "<div id=e class=c><div></div><div></div><div></div></div>"
            "<div id=m class=c><div></div><div></div><div></div></div>"
            "<div id=b class=c><div></div><div></div><div></div></div>"
            "<div id=a class=c><div></div><div></div><div></div></div>"
            "<div id=v class=c><div></div><div></div><div></div></div>"
        )
        rows = boxes(ac_doc)[2:]
        # Line-0 and line-1 top offsets relative to each 120px (7680) container:
        # start: 0, 1920; end: 3840, 5760; center: 1920, 3840;
        # between: 0, 5760; around: 960, 4800; evenly: 1280, 4480.
        expected_rel = [(0, 1920), (3840, 5760), (1920, 3840), (0, 5760), (960, 4800), (1280, 4480)]
        for i, (y0, y1) in enumerate(expected_rel):
            base = rows[i * 4][2]
            self.assertEqual((rows[i * 4 + 1][2] - base, rows[i * 4 + 3][2] - base), (y0, y1))

    def test_calc_vmin_vmax_and_physical_units(self):
        source = DOCTYPE + """
            <style>
              html, body { margin: 0; padding: 0; }
              :root { --unit: 20px; }
              #hdr { width: calc(100% - 2in); height: calc(1in - 16px); margin: calc(10px + 6px) auto 0; border: calc(3pt) solid #0f172a; box-sizing: border-box; }
              #row { display: flex; width: calc(80vw - 40px); margin: 20px auto 0; gap: calc(1pc + 4px); }
              .card { flex: 1 0 calc(25% - var(--unit)); height: calc(10vh + 1in); border: calc(1px + 1px) solid #475569; box-sizing: border-box; padding: calc(12pt - 4px); }
              .bar { width: calc(100% - 10px); height: calc(2.54cm / 4); }
              #badge { position: absolute; left: calc(50% - 1in); top: calc(50vh + 20px); width: calc(2in); height: calc(25.4mm); }
              @media (min-width: calc(400px + 200px)) {
                #mq { position: fixed; right: calc(5vmax - 16px); bottom: calc(5vmin - 6px); width: calc(101.6q); height: calc(48pt); }
              }
            </style>
            <div id=hdr></div>
            <div id=row><div class=card><div class=bar></div></div><div class=card><div class=bar></div></div><div class=card><div class=bar></div></div></div>
            <div id=badge></div><div id=mq></div>"""
        expected = [
            ["html", 0, 0, 51200, 17408],
            ["body", 0, 1024, 51200, 16384],
            ["div", 6144, 1024, 38912, 5120],
            ["div", 6400, 7424, 38400, 9984],
            ["div", 6400, 7424, 11946, 9984],
            ["div", 7296, 8320, 9514, 1536],
            ["div", 19626, 7424, 11947, 9984],
            ["div", 20522, 8320, 9515, 1536],
            ["div", 32853, 7424, 11947, 9984],
            ["div", 33749, 8320, 9515, 1536],
            ["div", 19456, 20480, 12288, 6144],
            ["div", 43520, 32768, 6144, 4096],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi), expected)
        # Percentage-bearing calc() height inside an auto-height parent resolves to auto (0),
        # while a viewport-only calc() height remains definite.
        indef = DOCTYPE + (
            "<style>body{margin:0}#p{width:400px}"
            "#c{width:100px;height:calc(50% + 20px)}"
            "#d{width:100px;height:calc(10vh + 20px)}</style>"
            "<div id=p><div id=c></div><div id=d></div></div>"
        )
        self.assertEqual(boxes(indef)[2:], [
            ["div", 0, 0, 25600, 5120],
            ["div", 0, 0, 6400, 0],
            ["div", 0, 0, 6400, 5120],
        ])

    def test_font_size_em_rem_and_visibility(self):
        source = DOCTYPE + """
            <style>
              * { margin: 0; padding: 0; }
              html { font-size: 1.5rem; }
              body { font-size: 150%; }
              #row1 { display: flex; gap: 0.5rem; padding: 0.5rem; }
              #a { width: 2em; height: 2rem; padding: 0.25em 0.5rem; border: 0.25em solid #cc2222; }
              #b { font-size: 20px; width: calc(2em + 1rem + 10px); height: calc(10px - 1em); }
              #c { font-size: calc(1em + 4px); width: 2em; height: 2rem; }
              #d { font-size: xx-large; width: 2em; height: 1.5em; }
              #vis_parent { visibility: hidden; width: 8rem; height: 4rem; margin: 0.5rem; border: 4px solid #000; }
              #vis_child { visibility: visible; width: 5rem; height: 2rem; margin: 0.5rem; }
              #var_box { --unit: 1.25rem; font-size: var(--unit); width: calc(3em + 1rem); height: 1.5em; margin: 0.5rem; }
            </style>
            <div id=row1><div id=a></div><div id=b></div><div id=c></div><div id=d></div></div>
            <div id=vis_parent><div id=vis_child></div></div>
            <div id=var_box></div>"""
        # Expected border-box coordinates in 1/64 CSS px (exact match to Chrome 158):
        # html=24px (1.5*16), body=36px (150%*24)
        # row1=(0,0,800,108), a=(12,12,114,84), b=(138,12,74,0), c=(224,12,80,48), d=(316,12,64,48)
        # vis_parent=(12,120,200,104), vis_child=(28,136,120,48), var_box=(12,236,114,45)
        expected_divs = [
            ["div", 0, 0, 51200, 6912],
            ["div", 768, 768, 7296, 5376],
            ["div", 8832, 768, 4736, 0],
            ["div", 14336, 768, 5120, 3072],
            ["div", 20224, 768, 4096, 3072],
            ["div", 768, 7680, 12800, 6656],
            ["div", 1792, 8704, 7680, 3072],
            ["div", 768, 15104, 7296, 2880],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi)[2:], expected_divs)

    def test_css_grid_layout(self):
        source = DOCTYPE + """
            <style>
              html, body { margin: 0; padding: 0; font-size: 16px; }
              :root { --cols: 1fr 2fr; }
              #g1 { display: grid; width: 400px; grid-template-columns: repeat(4, 1fr);
                    grid-auto-rows: 40px; gap: 10px; padding: 10px; }
              #hdr { grid-column: 1 / -1; }
              #side { grid-column: 1 / 2; grid-row: 2 / span 2; }
              #main { grid-column: 2 / span 3; grid-row: 2 / 3; }
              #sub1 { grid-area: 3 / 2 / 4 / 4; }
              #g2 { display: grid; width: 300px; height: 200px;
                    grid-template-columns: 25% 1fr; grid-template-rows: 1fr 2fr;
                    row-gap: 10px; column-gap: 20px; }
              #p1 { height: 50%; }
              #p2 { width: 50%; height: 50%; margin: auto; }
              #g3 { display: grid; width: 300px; grid-template-columns: var(--cols);
                    grid-template-rows: 1fr 2fr; gap: 10px; }
              #i1 { height: 30px; }
              #i2 { height: 40px; }
            </style>
            <div id=g1><div id=hdr></div><div id=side></div><div id=main></div><div id=sub1></div><div id=sub2></div></div>
            <div id=g2><div id=a></div><div id=p1></div><div id=c></div><div id=p2></div></div>
            <div id=g3><div id=i1></div><div id=j1></div><div id=i2></div><div id=j2></div></div>"""
        # Expected border-box coordinates in 1/64 CSS px (exact 0.000000px match to Chrome 158):
        expected_divs = [
            ["div", 0, 0, 26880, 10240],
            ["div", 640, 640, 25600, 2560],
            ["div", 640, 3840, 5920, 5760],
            ["div", 7200, 3840, 19040, 2560],
            ["div", 7200, 7040, 12480, 2560],
            ["div", 20320, 7040, 5920, 2560],
            ["div", 0, 10240, 19200, 12800],
            ["div", 0, 10240, 4800, 4053],
            ["div", 6080, 10240, 13120, 2026],
            ["div", 0, 14933, 4800, 8107],
            ["div", 9360, 16960, 6560, 4053],
            ["div", 0, 23040, 19200, 6400],
            ["div", 0, 23040, 6186, 1920],
            ["div", 6826, 23040, 12374, 1920],
            ["div", 0, 25600, 6186, 2560],
            ["div", 6826, 25600, 12374, 3840],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi)[2:], expected_divs)

    def test_css_grid_areas_and_auto_repeat(self):
        source = DOCTYPE + """
            <style>
              html, body { margin: 0; padding: 0; font-size: 16px; }
              #g1 { display: grid; width: 400px; grid-template-columns: 100px 1fr 80px;
                    grid-template-rows: 40px 100px 30px; gap: 10px;
                    grid-template-areas: "hdr hdr hdr" "nav main aside" "ftr ftr ."; }
              #g1 .h { grid-area: hdr; } #g1 .n { grid-area: nav; } #g1 .m { grid-area: main; }
              #g1 .a { grid-area: aside; } #g1 .f { grid-area: ftr; }
              #g2 { display: grid; width: 300px; grid-template-areas: "a b" "a c"; grid-auto-rows: 40px; }
              #g2 .a { grid-area: a; } #g2 .b { grid-area: b; } #g2 .c { grid-area: c; }
              #g3 { display: grid; width: 300px; grid-template-columns: 100px 100px 100px; grid-template-rows: 50px 50px;
                    grid-template-areas: "a b c" "a d d"; }
              #g3 .x { grid-row: a; grid-column: b-start / c-end; }
              #g3 .y { grid-row-start: d-start; grid-column: d; }
              #g4 { display: grid; width: 350px; gap: 10px;
                    grid-template-columns: repeat(auto-fill, minmax(100px, 1fr)); grid-auto-rows: 30px; }
              #g5 { display: grid; width: 350px; gap: 10px;
                    grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)); grid-auto-rows: 30px; }
              #g6 { display: grid; width: 350px; gap: 10px; justify-content: space-between;
                    grid-template-columns: repeat(auto-fit, 80px); grid-auto-rows: 30px; }
              #g7 { display: grid; width: 300px; gap: 10px;
                    grid-template-columns: 40px repeat(auto-fill, 60px) 50px; grid-auto-rows: 30px; }
              #g8 { display: grid; width: 320px; gap: 10px;
                    grid-template-columns: repeat(auto-fit, 80px); grid-auto-rows: 30px; }
              #g8 .i1 { grid-column: 1; } #g8 .i2 { grid-column: 3; }
              #g9 { display: grid; width: 100px; height: 150px; gap: 10px;
                    grid-template-columns: 100px; grid-template-rows: repeat(auto-fit, minmax(40px, 1fr)); }
            </style>
            <div id=g1><div class=h></div><div class=n></div><div class=m></div><div class=a></div><div class=f></div></div>
            <div id=g2><div class=a></div><div class=b></div><div class=c></div></div>
            <div id=g3><div class=x></div><div class=y></div></div>
            <div id=g4><div></div><div></div></div>
            <div id=g5><div></div><div></div></div>
            <div id=g6><div></div><div></div></div>
            <div id=g7><div></div><div></div><div></div><div></div><div></div></div>
            <div id=g8><div class=i1></div><div class=i2></div></div>
            <div id=g9><div></div></div>"""
        # Expected border-box coordinates in 1/64 CSS px (verified exact against Chrome 158):
        def row(x, y, w, h):
            return ["div", x * 64, y * 64, w * 64, h * 64]
        expected_divs = [
            # g1 (y=0, h=190): holy grail
            row(0, 0, 400, 190), row(0, 0, 400, 40), row(0, 50, 100, 100),
            row(110, 50, 200, 100), row(320, 50, 80, 100), row(0, 160, 310, 30),
            # g2 (y=190, h=80): implicit explicit grid from areas
            row(0, 190, 300, 80), row(0, 190, 150, 80), row(150, 190, 150, 40), row(150, 230, 150, 40),
            # g3 (y=270, h=100): named -start/-end lines
            row(0, 270, 300, 100), row(100, 270, 200, 100), row(100, 320, 200, 50),
            # g4 (y=370, h=30): auto-fill minmax(100px, 1fr) -> 3 tracks @ 110px
            row(0, 370, 350, 30), row(0, 370, 110, 30), row(120, 370, 110, 30),
            # g5 (y=400, h=30): auto-fit minmax(100px, 1fr) -> 2 active tracks @ 170px
            row(0, 400, 350, 30), row(0, 400, 170, 30), row(180, 400, 170, 30),
            # g6 (y=430, h=30): auto-fit 80px + space-between -> x=0, x=270
            row(0, 430, 350, 30), row(0, 430, 80, 30), row(270, 430, 80, 30),
            # g7 (y=460, h=70): 40px repeat(auto-fill, 60px) 50px -> 4 cols (40,60,60,50)
            row(0, 460, 300, 70), row(0, 460, 40, 30), row(50, 460, 60, 30),
            row(120, 460, 60, 30), row(190, 460, 50, 30), row(0, 500, 40, 30),
            # g8 (y=530, h=30): auto-fit middle track collapse -> x=0, x=90
            row(0, 530, 320, 30), row(0, 530, 80, 30), row(90, 530, 80, 30),
            # g9 (y=560, h=150): auto-fit rows -> 1 active row stretches to 150px
            row(0, 560, 100, 150), row(0, 560, 100, 150),
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi)[2:], expected_divs)

    def test_inline_block_text_align_vertical_align_line_height(self):
        source = DOCTYPE + """
            <style>
              html, body { margin: 0; padding: 0; }
              #c1 { width: 200px; font-size: 0; line-height: 0; text-align: center; }
              #c1 span, #c1 a { display: inline-block; width: 40px; }
              #a1 { height: 40px; vertical-align: baseline; }
              #a2 { height: 20px; vertical-align: top; }
              #a3 { height: 20px; vertical-align: middle; }
              #a4 { height: 20px; vertical-align: bottom; }
              #c2 { width: 120px; font-size: 0; line-height: 30px; text-align: right; }
              #b1 { display: inline-block; width: 50px; height: 10px; margin: 5px; vertical-align: baseline; }
              #b2 { display: inline-block; width: 50px; height: 20px; margin: 5px; vertical-align: baseline; }
              #b3 { display: inline-block; padding: 5px; vertical-align: top; }
              #in3 { width: 30px; height: 10px; }
              #f1 { display: flex; width: 200px; gap: 10px; }
              #f1 span { display: inline-block; width: 50px; height: 20px; }
            </style>
            <div id=c1><span id=a1></span><span id=a2></span><a id=a3></a><span id=a4></span></div>
            <div id=c2><div id=b1></div><div id=b2></div><div id=b3><div id=in3></div></div></div>
            <div id=f1><span></span><span></span></div>"""
        # Expected border-box coordinates in 1/64 CSS px (verified 0px exact against Chrome 158):
        # c1: (0, 0, 200, 40); centered 160px row -> x_off = 20px
        #   a1=(20,0,40,40), a2=(60,0,40,20), a3=(100,30? No: max_above=40, max_below=10 -> line_h=50!)
        #   Wait: a1 baseline above=40 below=0; a3 middle (fs=0) above=10 below=10 -> max_above=40 max_below=10 -> line_h=50!
        #   a1 y=40-40=0, a2 top y=0, a3 middle y=40-10=30, a4 bottom y=50-20=30!
        # c2 (y=50, w=120, fs=0, lh=30 -> strut above=15 below=15, right align):
        #   line 1: b1 (outer 60x20) + b2 (outer 60x30) = 120px -> x_off=0; max_above=30 max_below=15 -> lh=45
        #     b1 outer_y=30-20=10 -> border_y=50+10+5=65; b2 outer_y=30-30=0 -> border_y=50+0+5=55
        #   line 2: b3 (shrink-to-fit 30+10=40px, h=10+10=20px) -> right x_off=80, max_above=15 max_below=15 -> lh=30
        #     b3 y=50+45=95, in3=(85,100,30,10); c2 total_h = 45+30 = 75
        # f1 (y=125, flex blockifies span inline-block): (0,125,200,20), spans at (0,125,50,20) and (60,125,50,20)
        expected = [
            ["div", 0, 0, 12800, 3200],
            ["span", 1280, 0, 2560, 2560],
            ["span", 3840, 0, 2560, 1280],
            ["a", 6400, 1920, 2560, 1280],
            ["span", 8960, 1920, 2560, 1280],
            ["div", 0, 3200, 7680, 4800],
            ["div", 320, 4160, 3200, 640],
            ["div", 4160, 3520, 3200, 1280],
            ["div", 5120, 6080, 2560, 1280],
            ["div", 5440, 6400, 1920, 640],
            ["div", 0, 8000, 12800, 1280],
            ["span", 0, 8000, 3200, 1280],
            ["span", 3840, 8000, 3200, 1280],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi)[2:], expected)

    def test_css_2d_transforms(self):
        source = DOCTYPE + """
            <style>
              html, body { margin: 0; padding: 0; font-size: 16px; }
              #t1 { position: absolute; left: 100px; top: 80px; width: 60px; height: 40px;
                    transform: translate(-50%, -50%); }
              #s1 { position: absolute; left: 40px; top: 40px; width: 40px; height: 30px;
                    transform: scale(2); }
              #s2 { position: absolute; left: 40px; top: 140px; width: 60px; height: 40px;
                    transform: scale(0.5); transform-origin: right bottom; }
              #z0 { position: absolute; left: 120px; top: 20px; width: 40px; height: 40px;
                    transform: scale(0); }
              #m1 { position: absolute; left: 120px; top: 100px; width: 40px; height: 30px;
                    transform: matrix(2, 0, 0, 1.5, 10, 20); transform-origin: 0 0; }
              #c1 { position: absolute; left: 20px; top: 20px; width: 40px; height: 20px;
                    transform: translate(10px, 5px) scale(2); transform-origin: 0 0; }
              #c2 { position: absolute; left: 150px; top: 20px; width: 40px; height: 20px;
                    transform: scale(2) translate(10px, 5px); transform-origin: 0 0; }
              #p  { position: static; margin-left: 40px; margin-top: 200px; width: 120px; height: 100px;
                    transform: translate(20px, 10px); }
              #ab { position: absolute; left: 10px; top: 15px; width: 30px; height: 20px; }
              #fx { position: fixed; right: 10px; bottom: 15px; width: 30px; height: 20px; }
            </style>
            <div id=t1></div><div id=s1></div><div id=s2></div><div id=z0></div>
            <div id=m1></div><div id=c1></div><div id=c2></div>
            <div id=p><div id=ab></div><div id=fx></div></div>"""
        # Exact 1/64-px border-box coordinates verified 0px against Chrome 158:
        # t1=(70,60,60,40), s1=(20,25,80,60), s2=(70,160,30,20), z0=(140,40,0,0),
        # m1=(130,120,80,45), c1=(30,25,80,40), c2=(170,30,80,40),
        # p=(60,210,120,100), ab=(70,225,30,20), fx=(140,275,30,20)
        expected = [
            ["div", 4480, 3840, 3840, 2560],
            ["div", 1280, 1600, 5120, 3840],
            ["div", 4480, 10240, 1920, 1280],
            ["div", 8960, 2560, 0, 0],
            ["div", 8320, 7680, 5120, 2880],
            ["div", 1920, 1600, 5120, 2560],
            ["div", 10880, 1920, 5120, 2560],
            ["div", 3840, 13440, 7680, 6400],
            ["div", 4480, 14400, 1920, 1280],
            ["div", 8960, 17600, 1920, 1280],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi)[2:], expected)

    def test_img_replaced_layout(self):
        import base64
        import struct
        import zlib

        def make_png_url(w, h, rgba, *, interlace=0):
            def chunk(kind, payload):
                crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
                return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)
            raw = bytearray()
            for y in range(h):
                raw.append(0)
                raw.extend(rgba[y * w * 4:(y + 1) * w * 4])
            ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, interlace)
            png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b"")
            return "data:image/png;base64," + base64.b64encode(png).decode()

        url8x4 = make_png_url(8, 4, bytes([220, 40, 60, 255] * 32))
        interlaced = make_png_url(2, 2, bytes([255, 0, 0, 255] * 4), interlace=1)

        source = DOCTYPE + f"""
            <style>
              html, body {{ margin: 0; padding: 0; }}
              .b {{ display: block; }}
              .row {{ font-size: 0; width: 80px; text-align: center; }}
              .wrap {{ position: relative; width: 120px; height: 80px; }}
            </style>
            <img class=b src="{url8x4}">
            <img class=b style="width:24px" src="{url8x4}">
            <img class=b style="height:20px" src="{url8x4}">
            <img class=b width="16" height="12" src="{url8x4}">
            <img class=b width="16" height="12" style="width:auto" src="{url8x4}">
            <img class=b style="width:32px;padding:4px;border:2px solid #000;box-sizing:border-box" src="{url8x4}">
            <img class=b style="max-width:4px" src="{url8x4}">
            <img class=b style="min-height:12px" src="{url8x4}">
            <img class=b style="width:16px;margin:0 auto" src="{url8x4}">
            <div class=row><img style="vertical-align:top" src="{url8x4}"><img style="width:16px;vertical-align:bottom" src="{url8x4}"></div>
            <div class=wrap>
              <img style="position:absolute;left:10px;top:10px;width:24px" src="{url8x4}">
              <img style="position:absolute;right:10px;bottom:10px;width:16px;transform:translate(-4px,-4px) scale(2)" src="{url8x4}">
            </div>
            <img style="display:none" src="https://example.invalid/ignored.png">"""

        # Exact 1/64-px coordinates verified against Chrome 158:
        # 1) intrinsic 8x4 at (0,0)
        # 2) width:24px -> 24x12 at (0,4)
        # 3) height:20px -> 40x20 at (0,16)
        # 4) width=16 height=12 -> 16x12 at (0,36)
        # 5) width=16 height=12 style=width:auto -> 24x12 at (0,48)
        # 6) border-box 32px with 4px pad + 2px border -> content 20x10 -> border-box 32x22 at (0,60)
        # 7) max-width:4px -> 4x2 at (0,82)
        # 8) min-height:12px -> 24x12 at (0,84)
        # 9) width:16px margin:0 auto in 800px -> (392,96,16,8)
        # 10) .row (0,104,80,8) with centered 8x4 + 16x8 -> x=28..36 (top, y=104) and x=36..52 (bottom, y=104)
        # 11) .wrap (0,112,120,80) with abs (10,122,24,12) and transformed abs (82,166,32,16)
        expected = [
            ["img", 0, 0, 512, 256],
            ["img", 0, 256, 1536, 768],
            ["img", 0, 1024, 2560, 1280],
            ["img", 0, 2304, 1024, 768],
            ["img", 0, 3072, 1536, 768],
            ["img", 0, 3840, 2048, 1408],
            ["img", 0, 5248, 256, 128],
            ["img", 0, 5376, 1536, 768],
            ["img", 25088, 6144, 1024, 512],
            ["div", 0, 6656, 5120, 512],
            ["img", 1792, 6656, 512, 256],
            ["img", 2304, 6656, 1024, 512],
            ["div", 0, 7168, 7680, 5120],
            ["img", 640, 7808, 1536, 768],
            ["img", 5248, 10624, 2048, 1024],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(boxes(source, psi=psi)[2:], expected)

        # Fail-closed refusals (exit 65, zero stdout): missing src, remote URL, corrupt base64, interlaced PNG.
        for bad in (
            DOCTYPE + '<img style="display:block">',
            DOCTYPE + '<img style="display:block" src="https://example.invalid/a.png">',
            DOCTYPE + '<img style="display:block" src="data:image/png;base64,!!!not-base64!!!">',
            DOCTYPE + f'<img style="display:block" src="{interlaced}">',
        ):
            proc = run([ROOT / "build/chromatic", "boxes"], cwd=ROOT, input=bad.encode(), stdout=PIPE, timeout=10)
            self.assertEqual(proc.returncode, 65)
            self.assertEqual(proc.stdout, b"")

    def test_position_sticky(self):
        # CSS Positioned Layout Level 3 §3.4 position: sticky at initial scroll
        # offset (0, 0), verified 1:1 against Chrome 158:
        # 1) basic top shift + sibling keeps flow position
        # 2) CB clamping with padding/border and margin-bottom
        # 3) viewport bottom shift (800x600) + CB top clamping
        # 4) horizontal left + margin-right clamping
        # 5) overflow:hidden scroll container with border/padding, % top/bottom,
        #    flex-row right shift, and over-constrained top+bottom (top wins)
        # 6) overflow:clip does NOT establish a scroll container
        # 7) abspos child inside sticky, flex/grid sticky items, @supports
        cases = [
            (
                "basic_top_and_sibling",
                DOCTYPE + """<style>
                  body{margin:0}
                  #c{height:300px;width:200px}
                  #s{position:sticky;top:40px;height:50px;width:100px}
                  #after{height:30px;width:100px}
                </style><div id=c><div id=s></div><div id=after></div></div>""",
                [
                    ["div", 0, 0, 12800, 19200],
                    ["div", 0, 2560, 6400, 3200],
                    ["div", 0, 3200, 6400, 1920],
                ],
                False,
            ),
            (
                "cb_padding_and_margin_clamp",
                DOCTYPE + """<style>
                  body{margin:0}
                  #c1{height:70px;padding:10px;border:5px solid #000;width:200px}
                  #s1{position:sticky;top:40px;height:50px;width:100px}
                  #c2{height:70px;width:200px}
                  #s2{position:sticky;top:40px;margin-bottom:10px;height:50px;width:100px}
                  #c3{width:80px;height:100px}
                  #s3{position:sticky;left:40px;margin-right:10px;width:60px;height:40px}
                </style>
                <div id=c1><div id=s1></div></div>
                <div id=c2><div id=s2></div></div>
                <div id=c3><div id=s3></div></div>""",
                [
                    ["div", 0, 0, 14720, 6400],
                    ["div", 960, 2240, 6400, 3200],
                    ["div", 0, 6400, 12800, 4480],
                    ["div", 0, 6400, 6400, 3200],
                    ["div", 0, 10880, 5120, 6400],
                    ["div", 640, 10880, 3840, 2560],
                ],
                False,
            ),
            (
                "viewport_bottom_and_cb_top_clamp",
                DOCTYPE + """<style>
                  body{margin:0}
                  #c{height:900px;width:200px}
                  #sp{height:700px}
                  #s{position:sticky;bottom:30px;height:50px;width:100px}
                </style><div id=c><div id=sp></div><div id=s></div></div>""",
                [
                    ["div", 0, 0, 12800, 57600],
                    ["div", 0, 0, 12800, 44800],
                    ["div", 0, 33280, 6400, 3200],
                ],
                False,
            ),
            (
                "scroll_container_hidden_vs_clip_and_pct",
                DOCTYPE + """<style>
                  body{margin:0}
                  #sc1{margin-top:20px;width:200px;height:200px;border:5px solid #000;padding:10px;overflow:hidden}
                  #c1{height:400px}
                  #s1{position:sticky;top:10%;width:50px;height:40px}
                  #sc2{width:200px;height:200px;border:5px solid #000;padding:10px;overflow:hidden}
                  #c2{height:400px}
                  #sp2{height:250px}
                  #s2{position:sticky;bottom:10%;width:50px;height:40px}
                  #sc3{margin-top:20px;width:200px;height:200px;overflow:clip}
                  #c3{height:400px}
                  #s3{position:sticky;top:10px;width:50px;height:40px}
                </style>
                <div id=sc1><div id=c1><div id=s1></div></div></div>
                <div id=sc2><div id=c2><div id=sp2></div><div id=s2></div></div></div>
                <div id=sc3><div id=c3><div id=s3></div></div></div>""",
                [
                    ["div", 0, 1280, 14720, 14720],
                    ["div", 960, 2240, 12800, 25600],
                    ["div", 960, 3520, 3200, 2560],
                    ["div", 0, 16000, 14720, 14720],
                    ["div", 960, 16960, 12800, 25600],
                    ["div", 960, 16960, 12800, 16000],
                    ["div", 960, 25920, 3200, 2560],
                    ["div", 0, 32000, 12800, 12800],
                    ["div", 0, 32000, 12800, 25600],
                    ["div", 0, 32000, 3200, 2560],
                ],
                False,
            ),
            (
                "overconstrained_flex_grid_abspos_and_supports",
                DOCTYPE + """<style>
                  body{margin:0}
                  #sc{width:200px;height:100px;overflow:hidden}
                  #c{height:400px}
                  #sp{height:200px}
                  #s{position:sticky;top:40px;bottom:40px;width:50px;height:50px}
                  #f{width:200px;height:100px;overflow:hidden}
                  #fi{display:flex;width:500px;height:100px}
                  #fsp{width:300px;height:40px;flex-shrink:0}
                  #fs{position:sticky;right:20px;width:50px;height:40px;flex-shrink:0}
                  #g{display:grid;grid-template-columns:100px 100px;width:200px;height:200px;align-items:start}
                  @supports (position: sticky) {
                    #gs{position:sticky;top:250px;left:20px;width:60px;height:40px}
                  }
                  #ga{position:absolute;top:5px;left:10px;width:20px;height:20px}
                  #gsib{width:60px;height:40px}
                </style>
                <div id=sc><div id=c><div id=sp></div><div id=s></div></div></div>
                <div id=f><div id=fi><div id=fsp></div><div id=fs></div></div></div>
                <div id=g><div id=gs><div id=ga></div></div><div id=gsib></div></div>""",
                [
                    ["div", 0, 0, 12800, 6400],
                    ["div", 0, 0, 12800, 25600],
                    ["div", 0, 0, 12800, 12800],
                    ["div", 0, 2560, 3200, 3200],
                    ["div", 0, 6400, 12800, 6400],
                    ["div", 0, 6400, 32000, 6400],
                    ["div", 0, 6400, 19200, 2560],
                    ["div", 8320, 6400, 3200, 2560],
                    ["div", 0, 12800, 12800, 12800],
                    ["div", 1280, 16000, 3840, 2560],
                    ["div", 1920, 16320, 1280, 1280],
                    ["div", 6400, 12800, 3840, 2560],
                ],
                True,
            ),
        ]
        for name, source, expected, check_psi in cases:
            with self.subTest(case=name, psi=False):
                self.assertEqual(boxes(source, psi=False)[2:], expected)
            if check_psi:
                with self.subTest(case=name, psi=True):
                    self.assertEqual(boxes(source, psi=True)[2:], expected)

        for bad in (
            DOCTYPE + "<div style='position:center'></div>",
            DOCTYPE + "<div style='position:sticky relative'></div>",
        ):
            proc = run([ROOT / "build/chromatic", "boxes"], cwd=ROOT, input=bad.encode(), stdout=PIPE, timeout=10)
            self.assertEqual((proc.returncode, proc.stdout), (65, b""))


if __name__ == "__main__":
    unittest.main()

