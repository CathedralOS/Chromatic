"""Exercise native HTML to PNG with an empty PATH and working directory."""
from subprocess import PIPE, run
from tempfile import TemporaryDirectory
import unittest

from . import DOCTYPE
from .png import decode
from ..corpus import ROOT

WHITE = b"\xff" * 3
BLUE = b"\x00\x00\xff"
RED = b"\xff\x00\x00"
WIDTH, HEIGHT = 800, 600


def invoke(source, *args):
    with TemporaryDirectory() as cwd:
        return run([ROOT / "build/chromatic", "png", *args], cwd=cwd, env={"PATH": ""},
                   input=source.encode(), stdout=PIPE, timeout=10)


def paint(html):
    result = invoke(DOCTYPE + html)
    result.check_returncode()
    return decode(result.stdout, WIDTH, HEIGHT)


class BackgroundTests(unittest.TestCase):
    def test_empty_document(self):
        self.assertEqual(paint(""), WHITE * WIDTH * HEIGHT)

    def test_template_paint_isolation(self):
        visible = '<div style="height:9px;background-color:blue"></div>'
        inert = ('<template><style>body{background-color:red}</style>'
                 '<div style="height:40px;background-color:red"></div></template>')
        self.assertEqual(paint('<body>' + inert + visible), paint(visible))

    def test_body_propagates_once(self):
        pixels = paint("<body style='background-color:#00f8;height:10px'>")
        self.assertEqual(pixels, b"\x77\x77\xff" * WIDTH * HEIGHT)

    def test_root_and_body(self):
        pixels = paint("<html style='height:1px;background-color:red'>"
                       "<body style='height:1px;background-color:blue'>")
        row = RED * WIDTH
        expected = row * 8 + RED * 8 + BLUE * (WIDTH - 16) + RED * 8 + row * (HEIGHT - 9)
        self.assertEqual(pixels, expected)

    def test_clip_and_overlap(self):
        pixels = paint("<main style='height:0;width:0'>"
                       "<div style='width:999999px;height:999999px;background-color:blue'></div>"
                       "</main><footer style='height:1px;width:1px;background-color:red'>")
        row = WHITE * 8 + BLUE * (WIDTH - 8)
        self.assertEqual(pixels, WHITE * WIDTH * 8 + WHITE * 8 + RED + BLUE * (WIDTH - 9)
                         + row * (HEIGHT - 9))

    def test_fractional_paint(self):
        pixels = paint("<div style=height:0.5px></div>"
                       "<div style='height:0.75px;width:0.078125px;background-color:blue'>")
        i = WIDTH * 9 + 8
        self.assertEqual(pixels, WHITE * i + BLUE + WHITE * (WIDTH * HEIGHT - i - 1))

    def test_padding_and_box_sizing_paint(self):
        pixels = paint("<div style='box-sizing:border-box;width:10px;height:8px;"
                       "padding:2px 3px 1px 4px;background-color:blue'>"
                       "<div style='height:3px;background-color:red'></div></div>")
        # Outer blue box: x=[8,18), y=[8,16). Inner red box: x=[12,15), y=[10,13).
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(8, 16):
            for x in range(8, 18):
                color = RED if 10 <= y < 13 and 12 <= x < 15 else BLUE
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = color
        self.assertEqual(pixels, bytes(expected))

    def test_solid_and_translucent_border_paint(self):
        pixels = paint("<div style='box-sizing:border-box;width:12px;height:10px;"
                       "border:2px solid #ff000080;background-color:blue'>"
                       "<div style='height:4px;background-color:white'></div></div>")
        # Outer border-box: x=[8,20), y=[8,18). Content box: x=[10,18), y=[10,16).
        # Translucent #ff000080 (alpha 128) over opaque blue (0,0,255):
        # r = (255*128 + 0*127 + 127) // 255 = 128, g = 0, b = (0*128 + 255*127 + 127) // 255 = 127.
        blended = b"\x80\x00\x7f"
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(8, 18):
            for x in range(8, 20):
                on_border = y < 10 or y >= 16 or x < 10 or x >= 18
                in_child = 10 <= y < 14 and 10 <= x < 18
                color = blended if on_border else (WHITE if in_child else BLUE)
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = color
        self.assertEqual(pixels, bytes(expected))

    def test_root_border_over_body_canvas(self):
        pixels = paint("<html style='border:2px solid red'><body style='background-color:blue;height:4px'>")
        # Canvas fills entire viewport with blue; html border-box is x=[0,800), y=[0,24) (2+8+4+8+2=24).
        expected = bytearray(BLUE * WIDTH * HEIGHT)
        for y in range(24):
            for x in range(WIDTH):
                if y < 2 or y >= 22 or x < 2 or x >= WIDTH - 2:
                    offset = (y * WIDTH + x) * 3
                    expected[offset:offset + 3] = RED
        self.assertEqual(pixels, bytes(expected))

    def test_centered_margin_paint(self):
        pixels = paint("<body style='margin:0'>"
                       "<div style='width:20px;height:10px;margin:5px auto;background-color:blue'></div>"
                       "<div style='width:10px;height:6px;margin-left:auto;margin-top:8px;background-color:red'></div></body>")
        # Blue centered: x=[390,410), y=[5,15). Bottom margin 5 collapses with red top margin 8 -> red at y=[23,29), x=[790,800).
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(5, 15):
            for x in range(390, 410):
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = BLUE
        for y in range(23, 29):
            for x in range(790, 800):
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = RED
        self.assertEqual(pixels, bytes(expected))

    def test_relative_and_viewport_units_paint(self):
        pixels = paint("<html style='height:100%'><body style='margin:0;height:100%'>"
                       "<div style='width:50%;height:10vh;margin:5% auto;background-color:blue'>"
                       "<div style='width:50%;height:50%;background-color:red'></div></div></body></html>")
        # Blue: x=[200,600), y=[40,100). Red: x=[200,400), y=[40,70).
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(40, 100):
            for x in range(200, 600):
                color = RED if y < 70 and x < 400 else BLUE
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = color
        self.assertEqual(pixels, bytes(expected))

    def test_min_max_sizing_paint(self):
        pixels = paint("<body style='margin:0'>"
                       "<div style='max-width:40px;min-height:20px;margin:10px auto;background-color:blue'>"
                       "<div style='width:10px;min-width:20px;max-width:15px;height:10px;background-color:red'></div></div></body>")
        # Blue: x=[380,420), y=[10,30). Red: min-width 20 beats max-width 15 -> x=[380,400), y=[10,20).
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(10, 30):
            for x in range(380, 420):
                color = RED if y < 20 and x < 400 else BLUE
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = color
        self.assertEqual(pixels, bytes(expected))

    def test_flexbox_layout_paint(self):
        pixels = paint("""<style>
            body { margin: 0 }
            #shell { display: flex; flex-direction: column; width: 100px; height: 80px; gap: 10px }
            #hdr { display: flex; justify-content: space-between; align-items: center; height: 20px; background: blue }
            #l { width: 10px; height: 10px; background: red }
            #r { width: 20px; height: 10px; background: red }
            #body { display: flex; flex: 1; gap: 10px }
            #side { width: 30px; background: red }
            #main { flex: 1; background: blue }
            </style><div id=shell><div id=hdr><div id=l></div><div id=r></div></div>
            <div id=body><div id=side></div><div id=main></div></div></div>""")
        # #hdr: x=[0,100), y=[0,20) blue; #l: x=[0,10), y=[5,15) red; #r: x=[80,100), y=[5,15) red.
        # gap 10px: y=[20,30) white.
        # #body: y=[30,80) (height 50); #side: x=[0,30), y=[30,80) red; gap x=[30,40) white; #main: x=[40,100), y=[30,80) blue.
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(20):
            for x in range(100):
                in_red = 5 <= y < 15 and (x < 10 or x >= 80)
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = RED if in_red else BLUE
        for y in range(30, 80):
            for x in range(30):
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = RED
            for x in range(40, 100):
                offset = (y * WIDTH + x) * 3
                expected[offset:offset + 3] = BLUE
        self.assertEqual(pixels, bytes(expected))

    def test_overflow_clipping_paint(self):
        # Outer box: x=[10, 40), y=[10, 30), border 3px blue, padding 2px, overflow: hidden.
        # Padding-box clip is x=[13, 37), y=[13, 27). Child starts at (15, 15) and overflows to 100x100 red.
        pixels = paint("""<style>body{margin:0}</style>
            <div style="margin:10px;width:20px;height:10px;border:3px solid blue;padding:2px;overflow:hidden">
              <div style="width:100px;height:100px;background:red"></div>
            </div>""")
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(10, 30):
            for x in range(10, 40):
                on_border = y < 13 or y >= 27 or x < 13 or x >= 37
                in_child = 15 <= y < 27 and 15 <= x < 37
                if on_border:
                    offset = (y * WIDTH + x) * 3
                    expected[offset:offset + 3] = BLUE
                elif in_child:
                    offset = (y * WIDTH + x) * 3
                    expected[offset:offset + 3] = RED
        self.assertEqual(pixels, bytes(expected))

        # Single-axis overflow-x: clip clips horizontally to [0, 30) while allowing vertical overflow to [0, 50).
        pixels_x = paint("<body style='margin:0'>"
                         "<div style='width:30px;height:20px;overflow-x:clip'>"
                         "<div style='width:80px;height:50px;background:red'></div></div></body>")
        expected_x = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(50):
            for x in range(30):
                offset = (y * WIDTH + x) * 3
                expected_x[offset:offset + 3] = RED
        self.assertEqual(pixels_x, bytes(expected_x))

        # Body overflow: hidden propagates to viewport when html is visible, so child is NOT clipped to body.
        pixels_body = paint("<style>html{margin:0}body{margin:0;width:20px;height:20px;overflow:hidden}</style>"
                            "<div style='width:40px;height:40px;background:blue'></div>")
        expected_body = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(40):
            for x in range(40):
                offset = (y * WIDTH + x) * 3
                expected_body[offset:offset + 3] = BLUE
        self.assertEqual(pixels_body, bytes(expected_body))

    def test_positioning_and_stacking_context_paint(self):
        # 1) Stacking contexts & z-index ordering:
        #    - z-index: -1 paints behind in-flow static block (and above canvas)
        #    - position: fixed creates a stacking context even with z-index: auto,
        #      trapping inner z-index: 99 below sibling z-index: 1
        #    - position: absolute; z-index: auto does NOT create a stacking context,
        #      so inner z-index: 10 paints above sibling z-index: 2
        GREEN = b"\x00\x80\x00"
        pixels = paint(
            "<style>"
            "body{margin:0}"
            "#neg{position:absolute;top:0;left:0;width:40px;height:20px;background:red;z-index:-1}"
            "#flow{width:20px;height:20px;background:blue}"
            "#fix{position:fixed;top:30px;left:0;width:40px;height:20px;background:red}"
            "#fix_in{position:relative;z-index:99;width:40px;height:20px;background:red}"
            "#over_fix{position:absolute;top:30px;left:0;width:20px;height:20px;background:blue;z-index:1}"
            "#pass{position:absolute;top:60px;left:0;width:40px;height:20px}"
            "#pass_in{position:relative;z-index:10;width:20px;height:20px;background:green}"
            "#under_pass{position:absolute;top:60px;left:0;width:40px;height:20px;background:red;z-index:2}"
            "</style>"
            "<div id=neg></div><div id=flow></div>"
            "<div id=fix><div id=fix_in></div></div><div id=over_fix></div>"
            "<div id=pass><div id=pass_in></div></div><div id=under_pass></div>"
        )
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        def fill(x0, y0, w, h, color):
            for y in range(y0, y0 + h):
                for x in range(x0, x0 + w):
                    off = (y * WIDTH + x) * 3
                    expected[off:off + 3] = color
        fill(0, 0, 40, 20, RED)
        fill(0, 0, 20, 20, BLUE)
        fill(0, 30, 40, 20, RED)
        fill(0, 30, 20, 20, BLUE)
        fill(0, 60, 40, 20, RED)
        fill(0, 60, 20, 20, GREEN)
        self.assertEqual(pixels, bytes(expected))

        # 2) CB-based overflow clipping:
        #    - abspos child escapes intermediate non-CB overflow: hidden, clipped by positioned CB
        #    - fixed child escapes all ancestor overflow: hidden
        pixels_clip = paint(
            "<style>"
            "body{margin:0}"
            "#cb{position:relative;width:50px;height:50px;overflow:hidden}"
            "#mid{width:10px;height:10px;overflow:hidden}"
            "#abs{position:absolute;top:0;left:0;width:80px;height:20px;background:blue}"
            "#fix{position:fixed;top:30px;left:0;width:80px;height:20px;background:red}"
            "</style>"
            "<div id=cb><div id=mid><div id=abs></div><div id=fix></div></div></div>"
        )
        expected_clip = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(20):
            for x in range(50):
                off = (y * WIDTH + x) * 3
                expected_clip[off:off + 3] = BLUE
        for y in range(30, 50):
            for x in range(80):
                off = (y * WIDTH + x) * 3
                expected_clip[off:off + 3] = RED
        self.assertEqual(pixels_clip, bytes(expected_clip))

    def test_custom_properties_and_root(self):
        pixels = paint(
            "<style>"
            ":root{--r:255;--g:0;--b:0;--w:40px;--h:20px;--bw:2px}"
            "body{margin:0}"
            ".card{--c:rgb(var(--r), var(--g), var(--b));width:var(--w);height:var(--h);background:var(--c);border:var(--bw) solid #0000ff}"
            "</style>"
            "<div class=card></div>"
        )
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(24):
            for x in range(44):
                off = (y * WIDTH + x) * 3
                if y < 2 or y >= 22 or x < 2 or x >= 42:
                    expected[off:off + 3] = BLUE
                else:
                    expected[off:off + 3] = RED
        self.assertEqual(pixels, bytes(expected))

    def test_media_queries_paint(self):
        pixels = paint(
            "<style>"
            ":root{--c:#ff0000}"
            "body{margin:0}"
            ".box{width:20px;height:20px;background:var(--c)}"
            "@media screen and (600px <= width <= 900px) and (aspect-ratio: 4/3){"
            ":root{--c:#0000ff}"
            ".box{width:40px}"
            "}"
            "@media (max-width: 500px){.box{background:#00ff00}}"
            "</style>"
            "<div class=box></div>"
        )
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        for y in range(20):
            for x in range(40):
                off = (y * WIDTH + x) * 3
                expected[off:off + 3] = BLUE
        self.assertEqual(pixels, bytes(expected))

    def test_opacity_paint(self):
        # 1) Group compositing: parent opacity 0.5 with red background + opaque blue child.
        #    Inside the group layer blue fully replaces red, then the group blends at 128/255
        #    over white -> red area is (255, 127, 127), blue child area is (127, 127, 255).
        # 2) Nested opacity: outer 0.5 containing inner 0.5 blue -> inner blends to (127,127,255)
        #    against white, then outer blends that against white -> (191, 191, 255).
        # 3) opacity: 0 hides the element and its positioned descendants.
        # 4) opacity: 0.999 rounds alpha byte to 255 yet still creates a stacking context,
        #    trapping inner z-index: 99 under sibling z-index: 1.
        # 5) Static non-flex opacity: 0.5 with z-index: 10 stays at stack level 0 (behind z-index: 1).
        pixels = paint(
            "<style>"
            ":root{--half:50%}"
            "body{margin:0}"
            "#grp{position:absolute;top:0;left:0;width:40px;height:20px;background:red;opacity:var(--half)}"
            "#grp_c{width:20px;height:20px;background:blue}"
            "#out{position:absolute;top:30px;left:0;width:20px;height:20px;opacity:0.5}"
            "#in{width:20px;height:20px;background:blue;opacity:0.5}"
            "#zero{position:absolute;top:60px;left:0;width:20px;height:20px;background:red;opacity:0}"
            "#zero_c{position:relative;z-index:50;width:20px;height:20px;background:blue}"
            "#sc999{position:absolute;top:90px;left:0;width:40px;height:20px;opacity:0.999}"
            "#sc999_in{position:relative;z-index:99;width:40px;height:20px;background:red}"
            "#over999{position:absolute;top:90px;left:0;width:20px;height:20px;background:blue;z-index:1}"
            "#stat{margin-top:120px;width:40px;height:20px;background:red;opacity:0.5;z-index:10}"
            "#over_stat{position:absolute;top:120px;left:0;width:20px;height:20px;background:blue;z-index:1}"
            "</style>"
            "<div id=grp><div id=grp_c></div></div>"
            "<div id=out><div id=in></div></div>"
            "<div id=zero><div id=zero_c></div></div>"
            "<div id=sc999><div id=sc999_in></div></div><div id=over999></div>"
            "<div id=stat></div><div id=over_stat></div>"
        )
        expected = bytearray(WHITE * WIDTH * HEIGHT)
        def fill(x0, y0, w, h, color):
            for y in range(y0, y0 + h):
                for x in range(x0, x0 + w):
                    off = (y * WIDTH + x) * 3
                    expected[off:off + 3] = color
        RED_HALF = b"\xff\x7f\x7f"
        BLUE_HALF = b"\x7f\x7f\xff"
        BLUE_QUARTER = b"\xbf\xbf\xff"
        fill(0, 0, 40, 20, RED_HALF)
        fill(0, 0, 20, 20, BLUE_HALF)
        fill(0, 30, 20, 20, BLUE_QUARTER)
        fill(0, 90, 40, 20, RED)
        fill(0, 90, 20, 20, BLUE)
        fill(0, 120, 40, 20, RED_HALF)
        fill(0, 120, 20, 20, BLUE)
        self.assertEqual(pixels, bytes(expected))

        # html root opacity applies to the viewport canvas.
        root_op = paint("<html style='background:red;opacity:0.5'><body style='margin:0'></body></html>")
        self.assertEqual(root_op, RED_HALF * WIDTH * HEIGHT)

        # body background propagated to viewport canvas stays full opacity when html is transparent,
        # while body's descendants render inside body's 0.5 layer.
        body_op = paint("<body style='margin:0;background:red;opacity:0.5'>"
                        "<div style='width:20px;height:20px;background:blue'></div></body>")
        expected_body = bytearray(RED * WIDTH * HEIGHT)
        for y in range(20):
            for x in range(20):
                off = (y * WIDTH + x) * 3
                expected_body[off:off + 3] = b"\x7f\x00\x80"
        self.assertEqual(body_op, bytes(expected_body))

    def test_border_radius_paint(self):
        # 1) Rounded box: 100x100 red box at (20,20) with 50% radius (circle).
        #    Corners (20,20), (119,20), (20,119), (119,119) must remain white;
        #    center (70,70) must be exact red; all 4 quadrants must be symmetric.
        pixels = paint("<body style='margin:0'>"
                       "<div style='margin:20px;width:100px;height:100px;background:red;border-radius:50%'></div></body>")
        def px(buf, x, y):
            off = (y * WIDTH + x) * 3
            return buf[off:off + 3]
        for corner in ((20, 20), (119, 20), (20, 119), (119, 119)):
            self.assertEqual(px(pixels, *corner), WHITE)
        self.assertEqual(px(pixels, 70, 70), RED)
        self.assertEqual(px(pixels, 35, 35), px(pixels, 104, 35))
        self.assertEqual(px(pixels, 35, 35), px(pixels, 35, 104))
        self.assertEqual(px(pixels, 35, 35), px(pixels, 104, 104))

        # 2) Rounded border + background: no background bleed outside border, exact interior border/bg.
        bordered = paint("<body style='margin:0'>"
                         "<div style='margin:20px;width:100px;height:60px;background:red;"
                         "border:10px solid blue;border-radius:25px'></div></body>")
        self.assertEqual(px(bordered, 20, 20), WHITE)
        self.assertEqual(px(bordered, 70, 25), BLUE)
        self.assertEqual(px(bordered, 70, 60), RED)
        # On the outer curve where the opaque blue border blends against white (g > 0),
        # red must equal green (zero red background bleed through the outer border edge).
        for y in range(20, 45):
            for x in range(20, 45):
                r, g, b = px(bordered, x, y)
                if g > 0 and b > g:
                    self.assertEqual(r, g)

        # 3) Rounded overflow: hidden card clips rectangular blue header to the rounded padding box.
        clipped = paint("<body style='margin:0'>"
                        "<div style='margin:20px;width:100px;height:100px;background:#eeeeee;"
                        "border-radius:30px;overflow:hidden'>"
                        "<div style='height:50px;background:blue'></div></div></body>")
        self.assertEqual(px(clipped, 20, 20), WHITE)
        self.assertEqual(px(clipped, 24, 24), WHITE)
        self.assertEqual(px(clipped, 70, 40), BLUE)
        self.assertEqual(px(clipped, 70, 90), b"\xee\xee\xee")

    def test_flexbox_multiline_and_order_paint(self):
        pixels = paint("""<style>
            body { margin: 0; background: white }
            #cards { display: flex; flex-flow: row wrap; align-content: space-between; width: 160px; height: 90px; background: rgb(240,240,240) }
            #c1 { order: 3; width: 60px; height: 25px; background: red }
            #c2 { order: 1; width: 60px; height: 35px; background: rgb(0,128,0) }
            #c3 { order: 2; width: 60px; height: 20px; background: blue }
            #rel { display: flex; width: 120px; height: 40px }
            #a1 { order: 2; width: 60px; height: 40px; background: red; position: relative; right: 30px }
            #b1 { order: 1; width: 60px; height: 40px; background: blue; position: relative }
            #zbox { display: flex; width: 120px; height: 40px }
            #a2 { order: 2; width: 60px; height: 40px; background: red; position: relative; right: 30px; z-index: 1 }
            #b2 { order: 1; width: 60px; height: 40px; background: blue; position: relative; z-index: 1 }
            </style>
            <div id=cards><div id=c1></div><div id=c2></div><div id=c3></div></div>
            <div id=rel><div id=a1></div><div id=b1></div></div>
            <div id=zbox><div id=a2></div><div id=b2></div></div>""")
        def px(x, y):
            off = (y * WIDTH + x) * 3
            return pixels[off:off + 3]
        # Line 0: #c2 (green, x=0..60, y=0..35) then #c3 (blue, x=60..120, y=0..20).
        self.assertEqual(px(10, 10), b"\x00\x80\x00")
        self.assertEqual(px(70, 10), BLUE)
        self.assertEqual(px(70, 30), b"\xf0\xf0\xf0")
        # Line 1 pushed to bottom by align-content: space-between -> #c1 (red, x=0..60, y=65..90).
        self.assertEqual(px(10, 50), b"\xf0\xf0\xf0")
        self.assertEqual(px(10, 75), RED)
        # CSS Flexbox 1 §5.4: order modifies paint order for both positioned items and equal z-index SCs.
        # In both #rel (y=90..130) and #zbox (y=130..170), #b (order 1) paints first, #a (order 2) paints on top -> RED at x=45.
        self.assertEqual(px(10, 110), BLUE)
        self.assertEqual(px(45, 110), RED)
        self.assertEqual(px(10, 150), BLUE)
        self.assertEqual(px(45, 150), RED)

    def test_visibility_and_font_relative_units(self):
        # visibility: hidden suppresses own background/border while preserving layout space
        # and allowing a visibility: visible descendant to paint.
        pixels = paint("""
            <style>
              * { margin: 0; padding: 0; }
              html { font-size: 20px; background: #ffffff; }
              #parent { visibility: hidden; width: 10rem; height: 5rem; background: #ff0000; border: 0.25rem solid #0000ff; }
              #child { visibility: visible; width: 4rem; height: 2rem; margin: 1rem; background: #00aa00; }
              #after { width: 5rem; height: 2rem; background: #0000ff; }
            </style>
            <div id=parent><div id=child></div></div>
            <div id=after></div>""")
        px = lambda buf, x, y: buf[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # Parent border (x=2, y=2) and background (x=10, y=10) stay white (hidden).
        self.assertEqual(px(pixels, 2, 2), WHITE)
        self.assertEqual(px(pixels, 10, 10), WHITE)
        # Child inside hidden parent (x=5+20=25..105, y=5+20=25..65) paints green.
        self.assertEqual(px(pixels, 40, 40), b"\x00\xaa\x00")
        # Sibling after hidden parent starts at y = 5 + 100 + 5 = 110 (layout preserved).
        self.assertEqual(px(pixels, 10, 105), WHITE)
        self.assertEqual(px(pixels, 10, 115), BLUE)
        # Root html visibility:hidden preserves canvas background while suppressing root border.
        p2 = paint(
            "<html style='visibility:hidden;background:#224466;border:10px solid #ff0000'>"
            "<body style='margin:0'><div style='visibility:visible;width:2rem;height:2rem;background:#33aa55'></div></body></html>"
        )
        self.assertEqual(px(p2, 20, 20), b"\x33\xaa\x55")
        self.assertEqual(px(p2, 2, 2), b"\x22\x44\x66")
        self.assertEqual(px(p2, 100, 100), b"\x22\x44\x66")

    def test_css_grid_paint(self):
        pixels = paint("""
            <style>
              html, body { margin: 0; background: #ffffff; }
              .g { display: grid; width: 400px; grid-template-columns: repeat(4, 1fr);
                   grid-auto-rows: 40px; gap: 10px; background: #eeeeee; padding: 10px; }
              .hdr { grid-column: 1 / -1; background: #222244; }
              .side { grid-column: 1 / 2; grid-row: 2 / span 2; background: #228844; }
              .main { grid-column: 2 / span 3; grid-row: 2 / 3; background: #884422; }
              .sub1 { grid-area: 3 / 2 / 4 / 4; background: #442288; }
              .sub2 { background: #cc6600; }
            </style>
            <div class=g>
              <div class=hdr></div><div class=side></div><div class=main></div>
              <div class=sub1></div><div class=sub2></div>
            </div>""")
        px = lambda x, y: pixels[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # Content box starts at (10, 10); 4 cols = (400 - 30) / 4 = 92.5px each.
        # Header spans all 4 cols: (10..410, 10..50).
        self.assertEqual(px(5, 5), b"\xee\xee\xee")
        self.assertEqual(px(20, 20), b"\x22\x22\x44")
        self.assertEqual(px(405, 45), b"\x22\x22\x44")
        # Row gap at y=55 is container #eeeeee.
        self.assertEqual(px(20, 55), b"\xee\xee\xee")
        # Sidebar spans rows 2..3 (y=60..150), col 1 (x=10..102).
        self.assertEqual(px(50, 80), b"\x22\x88\x44")
        self.assertEqual(px(50, 130), b"\x22\x88\x44")
        # Main spans cols 2..4 (x=113..410), row 2 (y=60..100).
        self.assertEqual(px(200, 80), b"\x88\x44\x22")
        # sub1 in row 3, cols 2..3 (x=113..307, y=110..150); sub2 auto-placed in col 4 (x=318..410, y=110..150).
        self.assertEqual(px(200, 130), b"\x44\x22\x88")
        self.assertEqual(px(350, 130), b"\xcc\x66\x00")
        self.assertEqual(px(500, 20), WHITE)

    def test_css_grid_areas_and_auto_repeat_paint(self):
        pixels = paint("""
            <style>
              html, body { margin: 0; background: #ffffff; }
              .page { display: grid; width: 400px; grid-template-columns: 100px 1fr 80px;
                      grid-template-rows: 40px 80px 30px; gap: 10px; background: #eeeeee;
                      grid-template-areas: "hdr hdr hdr" "nav main aside" "ftr ftr ."; }
              .hdr { grid-area: hdr; background: #113366; }
              .nav { grid-area: nav; background: #227744; }
              .main { grid-area: main; background: #cc5522; }
              .aside { grid-area: aside; background: #663399; }
              .ftr { grid-area: ftr; background: #333333; }
              .cards { display: grid; width: 350px; gap: 10px; background: #dddddd;
                       grid-template-columns: repeat(auto-fit, minmax(100px, 1fr)); grid-auto-rows: 40px; }
              .c1 { background: #aa1122; }
              .c2 { background: #1166aa; }
            </style>
            <div class=page>
              <div class=hdr></div><div class=nav></div><div class=main></div>
              <div class=aside></div><div class=ftr></div>
            </div>
            <div class=cards><div class=c1></div><div class=c2></div></div>""")
        px = lambda x, y: pixels[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # Holy grail areas: hdr (0..400, 0..40), nav (0..100, 50..130), main (110..310, 50..130),
        # aside (320..400, 50..130), ftr (0..310, 140..170), empty '.' cell (320..400, 140..170).
        self.assertEqual(px(200, 20), b"\x11\x33\x66")
        self.assertEqual(px(50, 90), b"\x22\x77\x44")
        self.assertEqual(px(210, 90), b"\xcc\x55\x22")
        self.assertEqual(px(360, 90), b"\x66\x33\x99")
        self.assertEqual(px(150, 155), b"\x33\x33\x33")
        self.assertEqual(px(360, 155), b"\xee\xee\xee")
        # Cards row starts at y=170: 2 items in auto-fit expand to 170px each (0..170 and 180..350), gap 170..180.
        self.assertEqual(px(85, 190), b"\xaa\x11\x22")
        self.assertEqual(px(175, 190), b"\xdd\xdd\xdd")
        self.assertEqual(px(265, 190), b"\x11\x66\xaa")
        self.assertEqual(px(360, 190), WHITE)

    def test_linear_gradient_rendering(self):
        pixels = paint(
            "<style>:root{--g:linear-gradient(to right, currentcolor, blue);}</style>"
            + "<body style='margin:0;background:white'>"
            + "<div style='width:200px;height:40px;background:linear-gradient(to right, red 0% 25%, lime 25% 75%, blue 75% 100%)'></div>"
            + "<div style='width:200px;height:40px;background:lime linear-gradient(to right, rgba(255,0,0,1), rgba(0,0,255,0))'></div>"
            + "<div style='width:200px;height:40px;color:rgb(255,128,0);background-image:var(--g)'></div>"
            + "<div style='width:100px;height:100px;border:8px solid #222;border-radius:16px;background:linear-gradient(45deg, red, blue)'></div>"
            + "</body>"
        )
        px = lambda buf, x, y: buf[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # Hard double-position stops: red [0,50), lime [50,150), blue [150,200).
        self.assertEqual(px(pixels, 25, 20), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 100, 20), b"\x00\xff\x00")
        self.assertEqual(px(pixels, 175, 20), b"\x00\x00\xff")
        # Premultiplied alpha fade red->transparent over lime: midpoint is ~(127, 128, 0), B=0.
        r_mid, g_mid, b_mid = px(pixels, 100, 60)
        self.assertLessEqual(abs(r_mid - 127), 2)
        self.assertLessEqual(abs(g_mid - 128), 2)
        self.assertEqual(b_mid, 0)
        # var(--g) + currentcolor: left edge near (255, 128, 0), right edge near blue.
        r_l, g_l, b_l = px(pixels, 0, 100)
        self.assertGreater(r_l, 250)
        self.assertLessEqual(abs(g_l - 128), 2)
        self.assertLess(b_l, 5)
        r_r, g_r, b_r = px(pixels, 199, 100)
        self.assertLess(r_r, 5)
        self.assertGreater(b_r, 250)
        # Rounded bordered 45deg box: top-left corner clipped outside border stays white; center blends red+blue.
        self.assertEqual(px(pixels, 0, 120), WHITE)
        r_c, g_c, b_c = px(pixels, 58, 178)
        self.assertLessEqual(abs(r_c - 128), 3)
        self.assertEqual(g_c, 0)
        self.assertLessEqual(abs(b_c - 128), 3)

        # Canvas propagation & tiling from short body height=100px.
        canvas_raw = paint(
            "<html><body style='margin:0;height:100px;background:linear-gradient(to bottom, red, blue)'></body></html>"
        )
        self.assertGreater(px(canvas_raw, 50, 0)[0], 250)
        self.assertGreater(px(canvas_raw, 50, 99)[2], 250)
        # Tiled repeat at y=100 starts back at red.
        self.assertGreater(px(canvas_raw, 50, 100)[0], 250)
        self.assertGreater(px(canvas_raw, 50, 199)[2], 250)

    def test_radial_and_repeating_gradients(self):
        pixels = paint(
            "<style>:root{--rg:radial-gradient(circle closest-side at 60px 40px, currentcolor 0% 50%, blue 50% 100%);}</style>"
            + "<body style='margin:0;background:white'>"
            + "<div style='width:200px;height:40px;background:repeating-linear-gradient(to right, red 0px 20px, blue 20px 40px)'></div>"
            + "<div style='width:200px;height:80px;color:red;background-image:var(--rg)'></div>"
            + "<div style='width:160px;height:120px;background:repeating-radial-gradient(circle at right 80px bottom 60px, red 0px 15px, blue 15px 30px)'></div>"
            + "<div style='width:100px;height:60px;background:radial-gradient(circle 0px, red, blue)'></div>"
            + "<div style='width:100px;height:60px;background:repeating-radial-gradient(circle 0px, red, blue)'></div>"
            + "<div style='width:120px;height:100px;border:6px solid #222;border-radius:16px;background:lime radial-gradient(ellipse 60px 40px at 50% 50%, rgba(255,0,0,1), rgba(0,0,255,0))'></div>"
            + "</body>"
        )
        px = lambda buf, x, y: buf[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # 1) repeating-linear-gradient hard stripes: [0..20) red, [20..40) blue, [40..60) red, [60..80) blue.
        self.assertEqual(px(pixels, 10, 20), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 30, 20), b"\x00\x00\xff")
        self.assertEqual(px(pixels, 50, 20), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 70, 20), b"\x00\x00\xff")
        # 2) radial-gradient circle closest-side at (60, 40) on 200x80 (y=40..120): r=40, 50%=20px.
        # Center (60, 80) is red; (70, 80) d=10 red; (90, 80) d=30 blue.
        self.assertEqual(px(pixels, 60, 80), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 70, 80), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 90, 80), b"\x00\x00\xff")
        # 3) repeating-radial-gradient 4-value position right 80px bottom 60px -> center (80, 60) in box (y=120..240 -> global (80, 180)).
        # d=0.5 red, d=20.5 blue, d=35.5 (wraps to 5.5) red, d=50.5 (wraps to 20.5) blue.
        self.assertEqual(px(pixels, 80, 180), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 100, 180), b"\x00\x00\xff")
        self.assertEqual(px(pixels, 115, 180), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 130, 180), b"\x00\x00\xff")
        # 4) Degenerate radial-gradient(circle 0px, red, blue) -> solid blue (last stop).
        self.assertEqual(px(pixels, 50, 270), b"\x00\x00\xff")
        # 5) Degenerate repeating-radial-gradient(circle 0px, red, blue) -> solid average (128, 0, 128).
        self.assertEqual(px(pixels, 50, 330), b"\x80\x00\x80")
        # 6) Rounded bordered premultiplied radial ellipse over lime (y=360..472): corner clipped white, center near red, outer lime.
        self.assertEqual(px(pixels, 0, 360), WHITE)
        r_c, g_c, b_c = px(pixels, 66, 416)
        self.assertGreater(r_c, 248)
        self.assertLess(g_c, 8)
        self.assertEqual(b_c, 0)
        r_e, g_e, b_e = px(pixels, 124, 416)
        self.assertLessEqual(r_e, 7)
        self.assertGreaterEqual(g_e, 248)
        self.assertEqual(b_e, 0)
        r_e2, g_e2, b_e2 = px(pixels, 125, 416)
        self.assertLess(r_e2, 5)
        self.assertGreater(g_e2, 250)
        self.assertEqual(b_e2, 0)

    def test_conic_and_repeating_conic_gradients(self):
        pixels = paint(
            "<style>:root{--cg:conic-gradient(from 90deg, red 0% 25%, lime 25% 50%, blue 50% 75%, yellow 75% 100%);}</style>"
            + "<body style='margin:0;background:white'>"
            # 1) Basic 4-quadrant conic pie (y=0..100, center (50, 50))
            + "<div style='width:100px;height:100px;background:conic-gradient(red 0deg 90deg, lime 90deg 180deg, blue 180deg 270deg, yellow 270deg 360deg)'></div>"
            # 2) Rotated from 90deg via var(--cg) (y=100..200, center (50, 150))
            + "<div style='width:100px;height:100px;background-image:var(--cg)'></div>"
            # 3) repeating-conic-gradient checkerboard tiled 40x40 (y=200..280)
            + "<div style='width:80px;height:80px;background:repeating-conic-gradient(#222 0% 25%, #eee 0% 50%) 0 0 / 40px 40px repeat'></div>"
            # 4) Off-center at right 40px bottom 40px + currentcolor + turn stops (y=280..380, box 120x100 -> center (80, 60) -> global (80, 340))
            + "<div style='width:120px;height:100px;color:red;background:conic-gradient(from 0 at right 40px bottom 40px, currentcolor 0turn 0.5turn, blue 0.5turn 1turn)'></div>"
            # 5) Out-of-range signed stops red -90deg -> blue 90deg (y=380..480, center (50, 430)): 0deg is 50/50 purple, 90deg..360deg is solid blue
            + "<div style='width:100px;height:100px;background:conic-gradient(red -90deg, blue 90deg)'></div>"
            # 6) Degenerate repeating-conic-gradient(red 0deg, blue 0deg) (y=480..540) -> average (128, 0, 128)
            + "<div style='width:100px;height:60px;background:repeating-conic-gradient(red 0deg, blue 0deg)'></div>"
            + "</body>"
        )
        px = lambda buf, x, y: buf[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # 1) Basic pie quadrants around (50, 50): TR red, BR lime, BL blue, TL yellow
        self.assertEqual(px(pixels, 75, 25), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 75, 75), b"\x00\xff\x00")
        self.assertEqual(px(pixels, 25, 75), b"\x00\x00\xff")
        self.assertEqual(px(pixels, 25, 25), b"\xff\xff\x00")
        # 2) Rotated from 90deg around (50, 150): BR red, BL lime, TL blue, TR yellow
        self.assertEqual(px(pixels, 75, 175), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 25, 175), b"\x00\xff\x00")
        self.assertEqual(px(pixels, 25, 125), b"\x00\x00\xff")
        self.assertEqual(px(pixels, 75, 125), b"\xff\xff\x00")
        # 3) Checkerboard 40x40 tiles (y=200..280):
        # Within each 40x40 tile (center 20,20): TR/BL = #222 (0..25%, 50..75%), BR/TL = #eee (25..50%, 75..100%)
        self.assertEqual(px(pixels, 30, 210), b"\x22\x22\x22")
        self.assertEqual(px(pixels, 10, 210), b"\xee\xee\xee")
        self.assertEqual(px(pixels, 70, 250), b"\x22\x22\x22")
        self.assertEqual(px(pixels, 50, 250), b"\xee\xee\xee")
        # 4) Off-center (80, 340): right half (x > 80) red, left half (x < 80) blue
        self.assertEqual(px(pixels, 100, 340), b"\xff\x00\x00")
        self.assertEqual(px(pixels, 40, 340), b"\x00\x00\xff")
        # 5) Out-of-range signed stops (y=380..480, center (50, 430)):
        # Just right of 12 o'clock (51, 390) ~ 1.4deg -> ~50.8% from -90..90 -> near (125, 0, 130)
        r_top, g_top, b_top = px(pixels, 51, 390)
        self.assertTrue(120 <= r_top <= 132 and g_top == 0 and 123 <= b_top <= 135)
        # Left half (25, 430) = 270deg >= 90deg -> solid blue
        self.assertEqual(px(pixels, 25, 430), b"\x00\x00\xff")
        # 6) Degenerate repeating-conic-gradient -> solid average (128, 0, 128)
        self.assertEqual(px(pixels, 50, 510), b"\x80\x00\x80")

    def test_background_clip_origin_size_position_repeat(self):
        html = (
            "<style>:root{--tile:40px 20px;}</style>"
            "<body style='margin:0;background:#fff;font-size:20px'>"
            # 1) background-clip: padding-box with semi-transparent border over white canvas (y=0..110)
            + "<div style='width:120px;height:60px;padding:15px;border:10px solid rgba(0,0,255,0.5);background-color:red;background-clip:padding-box'></div>"
            # 2) background-clip: content-box (y=110..210)
            + "<div style='width:100px;height:40px;padding:20px;border:10px solid #222;background-color:#0f0;background-clip:content-box'></div>"
            # 3) background-origin: border-box vs content-box with no-repeat (y=210..290)
            + "<div style='width:100px;height:40px;padding:10px;border:10px solid rgba(0,0,0,0.4);background-image:linear-gradient(to right, red 0% 50%, blue 50% 100%);background-origin:content-box;background-repeat:no-repeat'></div>"
            # 4) background-size + 4-value background-position + no-repeat (y=290..390)
            + "<div style='width:200px;height:100px;background-color:#ddd;background-image:linear-gradient(to right, red 0% 50%, blue 50% 100%);background-size:var(--tile);background-repeat:no-repeat;background-position:right 25% bottom 15px'></div>"
            # 5) background-repeat: repeat-x with position-x/y + shorthand reset (y=390..450)
            + "<div style='width:200px;height:60px;background-color:#eee;background-image:linear-gradient(to right, red 0% 50%, blue 50% 100%);background-size:40px 20px;background-repeat:repeat-x;background-position-x:10px;background-position-y:center'></div>"
            # 6) full shorthand + reset + rounded background-clip: content-box (y=450..550)
            + "<div style='width:100px;height:40px;padding:20px;border:10px solid #222;border-radius:24px;background-size:10px 10px;background-repeat:no-repeat;background:#ff8800 linear-gradient(to right, red 0% 50%, blue 50% 100%) center / 60px 20px no-repeat content-box content-box'></div>"
            + "</body>"
        )
        pixels = paint(html)
        px = lambda buf, x, y: buf[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
        # 1) Border at (5, 50) blends blue@0.5 over WHITE (not red!): (127, 127, 255)
        self.assertEqual(px(pixels, 5, 50), bytes((127, 127, 255)))
        # Inside padding-box at (15, 50): pure red
        self.assertEqual(px(pixels, 15, 50), RED)
        # 2) Padding at (15, 160) stays white; content at (35, 160) is lime
        self.assertEqual(px(pixels, 15, 160), WHITE)
        self.assertEqual(px(pixels, 35, 160), b"\x00\xff\x00")
        # 3) content-box origin [20..120) x [230..270) with no-repeat: padding at (15, 250) stays white,
        # left half of content (40, 250) is red, right half (100, 250) is blue.
        self.assertEqual(px(pixels, 15, 250), WHITE)
        self.assertEqual(px(pixels, 40, 250), RED)
        self.assertEqual(px(pixels, 100, 250), BLUE)
        # 4) 200x100 with 40x20 tile at right 25% bottom 15px -> x = (200-40)*0.75 = 120..160, y = 290 + (100-20-15) = 355..375
        self.assertEqual(px(pixels, 10, 360), bytes((0xdd, 0xdd, 0xdd)))
        self.assertEqual(px(pixels, 130, 365), RED)
        self.assertEqual(px(pixels, 150, 365), BLUE)
        self.assertEqual(px(pixels, 170, 365), bytes((0xdd, 0xdd, 0xdd)))
        # 5) repeat-x at x=10, y=center (410..430): y=400 stays #eee, x=5 (wrapped left tile [30..40)) is blue, x=15 is red, x=55 is red
        self.assertEqual(px(pixels, 20, 400), bytes((0xee, 0xee, 0xee)))
        self.assertEqual(px(pixels, 5, 420), BLUE)
        self.assertEqual(px(pixels, 15, 420), RED)
        self.assertEqual(px(pixels, 55, 420), RED)
        # 6) Rounded box with content-box clip & origin: padding at (15, 500) is white,
        # outer content at (35, 500) is #ff8800, centered 60x20 tile [50..110) x [490..510): (60, 500) red, (95, 500) blue.
        self.assertEqual(px(pixels, 15, 500), WHITE)
        self.assertEqual(px(pixels, 35, 500), bytes((0xff, 0x88, 0x00)))
        self.assertEqual(px(pixels, 60, 500), RED)
        self.assertEqual(px(pixels, 95, 500), BLUE)

        # Canvas background with size + position + no-repeat
        canvas_pixels = paint(
            "<html style='height:200px;background:#eef linear-gradient(to right, red 0% 50%, blue 50% 100%) center / 100px 60px no-repeat'><body style='margin:0'></body></html>"
        )
        # Root box is 800x200 -> centered 100x60 tile is [350..450) x [70..130)
        self.assertEqual(px(canvas_pixels, 10, 10), bytes((0xee, 0xee, 0xff)))
        self.assertEqual(px(canvas_pixels, 375, 100), RED)
        self.assertEqual(px(canvas_pixels, 425, 100), BLUE)
        self.assertEqual(px(canvas_pixels, 400, 300), bytes((0xee, 0xee, 0xff)))

    def test_reject_without_output(self):
        nested_layers = "<div style='opacity:0.5'>" * 9 + "</div>" * 9
        for source in ("", "<div>", DOCTYPE + "text", DOCTYPE + "<div style='width:50ch'>",
                       DOCTYPE + "<div style='margin:-2px'>",
                       DOCTYPE + "<div style='padding:-2px'>",
                       DOCTYPE + "<div style='box-sizing:invalid'>",
                       DOCTYPE + "<div style='border-style:wavy'>",
                       DOCTYPE + "<div style='width:20px;height:20px;border:4px dashed red;border-radius:6px'>",
                       DOCTYPE + "<div style='width:20px;height:20px;outline:4px dotted red;border-radius:6px'>",
                       DOCTYPE + "<div style='width:20px;height:20px;border-top:2px solid red;border-left:2px solid blue'>",
                       DOCTYPE + "<div style='width:40px;height:40px;border-top:4px solid red;border-bottom:4px solid blue;border-radius:10px'>",
                       DOCTYPE + "<div style='border-radius:-5px'>",
                       DOCTYPE + "<div style='border-radius:10px /'>",
                       DOCTYPE + "<div style='border-radius:10px / 20px / 30px'>",
                       DOCTYPE + "<div style='border-top-left-radius:1px 2px 3px'>",
                       DOCTYPE + "<body style='margin:0'><div style='width:80px;height:80px;border-radius:20px;overflow:hidden'><div style='width:80px;height:80px;border-radius:10px;overflow:hidden'></div></div></body>",
                       DOCTYPE + "<div style='overflow:scroll'>",
                       DOCTYPE + "<div style='overflow:auto'>",
                       DOCTYPE + "<div style='overflow:hidden visible'>",
                       DOCTYPE + "<div style='overflow-x:hidden'>",
                       DOCTYPE + "<div style='display:flex;flex-wrap:sideways'>",
                       DOCTYPE + "<div style='display:flex;flex-flow:row column'>",
                       DOCTYPE + "<div style='display:flex;align-content:baseline'>",
                       DOCTYPE + "<div style='display:flex;align-items:baseline'>",
                       DOCTYPE + "<div style='order:1.5'>",
                       DOCTYPE + "<div style='flex-grow:-1'>",
                       DOCTYPE + "<body style='margin:0'><div style='display:flex;width:100px;justify-content:center'><div style='flex:0 0 80px;height:20px'></div><div style='flex:0 0 50px;height:20px'></div></div></body>",
                       DOCTYPE + "<div style='display:inline-grid'>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:minmax(1fr,100px)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:repeat(0,1fr)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:repeat(auto-fill,1fr)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:repeat(auto-fit,auto)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:repeat(auto-fill,50px) repeat(auto-fit,50px)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:1fr repeat(auto-fill,50px)'>",
                       DOCTYPE + "<div style='display:grid;grid-template-areas:\"a a\" \"a b\"'>",
                       DOCTYPE + "<div style='display:grid;grid-template-areas:\"a b\" \"c\"'>",
                       DOCTYPE + "<div style='display:grid;grid-template-areas:\"a b\"'><div style='grid-area:missing'></div></div>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:[a] 100px [b]'>",
                       DOCTYPE + "<div style='display:grid'><div style='grid-column:0'></div></div>",
                       DOCTYPE + "<div style='display:grid'><div style='grid-row:span 0'></div></div>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:100px'>hello</div>",
                       DOCTYPE + "<div style='display:grid;position:relative;grid-template-columns:100px 100px'><div style='position:absolute;grid-column:2;width:20px;height:20px'></div></div>",
                       DOCTYPE + "<div style='display:grid;grid-template-columns:200px'><div style='justify-self:center'><div style='width:40px;height:20px'></div></div></div>",
                       DOCTYPE + "<div style='background-image:linear-gradient(red)'>",
                       DOCTYPE + "<div style='background-image:linear-gradient(to top bottom, red, blue)'>",
                       DOCTYPE + "<div style='background-image:linear-gradient(45, red, blue)'>",
                       DOCTYPE + "<div style='background-image:radial-gradient(50%, red, blue)'>",
                       DOCTYPE + "<div style='background-image:radial-gradient(ellipse 50px, red, blue)'>",
                       DOCTYPE + "<div style='background-image:radial-gradient(circle at top 20px, red, blue)'>",
                       DOCTYPE + "<div style='background-image:repeating-linear-gradient(red)'>",
                       DOCTYPE + "<div style='background-image:repeating-radial-gradient(circle, red)'>",
                       DOCTYPE + "<div style='background-image:conic-gradient(red)'>",
                       DOCTYPE + "<div style='background-image:conic-gradient(red 10px, blue 20px)'>",
                       DOCTYPE + "<div style='background-image:conic-gradient(at 50% 50% from 45deg, red, blue)'>",
                       DOCTYPE + "<div style='background-image:conic-gradient(in oklch, red, blue)'>",
                       DOCTYPE + "<div style='background-image:repeating-conic-gradient(red)'>",
                       DOCTYPE + "<div style='background-image:url(x.png)'>",
                       DOCTYPE + "<div style='background-image:linear-gradient(red, blue), linear-gradient(lime, black)'>",
                       DOCTYPE + "<div style='background-image:linear-gradient(red, 50%, blue)'>",
                       DOCTYPE + "<div style='background-image:linear-gradient(in oklch, red, blue)'>",
                       DOCTYPE + "<div style='background-image:linear-gradient(red, orange, yellow, green, blue, indigo, violet, white, black)'>",
                       DOCTYPE + "<div style='background:red blue'>",
                       DOCTYPE + "<div style='background-clip:text'>",
                       DOCTYPE + "<div style='background-clip:border-box, padding-box'>",
                       DOCTYPE + "<div style='background-origin:border-box padding-box'>",
                       DOCTYPE + "<div style='background-size:-10px'>",
                       DOCTYPE + "<div style='background-size:cover contain'>",
                       DOCTYPE + "<div style='background-size:10px 20px 30px'>",
                       DOCTYPE + "<div style='background-repeat:space'>",
                       DOCTYPE + "<div style='background-repeat:round'>",
                       DOCTYPE + "<div style='background-repeat:repeat-x no-repeat'>",
                       DOCTYPE + "<div style='background-position:top 10px'>",
                       DOCTYPE + "<div style='background-position:10px 20px 30px'>",
                       DOCTYPE + "<div style='background-position-x:top'>",
                       DOCTYPE + "<div style='background-position-y:left'>",
                       DOCTYPE + "<div style='background:/ cover'>",
                       DOCTYPE + "<div style='background:fixed red'>",
                       DOCTYPE + "<div style='background:border-box padding-box content-box'>",
                       DOCTYPE + "<div style='background:red, blue'>",
                       DOCTYPE + "<div style='box-shadow:10px'>",
                       DOCTYPE + "<div style='box-shadow:10px 10px -4px #000'>",
                       DOCTYPE + "<div style='box-shadow:10px inset 10px #000'>",
                       DOCTYPE + "<div style='box-shadow:10px 10px #000,'>",
                       DOCTYPE + "<div style='box-shadow:10% 10px #000'>",
                       DOCTYPE + "<div style='box-shadow:1px 1px #000, 2px 2px #000, 3px 3px #000, 4px 4px #000, 5px 5px #000'>",
                       DOCTYPE + "<div style='position:center'>",
                       DOCTYPE + "<div style='top:-5px'>",
                       DOCTYPE + "<div style='z-index:1.5'>",
                       DOCTYPE + "<body style='margin:0'><div style='position:relative;right:10px;width:20px;height:20px'></div></body>",
                       DOCTYPE + "<body style='margin:0'><div style='position:absolute;top:0;left:0'><div style='width:20px;height:20px'></div></div></body>",
                       DOCTYPE + "<style>div{--u:25ch;width:var(--u)}</style><div></div>",
                       DOCTYPE + "<style>div{--u:revert;color:var(--u, red)}</style><div></div>",
                       DOCTYPE + "<style>div{--n:10;width:var(--n)px}</style><div></div>",
                       DOCTYPE + "<div style='opacity:50px'>",
                       DOCTYPE + "<div style='opacity:auto'>",
                       DOCTYPE + "<div style='opacity:0.5 0.5'>",
                       DOCTYPE + "<div style='font-size:-1px'>",
                       DOCTYPE + "<div style='font-size:10vw'>",
                       DOCTYPE + "<div style='visibility:collapse'>",
                       DOCTYPE + "<div style='width:calc(10px+20px)'>",
                       DOCTYPE + "<div style='width:calc(10px * 2px)'>",
                       DOCTYPE + "<div style='width:calc(10px / 0)'>",
                        DOCTYPE + "<div style='margin:calc(5px - 20px)'>",
                        DOCTYPE + "<div style='line-height:-1'>",
                        DOCTYPE + "<div style='line-height:-5px'>",
                        DOCTYPE + "<div style='text-align:justify'>",
                        DOCTYPE + "<div style='vertical-align:super'>",
                        DOCTYPE + "<div><span></span></div>",
                        DOCTYPE + "<style>html,body{margin:0}.b{display:inline-block;width:20px;height:20px}</style><div><div class=b></div></div>",
                        DOCTYPE + "<style>html,body{margin:0}.c{font-size:0}.b{display:inline-block;width:20px;height:20px}</style><div class=c><div class=b></div><div></div></div>",
                        DOCTYPE + "<div style='width:20px;height:20px;transform:rotate(45deg)'>",
                        DOCTYPE + "<div style='width:20px;height:20px;transform:skew(10deg)'>",
                        DOCTYPE + "<div style='width:20px;height:20px;transform:scale(-1)'>",
                        DOCTYPE + "<div style='width:20px;height:20px;transform:matrix(0,1,-1,0,0,0)'>",
                        DOCTYPE + "<div style='width:20px;height:20px;transform:translate3d(0,0,5px)'>",
                        DOCTYPE + "<div style='width:20px;height:20px;transform:scale(2);transform-origin:50% 50% 5px'>",
                        DOCTYPE + "<body style='margin:0'><div style='width:20px;height:20px;transform:translate(-30px,0)'></div></body>",
                        DOCTYPE + "<div style='width:40px;height:40px;border-radius:5px;transform:scale(2);transform-origin:0 0'>",
                        DOCTYPE + "<div style='width:40px;height:40px;box-shadow:2px 2px 0 #000;transform:scale(2);transform-origin:0 0'>",
                        DOCTYPE + "<div style='width:40px;height:40px;background:linear-gradient(red,blue);transform:scale(2);transform-origin:0 0'>",
                        DOCTYPE + "<div style='width:40px;height:40px;border:1px solid #000;transform:scale(0.5);transform-origin:0 0'>",
                        DOCTYPE + "<body style='margin:0'>" + nested_layers + "</body>"):
            with self.subTest(source=source):
                result = invoke(source)
                self.assertEqual((result.returncode, result.stdout), (65, b""))
        result = invoke(DOCTYPE, "ignored")
        self.assertEqual((result.returncode, result.stdout), (64, b""))

    def test_box_shadow_paint(self):
        # 1) Exact outer sharp shadow + inset shadow + border + multi-layer front-to-back order.
        # Box at (20, 20) 40x30 (x=[20..60), y=[20..50)) with 2px solid black border (inner [22..58) x [22..48)):
        # - outer shadow 1 (top): 0 0 0 4px red -> [16..64) x [16..54) outside box
        # - outer shadow 2 (bottom): 0 0 0 8px blue -> [12..68) x [12..58) outside shadow 1
        # - inset shadow: 4px 0 0 0 lime -> inside inner [22..26) x [22..48)
        pixels = paint(
            "<style>body{margin:0;background:#fff}"
            ".b{margin:20px;width:36px;height:26px;border:2px solid #000;background:#fff;"
            "box-shadow:0 0 0 4px #f00, 0 0 0 8px #00f, inset 4px 0 0 0 #0f0}</style>"
            "<div class=b></div>"
        )
        def px(x, y):
            o = (y * WIDTH + x) * 3
            return pixels[o:o + 3]
        self.assertEqual(px(14, 30), b"\x00\x00\xff")  # outer bottom blue ring
        self.assertEqual(px(18, 30), b"\xff\x00\x00")  # outer top red ring
        self.assertEqual(px(20, 30), b"\x00\x00\x00")  # black border
        self.assertEqual(px(23, 30), b"\x00\xff\x00")  # inset lime strip inside padding box
        self.assertEqual(px(40, 30), b"\xff\xff\xff")  # white interior
        self.assertEqual(px(5, 5), b"\xff\xff\xff")    # untouched canvas

        # 2) Blurred outer shadow over transparent box verifies border-box cutout + Gaussian falloff.
        blur_pixels = paint(
            "<style>body{margin:0;background:#fff}"
            ".b{margin:40px;width:40px;height:40px;background:transparent;"
            "box-shadow:0 0 16px rgba(0,0,0,0.5)}</style>"
            "<div class=b></div>"
        )
        def bpx(x, y):
            o = (y * WIDTH + x) * 3
            return blur_pixels[o:o + 3]
        self.assertEqual(bpx(60, 60), b"\xff\xff\xff")  # center cut out (pure white)
        near = bpx(82, 60)[0]
        far = bpx(90, 60)[0]
        self.assertTrue(160 < near < far < 255)

    def test_inline_block_atomic_paint_and_alignment(self):
        # Centered inline-blocks with overlapping box-shadow verify atomic CSS 2.1 App E step 7.2 paint order:
        # b2's green fill paints over b1's blue shadow extending right by 15px.
        pixels = paint(
            "<style>html,body{margin:0;background:#fff}"
            ".c{width:200px;font-size:0;line-height:0;text-align:center;background:#eee}"
            ".b1{display:inline-block;width:40px;height:40px;background:#f00;box-shadow:15px 0 0 0 #00f}"
            ".b2{display:inline-block;width:40px;height:20px;background:#0f0;vertical-align:bottom}</style>"
            "<div class=c><div class=b1></div><div class=b2></div></div>"
        )
        def px(x, y):
            o = (y * WIDTH + x) * 3
            return pixels[o:o + 3]
        # Row width = 80px centered in 200px -> x=[60..100) for b1, x=[100..140) for b2 (y=[20..40))
        self.assertEqual(px(50, 10), b"\xee\xee\xee")   # left container background
        self.assertEqual(px(80, 10), b"\xff\x00\x00")   # b1 red
        self.assertEqual(px(105, 10), b"\x00\x00\xff")  # b1 shadow visible above b2 (y=10)
        self.assertEqual(px(105, 30), b"\x00\xff\x00")  # b2 green paints atomically on top of b1's shadow!

    def test_css_2d_transforms_paint(self):
        # 1) Stacking context isolation (transformed #t traps #child z-index:100 under #after z-index:1),
        #    scaled integer border (#sc has 2px * 2 = 4px border), overflow clip on scaled box (#cl),
        #    and scale(0) collapse (#z0 paints nothing).
        pixels = paint(
            "<style>body{margin:0;background:#fff}"
            "#t{position:absolute;left:20px;top:20px;width:80px;height:80px;background:#f00;transform:translate(20px,20px)}"
            "#child{position:relative;z-index:100;width:50px;height:50px;background:#0f0}"
            "#after{position:absolute;left:50px;top:50px;z-index:1;width:80px;height:80px;background:#00f}"
            "#sc{position:absolute;left:200px;top:20px;width:40px;height:30px;background:#ff0;border:2px solid #000;"
            "transform:scale(2);transform-origin:0 0}"
            "#z0{position:absolute;left:350px;top:20px;width:40px;height:40px;background:#f0f;transform:scale(0)}"
            "</style>"
            "<div id=t><div id=child></div></div><div id=after></div><div id=sc></div><div id=z0></div>"
        )
        def px(x, y):
            o = (y * WIDTH + x) * 3
            return pixels[o:o + 3]
        self.assertEqual(px(45, 45), b"\x00\xff\x00")   # #child inside #t outside #after
        self.assertEqual(px(60, 60), b"\x00\x00\xff")   # #after (z=1) paints OVER #child (z=100 inside #t SC)
        self.assertEqual(px(100, 100), b"\x00\x00\xff") # #after outside #t
        self.assertEqual(px(202, 22), b"\x00\x00\x00")  # scaled 4px border at x=200..204
        self.assertEqual(px(205, 25), b"\xff\xff\x00")  # scaled interior at x=204..284
        self.assertEqual(px(360, 30), b"\xff\xff\xff")  # scale(0) box suppressed

    def test_img_replaced_paint(self):
        import base64
        import struct
        import zlib

        def chunk(kind, payload):
            crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

        def make_png_url(w, h, bit_depth, color_type, raw_rows, *, plte=None, trns=None):
            raw = b"".join(b"\x00" + r for r in raw_rows)
            parts = [
                b"\x89PNG\r\n\x1a\n",
                chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bit_depth, color_type, 0, 0, 0)),
            ]
            if plte is not None:
                parts.append(chunk(b"PLTE", plte))
            if trns is not None:
                parts.append(chunk(b"tRNS", trns))
            parts.append(chunk(b"IDAT", zlib.compress(raw)))
            parts.append(chunk(b"IEND", b""))
            return "data:image/png;base64," + base64.b64encode(b"".join(parts)).decode()

        # 2x1 RGBA PNG: left=red(255,0,0,255), right=blue(0,0,255,255)
        url_2x1 = make_png_url(2, 1, 8, 6, [bytes([255, 0, 0, 255, 0, 0, 255, 255])])
        # 2x1 semi-transparent RGBA PNG: left=(200,100,50,128), right=(0,0,0,0)
        url_alpha = make_png_url(2, 1, 8, 6, [bytes([200, 100, 50, 128, 0, 0, 0, 0])])
        # 2x1 Indexed PNG with partial tRNS: idx 0 = (0,255,0,0) transparent, idx 1 = (10,20,30,255) opaque
        url_indexed = make_png_url(2, 1, 8, 3, [bytes([0, 1])], plte=bytes([0, 255, 0, 10, 20, 30]), trns=bytes([0]))

        pixels = paint(
            "<style>body{margin:0;background:rgb(40,80,120)}img{display:block}</style>"
            # y=0..4: 2x1 upscaled to 8x4 (exact Skia bilinear ramp verified 0-pixel-diff against Chrome 158)
            f'<img style="width:8px;height:4px" src="{url_2x1}">'
            # y=4..5: 1:1 alpha composited over rgb(40,80,120) -> (120,90,85) and untouched (40,80,120)
            f'<img src="{url_alpha}">'
            # y=5..6: Indexed + partial tRNS: x=0 transparent -> (40,80,120), x=1 opaque -> (10,20,30)
            f'<img src="{url_indexed}">'
            # y=6..26: rounded 20x20 red/blue image with 2px black border and 6px radius (corners clipped!)
            f'<img style="width:20px;height:20px;border:2px solid #000;border-radius:6px" src="{url_2x1}">'
            # y=30..34: visibility:hidden must not paint
            f'<img style="position:absolute;left:40px;top:30px;width:8px;height:4px;visibility:hidden" src="{url_2x1}">'
            # y=30..34 at x=60..64: opacity:0.5 red/blue over rgb(40,80,120)
            f'<img style="position:absolute;left:60px;top:30px;width:4px;height:4px;opacity:0.5" src="{url_2x1}">'
        )
        def px(x, y):
            o = (y * WIDTH + x) * 3
            return pixels[o:o + 3]

        # Exact Chrome 158 Skia bilinear ramp on row y=0..3:
        expected_ramp = [
            b"\xff\x00\x00", b"\xff\x00\x00", b"\xdf\x00\x1f", b"\x9f\x00\x5f",
            b"\x5f\x00\x9f", b"\x1f\x00\xdf", b"\x00\x00\xff", b"\x00\x00\xff",
        ]
        for x, exp in enumerate(expected_ramp):
            self.assertEqual(px(x, 0), exp)
            self.assertEqual(px(x, 3), exp)
        # Alpha over rgb(40,80,120):
        self.assertEqual(px(0, 4), bytes([120, 90, 85]))
        self.assertEqual(px(1, 4), bytes([40, 80, 120]))
        # Indexed + partial tRNS:
        self.assertEqual(px(0, 5), bytes([40, 80, 120]))
        self.assertEqual(px(1, 5), bytes([10, 20, 30]))
        # Rounded bordered img at y=6..30, x=0..24:
        self.assertEqual(px(0, 6), bytes([40, 80, 120]))   # outer corner clipped to canvas
        self.assertEqual(px(10, 6), b"\x00\x00\x00")       # top border
        self.assertEqual(px(4, 15), b"\xff\x00\x00")       # left red interior
        self.assertEqual(px(19, 15), b"\x00\x00\xff")      # right blue interior
        # visibility:hidden suppressed:
        self.assertEqual(px(42, 31), bytes([40, 80, 120]))
        # opacity:0.5 red over rgb(40,80,120) -> ~(148,40,60):
        r, g, b = px(60, 31)
        self.assertTrue(146 <= r <= 149 and 39 <= g <= 41 and 59 <= b <= 61)

        # Fail-closed refusal on remote img URL -> exit 65, zero output.
        refused = invoke(DOCTYPE + '<img style="display:block" src="https://example.invalid/x.png">')
        self.assertEqual(refused.returncode, 65)
        self.assertEqual(refused.stdout, b"")

    def test_inline_jpeg_images(self):
        from .jpeg_decode import FIXTURES, PROGRESSIVE_JPEG_B64
        quad_420_b64 = next(jb64 for name, _, _, _, jb64, _ in FIXTURES if name == "quad_32x32_420")
        url_jpg = "data:image/jpeg;base64," + quad_420_b64
        url_jpg_alias = "DATA:image/JPG;charset=utf-8;base64," + quad_420_b64
        pixels = paint(
            "<style>body{margin:0;background:rgb(40,80,120)}img{display:block}</style>"
            # y=0..32: intrinsic 32x32 4:2:0 four-quadrant JPEG (red, green, blue, yellow)
            f'<img src="{url_jpg}">'
            # y=32..64: scaled 64x32 with image/jpg MIME alias + 2px black border & 6px radius
            f'<img style="width:64px;height:32px;border:2px solid #000;border-radius:6px" src="{url_jpg_alias}">'
        )
        def px(x, y):
            o = (y * WIDTH + x) * 3
            return pixels[o:o + 3]

        # Four solid quadrant interiors at 1:1 intrinsic 32x32 (0/3072 differing bytes vs Chrome 158):
        self.assertEqual(px(4, 4), bytes([220, 40, 41]))    # top-left red
        self.assertEqual(px(24, 4), bytes([40, 179, 60]))   # top-right green
        self.assertEqual(px(4, 24), bytes([41, 80, 220]))   # bottom-left blue
        self.assertEqual(px(24, 24), bytes([231, 200, 31])) # bottom-right yellow
        # Fancy triangle upsampling boundary at x=15,16 matches Chrome 158 / libjpeg-turbo:
        self.assertEqual(px(15, 4), bytes([167, 68, 37]))
        self.assertEqual(px(16, 4), bytes([93, 151, 64]))
        # Scaled + rounded bordered JPEG at y=32..68, x=0..68:
        self.assertEqual(px(0, 32), bytes([40, 80, 120]))   # outer rounded corner clipped to canvas
        self.assertEqual(px(30, 32), b"\x00\x00\x00")       # top border
        self.assertEqual(px(10, 40), bytes([220, 40, 41]))  # scaled top-left red
        self.assertEqual(px(55, 58), bytes([231, 200, 31])) # scaled bottom-right yellow

        # Fail-closed refusal on progressive SOF2 JPEG -> exit 65, zero output.
        prog_url = "data:image/jpeg;base64," + PROGRESSIVE_JPEG_B64
        refused = invoke(DOCTYPE + f'<img style="display:block" src="{prog_url}">')
        self.assertEqual(refused.returncode, 65)
        self.assertEqual(refused.stdout, b"")

    def test_inline_gif_images(self):
        from .gif_decode import FIXTURES
        by_name = {name: gb64 for name, _, _, gb64, _ in FIXTURES}
        pixels = paint(
            "<style>body{margin:0;background:rgb(40,80,120)}img{display:block}</style>"
            # y=0..16: intrinsic 16x16 4-color GCT GIF
            f'<img src="data:image/gif;base64,{by_name["quad_16x16_gct"]}">'
            # y=16..34: 24x18 transparent GIF89a over rgb(40,80,120) background
            f'<img src="DATA:image/GIF;charset=utf-8;base64,{by_name["transparent_24x18"]}">'
            # y=34..61: 33x27 4-pass interlaced transparent GIF89a
            f'<img src="data:image/gif;base64,{by_name["interlaced_33x27"]}">'
            # y=61..71: 12x10 sub-frame (3,2,5,4) LCT GIF89a
            f'<img src="data:image/gif;base64,{by_name["subframe_lct_12x10"]}">'
            # y=71..107: scaled 32x32 quad GIF with 2px black border & 6px radius
            f'<img style="width:32px;height:32px;border:2px solid #000;border-radius:6px" src="data:image/gif;base64,{by_name["quad_16x16_gct"]}">'
        )
        def px(x, y):
            o = (y * WIDTH + x) * 3
            return pixels[o:o + 3]

        bg = bytes([40, 80, 120])
        # Intrinsic 16x16 GCT four-quadrant GIF (0-diff vs Chrome 158):
        self.assertEqual(px(2, 2), bytes([220, 40, 40]))
        self.assertEqual(px(12, 2), bytes([40, 180, 60]))
        self.assertEqual(px(2, 12), bytes([40, 80, 220]))
        self.assertEqual(px(12, 12), bytes([230, 200, 30]))
        # Transparent GIF89a composited over body background:
        self.assertEqual(px(0, 16), bg)                     # (0, 0) transparent -> bg
        self.assertEqual(px(1, 16), bytes([255, 64, 32]))   # (1, 0) opaque palette 1
        # Interlaced 33x27 transparent GIF (0-diff vs Chrome 158):
        self.assertEqual(px(0, 34), bytes([0, 0, 0]))       # pass 0 row 0, idx 0
        self.assertEqual(px(1, 35), bytes([84, 92, 148]))   # pass 3 row 1, idx (7+13)%64=20
        # Sub-frame (left=3, top=2, w=5, h=4) LCT GIF:
        self.assertEqual(px(0, 61), bg)                     # outside sub-frame -> transparent bg
        self.assertEqual(px(3, 63), bytes([255, 0, 0]))     # sub-frame (0, 0) red
        self.assertEqual(px(4, 63), bytes([0, 255, 0]))     # sub-frame (1, 0) green
        self.assertEqual(px(5, 63), bg)                     # sub-frame (2, 0) transparent index 2 -> bg
        self.assertEqual(px(6, 63), bytes([255, 255, 0]))   # sub-frame (3, 0) yellow
        # Scaled + rounded bordered GIF at y=71..107, x=0..36:
        self.assertEqual(px(0, 71), bg)                     # outer rounded corner clipped to canvas
        self.assertEqual(px(16, 71), b"\x00\x00\x00")       # top border
        self.assertEqual(px(6, 77), bytes([220, 40, 40]))   # top-left red
        self.assertEqual(px(28, 99), bytes([230, 200, 30])) # bottom-right yellow

        # Fail-closed refusal on corrupt/truncated GIF -> exit 65, zero output.
        refused = invoke(DOCTYPE + '<img style="display:block" src="data:image/gif;base64,R0lGODlhAQABAAAA">')
        self.assertEqual(refused.returncode, 65)
        self.assertEqual(refused.stdout, b"")

    def test_text_decoration_and_white_space(self):
        def paint_ahem(html):
            result = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                         input=(DOCTYPE + html).encode(), stdout=PIPE, timeout=10)
            result.check_returncode()
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(buf, x, y):
            o = (y * WIDTH + x) * 3
            return buf[o:o + 3]

        # Multi-line centered underline + overline + line-through with line-height:2 (0-pixel-diff vs Chrome 158)
        deco = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".m{width:100px;line-height:2;text-align:center;"
            "text-decoration:underline overline line-through;text-decoration-color:#f00;text-decoration-skip-ink:none}"
            ".p{text-decoration:line-through solid #00f;width:100px}"
            ".c{color:#080}"
            ".ib{display:inline-block;color:#080}"
            "</style>"
            "<div class='m'>X X XX</div>"
            "<div class='p'><div class='c'>p p</div></div>"
            "<div class='p'><div class='ib'>p p</div></div>"
        )
        # Line 1 ("X X" at x=20..80, glyph_top=10):
        self.assertEqual(px(deco, 25, 8), RED)          # overline at top-2..top
        self.assertEqual(px(deco, 25, 10), b"\x00\x00\x00")  # black X glyph
        self.assertEqual(px(deco, 25, 20), RED)         # line-through OVER glyph
        self.assertEqual(px(deco, 25, 27), b"\x00\x00\x00")  # glyph OVER underline
        self.assertEqual(px(deco, 50, 27), RED)         # underline visible in gap between X's
        # Line 2 ("XX" at x=30..70, glyph_top=50):
        self.assertEqual(px(deco, 35, 48), RED)         # overline
        self.assertEqual(px(deco, 35, 60), RED)         # line-through over glyph
        # Propagated blue line-through at y=80..100 (glyph_top=80 -> line-through at y=90):
        self.assertEqual(px(deco, 10, 90), BLUE)
        self.assertEqual(px(deco, 10, 97), b"\x00\x88\x00")  # green p descender (#080 -> #008800)
        # Stopped at inline-block (y=100..120 -> y=110 stays white):
        self.assertEqual(px(deco, 10, 110), WHITE)

        # white-space: nowrap, pre, pre-wrap, pre-line, and inline-block shrink-to-fit
        ws = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".nw{white-space:nowrap;width:40px}"
            ".pre{white-space:pre;width:100px}"
            ".pw{white-space:pre-wrap;width:60px}"
            ".pl{white-space:pre-line;width:100px}"
            ".ib{display:inline-block;white-space:nowrap;background:#0f0}"
            "</style>"
            "<div class='nw'>xx yy</div>"
            "<div class='pre'>  a\n\nb</div>"
            "<div class='pw'>  a  b</div>"
            "<div class='pl'>  a   b  \n  c  </div>"
            "<div style='width:120px'><div class='ib'>a b c</div></div>"
        )
        # nowrap: "xx yy" stays on line y=0..20 (yy starts at x=60)
        self.assertEqual(px(ws, 65, 5), b"\x00\x00\x00")
        # pre: "  a\n\nb" -> a at (40,20), blank line at y=40, b at (0,60)
        self.assertEqual(px(ws, 10, 25), WHITE)
        self.assertEqual(px(ws, 45, 25), b"\x00\x00\x00")
        self.assertEqual(px(ws, 10, 45), WHITE)
        self.assertEqual(px(ws, 10, 65), b"\x00\x00\x00")
        # pre-wrap: "  a  b" in 60px -> a at (40,80), b wraps to (0,100)
        self.assertEqual(px(ws, 45, 85), b"\x00\x00\x00")
        self.assertEqual(px(ws, 10, 105), b"\x00\x00\x00")
        # pre-line: "  a   b  \n  c  " -> a at (0,120), b at (40,120), c at (0,140)
        self.assertEqual(px(ws, 5, 125), b"\x00\x00\x00")
        self.assertEqual(px(ws, 45, 125), b"\x00\x00\x00")
        self.assertEqual(px(ws, 5, 145), b"\x00\x00\x00")
        # inline-block with white-space:nowrap shrinks to full 100px width (green bg at x=95, white at x=105)
        self.assertEqual(px(ws, 95, 165), b"\x00\x00\x00")
        self.assertEqual(px(ws, 105, 165), WHITE)

        # Fail-closed refusals -> exit 65, zero output
        for bad in [
            "<div style='font:20px/20px Ahem;white-space:break-spaces'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration:solid dashed underline'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration:underline underline'>a</div>",
            "<div style='font:20px/20px Ahem;white-space:pre'>a\tb</div>",
        ]:
            refused = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                          input=(DOCTYPE + bad).encode(), stdout=PIPE, timeout=10)
            self.assertEqual(refused.returncode, 65)
            self.assertEqual(refused.stdout, b"")

    def test_css_text_spacing_indent_transform(self):
        def paint_ahem(html):
            result = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                         input=(DOCTYPE + html).encode(), stdout=PIPE, timeout=10)
            result.check_returncode()
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(buf, x, y):
            o = (y * WIDTH + x) * 3
            return buf[o:o + 3]

        BLACK = b"\x00\x00\x00"
        GREEN = b"\x00\xff\x00"

        # 1. letter-spacing (+4px, -4px, em/calc, wrapping, text-align: right/center)
        ls = paint_ahem(
            "<style>"
            ":root{--ls:4px}"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".pos{width:60px;letter-spacing:var(--ls)}"
            ".neg{width:100px;letter-spacing:-0.2em}"
            ".rt{width:80px;text-align:right;letter-spacing:4px}"
            ".ct{width:80px;text-align:center;letter-spacing:4px}"
            ".ib{display:inline-block;letter-spacing:4px;background:#0f0}"
            "</style>"
            "<div class='pos'>ab cd</div>"
            "<div class='neg'>ab</div>"
            "<div class='rt'>ab</div>"
            "<div class='ct'>ab</div>"
            "<div style='width:200px'><div class='ib'>ab cd</div></div>"
        )
        # .pos: "ab" at y=0..20 (a=[0,20), gap=[20,24), b=[24,44)), wraps "cd" to y=20..40
        self.assertEqual(px(ls, 19, 5), BLACK)
        self.assertEqual(px(ls, 22, 5), WHITE)
        self.assertEqual(px(ls, 24, 5), BLACK)
        self.assertEqual(px(ls, 44, 5), WHITE)
        self.assertEqual(px(ls, 24, 25), BLACK)
        # .neg: -0.2em = -4px -> a=[0,20), b=[16,36), white at 36
        self.assertEqual(px(ls, 35, 45), BLACK)
        self.assertEqual(px(ls, 36, 45), WHITE)
        # .rt: width=80, line_w=2*24=48, delta=32 -> a=[32,52), gap=[52,56), b=[56,76)
        self.assertEqual(px(ls, 31, 65), WHITE)
        self.assertEqual(px(ls, 32, 65), BLACK)
        self.assertEqual(px(ls, 54, 65), WHITE)
        self.assertEqual(px(ls, 75, 65), BLACK)
        self.assertEqual(px(ls, 76, 65), WHITE)
        # .ct: width=80, line_w=48, free/2=16 -> a=[16,36), b=[40,60)
        self.assertEqual(px(ls, 15, 85), WHITE)
        self.assertEqual(px(ls, 16, 85), BLACK)
        self.assertEqual(px(ls, 59, 85), BLACK)
        self.assertEqual(px(ls, 60, 85), WHITE)
        # .ib: shrink-to-fit width = 5*24 = 120px (green/black up to 119, white at 120)
        self.assertEqual(px(ls, 118, 105), GREEN)
        self.assertEqual(px(ls, 120, 105), WHITE)

        # 2. word-spacing (+10px, -10px, white-space: pre) and text-indent (px, %, wrap, pre, text-align)
        wsti = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".ws{width:160px;word-spacing:10px}"
            ".wspre{width:160px;white-space:pre;word-spacing:10px}"
            ".ti{width:60px;text-indent:20px}"
            ".tipct{width:80px;text-indent:25%}"
            ".tipre{width:100px;white-space:pre;text-indent:20px}"
            ".tirt{width:80px;text-align:right;text-indent:20px}"
            ".tict{width:80px;text-align:center;text-indent:20px}"
            ".ibti{display:inline-block;text-indent:20px;background:#0f0}"
            ".ibpct{display:inline-block;text-indent:25%;background:#0f0}"
            "</style>"
            "<div class='ws'>a b c</div>"
            "<div class='wspre'>a  b</div>"
            "<div class='ti'>ab cd</div>"
            "<div class='tipct'>a</div>"
            "<div class='tipre'>a\nb</div>"
            "<div class='tirt'>a</div>"
            "<div class='tict'>a</div>"
            "<div style='width:200px'><div class='ibti'>ab</div></div>"
            "<div style='width:200px'><div class='ibpct'>ab</div></div>"
        )
        # .ws: a=[0,20), space=30, b=[50,70), space=30, c=[100,120)
        self.assertEqual(px(wsti, 49, 5), WHITE)
        self.assertEqual(px(wsti, 50, 5), BLACK)
        self.assertEqual(px(wsti, 100, 5), BLACK)
        # .wspre: "a  b" -> a=[0,20), 2 spaces=60, b=[80,100)
        self.assertEqual(px(wsti, 79, 25), WHITE)
        self.assertEqual(px(wsti, 80, 25), BLACK)
        # .ti: line 1 a=[20,40), b=[40,60); wrapped line 2 c=[0,20), d=[20,40)
        self.assertEqual(px(wsti, 19, 45), WHITE)
        self.assertEqual(px(wsti, 20, 45), BLACK)
        self.assertEqual(px(wsti, 0, 65), BLACK)
        # .tipct: 25% of 80 = 20px -> a=[20,40)
        self.assertEqual(px(wsti, 19, 85), WHITE)
        self.assertEqual(px(wsti, 20, 85), BLACK)
        # .tipre: line 1 a=[20,40), hard-break line 2 b=[0,20)
        self.assertEqual(px(wsti, 19, 105), WHITE)
        self.assertEqual(px(wsti, 20, 105), BLACK)
        self.assertEqual(px(wsti, 0, 125), BLACK)
        # .tirt: width=80, indent=20, a=20 -> line_w=40, delta=40 -> a=[60,80)
        self.assertEqual(px(wsti, 59, 145), WHITE)
        self.assertEqual(px(wsti, 60, 145), BLACK)
        # .tict: width=80, indent=20, a=20 -> free/2=20 -> a=[40,60)
        self.assertEqual(px(wsti, 39, 165), WHITE)
        self.assertEqual(px(wsti, 40, 165), BLACK)
        self.assertEqual(px(wsti, 60, 165), WHITE)
        # .ibti: intrinsic width = 20 + 40 = 60px (green at x=5, black at x=25, white at x=60)
        self.assertEqual(px(wsti, 5, 185), GREEN)
        self.assertEqual(px(wsti, 25, 185), BLACK)
        self.assertEqual(px(wsti, 60, 185), WHITE)
        # .ibpct: % contributes 0 to intrinsic width -> box width = 40px, indent = 25% of 40 = 10px -> green [0,10), black [10,50)
        self.assertEqual(px(wsti, 5, 205), GREEN)
        self.assertEqual(px(wsti, 10, 205), BLACK)
        self.assertEqual(px(wsti, 45, 205), BLACK)

        # 3. text-transform: uppercase, lowercase, capitalize + inheritance
        # In Ahem, lowercase 'p' only paints descender y=16..20 (y=5 is white), while uppercase 'P' paints full y=0..20!
        tt = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".up{text-transform:uppercase}"
            ".lo{text-transform:lowercase}"
            ".cap{text-transform:capitalize}"
            ".reset{text-transform:none}"
            "</style>"
            "<div class='up'><div>p</div></div>"
            "<div class='lo'>P</div>"
            "<div class='cap'>p&amp;p 1p pp</div>"
            "<div class='up'><div class='reset'>p</div></div>"
        )
        # Inherited uppercase 'p' -> 'P': black at y=5
        self.assertEqual(px(tt, 10, 5), BLACK)
        # Lowercase 'P' -> 'p': white at y=25, black descender at y=38
        self.assertEqual(px(tt, 10, 25), WHITE)
        self.assertEqual(px(tt, 10, 38), BLACK)
        # Capitalize "p&p 1p pp" -> "P&P 1p Pp":
        # glyph 0 'P' (x=0..20) black at y=45; glyph 2 'P' (x=40..60) black at y=45;
        # glyph 4 'p' in "1p" (x=100..120) stays lowercase (white at y=45, black at y=58);
        # glyph 5 'P' in "Pp" (x=140..160) black at y=45; glyph 6 'p' (x=160..180) white at y=45
        self.assertEqual(px(tt, 10, 45), BLACK)
        self.assertEqual(px(tt, 50, 45), BLACK)
        self.assertEqual(px(tt, 110, 45), WHITE)
        self.assertEqual(px(tt, 110, 58), BLACK)
        self.assertEqual(px(tt, 150, 45), BLACK)
        self.assertEqual(px(tt, 170, 45), WHITE)
        # Reset to none: 'p' stays lowercase (white at y=65, black at y=78)
        self.assertEqual(px(tt, 10, 65), WHITE)
        self.assertEqual(px(tt, 10, 78), BLACK)

        # 4. Fail-closed refusals -> exit 65, zero output
        for bad in [
            "<div style='font:20px/20px Ahem;text-transform:full-width'>a</div>",
            "<div style='font:20px/20px Ahem;letter-spacing:10%'>a</div>",
            "<div style='font:20px/20px Ahem;word-spacing:5%'>a</div>",
            "<div style='font:20px/20px Ahem;text-indent:20px hanging'>a</div>",
            "<div style='font:20px/20px Ahem;letter-spacing:-20px'>ab</div>",
            "<div style='font:20px/20px Ahem;word-spacing:-21px'>a b</div>",
            "<div style='font:20px/20px Ahem;text-indent:-20px'>a</div>",
            "<div style='font:20px/20px Ahem;letter-spacing:0.5px'>ab</div>",
        ]:
            refused = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                          input=(DOCTYPE + bad).encode(), stdout=PIPE, timeout=10)
            self.assertEqual(refused.returncode, 65)
            self.assertEqual(refused.stdout, b"")

    def test_css_table_layout(self):
        def paint_ahem(html):
            result = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                         input=(DOCTYPE + html).encode(), stdout=PIPE, timeout=10)
            result.check_returncode()
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(buf, x, y):
            o = (y * WIDTH + x) * 3
            return buf[o:o + 3]

        BLACK = b"\x00\x00\x00"

        # 1. table-layout: fixed with px, %, auto columns + border-spacing + table padding/border
        fixed = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            "table{table-layout:fixed;width:300px;border-spacing:10px 6px;background:#eee;border:4px solid #111;padding:6px}"
            "td{padding:4px;border:2px solid #333;background:#cfc}"
            "</style>"
            "<table><tr><td style='width:80px'>A</td><td style='width:25%'>B</td><td>C</td></tr>"
            "<tr><td>XX</td><td>YY</td><td>ZZ</td></tr></table>"
        )
        # Table outer border at (0,0), inner bg #eee in spacing gap (115,25), cells at x=20..112, 122..194, 204..280
        self.assertEqual(px(fixed, 1, 1), b"\x11\x11\x11")
        self.assertEqual(px(fixed, 115, 25), b"\xee\xee\xee")
        self.assertEqual(px(fixed, 26, 22), BLACK)         # row 0 col 0 'A'
        self.assertEqual(px(fixed, 128, 22), BLACK)        # row 0 col 1 'B' (width 25% of 240 + 12 inset = 72px)
        self.assertEqual(px(fixed, 210, 22), BLACK)        # row 0 col 2 'C'
        self.assertEqual(px(fixed, 203, 25), b"\xee\xee\xee")  # spacing gap before col 2
        self.assertEqual(px(fixed, 204, 25), b"\x33\x33\x33")  # col 2 left border
        self.assertEqual(px(fixed, 300, 10), WHITE)        # right of 300px border-box table

        # 2. Section reordering (tfoot/tbody/thead in DOM -> thead/tbody/tfoot visually) + background layers
        reord = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            "table{border-spacing:8px;background:#eee;border:2px solid #000}"
            "thead{background:#aaf}tbody{background:#afa}tfoot{background:#faa}tr.hi{background:#ff0}"
            "td,th{padding:6px;border:1px solid #000}"
            "</style>"
            "<table>"
            "<tfoot><tr><td>F1</td><td>F2</td></tr></tfoot>"
            "<tbody><tr class='hi'><td>B1</td><td>B2</td></tr><tr><td>B3</td><td style='background:#0ff'>B4</td></tr></tbody>"
            "<thead><tr><th>H1</th><th>H2</th></tr></thead>"
            "</table>"
        )
        # Visual row 0 is thead (#aaf) at y=10..44; spacing gap above at y=5 stays #eee (never bleeds section bg)
        self.assertEqual(px(reord, 20, 5), b"\xee\xee\xee")
        self.assertEqual(px(reord, 12, 12), b"\xaa\xaa\xff")   # thead padding area
        # Visual row 1 is tbody tr.hi (#ff0 overrides tbody #afa) at y=52..86
        self.assertEqual(px(reord, 12, 54), b"\xff\xff\x00")
        # Visual row 2 is tbody row 2 (#afa in col 0, #0ff cell override in col 1) at y=94..128
        self.assertEqual(px(reord, 12, 96), b"\xaa\xff\xaa")
        self.assertEqual(px(reord, 74, 96), b"\x00\xff\xff")
        # Visual row 3 is tfoot (#faa) at y=136..170
        self.assertEqual(px(reord, 12, 138), b"\xff\xaa\xaa")

        # 3. colspan, rowspan, and rowspan clamping at section boundary
        spans = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            "table{border-spacing:6px;background:#eee;border:2px solid #000}"
            "td{padding:4px;border:2px solid #333;background:#ffd}"
            "</style>"
            "<table>"
            "<tr><td colspan='2' style='background:#fcc'>HEADER</td><td rowspan='2' style='background:#ccf'>TALL</td></tr>"
            "<tr><td>L</td><td>R</td></tr>"
            "<tr><td>A</td><td colspan='2'>WIDE</td></tr>"
            "</table>"
        )
        # HEADER spans cols 0+1 (x=8..140, y=8..40), TALL spans rows 0+1 (x=146..238, y=8..78)
        self.assertEqual(px(spans, 12, 12), b"\xff\xcc\xcc")
        self.assertEqual(px(spans, 135, 12), b"\xff\xcc\xcc")
        self.assertEqual(px(spans, 150, 42), b"\xcc\xcc\xff")  # inside TALL across vertical spacing gap

        # 4. vertical-align: top | middle | bottom | baseline + odd-slack middle half-up rounding
        valign = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            "table{border-spacing:4px;background:#ddd;border:2px solid #000}"
            "tr{height:80px}td{padding:4px;background:#efe;border:1px solid #060;width:60px}"
            "</style>"
            "<table><tr>"
            "<td style='vertical-align:top'>T</td>"
            "<td style='vertical-align:middle'>M</td>"
            "<td style='vertical-align:bottom'>B</td>"
            "<td style='vertical-align:baseline'>L</td>"
            "</tr></table>"
        )
        self.assertEqual(px(valign, 15, 15), BLACK)         # top: y=11..31
        self.assertEqual(px(valign, 15, 45), b"\xee\xff\xee")
        self.assertEqual(px(valign, 90, 15), b"\xee\xff\xee")
        self.assertEqual(px(valign, 90, 45), BLACK)         # middle: y=36..56
        self.assertEqual(px(valign, 165, 45), b"\xee\xff\xee")
        self.assertEqual(px(valign, 165, 70), BLACK)        # bottom: y=61..81
        self.assertEqual(px(valign, 240, 15), BLACK)        # baseline: y=11..31

        # Definite table height with odd slack (39px -> round half-up to 20px shift -> text at y=33..53)
        defh = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            "table{width:200px;height:160px;border-spacing:6px;background:#ddd;border:2px solid #000}"
            "td{padding:4px;background:#def;border:1px solid #036}"
            "</style>"
            "<table><tr><td>A</td><td>B</td></tr><tr><td>C</td><td>D</td></tr></table>"
        )
        self.assertEqual(px(defh, 15, 32), b"\xdd\xee\xff")
        self.assertEqual(px(defh, 15, 33), BLACK)

        # 5. Pure CSS div table (content-box, 0 border-spacing, 0 cell padding by default) + shrink-to-fit centering
        pure_css = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".t{display:table;width:240px;background:#ccc;border:4px solid #111;padding:6px}"
            ".r{display:table-row}"
            ".c{display:table-cell;background:#cef;border:2px solid #048;padding:4px}"
            "</style>"
            "<div class='t'><div class='r'><div class='c'>AA</div><div class='c'>BB</div></div></div>"
        )
        # content-box 240 + 12 pad + 8 border = 260px outer width; no spacing gap between table padding and cell border
        self.assertEqual(px(pure_css, 258, 10), b"\x11\x11\x11")
        self.assertEqual(px(pure_css, 260, 10), WHITE)
        self.assertEqual(px(pure_css, 10, 10), b"\x00\x44\x88")

        # 6. CSS 2.2 section 17.6.2 border-collapse: collapse
        # (a) Equal & odd widths, hidden overriding solid, table background visible under hidden border
        collapsed_hidden = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff}"
            "table{border-collapse:collapse;margin:20px;border:4px solid #ff0000;background:#ccffcc;border-spacing:20px;padding:15px}"
            "td{width:60px;height:40px;border:4px solid #0000ff;padding:0}"
            ".h{border-top:hidden;border-right:hidden}"
            "</style>"
            "<table><tr><td class='h'></td><td></td></tr><tr><td></td><td></td></tr></table>"
        )
        # Outer left border (4px blue) at x=20..24; top of cell (0,0) is hidden so table bg #ccffcc shows at (30,20)
        self.assertEqual(px(collapsed_hidden, 20, 30), b"\x00\x00\xff")
        self.assertEqual(px(collapsed_hidden, 30, 20), b"\xcc\xff\xcc")
        # Top of cell (0,1) is 4px blue (cell beats table 4px red) at y=20..24
        self.assertEqual(px(collapsed_hidden, 100, 21), b"\x00\x00\xff")
        # Vertical interior border between (0,0) and (0,1) is hidden -> table bg #ccffcc at x=82, y=35
        self.assertEqual(px(collapsed_hidden, 82, 35), b"\xcc\xff\xcc")

        # (b) Priority chain (cell > tr > tbody > table) and rowspan/colspan interior suppression + tiebreak
        collapsed_span = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff}"
            "table{border-collapse:collapse;margin:20px;border:2px solid #000000}"
            "tr{border:2px solid #00aa00}"
            "td{width:50px;height:30px;border:2px solid #cc0000;background:#ddeeff;padding:0}"
            ".sp{border:4px solid #0000cc;background:#ffeedd}"
            "</style>"
            "<table>"
            "<tr><td colspan='2' class='sp'></td><td></td></tr>"
            "<tr><td rowspan='2' class='sp'></td><td></td><td></td></tr>"
            "<tr><td></td><td></td></tr>"
            "</table>"
        )
        # Interior vertical line inside colspan=2 cell (at x~72, y=35) must be suppressed -> cell bg #ffeedd
        self.assertEqual(px(collapsed_span, 72, 35), b"\xff\xee\xdd")
        # Top border of colspan=2 cell (4px #0000cc beats 2px #000000) at (50, 21)
        self.assertEqual(px(collapsed_span, 50, 21), b"\x00\x00\xcc")
        # Shared border between colspan=2 (row 0) and rowspan=2 (row 1): equal 4px #0000cc at y=54..58 (gridline y=56)
        self.assertEqual(px(collapsed_span, 40, 56), b"\x00\x00\xcc")

        # (c) Ahem text inside collapsed cells + border-radius ignored + border-box explicit width
        collapsed_ahem = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            "table{border-collapse:collapse;box-sizing:border-box;width:160px;margin:10px;border:4px solid #111111;border-radius:10px}"
            "td{border:2px solid #cc4400;padding:4px;background:#f4f4f4;border-radius:8px}"
            "</style>"
            "<table><tr><td>X</td><td>Y</td></tr></table>"
        )
        # Corner (10,10) must be square #111111 (border-radius ignored on collapsed table)
        self.assertEqual(px(collapsed_ahem, 10, 10), b"\x11\x11\x11")
        # Total outer width = 160px -> x=169 is #111111, x=170 is WHITE
        self.assertEqual(px(collapsed_ahem, 169, 20), b"\x11\x11\x11")
        self.assertEqual(px(collapsed_ahem, 170, 20), WHITE)
        # Ahem 'X' starts at x = 10 + 4 (left border) + 4 (pad) = 18, y = 10 + 4 + 4 = 18
        self.assertEqual(px(collapsed_ahem, 20, 20), BLACK)

        # 7. Fail-closed refusals -> exit 65, zero output
        for bad in [
            "<style>table{border-collapse:collapse;transform:scale(2)}</style><table><tr><td>a</td></tr></table>",
            "<table><tr><td colspan='0'>a</td></tr></table>",
            "<table><tr><td rowspan='0'>a</td></tr></table>",
            "<div style='display:table-cell'>a</div>",
            "<div style='display:table-row'>a</div>",
            "<table><caption>C</caption><tr><td>a</td></tr></table>",
            "<table><colgroup><col></colgroup><tr><td>a</td></tr></table>",
            "<style>table{border-spacing:10%}</style><table><tr><td>a</td></tr></table>",
            "<style>table{border-spacing:-2px}</style><table><tr><td>a</td></tr></table>",
            "<table><tr><td><table><tr><td>nested auto</td></tr></table></td></tr></table>",
        ]:
            refused = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                          input=(DOCTYPE + bad).encode(), stdout=PIPE, timeout=10)
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_object_fit_and_object_position(self):
        import base64
        import struct
        import zlib

        def make_png_url(w, h, rgba_rows):
            def chunk(kind, payload):
                crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
                return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

            raw = b"".join(b"\x00" + r for r in rgba_rows)
            parts = [
                b"\x89PNG\r\n\x1a\n",
                chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)),
                chunk(b"IDAT", zlib.compress(raw)),
                chunk(b"IEND", b""),
            ]
            return "data:image/png;base64," + base64.b64encode(b"".join(parts)).decode()

        # 32x16 4-quadrant PNG (LT=red, RT=green, LB=blue, RB=yellow)
        wide_rows = []
        for y in range(16):
            row = bytearray()
            for x in range(32):
                if y < 8 and x < 16:
                    row.extend((220, 40, 40, 255))
                elif y < 8:
                    row.extend((40, 180, 60, 255))
                elif x < 16:
                    row.extend((40, 80, 220, 255))
                else:
                    row.extend((230, 200, 30, 255))
            wide_rows.append(bytes(row))
        src_wide = make_png_url(32, 16, wide_rows)

        # 30x20 solid magenta PNG (tests fractional 40x26.67 contain in 40x40)
        src_frac = make_png_url(30, 20, [bytes([200, 50, 120, 255]) * 30 for _ in range(20)])
        # 16x16 solid teal PNG (tests scale-down smaller-than-box)
        src_small = make_png_url(16, 16, [bytes([30, 160, 110, 255]) * 16 for _ in range(16)])

        bg = (208, 208, 208)
        red = (220, 40, 40)
        green = (40, 180, 60)
        blue = (40, 80, 220)
        yellow = (230, 200, 30)
        magenta = (200, 50, 120)
        teal = (30, 160, 110)

        items = [
            (8, 8, "width:40px;height:40px;object-fit:contain", src_wide),
            (56, 8, "width:40px;height:40px;object-fit:cover", src_wide),
            (104, 8, "width:40px;height:40px;object-fit:none", src_wide),
            (152, 8, "width:40px;height:40px;object-fit:scale-down", src_wide),
            (200, 8, "width:40px;height:40px;object-fit:scale-down", src_small),
            (8, 64, "width:24px;height:24px;object-fit:scale-down", src_wide),
            (56, 64, "width:40px;height:40px;object-fit:contain;object-position:left top", src_wide),
            (104, 64, "width:40px;height:40px;object-fit:cover;object-position:right 4px bottom 2px", src_wide),
            (152, 64, "width:40px;height:40px;object-fit:none;object-position:6px -4px", src_wide),
            (200, 64, "width:40px;height:40px;object-fit:contain", src_frac),
            (8, 120, "width:40px;height:40px;object-fit:none;object-position:left 4px top 2px;transform:translate(4px, 2px)", src_small),
            (56, 120, "width:40px;height:40px;object-fit:cover;object-position:left top;padding:4px;border:2px solid #202020;box-sizing:border-box", src_wide),
        ]
        tags = "".join(
            f"<img style='position:absolute;left:{x}px;top:{y}px;background:#d0d0d0;{st}' src='{s}'>"
            for x, y, st, s in items
        )
        pixels = paint("<style>html,body{margin:0;padding:0;background:#ffffff}</style>" + tags)
        w = WIDTH

        def pixel(buf, width, x, y):
            off = (y * width + x) * 3
            return (buf[off], buf[off + 1], buf[off + 2])

        # 1. contain (32x16 in 40x40 -> 40x20 centered at y=8+10..8+30)
        self.assertEqual(pixel(pixels, w, 8 + 5, 8 + 5), bg)
        self.assertEqual(pixel(pixels, w, 8 + 5, 8 + 12), red)
        self.assertEqual(pixel(pixels, w, 8 + 30, 8 + 12), green)
        self.assertEqual(pixel(pixels, w, 8 + 5, 8 + 25), blue)
        self.assertEqual(pixel(pixels, w, 8 + 30, 8 + 25), yellow)
        self.assertEqual(pixel(pixels, w, 8 + 5, 8 + 35), bg)

        # 2. cover (32x16 in 40x40 -> 80x40 centered at x=56-20..56+60, clipped to 56..96)
        self.assertEqual(pixel(pixels, w, 56 + 5, 8 + 5), red)
        self.assertEqual(pixel(pixels, w, 56 + 35, 8 + 5), green)
        self.assertEqual(pixel(pixels, w, 56 + 5, 8 + 35), blue)
        self.assertEqual(pixel(pixels, w, 56 + 35, 8 + 35), yellow)
        self.assertEqual(pixel(pixels, w, 55, 8 + 5), (255, 255, 255))
        self.assertEqual(pixel(pixels, w, 96, 8 + 5), (255, 255, 255))

        # 3. none (32x16 in 40x40 -> centered at dx=4..36, dy=12..28)
        self.assertEqual(pixel(pixels, w, 104 + 3, 8 + 15), bg)
        self.assertEqual(pixel(pixels, w, 104 + 4, 8 + 12), red)
        self.assertEqual(pixel(pixels, w, 104 + 35, 8 + 27), yellow)
        self.assertEqual(pixel(pixels, w, 104 + 36, 8 + 15), bg)

        # 4. scale-down (32x16 in 40x40 -> matches none; 16x16 in 40x40 -> 16x16 centered; 32x16 in 24x24 -> 24x12 centered)
        self.assertEqual(pixel(pixels, w, 152 + 3, 8 + 15), bg)
        self.assertEqual(pixel(pixels, w, 152 + 4, 8 + 12), red)
        self.assertEqual(pixel(pixels, w, 200 + 11, 8 + 20), bg)
        self.assertEqual(pixel(pixels, w, 200 + 12, 8 + 12), teal)
        self.assertEqual(pixel(pixels, w, 200 + 27, 8 + 27), teal)
        self.assertEqual(pixel(pixels, w, 200 + 28, 8 + 20), bg)
        self.assertEqual(pixel(pixels, w, 8 + 5, 64 + 5), bg)
        self.assertEqual(pixel(pixels, w, 8 + 5, 64 + 6), red)
        self.assertEqual(pixel(pixels, w, 8 + 5, 64 + 17), blue)
        self.assertEqual(pixel(pixels, w, 8 + 5, 64 + 18), bg)

        # 5. contain + object-position: left top (40x20 pinned at top)
        self.assertEqual(pixel(pixels, w, 56 + 5, 64 + 2), red)
        self.assertEqual(pixel(pixels, w, 56 + 5, 64 + 18), blue)
        self.assertEqual(pixel(pixels, w, 56 + 5, 64 + 22), bg)

        # 6. cover + 4-value object-position: right 4px bottom 2px (80x40 shifted to dx=-44..36, dy=-2..38)
        self.assertEqual(pixel(pixels, w, 104 + 0, 64 + 5), green)
        self.assertEqual(pixel(pixels, w, 104 + 35, 64 + 5), green)
        self.assertEqual(pixel(pixels, w, 104 + 36, 64 + 5), bg)
        self.assertEqual(pixel(pixels, w, 104 + 10, 64 + 37), yellow)
        self.assertEqual(pixel(pixels, w, 104 + 10, 64 + 38), bg)

        # 7. none + signed px object-position: 6px -4px (32x16 at dx=6..38, dy=-4..12 clipped to dy=0..12)
        self.assertEqual(pixel(pixels, w, 152 + 5, 64 + 2), bg)
        self.assertEqual(pixel(pixels, w, 152 + 6, 64 + 3), red)
        self.assertEqual(pixel(pixels, w, 152 + 6, 64 + 4), blue)
        self.assertEqual(pixel(pixels, w, 152 + 6, 64 + 11), blue)
        self.assertEqual(pixel(pixels, w, 152 + 6, 64 + 12), bg)

        # 8. Fractional contain (30x20 in 40x40 -> 40x26.67 snapped to dy=7..33 matching Chrome 158)
        self.assertEqual(pixel(pixels, w, 200 + 20, 64 + 6), bg)
        self.assertEqual(pixel(pixels, w, 200 + 20, 64 + 7), magenta)
        self.assertEqual(pixel(pixels, w, 200 + 20, 64 + 32), magenta)
        self.assertEqual(pixel(pixels, w, 200 + 20, 64 + 33), bg)

        # 9. 4-value object-position + transform: translate(4px, 2px) -> box at (12, 122), image at (16..32, 124..140)
        self.assertEqual(pixel(pixels, w, 15, 124), bg)
        self.assertEqual(pixel(pixels, w, 16, 124), teal)
        self.assertEqual(pixel(pixels, w, 31, 139), teal)
        self.assertEqual(pixel(pixels, w, 32, 124), bg)

        # 10. padding + border + box-sizing: border-box clips cover image to inner 28x28 content box
        self.assertEqual(pixel(pixels, w, 56 + 1, 120 + 1), (32, 32, 32))
        self.assertEqual(pixel(pixels, w, 56 + 4, 120 + 4), bg)
        self.assertEqual(pixel(pixels, w, 56 + 6, 120 + 6), red)
        self.assertEqual(pixel(pixels, w, 56 + 32, 120 + 6), red)
        self.assertEqual(pixel(pixels, w, 56 + 34, 120 + 6), bg)

        # 11. Fail-closed refusals -> exit 65, zero output
        for bad in [
            f"<img style='width:40px;height:40px;object-fit:bogus' src='{src_small}'>",
            f"<img style='width:40px;height:40px;object-position:left 4px top' src='{src_small}'>",
            f"<img style='width:40px;height:40px;object-position:top 10px' src='{src_small}'>",
            f"<img style='width:40px;height:40px;object-position:left right' src='{src_small}'>",
            f"<img style='width:40px;height:40px;object-fit:contain;transform:scale(2)' src='{src_small}'>",
            f"<img style='width:40px;height:40px;object-position:left top;transform:scale(2)' src='{src_small}'>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_css_outline(self):
        # Single scene exercising default solid/currentColor, positive/negative/collapsed
        # outline-offset, Appendix E step 10 paint order over overlapping children,
        # self vs ancestor overflow:hidden clipping, translucent non-overlapping corners,
        # rounded outline corners, transform: scale(2), and zero layout impact.
        html = (
            "<style>"
            + "body{margin:0;background:#fff}"
            + ".def{position:absolute;left:20px;top:20px;width:40px;height:30px;background:#eef;color:#008080;outline:solid}"
            + ".pos{position:absolute;left:100px;top:20px;width:40px;height:30px;background:navy;outline:4px solid lime;outline-offset:6px}"
            + ".neg{position:absolute;left:180px;top:20px;width:60px;height:40px;background:navy;outline:4px solid lime;outline-offset:-8px}"
            + ".col{position:absolute;left:270px;top:20px;width:60px;height:20px;background:navy;outline:4px solid lime;outline-offset:-20px}"
            + ".ovp{position:absolute;left:360px;top:20px;width:60px;height:40px;background:navy;outline:6px solid lime;outline-offset:-4px}"
            + ".ovc{width:70px;height:20px;background:red}"
            + ".clip-out{position:absolute;left:20px;top:90px;width:60px;height:60px;overflow:hidden;background:#ddd}"
            + ".clip-in{margin-left:20px;margin-top:20px;width:30px;height:30px;overflow:hidden;background:navy;outline:10px solid lime;outline-offset:4px}"
            + ".alpha{position:absolute;left:120px;top:90px;width:40px;height:30px;background:#ddd;outline:10px solid rgba(255,0,0,0.5);outline-offset:2px}"
            + ".rnd{position:absolute;left:200px;top:90px;width:60px;height:50px;background:navy;border-radius:10px;outline:6px solid lime;outline-offset:4px}"
            + ".scl{position:absolute;left:300px;top:90px;width:30px;height:20px;background:navy;outline:3px solid lime;outline-offset:4px;transform:scale(2);transform-origin:0 0}"
            + ".hid{position:absolute;left:420px;top:90px;width:30px;height:20px;background:navy;outline:6px solid lime;visibility:hidden}"
            + "</style>"
            + "<div class=def></div>"
            + "<div class=pos></div>"
            + "<div class=neg></div>"
            + "<div class=col></div>"
            + "<div class=ovp><div class=ovc></div></div>"
            + "<div class=clip-out><div class=clip-in></div></div>"
            + "<div class=alpha></div>"
            + "<div class=rnd></div>"
            + "<div class=scl></div>"
            + "<div class=hid></div>"
        )
        pixels = paint(html)
        w = WIDTH

        def pixel(buf, width, x, y):
            off = (y * width + x) * 3
            return (buf[off], buf[off + 1], buf[off + 2])

        white = (255, 255, 255)
        navy = (0, 0, 128)
        lime = (0, 255, 0)
        red = (255, 0, 0)
        teal = (0, 128, 128)

        # 1. Default outline: solid -> 3px wide, currentColor (#008080)
        self.assertEqual(pixel(pixels, w, 16, 35), white)
        self.assertEqual(pixel(pixels, w, 17, 35), teal)
        self.assertEqual(pixel(pixels, w, 19, 35), teal)
        self.assertEqual(pixel(pixels, w, 20, 35), (238, 238, 255))

        # 2. Positive outline-offset: 6px gap, 4px outline at x=90..94, gap 94..100
        self.assertEqual(pixel(pixels, w, 89, 35), white)
        self.assertEqual(pixel(pixels, w, 90, 35), lime)
        self.assertEqual(pixel(pixels, w, 93, 35), lime)
        self.assertEqual(pixel(pixels, w, 94, 35), white)
        self.assertEqual(pixel(pixels, w, 100, 35), navy)

        # 3. Negative outline-offset: -8px -> inner x=188, outer x=184..188 inside navy box
        self.assertEqual(pixel(pixels, w, 183, 40), navy)
        self.assertEqual(pixel(pixels, w, 184, 40), lime)
        self.assertEqual(pixel(pixels, w, 187, 40), lime)
        self.assertEqual(pixel(pixels, w, 188, 40), navy)

        # 4. Collapsed negative outline-offset: -20px on 60x20 box -> Y clamped to midpoint 30 -> y=26..34
        self.assertEqual(pixel(pixels, w, 300, 25), navy)
        self.assertEqual(pixel(pixels, w, 300, 26), lime)
        self.assertEqual(pixel(pixels, w, 300, 33), lime)
        self.assertEqual(pixel(pixels, w, 300, 34), navy)

        # 5. Appendix E step 10: parent outline paints OVER overlapping in-flow child
        self.assertEqual(pixel(pixels, w, 422, 30), red)
        self.assertEqual(pixel(pixels, w, 418, 30), lime)

        # 6. Own overflow:hidden does NOT clip outline; ancestor overflow:hidden DOES clip at x=80
        self.assertEqual(pixel(pixels, w, 30, 125), lime)
        self.assertEqual(pixel(pixels, w, 79, 125), lime)
        self.assertEqual(pixel(pixels, w, 80, 125), white)

        # 7. Translucent outline corners match side strips with zero double-blending
        self.assertEqual(pixel(pixels, w, 112, 82), pixel(pixels, w, 140, 82))
        self.assertEqual(pixel(pixels, w, 112, 82), pixel(pixels, w, 112, 105))

        # 8. Rounded outline: outer top-left corner at (190, 80) is outside curve (white), straight top edge at (230, 80) is lime
        self.assertEqual(pixel(pixels, w, 190, 80), white)
        self.assertEqual(pixel(pixels, w, 230, 80), lime)
        self.assertEqual(pixel(pixels, w, 230, 86), white)

        # 9. Transform scale(2): box at 300..360, offset 8px, width 6px -> outer x=286..292
        self.assertEqual(pixel(pixels, w, 285, 110), white)
        self.assertEqual(pixel(pixels, w, 286, 110), lime)
        self.assertEqual(pixel(pixels, w, 291, 110), lime)
        self.assertEqual(pixel(pixels, w, 292, 110), white)

        # 10. visibility: hidden hides outline too
        self.assertEqual(pixel(pixels, w, 416, 100), white)

        # 11. Zero layout impact: outline does not shift a following sibling block
        flow_no_outline = paint("<style>body{margin:0}.a{width:60px;height:30px;background:navy}.b{width:60px;height:30px;background:red}</style><div class=a></div><div class=b></div>")
        flow_with_outline = paint("<style>body{margin:0}.a{width:60px;height:30px;background:navy;outline:10px solid transparent}.b{width:60px;height:30px;background:red}</style><div class=a></div><div class=b></div>")
        self.assertEqual(flow_no_outline, flow_with_outline)

        # 12. Fail-closed refusals -> exit 65, zero output
        for bad in [
            "<div style='outline-style:wavy'></div>",
            "<div style='outline-style:hidden'></div>",
            "<div style='outline-offset:50%'></div>",
            "<div style='outline-color:invert'></div>",
            "<div style='outline-width:-2px'></div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_css_aspect_ratio(self):
        import base64
        import struct
        import zlib

        def make_png_2x1():
            def chunk(tag, data):
                return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
            ihdr = struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0)
            raw = b"\x00" + b"\xff\x00\x00\xff\x00\x00"
            return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")

        def px(buf, x, y):
            off = (y * WIDTH + x) * 3
            return buf[off:off + 3]

        # 1. Normal-flow blocks: definite width, auto width, definite height -> width,
        # transferred max-height, border-box/content-box, overflow auto-min, % child,
        # degenerate ratio, var(), @supports, inherit/!important.
        blocks = paint(
            "<style>"
            "body{margin:0;background:#ffffff;--ar:2 / 1}"
            ".wrap{width:400px}"
            ".a{width:200px;aspect-ratio:var(--ar);background:#cc0000}"
            ".b{aspect-ratio:4/1;background:#00aa00}"
            ".c{height:60px;aspect-ratio:2 / 1;background:#0000cc}"
            ".d{aspect-ratio:2 / 1;max-height:40px;background:#cc8800}"
            ".e{box-sizing:border-box;width:160px;padding:10px;border:10px solid #000000;aspect-ratio:2 / 1;background:#00aaaa}"
            ".f{width:100px;aspect-ratio:2 / 1;background:#ff00ff}"
            ".f>div{height:70px;width:40px;background:#440044}"
            ".g{width:100px;aspect-ratio:2 / 1;overflow:hidden;background:#66aaff}"
            ".g>div{height:70px;width:40px;background:#002244}"
            ".h{width:120px;aspect-ratio:2 / 1;background:#dddddd}"
            ".h>div{height:50%;width:60px;background:#222222}"
            ".degen{width:200px;aspect-ratio:0 / 1;background:#ff8800}"
            "@supports (aspect-ratio: 16 / 9) and (not (aspect-ratio: -1 / 2)){"
            ".sup{width:90px;aspect-ratio:3 / 1 !important;aspect-ratio:1 / 1;background:#006600}"
            "}"
            "</style><div class=wrap>"
            "<div class=a></div><div class=b></div><div class=c></div><div class=d></div>"
            "<div class=e></div><div class=f><div></div></div><div class=g><div></div></div>"
            "<div class=h><div></div></div><div class=degen></div><div class=sup></div>"
            "</div>"
        )
        # .a: 200x100 at y=0..100
        self.assertEqual(px(blocks, 199, 99), b"\xcc\x00\x00")
        self.assertEqual(px(blocks, 200, 50), b"\xff\xff\xff")
        # .b: 400x100 at y=100..200
        self.assertEqual(px(blocks, 399, 199), b"\x00\xaa\x00")
        self.assertEqual(px(blocks, 400, 150), b"\xff\xff\xff")
        # .c: 120x60 at y=200..260 (width derived from height)
        self.assertEqual(px(blocks, 119, 259), b"\x00\x00\xcc")
        self.assertEqual(px(blocks, 120, 230), b"\xff\xff\xff")
        # .d: 80x40 at y=260..300 (max-height transferred to width)
        self.assertEqual(px(blocks, 79, 299), b"\xcc\x88\x00")
        self.assertEqual(px(blocks, 80, 280), b"\xff\xff\xff")
        # .e: border-box 160x80 at y=300..380
        self.assertEqual(px(blocks, 159, 379), b"\x00\x00\x00")
        self.assertEqual(px(blocks, 80, 340), b"\x00\xaa\xaa")
        self.assertEqual(px(blocks, 160, 340), b"\xff\xff\xff")
        # .f: overflow:visible expands from 50px to 70px -> y=380..450
        self.assertEqual(px(blocks, 80, 449), b"\xff\x00\xff")
        # .g: overflow:hidden stays 50px -> y=450..500
        self.assertEqual(px(blocks, 80, 499), b"\x66\xaa\xff")
        # .h: 120x60 at y=500..560 with 50% (30px) child at y=500..530
        self.assertEqual(px(blocks, 30, 529), b"\x22\x22\x22")
        self.assertEqual(px(blocks, 30, 530), b"\xdd\xdd\xdd")
        # .degen: 0 height, .sup: 90x30 at y=560..590
        self.assertEqual(px(blocks, 89, 589), b"\x00\x66\x00")
        self.assertEqual(px(blocks, 90, 575), b"\xff\xff\xff")
        self.assertEqual(px(blocks, 45, 590), b"\xff\xff\xff")

        # 2. Replaced img, inline-block, abspos, Flexbox, and Grid
        img_uri = "data:image/png;base64," + base64.b64encode(make_png_2x1()).decode()
        layout = paint(
            "<style>"
            "body{margin:0;background:#ffffff}"
            ".stage{position:relative;width:400px;height:500px}"
            ".img1{display:block;width:80px;aspect-ratio:1 / 1}"
            ".img2{display:block;width:80px;aspect-ratio:auto 1 / 1}"
            ".row{font-size:0;line-height:0}"
            ".ib{display:inline-block;height:40px;aspect-ratio:2 / 1;background:#00aa00;vertical-align:top}"
            ".abs{position:absolute;top:300px;left:20px;height:60px;aspect-ratio:2 / 1;background:#0000cc}"
            ".frow{display:flex;width:400px;align-items:flex-start}"
            ".fr{height:50px;aspect-ratio:2 / 1;background:#cc8800}"
            ".grid{display:grid;grid-template-columns:100px auto;width:400px;align-items:start;justify-items:start}"
            ".g1{width:100%;aspect-ratio:2 / 1;background:#8800aa}"
            ".g2{height:60px;aspect-ratio:2 / 1;background:#008888}"
            "</style><div class=stage>"
            f"<img class=img1 src='{img_uri}'><img class=img2 src='{img_uri}'>"
            "<div class=row><span class=ib></span></div>"
            "<div class=abs></div>"
            "<div class=frow><div class=fr></div></div>"
            "<div class=grid><div class=g1></div><div class=g2></div></div>"
            "</div>"
        )
        # img1 (override 1/1): 80x80 at y=0..80; img2 (auto 1/1 -> natural 2/1): 80x40 at y=80..120
        self.assertEqual(px(layout, 79, 79), b"\xff\x00\x00")
        self.assertEqual(px(layout, 79, 119), b"\xff\x00\x00")
        # ib: 80x40 at y=120..160
        self.assertEqual(px(layout, 79, 159), b"\x00\xaa\x00")
        self.assertEqual(px(layout, 80, 140), b"\xff\xff\xff")
        # flex row item: 100x50 at y=160..210
        self.assertEqual(px(layout, 99, 209), b"\xcc\x88\x00")
        self.assertEqual(px(layout, 100, 185), b"\xff\xff\xff")
        # grid: g1 100x50 at x=0..100, y=210..260; g2 120x60 at x=100..220, y=210..270
        self.assertEqual(px(layout, 99, 259), b"\x88\x00\xaa")
        self.assertEqual(px(layout, 219, 269), b"\x00\x88\x88")
        self.assertEqual(px(layout, 220, 240), b"\xff\xff\xff")
        # abs: 120x60 at x=20..140, y=300..360
        self.assertEqual(px(layout, 139, 359), b"\x00\x00\xcc")
        self.assertEqual(px(layout, 140, 330), b"\xff\xff\xff")

        # 3. Invalid aspect-ratio declarations fail closed -> exit 65, zero output
        for bad in [
            "<div style='aspect-ratio:-1'></div>",
            "<div style='aspect-ratio:-1 / 2'></div>",
            "<div style='aspect-ratio:1 / -2'></div>",
            "<div style='aspect-ratio:16px / 9px'></div>",
            "<div style='aspect-ratio:16 /'></div>",
            "<div style='aspect-ratio:/ 9'></div>",
            "<div style='aspect-ratio:auto auto'></div>",
            "<div style='aspect-ratio:16 9'></div>",
            "<div style='aspect-ratio:16 / 9 / 2'></div>",
            "<div style='aspect-ratio:auto 16 / 9 auto'></div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_css_text_wrapping_and_overflow(self):
        def paint_ahem(html):
            result = run(
                [ROOT / "build/chromatic", "png-ahem"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + html).encode(),
                stdout=PIPE,
                timeout=10,
            )
            result.check_returncode()
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(buf, x, y):
            o = (y * WIDTH + x) * 3
            return buf[o:o + 3]

        INK = b"\x00\x00\x00"
        GREEN = b"\x00\x66\x00"
        BG = b"\xee\xee\xff"

        # 1. overflow-wrap (break-word, anywhere), legacy word-wrap, word-break (break-all, break-word, keep-all), @supports
        wrap = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".row{display:flex;gap:20px}"
            ".box{width:100px;background:#eef}"
            ".ow-bw{overflow-wrap:break-word}"
            ".ow-any{overflow-wrap:anywhere}"
            ".ww-bw{word-wrap:break-word}"
            ".wb-all{word-break:break-all}"
            ".wb-bw{word-break:break-word}"
            "@supports (overflow-wrap: anywhere) and (word-wrap: break-word) and (word-break: break-all) and (text-overflow: ellipsis){.sup{color:#006600}}"
            "</style>"
            "<div class=row>"
            "<div class='box ow-bw sup'>AA BBBBBB</div>"
            "<div class='box wb-all'>AA BBBBBB</div>"
            "<div class='box ww-bw' style='text-indent:40px'>ABCDEFGH</div>"
            "<div class='box ow-bw' style='width:10px'>ABC</div>"
            "</div>"
        )
        # Box 0 (x=0..100, overflow-wrap: break-word + @supports green):
        # Line 0: "AA" (x=0..40, x=50 is BG); Line 1: "BBBBB" (x=0..100); Line 2: "B" (x=0..20, x=30 is BG)
        self.assertEqual(px(wrap, 10, 10), GREEN)
        self.assertEqual(px(wrap, 50, 10), BG)
        self.assertEqual(px(wrap, 90, 30), GREEN)
        self.assertEqual(px(wrap, 10, 50), GREEN)
        self.assertEqual(px(wrap, 30, 50), BG)
        # Box 1 (x=120..220, word-break: break-all):
        # Line 0: "AA BB" (x=120..160 ink, 160..180 space BG, 180..220 ink); Line 1: "BBBB" (x=120..200 ink, 210 BG); no line 2 ink
        self.assertEqual(px(wrap, 130, 10), INK)
        self.assertEqual(px(wrap, 170, 10), BG)
        self.assertEqual(px(wrap, 210, 10), INK)
        self.assertEqual(px(wrap, 190, 30), INK)
        self.assertEqual(px(wrap, 210, 30), BG)
        self.assertEqual(px(wrap, 130, 50), BG)
        # Box 2 (x=240..340, word-wrap: break-word + text-indent: 40px):
        # Line 0: indent 40px (240..280 BG) + "ABC" (280..340 ink); Line 1: "DEFGH" (240..340 ink)
        self.assertEqual(px(wrap, 260, 10), BG)
        self.assertEqual(px(wrap, 290, 10), INK)
        self.assertEqual(px(wrap, 330, 30), INK)
        # Box 3 (x=360..370, width: 10px < char_adv): forward progress -> 3 lines (y=0..60)
        self.assertEqual(px(wrap, 365, 10), INK)
        self.assertEqual(px(wrap, 365, 30), INK)
        self.assertEqual(px(wrap, 365, 50), INK)

        # 2. text-overflow: ellipsis with Ahem descender 'p' vs full-em ellipsis square
        ell = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".e{width:100px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;background:#eee}"
            "</style>"
            "<div class=e>pppppXXX</div>"
            "<div class=e style='overflow:visible'>pppppXXX</div>"
            "<div class=e style='width:50px'>p p p p</div>"
            "<div class=e style='width:60px'>p p p p</div>"
            "<div class=e style='width:15px'>pXX</div>"
            "<div class=e style='width:95px;letter-spacing:5px'>ppppX</div>"
        )
        EEE = b"\xee\xee\xee"
        # Row 0 (y=0..20, "pppppXXX" in 100px): 4 'p' (0..80 descender only) + ellipsis square at 80..100
        self.assertEqual(px(ell, 70, 10), EEE)
        self.assertEqual(px(ell, 70, 18), INK)
        self.assertEqual(px(ell, 90, 10), INK)
        # Row 1 (y=20..40, overflow: visible): NOT ellipsized -> glyph 4 at x=80..100 stays 'p' (EEE at y=30, INK at y=38)
        self.assertEqual(px(ell, 90, 30), EEE)
        self.assertEqual(px(ell, 90, 38), INK)
        # Row 2 (y=40..60, "p p p p" in 50px): space doesn't fit -> ellipsis at x=20..40
        self.assertEqual(px(ell, 30, 50), INK)
        self.assertEqual(px(ell, 45, 50), EEE)
        # Row 3 (y=60..80, "p p p p" in 60px): space fits -> ellipsis at x=40..60
        self.assertEqual(px(ell, 30, 70), EEE)
        self.assertEqual(px(ell, 50, 70), INK)
        # Row 4 (y=80..100, "pXX" in 15px): first char kept & clipped (not ellipsized)
        self.assertEqual(px(ell, 5, 90), EEE)
        self.assertEqual(px(ell, 5, 98), INK)
        # Row 5 (y=100..120, "ppppX" in 95px with letter-spacing: 5px): 3 'p' at 0,25,50 + ellipsis at 75..95
        self.assertEqual(px(ell, 60, 110), EEE)
        self.assertEqual(px(ell, 85, 110), INK)

        # 3. Intrinsic sizing: overflow-wrap: break-word keeps word min-content (80px), anywhere/break-all shrinks to 60px avail
        intr = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;color:#000}"
            ".w{width:60px}"
            ".ib{display:inline-block;background:#cde}"
            "</style>"
            "<div class=w><div class=ib style='overflow-wrap:break-word'>ABCD EF</div></div>"
            "<div class=w><div class=ib style='overflow-wrap:anywhere'>ABCD EF</div></div>"
        )
        # First inline-block has min-content 80px -> background extends to x=75 (height 40px: y=0..40)
        self.assertEqual(px(intr, 75, 30), b"\xcc\xdd\xee")
        # Second inline-block shrinks to avail 60px -> x=75 at y=50 is WHITE
        self.assertEqual(px(intr, 75, 50), WHITE)

        # 4. Fail-closed refusals -> exit 65, zero output
        for bad in [
            "<div style='font:20px/20px Ahem;overflow-wrap:break-all'>a</div>",
            "<div style='font:20px/20px Ahem;word-wrap:invalid'>a</div>",
            "<div style='font:20px/20px Ahem;word-break:auto-phrase'>a</div>",
            "<div style='font:20px/20px Ahem;text-overflow:\"...\"'>a</div>",
            "<div style='font:20px/20px Ahem;text-overflow:clip ellipsis'>a</div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png-ahem"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_clip_path_paint(self):
        def paint_rgb(body):
            result = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + body).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, msg=body)
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(pixels, x, y):
            offset = (y * 800 + x) * 3
            return pixels[offset:offset + 3]

        WHITE = b"\xff\xff\xff"
        RED = b"\xff\x00\x00"
        GREEN = b"\x00\x80\x00"
        BLUE = b"\x00\x00\xff"

        # 1. inset() clipping (4-edge + percent + child clipping)
        ins = paint_rgb(
            "<style>body{margin:0;background:#fff}"
            ".b{width:200px;height:120px;margin:20px;background:#ff0000;clip-path:inset(10px 30px 20px 40px)}"
            "</style><div class=b></div>"
        )
        # Box occupies x=20..220, y=20..140; inset leaves x=60..190, y=30..120.
        self.assertEqual(px(ins, 55, 70), WHITE)
        self.assertEqual(px(ins, 65, 70), RED)
        self.assertEqual(px(ins, 185, 70), RED)
        self.assertEqual(px(ins, 195, 70), WHITE)
        self.assertEqual(px(ins, 100, 25), WHITE)
        self.assertEqual(px(ins, 100, 35), RED)
        self.assertEqual(px(ins, 100, 115), RED)
        self.assertEqual(px(ins, 100, 125), WHITE)

        # 2. Negative inset expands clip past border-box (clips box-shadow at -15px)
        neg = paint_rgb(
            "<style>body{margin:0;background:#fff}"
            ".b{width:100px;height:100px;margin:40px;background:#0000ff;box-shadow:0 0 0 30px #ff0000;clip-path:inset(-15px)}"
            "</style><div class=b></div>"
        )
        # Box x=40..140; shadow x=10..170; clip-path x=25..155
        self.assertEqual(px(neg, 20, 90), WHITE)
        self.assertEqual(px(neg, 30, 90), RED)
        self.assertEqual(px(neg, 90, 90), BLUE)
        self.assertEqual(px(neg, 150, 90), RED)
        self.assertEqual(px(neg, 160, 90), WHITE)

        # 3. circle() and ellipse()
        circ = paint_rgb(
            "<style>body{margin:0;background:#fff}"
            ".c{width:160px;height:100px;margin:20px;background:#ff0000;clip-path:circle(40px at 80px 50px)}"
            ".e{width:200px;height:100px;margin:20px;background:#008000;clip-path:ellipse(80px 30px at 50% 50%)}"
            "</style><div class=c></div><div class=e></div>"
        )
        # Circle center=(100, 70), r=40
        self.assertEqual(px(circ, 100, 70), RED)
        self.assertEqual(px(circ, 100, 35), RED)
        self.assertEqual(px(circ, 25, 25), WHITE)
        # Ellipse at y=140..240, center=(120, 190), rx=80, ry=30
        self.assertEqual(px(circ, 120, 190), GREEN)
        self.assertEqual(px(circ, 190, 190), GREEN)
        self.assertEqual(px(circ, 120, 150), WHITE)

        # 4. polygon() nonzero vs evenodd on self-intersecting 5-point star
        poly = paint_rgb(
            "<style>body{margin:0;background:#fff}"
            ".a{width:160px;height:160px;margin:10px;background:#0000ff;"
            "clip-path:polygon(nonzero, 50% 0%, 20% 100%, 100% 38%, 0% 38%, 80% 100%)}"
            ".b{width:160px;height:160px;margin:10px;background:#ff0000;"
            "clip-path:polygon(evenodd, 50% 0%, 20% 100%, 100% 38%, 0% 38%, 80% 100%)}"
            "</style><div class=a></div><div class=b></div>"
        )
        # Star center: nonzero fills the center pentagon (BLUE), evenodd leaves a hole (WHITE)
        self.assertEqual(px(poly, 90, 95), BLUE)
        self.assertEqual(px(poly, 90, 265), WHITE)
        # Upper star tip is inside both
        self.assertEqual(px(poly, 90, 45), BLUE)
        self.assertEqual(px(poly, 90, 215), RED)

        # 5. <geometry-box> (padding-box / content-box) + @supports + stacking context
        geo = paint_rgb(
            "<style>body{margin:0;background:#fff}"
            ".b{width:100px;height:60px;padding:15px;border:10px solid #0000ff;margin:10px;background:#008000;clip-path:content-box}"
            "@supports (clip-path: inset(10px)){.s{width:100px;height:40px;margin:10px;background:#ff0000;clip-path:inset(10px)}}"
            "</style><div class=b></div><div class=s></div>"
        )
        # Border (10..20) and padding (20..35) clipped away; content (35..135, 35..95) visible
        self.assertEqual(px(geo, 15, 50), WHITE)
        self.assertEqual(px(geo, 25, 50), WHITE)
        self.assertEqual(px(geo, 50, 50), GREEN)
        # @supports block applied
        self.assertEqual(px(geo, 15, 140), WHITE)
        self.assertEqual(px(geo, 50, 140), RED)

        # 6. Fail-closed invalid/unsupported clip-path declarations -> exit 65
        for bad in [
            "<div style='width:50px;height:50px;clip-path:circle(-10px)'></div>",
            "<div style='width:50px;height:50px;clip-path:ellipse(20px)'></div>",
            "<div style='width:50px;height:50px;clip-path:polygon()'></div>",
            "<div style='width:50px;height:50px;clip-path:inset(10px round -5px)'></div>",
            "<div style='width:50px;height:50px;clip-path:border-box padding-box'></div>",
            "<div style='width:50px;height:50px;clip-path:url(#m)'></div>",
            "<div style='width:50px;height:50px;transform:scale(2);clip-path:inset(5px)'></div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_text_shadow_paint(self):
        def paint_ahem(html):
            result = run(
                [ROOT / "build/chromatic", "png-ahem"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + html).encode(),
                stdout=PIPE,
                timeout=10,
            )
            result.check_returncode()
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(buf, x, y):
            o = (y * WIDTH + x) * 3
            return buf[o:o + 3]

        GREEN = bytes([0, 128, 0])

        # 1. Sharp single offset + negative offset + multi-layer front-to-back paint order
        sharp = paint_ahem(
            "<style>body{margin:0;background:#fff;font:20px/20px Ahem}</style>"
            "<div style='margin:20px;color:#000;text-shadow:8px 6px rgb(255,0,0)'>X</div>"
            "<div style='margin:30px;color:rgb(0,0,255);text-shadow:-10px -8px rgb(0,180,0)'>X</div>"
            "<div style='margin:20px;color:#000;"
            "text-shadow:rgb(255,0,0) 6px 4px, rgb(0,255,0) 12px 8px, 18px 12px rgb(0,0,255)'>X</div>"
        )
        # First div: glyph at (20..40, 20..40), red shadow at (28..48, 26..46)
        self.assertEqual(px(sharp, 30, 30), bytes([0, 0, 0]))
        self.assertEqual(px(sharp, 44, 30), RED)
        self.assertEqual(px(sharp, 30, 43), RED)
        # Second div: glyph at (30..50, 70..90), green shadow at (20..40, 62..82)
        self.assertEqual(px(sharp, 25, 65), bytes([0, 180, 0]))
        self.assertEqual(px(sharp, 40, 80), BLUE)
        # Third div: glyph at (20..40, 120..140); first shadow (red) on top of second (lime) on top of third (blue)
        self.assertEqual(px(sharp, 42, 130), RED)     # inside red + lime + blue overlap -> red wins
        self.assertEqual(px(sharp, 48, 135), bytes([0, 255, 0]))  # outside red (x>=46), inside lime + blue -> lime wins
        self.assertEqual(px(sharp, 54, 140), BLUE)    # outside lime (x>=52), inside blue -> blue wins

        # 2. Inheritance with omitted currentColor overridden by child color, plus unset/initial/none
        inh = paint_ahem(
            "<style>body{margin:0;background:#fff;font:20px/20px Ahem}</style>"
            "<div style='margin:20px;color:rgb(255,0,0);text-shadow:10px 0px'>"
            "<div style='color:rgb(0,0,255)'>X</div>"
            "<div style='text-shadow:unset;color:rgb(0,128,0)'>X</div>"
            "<div style='text-shadow:initial'>X</div>"
            "<div style='text-shadow:none'>X</div>"
            "</div>"
        )
        self.assertEqual(px(inh, 45, 30), BLUE)       # child 1: inherited shadow uses child's blue foreground
        self.assertEqual(px(inh, 45, 50), GREEN)      # child 2: unset inherits shadow, uses child's green foreground
        self.assertEqual(px(inh, 45, 70), WHITE)      # child 3: initial clears shadow
        self.assertEqual(px(inh, 45, 90), WHITE)      # child 4: none clears shadow

        # 3. Gaussian blur shadow + overflow:hidden clipping + underline shadow + @supports/var()
        fx = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;--sh:6px 6px rgb(0,128,0)}"
            "@supports (text-shadow: 2px 2px red){.s{text-shadow:var(--sh)}}"
            "@supports (text-shadow: inset 2px 2px red){.s{text-shadow:10px 10px rgb(255,0,0)}}"
            "</style>"
            "<div style='margin:20px;color:#000;text-shadow:8px 6px 8px rgba(0,0,0,0.75)'>X</div>"
            "<div style='margin:20px;width:25px;height:25px;overflow:hidden;color:#000;text-shadow:12px 12px rgb(255,0,0)'>X</div>"
            "<div style='margin:20px;color:#000;text-decoration:underline;text-decoration-skip-ink:none;text-shadow:0px 10px rgb(255,0,0)'>p X</div>"
            "<div class='s' style='margin:20px;color:#000'>X</div>"
        )
        # Blurred shadow halo outside sharp edge (x=50, y=35) is soft gray (not white, not black)
        blur_px = px(fx, 50, 35)
        self.assertTrue(100 < blur_px[0] < 250 and blur_px[0] == blur_px[1] == blur_px[2], msg=f"blur={blur_px}")
        # Clipped div (y=60..85, x=20..45): shadow inside clip at (42, 75) is red; outside clip at (48, 75) is white
        self.assertEqual(px(fx, 42, 75), RED)
        self.assertEqual(px(fx, 48, 75), WHITE)
        # Underline shadow: y=105..125, underline at y=122..124, red shadow shifted +10px to y=132..134
        self.assertEqual(px(fx, 45, 132), RED)
        # @supports + var(--sh): y=145..165, green shadow at (42, 160)
        self.assertEqual(px(fx, 42, 160), GREEN)

        # 4. Fail-closed invalid/unsupported text-shadow declarations -> exit 65
        for bad in [
            "<div style='font:20px/20px Ahem;text-shadow:inset 2px 2px red'>X</div>",
            "<div style='font:20px/20px Ahem;text-shadow:2px 2px 4px 1px red'>X</div>",
            "<div style='font:20px/20px Ahem;text-shadow:2px 2px -2px red'>X</div>",
            "<div style='font:20px/20px Ahem;text-shadow:10% 2px red'>X</div>",
            "<div style='font:20px/20px Ahem;text-shadow:1px 1px,2px 2px,3px 3px,4px 4px,5px 5px'>X</div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png-ahem"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_css_border_and_outline_styles(self):
        def px(buf, x, y):
            off = (y * WIDTH + x) * 3
            return buf[off:off + 3]

        BLACK = b"\x00\x00\x00"
        DARK = b"\x2c\x2c\x2c"
        LIGHT = b"\xd4\xd4\xd4"

        # 1. All 7 new border styles rendered side-by-side at known coordinates
        scene = paint(
            "<style>body{margin:0;background:#fff}"
            ".b{position:absolute;width:40px;height:20px;box-sizing:content-box}"
            "</style>"
            "<div class=b style='left:10px;top:10px;border:2px dashed #000'></div>"
            "<div class=b style='left:70px;top:10px;border:4px dashed #000'></div>"
            "<div class=b style='left:140px;top:10px;border:2px dotted #000'></div>"
            "<div class=b style='left:200px;top:10px;border:4px dotted #000'></div>"
            "<div class=b style='left:270px;top:10px;border:6px double #000'></div>"
            "<div class=b style='left:340px;top:10px;border:6px groove #808080'></div>"
            "<div class=b style='left:410px;top:10px;border:6px ridge #808080'></div>"
            "<div class=b style='left:480px;top:10px;border:6px inset #808080'></div>"
            "<div class=b style='left:550px;top:10px;border:6px outset #808080'></div>"
            "<div class=b style='left:10px;top:60px;border-width:4px;border-color:#000;border-style:dashed dotted double solid'></div>"
        )
        # 2px dashed: (10..54, 10..34) starts with black dash, has white gap, ends with black dash
        self.assertEqual(px(scene, 10, 10), BLACK)
        self.assertEqual(px(scene, 53, 10), BLACK)
        top_2px_dashed = [px(scene, x, 10) for x in range(10, 54)]
        self.assertIn(WHITE, top_2px_dashed)
        self.assertGreater(top_2px_dashed.count(BLACK), 20)

        # 4px dashed: (70..118, 10..38) starts/ends black, has white gap, vertical sides also dashed
        self.assertEqual(px(scene, 70, 10), BLACK)
        self.assertEqual(px(scene, 117, 10), BLACK)
        self.assertIn(WHITE, [px(scene, x, 12) for x in range(70, 118)])
        self.assertIn(WHITE, [px(scene, 72, y) for y in range(14, 34)])

        # 2px dotted: (140..184, 10..34) crisp 2x2 square dots alternating with white
        self.assertEqual(px(scene, 140, 10), BLACK)
        self.assertEqual(px(scene, 141, 11), BLACK)
        self.assertIn(WHITE, [px(scene, x, 10) for x in range(140, 184)])

        # 4px dotted: (200..248, 10..38) circular dots with solid black center & AA corner
        self.assertEqual(px(scene, 201, 11), BLACK)
        self.assertEqual(px(scene, 202, 12), BLACK)
        corner_aa = px(scene, 200, 10)
        self.assertTrue(60 < corner_aa[0] < 220 and corner_aa[0] == corner_aa[1] == corner_aa[2], msg=f"aa={corner_aa}")
        self.assertIn(WHITE, [px(scene, x, 11) for x in range(200, 248)])

        # 6px double: (270..322, 10..42) -> 2px outer, 2px white gap, 2px inner on all 4 sides
        for y, expected in [(10, BLACK), (11, BLACK), (12, WHITE), (13, WHITE), (14, BLACK), (15, BLACK)]:
            self.assertEqual(px(scene, 295, y), expected, msg=f"double top y={y}")
        for x, expected in [(270, BLACK), (271, BLACK), (272, WHITE), (273, WHITE), (274, BLACK), (275, BLACK)]:
            self.assertEqual(px(scene, x, 25), expected, msg=f"double left x={x}")

        # 6px groove (#808080): outer 3px inset (top=DARK, bot=LIGHT), inner 3px outset (top=LIGHT, bot=DARK)
        self.assertEqual(px(scene, 365, 10), DARK)
        self.assertEqual(px(scene, 365, 12), DARK)
        self.assertEqual(px(scene, 365, 13), LIGHT)
        self.assertEqual(px(scene, 365, 15), LIGHT)
        self.assertEqual(px(scene, 365, 36), DARK)
        self.assertEqual(px(scene, 365, 41), LIGHT)
        # Top-right miter diagonal on outer ring: above diagonal is DARK (top), below is LIGHT (right)
        self.assertEqual(px(scene, 389, 10), DARK)
        self.assertEqual(px(scene, 391, 12), LIGHT)

        # 6px ridge (#808080): inverse of groove (top outer=LIGHT, top inner=DARK)
        self.assertEqual(px(scene, 435, 10), LIGHT)
        self.assertEqual(px(scene, 435, 13), DARK)
        self.assertEqual(px(scene, 435, 36), LIGHT)
        self.assertEqual(px(scene, 435, 41), DARK)

        # 6px inset (#808080): top/left=DARK, right/bottom=LIGHT
        self.assertEqual(px(scene, 505, 10), DARK)
        self.assertEqual(px(scene, 480, 25), DARK)
        self.assertEqual(px(scene, 531, 25), LIGHT)
        self.assertEqual(px(scene, 505, 41), LIGHT)

        # 6px outset (#808080): top/left=LIGHT, right/bottom=DARK
        self.assertEqual(px(scene, 575, 10), LIGHT)
        self.assertEqual(px(scene, 550, 25), LIGHT)
        self.assertEqual(px(scene, 601, 25), DARK)
        self.assertEqual(px(scene, 575, 41), DARK)

        # Mixed per-side styles (left:10, top:60, width:48, height:28): top=dashed, bottom=double (4px->1,2,1), left=solid
        self.assertIn(WHITE, [px(scene, x, 61) for x in range(10, 58)])
        self.assertEqual(px(scene, 30, 84), BLACK)
        self.assertEqual(px(scene, 30, 85), WHITE)
        self.assertEqual(px(scene, 30, 86), WHITE)
        self.assertEqual(px(scene, 30, 87), BLACK)
        self.assertEqual([px(scene, 11, y) for y in range(64, 84)], [BLACK] * 20)

        # 2. Styled outlines with outline-offset (including viewport edge clipping)
        outlines = paint(
            "<style>body{margin:0;background:#fff}.b{position:absolute;width:40px;height:20px}</style>"
            "<div class=b style='left:20px;top:20px;outline:4px dashed #ff0000;outline-offset:4px'></div>"
            "<div class=b style='left:100px;top:20px;outline:6px double #0000ff;outline-offset:2px'></div>"
            "<div class=b style='left:190px;top:20px;outline:6px groove #808080'></div>"
            "<div class=b style='left:0px;top:0px;outline:4px dotted #000000;outline-offset:2px'></div>"
        )
        # Dashed red outline: outer top is y = 20 - 4 - 4 = 12..16, x = 12..68
        self.assertEqual(px(outlines, 12, 12), RED)
        self.assertIn(WHITE, [px(outlines, x, 13) for x in range(12, 68)])
        # Double blue outline: outer top is y = 20 - 2 - 6 = 12..18 -> 12,13 blue; 14,15 white; 16,17 blue
        self.assertEqual(px(outlines, 120, 12), BLUE)
        self.assertEqual(px(outlines, 120, 14), WHITE)
        self.assertEqual(px(outlines, 120, 16), BLUE)
        # Groove outline: outer top y = 14..17 DARK, inner top y = 17..20 LIGHT
        self.assertEqual(px(outlines, 210, 14), DARK)
        self.assertEqual(px(outlines, 210, 17), LIGHT)

        # 3. CSS 2.2 §17.6.2.1 collapsed table border style precedence:
        # double (red) beats solid (blue); solid (blue) beats dashed (red) on equal widths
        tbl = paint(
            "<style>"
            "body{margin:0;background:#fff}"
            "table{border-collapse:collapse;margin:10px}"
            "td{width:40px;height:20px;padding:0}"
            "</style>"
            "<table><tr>"
            "<td style='border:6px solid #0000ff;border-right:6px double #ff0000'></td>"
            "<td style='border:6px dashed #008000;border-left:6px solid #0000ff'></td>"
            "</tr></table>"
        )
        # Shared vertical seam between col 0 and col 1 has 6px double red vs 6px solid blue -> double red wins!
        # Verify red double lines with white gap exist along the shared vertical border
        mid_row = [px(tbl, x, 24) for x in range(48, 62)]
        self.assertIn(RED, mid_row)
        self.assertNotIn(BLUE, mid_row)
        # Right outer border of col 1 is 6px dashed green: has both green and white along its vertical span
        GREEN = b"\x00\x80\x00"
        right_col = [px(tbl, 97, y) for y in range(10, 38)]
        self.assertIn(GREEN, right_col)
        self.assertIn(WHITE, right_col)

    def test_css_text_decoration_styles_thickness_offset(self):
        def paint_ahem(html):
            result = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                         input=(DOCTYPE + html).encode(), stdout=PIPE, timeout=10)
            result.check_returncode()
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(buf, x, y):
            o = (y * WIDTH + x) * 3
            return buf[o:o + 3]

        RED = b"\xff\x00\x00"
        GREEN = b"\x00\xff\x00"
        BLUE = b"\x00\x00\xff"
        BLACK = b"\x00\x00\x00"

        # 1. All 5 decoration styles, 4px thickness, underline-offset, @supports + var()
        # Use white-space:pre with spaces between Ahem glyphs so underline/overline pixels
        # in the middle (x=30..110) are unobstructed by opaque glyph squares.
        scene = paint_ahem(
            "<style>"
            ":root{--t:4px;--off:6px}"
            "body{margin:0;background:#fff;font:20px/20px Ahem;line-height:40px;white-space:pre;color:#000}"
            "div{height:40px}"
            ".dbl{text-decoration:underline double #f00}"
            ".dot{text-decoration:underline dotted #0f0}"
            ".dsh{text-decoration:underline dashed #00f}"
            ".wav{text-decoration:wavy #f00 underline}"
            "@supports (text-decoration-thickness: 4px) and (text-underline-offset: 6px) {"
            "  .thk{text-decoration:underline solid #f00 var(--t);text-underline-offset:var(--off)}"
            "}"
            ".zero{text-decoration:underline solid #f00 0}"
            ".pct{text-decoration:line-through solid #00f 20%}"
            ".calc{text-decoration:underline solid #0f0 calc(1px + 10%);text-underline-offset:-2px}"
            "</style>"
            "<div class=dbl>x     x</div>"
            "<div class=dot>x     x</div>"
            "<div class=dsh>x     x</div>"
            "<div class=wav>x     x</div>"
            "<div class=thk>x     x</div>"
            "<div class=zero>x     x</div>"
            "<div class=pct>x     x</div>"
            "<div class=calc>x     x</div>"
        )
        # Line height 40px, Ahem glyph 20px -> half-leading = 10px -> glyph_top = row*40 + 10,
        # default underline y_top = glyph_top + 17 = row*40 + 27.
        # Row 0 (.dbl): double 2px red -> bars at y=27..28 and y=30..31, white gap at y=29
        self.assertEqual(px(scene, 50, 27), RED)
        self.assertEqual(px(scene, 50, 28), RED)
        self.assertEqual(px(scene, 50, 29), WHITE)
        self.assertEqual(px(scene, 50, 30), RED)
        self.assertEqual(px(scene, 50, 31), RED)

        # Row 1 (.dot): dotted 2px green at y=67..68, period 4px -> alternating 2px green / 2px white
        dot_row = [px(scene, x, 67) for x in range(40, 80)]
        self.assertEqual(dot_row.count(GREEN), 20)
        self.assertEqual(dot_row.count(WHITE), 20)

        # Row 2 (.dsh): dashed 2px blue at y=107..108, dash=6px / gap=4px -> 60% blue, 40% white over 40px
        dash_row = [px(scene, x, 107) for x in range(40, 80)]
        self.assertEqual(dash_row.count(BLUE), 24)
        self.assertEqual(dash_row.count(WHITE), 16)

        # Row 3 (.wav): wavy 2px red at y=147..152 -> anti-aliased sine wave has red/pink ink & white gaps
        wavy_mid = [px(scene, x, 149) for x in range(40, 80)]
        self.assertTrue(any(p[0] == 255 and p[1] < 100 for p in wavy_mid))
        self.assertIn(WHITE, [px(scene, x, 147) for x in range(40, 80)])

        # Row 4 (.thk): solid 4px red, offset +6px -> glyph_top=170, baseline=186, y_top=186+6=192 -> 192..195
        self.assertEqual(px(scene, 50, 191), WHITE)
        for y in range(192, 196):
            self.assertEqual(px(scene, 50, y), RED)
        self.assertEqual(px(scene, 50, 196), WHITE)

        # Row 5 (.zero): 0px thickness paints nothing
        for y in range(225, 232):
            self.assertEqual(px(scene, 50, y), WHITE)

        # Row 6 (.pct): 20% of 20px = 4px line-through blue -> glyph_top=250, y_top=250+11-2=259 -> 259..262
        self.assertEqual(px(scene, 50, 258), WHITE)
        for y in range(259, 263):
            self.assertEqual(px(scene, 50, y), BLUE)
        self.assertEqual(px(scene, 50, 263), WHITE)

        # Row 7 (.calc): calc(1px + 10%) = 3px solid green, offset -2px -> glyph_top=290, baseline=306, y_top=304..306
        self.assertEqual(px(scene, 50, 303), WHITE)
        for y in range(304, 307):
            self.assertEqual(px(scene, 50, y), GREEN)
        self.assertEqual(px(scene, 50, 307), WHITE)

        # 2. Propagation of style, thickness, and inherited underline-offset + text-shadow
        prop = paint_ahem(
            "<style>"
            "body{margin:0;background:#fff;font:20px/20px Ahem;line-height:40px;white-space:pre;color:#000}"
            ".p{text-decoration:double 4px #f00 underline;text-underline-offset:4px}"
            ".ib{display:inline-block}"
            ".sh{text-decoration:underline solid #00f 4px;text-shadow:0 10px 0 #0f0}"
            "</style>"
            "<div class=p><div>x     x</div><div><div class=ib>x     x</div></div></div>"
            "<div class=sh>x     x</div>"
        )
        # Propagated child (row 0): glyph_top=10, baseline=26, offset=4 -> double 4px at 30..33, gap 34, 35..38
        self.assertEqual(px(prop, 50, 30), RED)
        self.assertEqual(px(prop, 50, 33), RED)
        self.assertEqual(px(prop, 50, 34), WHITE)
        self.assertEqual(px(prop, 50, 35), RED)
        self.assertEqual(px(prop, 50, 38), RED)
        # inline-block child (row 1): ancestor underline does NOT propagate
        for y in range(65, 80):
            self.assertEqual(px(prop, 50, y), WHITE)
        # text-shadow on 4px solid blue underline (row 2): glyph_top=90, underline y=107..110, shadow y=117..120
        self.assertEqual(px(prop, 50, 108), BLUE)
        self.assertEqual(px(prop, 50, 118), GREEN)

        # 3. Fail-closed refusals -> exit 65, empty stdout
        for bad in [
            "<div style='font:20px/20px Ahem;text-decoration-style:bogus'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration-thickness:-2px'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration-thickness:2vw'>a</div>",
            "<div style='font:20px/20px Ahem;text-underline-offset:2vw'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration:solid dashed underline'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration:2px 3px underline'>a</div>",
            "<div style='font:20px/20px Ahem;text-decoration:underline -2px'>a</div>",
        ]:
            refused = run([ROOT / "build/chromatic", "png-ahem"], cwd=ROOT, env={"PATH": ""},
                          input=(DOCTYPE + bad).encode(), stdout=PIPE, timeout=10)
            self.assertEqual(refused.returncode, 65, bad)
            self.assertEqual(refused.stdout, b"", bad)

    def test_filter_paint(self):
        def paint_rgb(body):
            result = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + "<style>html,body{margin:0;padding:0;background:#fff}</style>" + body).encode(),
                stdout=PIPE,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, msg=body)
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(pixels, x, y):
            offset = (y * 800 + x) * 3
            return tuple(pixels[offset:offset + 3])

        # 1. All sRGB color-matrix and opacity functions on #c08040 (verified vs Chrome 158)
        cases = [
            ("brightness(0.5)", (96, 64, 32)),
            ("brightness(1.5)", (255, 192, 96)),
            ("contrast(0.5)", (160, 128, 96)),
            ("contrast(2)", (255, 129, 0)),
            ("grayscale(1)", (137, 137, 137)),
            ("grayscale(0.5)", (164, 132, 100)),
            ("sepia(1)", (186, 166, 129)),
            ("sepia(0.5)", (189, 147, 96)),
            ("invert(1)", (63, 127, 191)),
            ("invert(0.5)", (128, 128, 128)),
            ("saturate(0)", (137, 137, 137)),
            ("saturate(2)", (247, 119, 0)),
            ("hue-rotate(90deg)", (64, 164, 82)),
            ("hue-rotate(180deg)", (82, 146, 210)),
            ("hue-rotate(-90deg)", (210, 110, 192)),
            ("opacity(0.5)", (223, 191, 159)),
            ("brightness(0.5) invert(1)", (159, 191, 223)),
            ("invert(1) brightness(0.5)", (32, 64, 96)),
        ]
        for decl, expected in cases:
            img = paint_rgb(f"<div style='width:80px;height:80px;background:#c08040;filter:{decl}'></div>")
            self.assertEqual(px(img, 40, 40), expected, msg=decl)
            # Backdrop outside filtered element must never be modified
            self.assertEqual(px(img, 120, 40), (255, 255, 255), msg=decl)

        # 2. blur(4px) Gaussian falloff (symmetric across edge x=40)
        blur_img = paint_rgb("<div style='width:100px;height:100px;margin:40px;background:#000;filter:blur(4px)'></div>")
        edge = [px(blur_img, x, 90)[0] for x in range(36, 45)]
        self.assertEqual(edge, [207, 187, 165, 140, 115, 90, 68, 48, 33])
        self.assertEqual(px(blur_img, 90, 90), (0, 0, 0))
        self.assertEqual(px(blur_img, 10, 90), (255, 255, 255))

        # 3. drop-shadow() sharp offset, blurred halo, currentColor default, and chained shadow
        ds_img = paint_rgb(
            "<style>.a{width:60px;height:60px;margin:30px;background:#ff0000;color:#0000ff;"
            "filter:drop-shadow(20px 10px 0px)}"
            ".b{width:60px;height:60px;margin:30px;background:#ff0000;filter:drop-shadow(0 0 4px #000)}</style>"
            "<div class=a></div><div class=b></div>"
        )
        # .a occupies x=30..90, y=30..90; shadow occupies x=50..110, y=40..100 in currentColor (#0000ff)
        self.assertEqual(px(ds_img, 60, 60), (255, 0, 0))
        self.assertEqual(px(ds_img, 100, 60), (0, 0, 255))
        self.assertEqual(px(ds_img, 60, 95), (0, 0, 255))
        self.assertEqual(px(ds_img, 15, 60), (255, 255, 255))
        # .b blurred halo at x=26..29 (margin collapsed: 30+60+30=120..180)
        self.assertEqual([px(ds_img, x, 150)[0] for x in range(26, 30)], [207, 187, 165, 140])

        # 4. filter runs before clip-path and opacity (matching Chrome 158)
        combo = paint_rgb(
            "<div style='width:100px;height:100px;margin:20px;background:#f00;"
            "clip-path:inset(20px);filter:drop-shadow(15px 0 0 #00f)'></div>"
        )
        # Box 20..120, clip-path inset 40..100 clips the shadow extending to x=108
        self.assertEqual(px(combo, 70, 70), (255, 0, 0))
        self.assertEqual(px(combo, 108, 70), (255, 255, 255))

        op_img = paint_rgb(
            "<div style='width:100px;height:100px;background:#808080;opacity:0.5;filter:opacity(0.5)'></div>"
        )
        self.assertEqual(px(op_img, 50, 50), (223, 223, 223))

        # 5. Nested filters, non-root fixed containing block, and @supports
        nested = paint_rgb(
            "<style>"
            ".outer{width:120px;height:120px;padding:20px;background:#f00;filter:invert(1)}"
            ".inner{width:60px;height:60px;background:#0f0;filter:invert(1)}"
            ".cb{width:100px;height:100px;margin:40px;background:#eee;filter:brightness(1)}"
            ".fix{position:fixed;top:10px;left:10px;width:20px;height:20px;background:#f00}"
            "@supports (filter: blur(2px)){.sup{width:40px;height:40px;background:#00f;filter:invert(1)}}"
            "</style>"
            "<div class=outer><div class=inner></div></div>"
            "<div class=cb><div class=fix></div></div>"
            "<div class=sup></div>"
        )
        # Outer red inverted once -> cyan; inner green inverted twice -> green
        self.assertEqual(px(nested, 10, 10), (0, 255, 255))
        self.assertEqual(px(nested, 50, 50), (0, 255, 0))
        # Fixed child anchored to .cb (y=160+40=200, x=40 -> child at x=50..70, y=210..230), NOT viewport (10,10)
        self.assertEqual(px(nested, 55, 215), (255, 0, 0))
        # @supports applied: blue inverted -> yellow at y=340..380
        self.assertEqual(px(nested, 20, 355), (255, 255, 0))

        # 6. Fail-closed invalid / unsupported filter declarations -> exit 65
        for bad in [
            "<div style='width:50px;height:50px;filter:blur(-2px)'></div>",
            "<div style='width:50px;height:50px;filter:blur(50%)'></div>",
            "<div style='width:50px;height:50px;filter:brightness(-0.5)'></div>",
            "<div style='width:50px;height:50px;filter:hue-rotate(90)'></div>",
            "<div style='width:50px;height:50px;filter:drop-shadow(inset 2px 2px #000)'></div>",
            "<div style='width:50px;height:50px;filter:drop-shadow(1px 2px 3px 4px #000)'></div>",
            "<div style='width:50px;height:50px;filter:url(#f)'></div>",
            "<div style='width:50px;height:50px;filter:unknown(1)'></div>",
            "<div style='width:50px;height:50px;transform:scale(2);filter:invert(1)'></div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_mix_blend_mode_and_isolation(self):
        """CSS Compositing and Blending Level 1: mix-blend-mode (16 modes) and isolation."""
        def paint_rgb(html):
            result = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + html).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, msg=html)
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(pixels, x, y):
            off = (y * WIDTH + x) * 3
            return tuple(pixels[off:off + 3])

        # 1. All 16 W3C Compositing 1 blend modes over rgb(220, 180, 60) with fg rgb(80, 160, 210)
        modes = [
            ("normal", (80, 160, 210)),
            ("multiply", (69, 113, 49)),
            ("screen", (231, 227, 221)),
            ("overlay", (207, 199, 99)),
            ("darken", (80, 160, 60)),
            ("lighten", (220, 180, 210)),
            ("color-dodge", (255, 255, 255)),
            ("color-burn", (143, 135, 18)),
            ("hard-light", (138, 199, 186)),
            ("soft-light", (209, 189, 101)),
            ("difference", (140, 20, 150)),
            ("exclusion", (162, 114, 171)),
            ("hue", (110, 199, 255)),
            ("saturation", (212, 180, 82)),
            ("color", (117, 197, 247)),
            ("luminosity", (183, 143, 23)),
        ]
        cells = "".join(
            f"<div style='position:absolute;left:{idx * 45}px;top:60px;width:40px;height:40px;"
            f"background:rgb(80,160,210);mix-blend-mode:{mode}'></div>"
            for idx, (mode, _) in enumerate(modes)
        )
        sheet = paint_rgb(
            "<style>html,body{margin:0;padding:0;width:800px;height:600px;background:rgb(220,180,60)}</style>"
            # Non-isolated wrapper vs isolation:isolate vs z-index:0 stacking context
            "<div style='position:absolute;left:0px;top:0px;width:40px;height:40px'>"
            "<div style='width:40px;height:40px;background:rgb(50,120,200);mix-blend-mode:difference'></div></div>"
            "<div style='position:absolute;left:50px;top:0px;width:40px;height:40px;isolation:isolate'>"
            "<div style='width:40px;height:40px;background:rgb(50,120,200);mix-blend-mode:difference'></div></div>"
            "<div style='position:absolute;left:100px;top:0px;width:40px;height:40px;z-index:0'>"
            "<div style='width:40px;height:40px;background:rgb(50,120,200);mix-blend-mode:difference'></div></div>"
            # Semi-transparent isolated group + semi-transparent blended child
            "<div style='position:absolute;left:150px;top:0px;width:40px;height:40px;isolation:isolate;background:rgba(255,0,0,0.5)'>"
            "<div style='width:40px;height:40px;background:rgba(0,0,255,0.5);mix-blend-mode:multiply'></div></div>"
            # mix-blend-mode + opacity, + filter, + clip-path
            "<div style='position:absolute;left:200px;top:0px;width:40px;height:40px;background:rgb(50,120,200);mix-blend-mode:multiply;opacity:0.5'></div>"
            "<div style='position:absolute;left:250px;top:0px;width:40px;height:40px;background:rgb(50,120,200);mix-blend-mode:difference;filter:invert(1)'></div>"
            "<div style='position:absolute;left:300px;top:0px;width:40px;height:40px;background:rgb(50,120,200);mix-blend-mode:difference;clip-path:inset(10px)'></div>"
            + cells
        )
        self.assertEqual(px(sheet, 700, 500), (220, 180, 60))
        self.assertEqual(px(sheet, 20, 20), (170, 60, 140))
        self.assertEqual(px(sheet, 70, 20), (50, 120, 200))
        self.assertEqual(px(sheet, 120, 20), (50, 120, 200))
        self.assertEqual(px(sheet, 170, 20), (118, 44, 79))
        self.assertEqual(px(sheet, 220, 20), (131, 132, 53))
        self.assertEqual(px(sheet, 270, 20), (15, 45, 5))
        self.assertEqual(px(sheet, 320, 20), (170, 60, 140))
        self.assertEqual(px(sheet, 302, 2), (220, 180, 60))
        for idx, (mode, expected) in enumerate(modes):
            self.assertEqual(px(sheet, idx * 45 + 20, 80), expected, msg=mode)

        # 2. W3C color-dodge / color-burn boundary cases (Cb=0 -> 0; Cb=1 -> 1)
        edge = paint_rgb(
            "<style>body{margin:0;background:#fff}</style>"
            "<div style='position:absolute;left:0px;top:0px;width:40px;height:40px;background:#000'></div>"
            "<div style='position:absolute;left:0px;top:0px;width:40px;height:40px;background:#fff;mix-blend-mode:color-dodge'></div>"
            "<div style='position:absolute;left:50px;top:0px;width:40px;height:40px;background:#fff'></div>"
            "<div style='position:absolute;left:50px;top:0px;width:40px;height:40px;background:#000;mix-blend-mode:color-burn'></div>"
            "<div style='position:absolute;left:100px;top:0px;width:40px;height:40px;background:#808080'></div>"
            "<div style='position:absolute;left:100px;top:0px;width:40px;height:40px;background:#fff;mix-blend-mode:color-dodge'></div>"
            "<div style='position:absolute;left:150px;top:0px;width:40px;height:40px;background:#808080'></div>"
            "<div style='position:absolute;left:150px;top:0px;width:40px;height:40px;background:#000;mix-blend-mode:color-burn'></div>"
        )
        self.assertEqual(px(edge, 20, 20), (0, 0, 0))
        self.assertEqual(px(edge, 70, 20), (255, 255, 255))
        self.assertEqual(px(edge, 120, 20), (255, 255, 255))
        self.assertEqual(px(edge, 170, 20), (0, 0, 0))

        # 3. Root html blending against canvas, body canvas propagation, isolation stacking context, @supports & var()
        root_img = paint_rgb(
            "<style>html{background:#00f;mix-blend-mode:difference}body{margin:0}</style>"
        )
        self.assertEqual(px(root_img, 40, 40), (255, 255, 0))

        body_prop = paint_rgb(
            "<style>body{margin:0;width:200px;height:200px;background:#00f;mix-blend-mode:difference}</style>"
            "<div style='width:100px;height:100px;background:#f00'></div>"
        )
        self.assertEqual(px(body_prop, 50, 50), (255, 0, 255))
        self.assertEqual(px(body_prop, 150, 150), (0, 0, 255))

        sc_img = paint_rgb(
            "<style>"
            "body{margin:0;background:#ff0;--bm:difference;--iso:isolate}"
            "@supports (mix-blend-mode: multiply) and (isolation: isolate){"
            ".wrap{position:relative;width:60px;height:60px;background:#0f0;isolation:var(--iso)}"
            ".neg{position:absolute;top:0;left:0;width:40px;height:40px;background:#00f;z-index:-1}"
            ".sup{width:40px;height:40px;background:#00f;mix-blend-mode:var(--bm)}"
            "}"
            "</style>"
            "<div class=wrap><div class=neg></div></div>"
            "<div class=sup></div>"
        )
        # Because .wrap creates a stacking context via isolation:isolate, z-index:-1 .neg paints ABOVE .wrap's #0f0 background
        self.assertEqual(px(sc_img, 20, 20), (0, 0, 255))
        # .sup blends blue over yellow body with difference -> white
        self.assertEqual(px(sc_img, 20, 80), (255, 255, 255))

        # 4. Fail-closed invalid mix-blend-mode / isolation declarations -> exit 65
        for bad in [
            "<div style='width:40px;height:40px;mix-blend-mode:none'></div>",
            "<div style='width:40px;height:40px;mix-blend-mode:plus-lighter'></div>",
            "<div style='width:40px;height:40px;mix-blend-mode:multiply screen'></div>",
            "<div style='width:40px;height:40px;isolation:none'></div>",
            "<div style='width:40px;height:40px;isolation:isolate auto'></div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_backdrop_filter_paint(self):
        """CSS Filter Effects Level 2: backdrop-filter painting, Backdrop Roots, CBs, and fail-closed refusals."""
        def paint_rgb(html):
            result = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + html).encode(),
                stdout=PIPE,
                timeout=15,
            )
            self.assertEqual(result.returncode, 0, msg=html)
            return decode(result.stdout, WIDTH, HEIGHT)

        def px(pixels, x, y):
            off = (y * WIDTH + x) * 3
            return tuple(pixels[off:off + 3])

        # 1. Core backdrop-filter functions, blur edge clamping, border-radius, opacity, clip-path,
        #    fixed CB, Backdrop Root isolation (opacity/clip-path/filter/mix-blend-mode/backdrop-filter
        #    isolate, whereas isolation:isolate does NOT), and composition with filter & mix-blend-mode.
        scene = paint_rgb(
            "<style>"
            "html,body{margin:0;padding:0;width:800px;height:600px;background:rgb(200,120,40)}"
            ".split-l{position:absolute;left:220px;top:20px;width:40px;height:80px;background:#000}"
            ".split-r{position:absolute;left:260px;top:20px;width:40px;height:80px;background:#fff}"
            "</style>"
            "<div class=split-l></div><div class=split-r></div>"
            # 1. invert(1) + semi-transparent white bg
            "<div style='position:absolute;left:20px;top:20px;width:80px;height:80px;backdrop-filter:invert(1);background:rgba(255,255,255,0.5)'></div>"
            # 2. invert(1) transparent bg
            "<div style='position:absolute;left:120px;top:20px;width:80px;height:80px;backdrop-filter:invert(1)'></div>"
            # 3. blur(4px) across #000/#fff boundary at x=260
            "<div style='position:absolute;left:230px;top:30px;width:60px;height:60px;backdrop-filter:blur(4px)'></div>"
            # 4. border-radius:40px + invert(1)
            "<div style='position:absolute;left:320px;top:20px;width:80px;height:80px;border-radius:40px;backdrop-filter:invert(1)'></div>"
            # 5. invert(1) + opacity:0.5
            "<div style='position:absolute;left:420px;top:20px;width:80px;height:80px;backdrop-filter:invert(1);opacity:0.5'></div>"
            # 6. invert(1) + clip-path:inset(15px)
            "<div style='position:absolute;left:520px;top:20px;width:80px;height:80px;backdrop-filter:invert(1);clip-path:inset(15px)'></div>"
            # 7. position:fixed child inside backdrop-filter containing block
            "<div style='position:absolute;left:20px;top:140px;width:100px;height:100px;backdrop-filter:brightness(1)'>"
            "<div style='position:fixed;left:10px;top:10px;width:30px;height:30px;background:#0f0'></div></div>"
            # 8. Backdrop Root isolation: opacity:0.8 parent blocks backdrop-filter from seeing body
            "<div style='position:absolute;left:140px;top:140px;width:80px;height:80px;opacity:0.8'>"
            "<div style='width:80px;height:80px;backdrop-filter:invert(1)'></div></div>"
            # 9. isolation:isolate is NOT a Backdrop Root (sees both sibling and body)
            "<div style='position:absolute;left:240px;top:140px;width:80px;height:80px;isolation:isolate'>"
            "<div style='position:absolute;left:0;top:0;width:40px;height:80px;background:rgb(40,80,200)'></div>"
            "<div style='position:absolute;left:0;top:0;width:80px;height:80px;backdrop-filter:invert(1)'></div></div>"
            # 10. backdrop-filter + filter on same element
            "<div style='position:absolute;left:340px;top:140px;width:80px;height:80px;backdrop-filter:invert(1);filter:brightness(0.5)'></div>"
            # 11. backdrop-filter + mix-blend-mode:multiply (transparent bg vs solid bg vs opacity:0.5)
            "<div style='position:absolute;left:440px;top:140px;width:80px;height:80px;backdrop-filter:invert(1);mix-blend-mode:multiply'></div>"
            "<div style='position:absolute;left:540px;top:140px;width:80px;height:80px;backdrop-filter:invert(1);mix-blend-mode:multiply;background:rgb(200,100,50)'></div>"
            "<div style='position:absolute;left:640px;top:140px;width:80px;height:80px;backdrop-filter:invert(1);mix-blend-mode:multiply;opacity:0.5'></div>"
            # 12. Chained backdrop-filter + @supports + var() + parent backdrop-filter as Backdrop Root
            "<style>:root{--bf:grayscale(1) brightness(0.5)}@supports (backdrop-filter: blur(4px)){.bf-sup{backdrop-filter:var(--bf)}}</style>"
            "<div class=bf-sup style='position:absolute;left:20px;top:260px;width:80px;height:80px'></div>"
            "<div style='position:absolute;left:120px;top:260px;width:80px;height:80px;backdrop-filter:invert(1)'>"
            "<div style='width:40px;height:80px;backdrop-filter:grayscale(1)'></div></div>"
            # 13. Backdrop Root triggers: clip-path, mix-blend-mode, filter parents
            "<div style='position:absolute;left:220px;top:260px;width:80px;height:80px;clip-path:inset(0px)'>"
            "<div style='width:80px;height:80px;backdrop-filter:invert(1)'></div></div>"
            "<div style='position:absolute;left:320px;top:260px;width:80px;height:80px;mix-blend-mode:multiply'>"
            "<div style='width:80px;height:80px;backdrop-filter:invert(1)'></div></div>"
            "<div style='position:absolute;left:420px;top:260px;width:80px;height:80px;filter:brightness(1)'>"
            "<div style='width:80px;height:80px;backdrop-filter:invert(1)'></div></div>"
        )
        self.assertEqual(px(scene, 700, 500), (200, 120, 40))
        self.assertEqual(px(scene, 60, 60), (155, 195, 235))
        self.assertEqual(px(scene, 160, 60), (55, 135, 215))
        # Blur across x=260 edge: untouched outside box, smooth Gaussian inside
        self.assertEqual(px(scene, 225, 60), (0, 0, 0))
        self.assertEqual([px(scene, x, 60)[0] for x in (256, 258, 260, 262, 264)], [48, 90, 140, 187, 222])
        self.assertEqual(px(scene, 295, 60), (255, 255, 255))
        # Rounded border-box clipping
        self.assertEqual(px(scene, 360, 60), (55, 135, 215))
        self.assertEqual(px(scene, 322, 22), (200, 120, 40))
        # Opacity & clip-path on backdrop-filter element
        self.assertEqual(px(scene, 460, 60), (128, 128, 128))
        self.assertEqual(px(scene, 560, 60), (55, 135, 215))
        self.assertEqual(px(scene, 525, 25), (200, 120, 40))
        # Fixed CB anchored to backdrop-filter ancestor
        self.assertEqual(px(scene, 45, 165), (0, 255, 0))
        self.assertEqual(px(scene, 15, 15), (200, 120, 40))
        # Backdrop Root isolation vs isolation:isolate
        self.assertEqual(px(scene, 180, 180), (200, 120, 40))
        self.assertEqual(px(scene, 260, 180), (215, 175, 55))
        self.assertEqual(px(scene, 300, 180), (55, 135, 215))
        # Composition with filter & mix-blend-mode
        self.assertEqual(px(scene, 380, 180), (28, 68, 108))
        self.assertEqual(px(scene, 480, 180), (55, 135, 215))
        self.assertEqual(px(scene, 580, 180), (43, 53, 42))
        self.assertEqual(px(scene, 680, 180), (128, 128, 128))
        # Chained + @supports + var() and nested Backdrop Root triggers
        self.assertEqual(px(scene, 60, 300), (66, 66, 66))
        self.assertEqual(px(scene, 140, 300), (55, 135, 215))
        self.assertEqual(px(scene, 180, 300), (55, 135, 215))
        self.assertEqual(px(scene, 260, 300), (200, 120, 40))
        self.assertEqual(px(scene, 360, 300), (200, 120, 40))
        self.assertEqual(px(scene, 460, 300), (200, 120, 40))

        # 2. Fail-closed invalid / unsupported backdrop-filter declarations -> exit 65
        for bad in [
            "<div style='width:50px;height:50px;backdrop-filter:blur(-2px)'></div>",
            "<div style='width:50px;height:50px;backdrop-filter:blur(50%)'></div>",
            "<div style='width:50px;height:50px;backdrop-filter:brightness(-0.5)'></div>",
            "<div style='width:50px;height:50px;backdrop-filter:url(#f)'></div>",
            "<div style='width:50px;height:50px;backdrop-filter:unknown(1)'></div>",
            "<div style='width:50px;height:50px;transform:scale(2);backdrop-filter:invert(1)'></div>",
        ]:
            refused = run(
                [ROOT / "build/chromatic", "png"],
                cwd=ROOT,
                env={"PATH": ""},
                input=(DOCTYPE + bad).encode(),
                stdout=PIPE,
                timeout=10,
            )
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_background_blend_mode(self):
        """CSS Compositing and Blending Level 1: background-blend-mode (16 modes), isolation, canvas propagation, and fail-closed refusals."""
        def px(img, x, y):
            off = (y * WIDTH + x) * 3
            return (img[off], img[off + 1], img[off + 2])

        modes = [
            ("normal", (100, 200, 240)),
            ("multiply", (78, 78, 47)),
            ("screen", (222, 222, 243)),
            ("overlay", (188, 157, 94)),
            ("darken", (100, 100, 50)),
            ("lighten", (200, 200, 240)),
            ("color-dodge", (255, 255, 255)),
            ("color-burn", (115, 57, 37)),
            ("hard-light", (157, 188, 231)),
            ("soft-light", (191, 134, 106)),
            ("difference", (100, 100, 190)),
            ("exclusion", (143, 143, 196)),
            ("hue", (45, 152, 195)),
            ("saturation", (195, 102, 55)),
            ("color", (50, 150, 190)),
            ("luminosity", (250, 150, 100)),
        ]
        divs = []
        for idx, (mode, _) in enumerate(modes):
            x = (idx % 8) * 50
            y = (idx // 8) * 50
            divs.append(
                f"<div style='position:absolute;left:{x}px;top:{y}px;width:40px;height:40px;"
                "background-color:rgb(200,100,50);"
                "background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));"
                f"background-blend-mode:{mode}'></div>"
            )
        # Row 2 (y=120): isolation over colored parent (transparent + semi-transparent),
        # background shorthand preservation, border-radius, background-clip:content-box,
        # composition with mix-blend-mode and opacity, plus @supports & var().
        divs.append(
            "<div style='position:absolute;left:0px;top:120px;width:40px;height:40px;background:rgb(0,255,0)'>"
            "<div style='width:40px;height:40px;background-image:linear-gradient(rgb(200,100,50),rgb(200,100,50));"
            "background-blend-mode:multiply'></div></div>"
        )
        divs.append(
            "<div style='position:absolute;left:50px;top:120px;width:40px;height:40px;background:rgb(0,255,0)'>"
            "<div style='width:40px;height:40px;background-color:rgba(200,100,50,0.5);"
            "background-image:linear-gradient(rgba(100,200,240,0.5),rgba(100,200,240,0.5));"
            "background-blend-mode:multiply'></div></div>"
        )
        divs.append(
            "<div style='position:absolute;left:100px;top:120px;width:40px;height:40px;"
            "background-blend-mode:multiply;background:rgb(200,100,50) linear-gradient(rgb(100,200,240),rgb(100,200,240))'></div>"
        )
        divs.append(
            "<div style='position:absolute;left:150px;top:120px;width:40px;height:40px;border-radius:10px;"
            "background-color:rgb(200,100,50);background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));"
            "background-blend-mode:difference'></div>"
        )
        divs.append(
            "<div style='position:absolute;left:200px;top:120px;width:40px;height:40px;padding:10px;box-sizing:border-box;"
            "border-radius:6px;background-clip:content-box;background-color:rgb(200,100,50);"
            "background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));background-blend-mode:screen'></div>"
        )
        divs.append(
            "<div style='position:absolute;left:250px;top:120px;width:40px;height:40px;background:rgb(200,200,200)'>"
            "<div style='width:40px;height:40px;background-color:rgb(200,100,50);"
            "background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));"
            "background-blend-mode:multiply;mix-blend-mode:difference'></div></div>"
        )
        divs.append(
            "<div style='position:absolute;left:300px;top:120px;width:40px;height:40px;"
            "background-color:rgb(200,100,50);background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));"
            "background-blend-mode:multiply;opacity:0.5'></div>"
        )
        divs.append(
            "<div class='sup' style='position:absolute;left:350px;top:120px;width:40px;height:40px;"
            "background-color:rgb(200,100,50);background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240))'></div>"
        )

        scene = paint(
            "<style>:root{--bbm:exclusion}body{margin:0;background:#fff}"
            "@supports (background-blend-mode: exclusion){.sup{background-blend-mode:var(--bbm)}}</style>"
            + "".join(divs)
        )
        for idx, (mode, expected) in enumerate(modes):
            x = (idx % 8) * 50 + 20
            y = (idx // 8) * 50 + 20
            self.assertEqual(px(scene, x, y), expected, msg=mode)
        self.assertEqual(px(scene, 20, 140), (200, 100, 50))
        self.assertEqual(px(scene, 70, 140), (94, 157, 84))
        self.assertEqual(px(scene, 120, 140), (78, 78, 47))
        self.assertEqual(px(scene, 170, 140), (100, 100, 190))
        self.assertEqual(px(scene, 151, 121), (255, 255, 255))
        self.assertEqual(px(scene, 220, 140), (222, 222, 243))
        self.assertEqual(px(scene, 205, 140), (255, 255, 255))
        self.assertEqual(px(scene, 270, 140), (122, 122, 153))
        self.assertEqual(px(scene, 320, 140), (166, 166, 151))
        self.assertEqual(px(scene, 370, 140), (143, 143, 196))

        # Root/body canvas propagation (opaque, semi-transparent isolated, transparent isolated, html)
        body_opaque = paint(
            "<style>body{margin:0;height:200px;background-color:rgb(200,100,50);"
            "background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));background-blend-mode:multiply}</style>"
        )
        self.assertEqual(px(body_opaque, 40, 40), (78, 78, 47))
        body_semi = paint(
            "<style>body{margin:0;height:200px;background-color:rgba(200,100,50,0.5);"
            "background-image:linear-gradient(rgba(100,200,240,0.5),rgba(100,200,240,0.5));background-blend-mode:multiply}</style>"
        )
        self.assertEqual(px(body_semi, 40, 40), (157, 157, 147))
        body_transp = paint(
            "<style>body{margin:0;height:200px;background-color:transparent;"
            "background-image:linear-gradient(rgb(200,100,50),rgb(200,100,50));background-blend-mode:difference}</style>"
        )
        self.assertEqual(px(body_transp, 40, 40), (200, 100, 50))
        html_screen = paint(
            "<style>html{height:200px;background-color:rgb(200,100,50);"
            "background-image:linear-gradient(rgb(100,200,240),rgb(100,200,240));background-blend-mode:screen}"
            "body{margin:0}</style>"
        )
        self.assertEqual(px(html_screen, 40, 40), (222, 222, 243))

        # Fail-closed invalid / unsupported background-blend-mode declarations -> exit 65
        for bad in [
            "<div style='width:40px;height:40px;background-blend-mode:none'></div>",
            "<div style='width:40px;height:40px;background-blend-mode:plus-lighter'></div>",
            "<div style='width:40px;height:40px;background-blend-mode:multiply screen'></div>",
            "<div style='width:40px;height:40px;background-blend-mode:multiply, screen'></div>",
        ]:
            refused = invoke(DOCTYPE + bad)
            self.assertEqual(refused.returncode, 65, msg=bad)
            self.assertEqual(refused.stdout, b"", msg=bad)

    def test_position_sticky_stacking_and_paint(self):
        # Verified 0-diff against Chrome 158:
        # 1) position:sticky creates a stacking context even with z-index:auto,
        #    so a z-index:-1 child paints above the sticky parent's background.
        # 2) shifted sticky box paints over a later static sibling.
        # 3) sticky box inside an overflow:hidden scroll container stays clipped.
        scene = paint(
            "<style>"
            "body{margin:0;background:#fff}"
            "#sc_wrap{width:100px;height:120px;background:#ccc}"
            "#s1{position:sticky;top:10px;width:80px;height:60px;background:#f00}"
            "#neg{position:relative;z-index:-1;width:40px;height:40px;background:#0f0}"
            "#c2{width:100px;height:120px}"
            "#s2{position:sticky;top:150px;width:60px;height:40px;background:#00f}"
            "#sib{width:80px;height:60px;background:#ff0}"
            "#clip_sc{width:60px;height:60px;overflow:hidden}"
            "#clip_in{width:120px;height:120px}"
            "#s3{position:sticky;top:40px;width:100px;height:40px;background:#f0f}"
            "</style>"
            "<div id=sc_wrap><div id=s1><div id=neg></div></div></div>"
            "<div id=c2><div id=s2></div><div id=sib></div></div>"
            "<div id=clip_sc><div id=clip_in><div id=s3></div></div></div>"
        )
        def px(buf, x, y):
            off = (y * WIDTH + x) * 3
            return tuple(buf[off:off + 3])

        self.assertEqual(px(scene, 20, 5), (204, 204, 204))
        self.assertEqual(px(scene, 20, 25), (0, 255, 0))
        self.assertEqual(px(scene, 60, 25), (255, 0, 0))
        self.assertEqual(px(scene, 30, 165), (0, 0, 255))
        self.assertEqual(px(scene, 70, 165), (255, 255, 0))
        self.assertEqual(px(scene, 30, 290), (255, 0, 255))
        self.assertEqual(px(scene, 80, 290), (255, 255, 255))
        self.assertEqual(px(scene, 30, 310), (255, 255, 255))

        for bad in (
            "<div style='position:center'></div>",
            "<div style='position:sticky fixed'></div>",
        ):
            refused = invoke(DOCTYPE + bad)
            self.assertEqual((refused.returncode, refused.stdout), (65, b""), msg=bad)

    def test_css_nesting_paint(self):
        # CSS Nesting Level 1 end-to-end style, layout and paint scene (verified 0-diff vs Chrome 158).
        scene = paint(
            "<style>"
            "body{margin:0;background:#fff}"
            ".card{"
            "  width:120px;height:40px;background:#f00;"
            "  &.active{height:50px;background:#0f0}"
            "  > .inner{width:40px;height:20px;background:#00f}"
            "  + .sib{width:80px;height:30px;background:#ff0}"
            "  @media screen{& .tag{width:30px;height:15px;background:#0ff}}"
            "  background:#800080;"
            "}"
            "</style>"
            "<div class=card><div class=inner><div class=tag></div></div></div>"
            "<div class=sib></div>"
            "<div class='card active'></div>"
        )
        def px(buf, x, y):
            off = (y * WIDTH + x) * 3
            return tuple(buf[off:off + 3])

        # .card trailing nested decl (#800080) beats initial #f00
        self.assertEqual(px(scene, 80, 10), (128, 0, 128))
        # .card > .inner (40x20 #00f) and nested @media & .tag (30x15 #0ff)
        self.assertEqual(px(scene, 10, 5), (0, 255, 255))
        self.assertEqual(px(scene, 35, 10), (0, 0, 255))
        self.assertEqual(px(scene, 10, 18), (0, 0, 255))
        # .card + .sib (80x30 #ff0 at y=40..70)
        self.assertEqual(px(scene, 40, 55), (255, 255, 0))
        # .card.active (120x50 #0f0 at y=70..120; higher specificity beats trailing #800080)
        self.assertEqual(px(scene, 60, 95), (0, 255, 0))
        self.assertEqual(px(scene, 60, 125), (255, 255, 255))


if __name__ == "__main__":
    unittest.main()



