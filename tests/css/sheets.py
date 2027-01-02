"""Trusted embedded CSS fixtures, independent of a browser installation."""
from subprocess import CalledProcessError, run, PIPE
import unittest

from ..rendering import DOCTYPE
from ..rendering.boxes import boxes
from .styles import styles, row
from ..corpus import ROOT


class EmbeddedRules(unittest.TestCase):
    def test_template_contents_are_inert(self):
        source = (DOCTYPE + '<body><template><style>div{color:red;height:20px}</style>'
                  '<template><style>body{color:blue}</style></template><div></div>'
                  '</template><div style="height:3px">')
        self.assertEqual(styles(source), [row(name) for name in
                                          ("html", "head", "body", "template", "div")])
        self.assertEqual(boxes(source), boxes(DOCTYPE + '<div style="height:3px">'))

    def test_quoted_attribute_values(self):
        source = DOCTYPE + """
            <style>
              [title='},@/*{']/*"}*/ { color:teal }
              [title*="] {"] { color:purple }
              [data-id=""] { color:red }
              [id^='node ' i] { color:blue }
            </style>
            <div title="},@/*{"></div><div title="] {x"></div>
            <div data-id></div><div id="Node X"></div><div>"""
        self.assertEqual(styles(source)[-5:], [
            row("div", "#008080ff"), row("div", "#800080ff"),
            row("div", "#ff0000ff"), row("div", "#0000ffff"), row("div"),
        ])

    def test_escaped_selector_delimiters(self):
        source = DOCTYPE + r"""
            <style>
              [x='\61'] { color:red }
              #a\{b.x\}y { color:blue }
              [title='a\'},@/*'] { color:teal }
              .b\,c { color:purple }
            </style>
            <div x=a></div><div id="a{b" class="x}y" x=a></div>
            <div title="a'},@/*"></div><div class="b,c"></div><div>"""
        self.assertEqual(styles(source)[-5:], [
            row("div", "#ff0000ff"), row("div", "#0000ffff"),
            row("div", "#008080ff"), row("div", "#800080ff"), row("div"),
        ])

    def test_attribute_identifiers(self):
        source = DOCTYPE + r"""
            <style>
              [data\:key=\31 \ a] { color:teal }
              [x\]y=a\,b] { color:red }
              [a\|b=x\=y][\74 ype=a\62 c] { color:lime }
              [a\+b=\}][\31 st=a\]b] { color:navy }
              div { color:purple }
            </style>
            <div data:key="1 a"></div><div x]y="a,b"></div>
            <div a|b="x=y" type=ABC></div><div a+b="}" 1st="a]b"></div><div>"""
        self.assertEqual(styles(source)[-5:], [
            row("div", "#008080ff"), row("div", "#ff0000ff"),
            row("div", "#00ff00ff"), row("div", "#000080ff"), row("div", "#800080ff"),
        ])

    def test_logical_specificity(self):
        source = DOCTYPE + r"""
            <style>
              :is(.item, #missing) { color:teal }
              div.item { color:red }
              :where(#chosen) { background:purple }
              div { background:blue }
              section:not(#absent, .skip) { color:lime }
              section.item { color:navy }
              aside:is(aside) { color:red }
              aside { color:green }
              main:\69 s(:where(#found), #absent) { color:purple }
              main[data-x] { color:navy }
            </style>
            <div id=chosen class=item></div><section class=item></section>
            <section class="item skip"></section><aside></aside><main id=found data-x>"""
        self.assertEqual(styles(source)[-5:], [
            row("div", "#008080ff", "#0000ffff"), row("section", "#00ff00ff"),
            row("section", "#008080ff"), row("aside", "#ff0000ff"), row("main", "#800080ff"),
        ])

    def test_logical_limits(self):
        for part in ("#x", ".x", ":is(div)"):
            selector = part * 254 + ":is(" + part + ")"
            source = DOCTYPE + "<style>" + selector + "{color:red}</style><div class=x id=x>"
            self.assertEqual(styles(source)[-1], row("div", "#ff0000ff"))
            overflow = source.replace("<style>", "<style>" + part, 1)
            result = run([ROOT / "build/chromatic", "style"], input=overflow.encode(),
                         cwd=ROOT, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_cascade(self):
        source = DOCTYPE + """
            <style>
              #pane { width:100px; height:4px; color:green }
              [title="}"] { color:red }
              .notice { color:purple !important; height:8px }
              div { color:tomato!important; background-color:currentcolor }
            </style>
            <div title="}" id=pane class=notice style="color:gold; width:70px"></div>
            <style>.notice { color:navy!important }</style>"""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[-2], row("div", "#000080ff", "#000080ff"))
        self.assertEqual(boxes(source)[-1], ["div", 512, 512, 4480, 256])

    def test_inherited_and_independent_values(self):
        source = DOCTYPE + ("<style>body{color:red}#x{color:teal}.y{background-color:currentcolor}"
                            "div{color:blue!important}</style><main class=y>"
                            "<div class=y id=x></div><aside id=x class=y>")
        self.assertEqual(styles(source)[-3:], [
            row("main", "#ff0000ff", "#ff0000ff"),
            row("div", "#0000ffff", "#0000ffff"),
            row("aside", "#008080ff", "#008080ff"),
        ])

    def test_doctype_name_with_identifiers(self):
        tail = "<style>div{height:3px;color:red}</style><div>"
        modern = DOCTYPE + tail
        for identifier in (' SYSTEM "about:legacy-compat"', ' PUBLIC "-//W3C//DTD HTML 4.01//EN"'):
            source = "<!doctype html" + identifier + ">" + tail
            self.assertEqual(styles(source), styles(modern))
            self.assertEqual(boxes(source), boxes(modern))
        for command in ("style", "boxes"):
            result = run([ROOT / "build/chromatic", command],
                         input=('<!doctype other SYSTEM "html">' + tail).encode(),
                         cwd=ROOT, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_class_whitespace_after_character_references(self):
        # A CR decoded from an attribute reference survives HTML preprocessing.
        sheet = DOCTYPE + '<style>DiV.x.y{color:ReD}</style>'
        for byte in (9, 10, 12, 13, 32, 11, 160):
            with self.subTest(byte=byte):
                source = sheet + f'<div class="x&#{byte};y">'
                expected = row("div") if byte in (11, 160) else row("div", "#ff0000ff")
                self.assertEqual(styles(source)[-1], expected)

    def test_compatibility_mode_precedes_rendering(self):
        # The name alone cannot distinguish these documents from standards mode.
        for prefix in ('<!doctype html PUBLIC "html">', '<!doctype html PUBLIC>',
                       '<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN">',
                       '<!doctype html PUBLIC "-//W3C//DTD HTML 4.01 Frameset//EN" "x">'):
            for sheet in ('', '<style>.x{color:red}</style>'):
                source = prefix + sheet + '<div class=X></div>'
                for command in ('style', 'boxes', 'png', 'boxes-ahem', 'png-ahem'):
                    if not sheet and command == 'style':
                        self.assertEqual(styles(source)[-1], row('div'))
                        continue
                    with self.subTest(prefix=prefix, sheet=sheet, command=command):
                        result = run([ROOT / 'build/chromatic', command], input=source.encode(),
                                     cwd=ROOT, stdout=PIPE, timeout=5)
                        self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_boundaries(self):
        declaration = "div{height:2px}"
        source = DOCTYPE + "<style>" + declaration * 1024 + "</style><div>"
        self.assertEqual(boxes(source)[-1][-1], 128)
        source = DOCTYPE + "<style>/*" + "x" * 8200 + "}*/div{height:3px}</style><div>"
        self.assertEqual(boxes(source)[-1][-1], 192)

    def test_combinators(self):
        source = DOCTYPE + r"""
            <style>
              div { color:gray; height:10px }
              main div { color:teal }
              main > div { color:navy; height:20px }
              header + div { background-color:lime }
              header ~ div { border:1px solid red }
              .a + .b ~ .c { color:purple }
              #hero > div, main > div { background-color:blue }
              :is(#missing, #hero) > section { color:olive }
              main.wrap > section { color:red }
              :where(#hero) > aside { color:orange }
              main > aside { color:green }
              div:not(.skip) + footer { color:maroon }
              div + footer { color:silver }
              main/*c*/>/*c*/article { color:aqua }
              [title="a > b"] + nav { color:fuchsia }
            </style>
            <div></div>
            <main id=hero class=wrap>
              <header style="height:4px"></header>
              <!-- comment -->
              <div class=a></div>
              <div class=b></div>
              <div class=c></div>
              <section><div class=skip></div><footer></footer></section>
              <aside></aside>
              <article></article>
              <div title="a > b"></div><nav></nav>
              <div></div><footer></footer>
            </main>"""
        expected = [
            row("div", "#808080ff"),
            row("main"),
            row("header"),
            row("div", "#000080ff", "#0000ffff"),
            row("div", "#000080ff", "#0000ffff"),
            row("div", "#800080ff", "#0000ffff"),
            row("section", "#808000ff"),
            row("div", "#008080ff"),
            row("footer", "#c0c0c0ff"),
            row("aside", "#008000ff"),
            row("article", "#00ffffff"),
            row("div", "#000080ff", "#0000ffff"),
            row("nav", "#ff00ffff"),
            row("div", "#000080ff", "#0000ffff"),
            row("footer", "#800000ff"),
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[-15:], expected)
        # Comma order independence: strongest matching complex selector wins.
        comma_a = DOCTYPE + "<style>main > div, #hero > div{color:lime}main.w > div.i{color:red}</style><main id=hero class=w><div class=i>"
        comma_b = DOCTYPE + "<style>#hero > div, main > div{color:lime}main.w > div.i{color:red}</style><main id=hero class=w><div class=i>"
        self.assertEqual(styles(comma_a)[-1], row("div", "#00ff00ff"))
        self.assertEqual(styles(comma_b)[-1], row("div", "#00ff00ff"))
        # Backtracking child chain under ancestor search: closer section lacks main parent.
        backtrack = DOCTYPE + "<style>main > section div{color:teal}</style><main><section><article><section><div></div></section></article></section></main><article><section><div></div></section></article>"
        self.assertEqual([r for r in styles(backtrack) if r[0] == "div"], [row("div", "#008080ff"), row("div")])
        # Document root cannot match a parent combinator.
        root_check = DOCTYPE + "<style>html > body{color:teal}div html{color:red}* > html{color:blue}</style><div>"
        self.assertEqual(styles(root_check)[0], row("html"))
        self.assertEqual(styles(root_check)[3], row("body", "#008080ff"))

    def test_root_and_custom_properties(self):
        # :root matches only the root HTML element, works inside :is() and combinators.
        root_source = DOCTYPE + """
            <style>
              :root { --accent: #008080; --gap: 12px; color: blue }
              :root > body { color: purple }
              :is(.x, :root) .child { color: var(--accent) }
            </style>
            <div class=child></div>"""
        for psi in (False, True):
            with self.subTest(case="root", psi=psi):
                rows = styles(root_source, psi=psi)
                self.assertEqual(rows[0], row("html", "#0000ffff"))
                self.assertEqual(rows[3], row("body", "#800080ff"))
                self.assertEqual(rows[4], row("div", "#008080ff"))

        # Custom properties: inheritance, overrides, computed-value inheritance,
        # nested fallbacks, Tarjan cycles, IACVT, !important, initial/inherit/unset, case sensitivity.
        vars_source = DOCTYPE + """
            <style>
              :root {
                --c: #ef4444;
                --a: 100px;
                --b: var(--a);
                --self: var(--self, red);
                --x: var(--y, red);
                --y: var(--x);
                --outside: var(--x, teal);
                --Color: #112233;
                --color: #445566;
              }
              body { color: green }
              .override { --c: blue; --a: 240px; color: var(--c); width: var(--b); height: var(--a) }
              .fallback { color: var(--undef, var(--missing, navy)) }
              .cycle-self { color: var(--self, lime) }
              .cycle-out { color: var(--outside, black) }
              .iacvt-bg { background-color: red; background-color: var(--undef) }
              .iacvt-fg { color: red; color: var(--undef) }
              .iacvt-imp { background-color: blue !important; background-color: var(--undef) }
              .reset { --c: initial; color: var(--c, purple) }
              .keep { --c: inherit; color: var(--c, purple) }
              .cases { color: var(--Color); background-color: var(--color) }
            </style>
            <div class=override></div>
            <div class=fallback></div>
            <div class=cycle-self></div>
            <div class=cycle-out></div>
            <div class=iacvt-bg></div>
            <div class=iacvt-fg></div>
            <div class=iacvt-imp></div>
            <div class=reset></div>
            <div class=keep></div>
            <div class=cases></div>"""
        expected = [
            row("div", "#0000ffff"),
            row("div", "#000080ff"),
            row("div", "#00ff00ff"),
            row("div", "#008080ff"),
            row("div", "#008000ff", "#00000000"),
            row("div", "#008000ff"),
            row("div", "#008000ff", "#0000ffff"),
            row("div", "#800080ff"),
            row("div", "#ef4444ff"),
            row("div", "#112233ff", "#445566ff"),
        ]
        for psi in (False, True):
            with self.subTest(case="vars", psi=psi):
                self.assertEqual(styles(vars_source, psi=psi)[-10:], expected)
        # Computed-value inheritance geometry: --b inherited as 100px (6400), --a overridden to 240px (15360).
        override_box = next(b for b in boxes(vars_source) if b[0] == "div")
        self.assertEqual((override_box[3], override_box[4]), (6400, 15360))

    def test_media_queries(self):
        source = DOCTYPE + """
            <style>
              :root { --theme: red; }
              @media all { .a { color: teal; height: 2px } }
              @media print { .a { color: red } }
              @media not print { .b { color: navy } }
              @media screen and (min-width: 768px) and (max-width: 1000px) { .c { color: green } }
              @media (width = 800px) and (height = 600px) { .d { color: blue } }
              @media (600px <= width <= 900px) and (1/1 <= aspect-ratio <= 16/9) { .e { color: purple } }
              @media (orientation: landscape) and (aspect-ratio: 4/3) { .f { color: lime } }
              @media (orientation: portrait) { .f { color: red } }
              @media only screen and ((max-width: 400px) or (min-width: 700px)) { .g { color: olive } }
              @media not screen and (max-width: 500px) { .h { color: maroon } }
              @media screen {
                @media (min-width: 600px) { :root { --theme: #112233; } }
                @media (max-width: 400px) { :root { --theme: #ff0000; } }
              }
              @media print, (max-width: 300px), (width >= 800px) { .i { color: var(--theme) } }
              @media { .j { color: aqua } }
            </style>
            <div class=a></div><div class=b></div><div class=c></div><div class=d></div>
            <div class=e></div><div class=f></div><div class=g></div><div class=h></div>
            <div class=i></div><div class=j></div>"""
        expected = [
            row("div", "#008080ff"),
            row("div", "#000080ff"),
            row("div", "#008000ff"),
            row("div", "#0000ffff"),
            row("div", "#800080ff"),
            row("div", "#00ff00ff"),
            row("div", "#808000ff"),
            row("div", "#800000ff"),
            row("div", "#112233ff"),
            row("div", "#00ffffff"),
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[-10:], expected)
        first_box = next(b for b in boxes(source) if b[0] == "div")
        self.assertEqual(first_box[4], 128)

    def test_supports_queries(self):
        source = DOCTYPE + """
            <style>
              :root { --accent: red; }
              @supports (display: flex) { .a { color: teal; height: 3px } }
              @supports (display: bogus) { .a { color: red; unknown-prop: 99px } }
              @supports not (display: bogus) { .b { color: navy } }
              @supports not (display: flex) { .b { color: red } }
              @supports (display: grid) and (object-fit: cover) { .c { color: green } }
              @supports (display: grid) and (display: bogus) { .c { color: red } }
              @supports (display: bogus) or (transform: translate(10px, 20px)) { .d { color: blue } }
              @supports (display: bogus) or (unknown-prop: 1px) { .d { color: red } }
              @supports (--x: 1) and (color: var(--accent)) { .e { color: purple } }
              @supports (not (anchor-name: --a)) and ((width: calc(10px + 20%)) or (unknown-prop: 1)) {
                .f { color: lime }
              }
              @supports (anchor-name: --a) {
                .f { anchor-name: --a; color: red }
              }
              @supports (backdrop-filter: blur(4px)) {
                .f { backdrop-filter: blur(4px) }
              }
              @SUPPORTS (DISPLAY: FLEX !important) {
                @media (min-width: 600px) { :root { --accent: #112233; } }
              }
              @media screen {
                @supports ((background-image: linear-gradient(red, blue)) and (background-image: radial-gradient(circle closest-side at top left, red, blue)) and (background-image: conic-gradient(from 45deg at 25% 75%, red 0deg 90deg, blue 90deg 360deg)) and (background-image: repeating-linear-gradient(45deg, red, blue 10px)) and (background-image: repeating-radial-gradient(circle, red, blue 10px)) and (background-image: repeating-conic-gradient(red 0%, blue 25%)) and (background-clip: content-box) and (background-origin: border-box) and (background-size: cover) and (background-repeat: no-repeat repeat) and (background-position: right 10px bottom 20px) and (background: red center / 50px 50px no-repeat padding-box content-box) and (text-transform: capitalize) and (letter-spacing: -2px) and (word-spacing: calc(1em + 4px)) and (text-indent: 25%)) { .g { color: var(--accent) } }
              }
              @supports ((background-image: conic-gradient(red 10px, blue 20px)) or (background-image: conic-gradient(at 50% 50% from 45deg, red, blue)) or (background-clip: text) or (background-repeat: space) or (background: / cover) or (text-transform: full-width) or (letter-spacing: 10%) or (word-spacing: 5%)) { .g { color: red } }
              @supports not (content: "a}b") { .h { color: olive } }
            </style>
            <div class=a></div><div class=b></div><div class=c></div><div class=d></div>
            <div class=e></div><div class=f></div><div class=g></div><div class=h></div>"""
        expected = [
            row("div", "#008080ff"),
            row("div", "#000080ff"),
            row("div", "#008000ff"),
            row("div", "#0000ffff"),
            row("div", "#800080ff"),
            row("div", "#00ff00ff"),
            row("div", "#112233ff"),
            row("div", "#808000ff"),
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[-8:], expected)
        first_box = next(b for b in boxes(source) if b[0] == "div")
        self.assertEqual(first_box[4], 192)

    def test_cascade_layers(self):
        source = DOCTYPE + """
            <style>
              @layer base, theme, overrides;
              @layer overrides { .a { color: green; height: 6px } }
              @layer base { div#id1.a { color: red; height: 20px } }
              @layer base { .b#id2 { color: red } }
              .b { color: blue }
              @layer base { .c { color: green !important } }
              @layer overrides { div#id3.c { color: blue !important } }
              div#id3.c { color: red !important }
              @layer base { .d { color: red !important } }
              @layer base { .e { color: green !important } }
              @layer parent {
                .f { color: green }
                .g#id4 { color: red !important }
                @layer child {
                  .f#id4 { color: red }
                  .g { color: green !important }
                }
              }
              @layer alpha.sub;
              @layer beta;
              @layer alpha { .h#id5 { color: red } }
              @layer beta { .h { color: green } }
              @layer { .i#id6 { color: red } }
              @layer{ .i { color: green } }
              @media print { @layer latent { .j { color: red } } }
              @supports (display: bogus) { @layer ghost { .k { color: red } } }
              @layer mid { .j#id7 { color: blue } .k#id8 { color: blue } }
              @layer latent { .j { color: green } }
              @layer ghost { .k { color: green } }
              @layer Camel { .l#id9 { color: red } }
              @layer camel { .l { color: green } }
              @layer initial { .m#id10 { color: red } }
              @layer inherit { .m { color: green } }
              @layer base { :root { --tok: red; --imp: green !important } }
              @layer overrides { :root { --tok: green; --imp: blue !important } }
              :root { --imp: red !important }
              .n { color: var(--tok) }
              .o { color: var(--imp) }
            </style>
            <style>
              @layer overrides { .p { color: green } }
              @layer base { .p#id11 { color: red } }
              @layer p { @layer x, y; @layer y { .q { color: green } } @layer x { .q#id12 { color: red } } }
            </style>
            <div id=id1 class=a></div>
            <div id=id2 class=b></div>
            <div id=id3 class=c></div>
            <div class=d style="color:green!important"></div>
            <div class=e style="color:red"></div>
            <div id=id4 class=f></div>
            <div id=id4 class=g></div>
            <div id=id5 class=h></div>
            <div id=id6 class=i></div>
            <div id=id7 class=j></div>
            <div id=id8 class=k></div>
            <div id=id9 class=l></div>
            <div id=id10 class=m></div>
            <div class=n></div>
            <div class=o></div>
            <div id=id11 class=p></div>
            <div id=id12 class=q></div>"""
        expected = [
            row("div", "#008000ff"),  # .a: overrides > base despite #id1 specificity
            row("div", "#0000ffff"),  # .b: unlayered > layered despite #id2 specificity
            row("div", "#008000ff"),  # .c: base !important > overrides !important > unlayered !important
            row("div", "#008000ff"),  # .d: inline !important > layer !important
            row("div", "#008000ff"),  # .e: layer !important > inline normal
            row("div", "#008000ff"),  # .f: parent > parent.child for normal
            row("div", "#008000ff"),  # .g: parent.child !important > parent !important
            row("div", "#008000ff"),  # .h: @layer alpha.sub creates alpha before beta, so beta > alpha
            row("div", "#008000ff"),  # .i: second anonymous layer (including @layer{) > first
            row("div", "#008000ff"),  # .j: inactive @media does not pre-register latent
            row("div", "#008000ff"),  # .k: inactive @supports does not pre-register ghost
            row("div", "#008000ff"),  # .l: case-sensitive layer names (Camel vs camel)
            row("div", "#008000ff"),  # .m: CSS-wide keyword layer names (initial, inherit)
            row("div", "#008000ff"),  # .n: custom property normal cascade across layers
            row("div", "#008000ff"),  # .o: custom property !important reversal across layers
            row("div", "#008000ff"),  # .p: multi-<style> shared layer order
            row("div", "#008000ff"),  # .q: nested @layer statement inside parent layer
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[-17:], expected)
        first_box = next(b for b in boxes(source) if b[0] == "div")
        self.assertEqual(first_box[4], 384)

    def test_css_nesting(self):
        source = DOCTYPE + """
            <style>
              .card {
                color: red;
                height: 10px;
                &.active { color: green; height: 20px; }
                .title { color: blue; }
                > .direct { color: teal; }
                + .adj { color: purple; }
                ~ .sib { background-color: lime; }
                color: navy;
              }
              #hero, .list-parent {
                .item { color: green; }
                &.hit { color: olive; }
              }
              .x.y.z .item { color: red; }
              .x.y.z.hit { color: red; }
              .parent {
                div& { color: green; }
                &:not(.skip) { background-color: aqua; }
                :is(&.a, &.b) { color: fuchsia; }
                @media screen {
                  .m { color: maroon; }
                }
                @supports (display: flex) {
                  .s { color: teal; }
                }
                @supports (display: bogus) {
                  .s { color: red; width: 25ch; }
                }
                @media print {
                  .m { color: red; }
                }
              }
              .order {
                color: red;
                & { color: green; }
                color: blue;
              }
              .layer-host {
                color: green;
                @layer inner { color: red; }
              }
              .vars {
                --tok: red;
                & { --tok: blue; }
                --tok: green;
                color: var(--tok);
              }
              main > .deep {
                .outer & { color: green; }
              }
              #hi {
                :where(&) { color: red; }
              }
              div#hi { color: green; }
              .dbl { && { color: green; } }
              .other { color: red; }
              .l0 { .l1 { .l2 { .l3 { .l4 { .l5 { .l6 { .l7 { .l8 { color: green; } } } } } } } } }
              & div.root-child { color: green; }
            </style>
            <div class=card>
              <section class=title></section>
              <aside class=direct></aside>
            </div>
            <div class='card active'></div>
            <div class=adj></div>
            <div class=sib></div>
            <div class='x y z list-parent hit'><section class=item></section></div>
            <div class=parent><section class=m></section><aside class=s></aside></div>
            <div class='parent skip'></div>
            <article class='parent a'></article>
            <div class=order></div>
            <div class=layer-host></div>
            <div class=vars></div>
            <section class=outer><main><div class=deep></div></main></section>
            <div id=hi></div>
            <div class='dbl other'></div>
            <div class=l0><div class=l1><div class=l2><div class=l3><div class=l4><div class=l5><div class=l6><div class=l7><div class=l8></div></div></div></div></div></div></div></div></div>
            <div class=root-child></div>"""
        expected = [
            row("div", "#000080ff"),                   # .card (trailing nested decl navy wins over red)
            row("section", "#0000ffff"),               # .card .title
            row("aside", "#008080ff"),                 # .card > .direct
            row("div", "#008000ff"),                   # .card.active (spec 0,2,0 beats trailing navy)
            row("div", "#800080ff"),                   # .card + .adj
            row("div", "#000000ff", "#00ff00ff"),      # .card ~ .sib
            row("div", "#808000ff"),                   # #hero, .list-parent { &.hit } spec (1,1,0) > (0,4,0)
            row("section", "#008000ff"),               # #hero, .list-parent { .item } spec (1,1,0) > (0,4,0)
            row("div", "#008000ff", "#00ffffff"),      # .parent div& + &:not(.skip)
            row("section", "#800000ff"),               # @media screen { .m }
            row("aside", "#008080ff"),                 # @supports (display: flex) { .s }
            row("div", "#008000ff"),                   # .parent.skip (no aqua bg)
            row("article", "#ff00ffff", "#00ffffff"),  # article.parent.a (:is(&.a, &.b) + &:not(.skip))
            row("div", "#0000ffff"),                   # .order (trailing blue beats & green)
            row("div", "#008000ff"),                   # .layer-host (unlayered beats nested @layer)
            row("div", "#008000ff"),                   # .vars (trailing --tok: green wins)
            row("section"),                            # section.outer
            row("main"),                               # main
            row("div", "#008000ff"),                   # main > .deep { .outer & }
            row("div", "#008000ff"),                   # #hi { :where(&) } spec (0,0,0) < div#hi
            row("div", "#008000ff"),                   # .dbl { && } spec (0,2,0) > .other (0,1,0)
            row("div"),                                # .l0
            row("div"),                                # .l1
            row("div"),                                # .l2
            row("div"),                                # .l3
            row("div"),                                # .l4
            row("div"),                                # .l5
            row("div"),                                # .l6
            row("div"),                                # .l7
            row("div", "#008000ff"),                   # .l8 (depth 8)
            row("div", "#008000ff"),                   # top-level & div.root-child
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[4:], expected)
        card_boxes = [b for b in boxes(source) if b[0] == "div"]
        self.assertEqual(card_boxes[0][4], 640)
        self.assertEqual(card_boxes[1][4], 1280)

    def test_unsupported_sheets_emit_nothing(self):
        invalid = [
            "div{", "div", "}div{color:red}", "div{width:25ch}", "div{color:prose}",
            "div{.red{color:red}", "div{&div{color:red}}", "div{color:red .b{color:blue}}",
            "div{>{color:red}}", "div{> > .a{color:red}}", "div{@layer a;}",
            "div{" * 10 + "color:red" + "}" * 10,
            "div{color:red; &{width:25ch}}",
            "@import 'x';", "@keyframes k{}",
            "@layer;",
            "@layer ;",
            "@layer a, b { div { color: red } }",
            "@layer a . b { div { color: red } }",
            "@layer .bad { div { color: red } }",
            "@layer bad. { div { color: red } }",
            "@layer a..b { div { color: red } }",
            "@layer , a;",
            "@layer a, ;",
            "@layer a,,b;",
            "@layer 123 { div { color: red } }",
            "@layer -1 { div { color: red } }",
            "@layer a { div { color: red }",
            "@layer a",
            "@layer a { div { width: 25ch } }",
            "@media print { @layer a, b { div { color: red } } }",
            "@layer " + ",".join(f"l{i}" for i in range(64)) + ";",
            "@layer a{" * 9 + "div{color:red}" + "}" * 9,
            "@supports {div{color:red}}",
            "@supports (){div{color:red}}",
            "@supports (display){div{color:red}}",
            "@supports (display:flex; color:red){div{color:red}}",
            "@supports not (display:flex; color:red){div{color:red}}",
            "@supports (display:flex) and (color:red) or (display:grid){div{color:red}}",
            "@supports not (display:flex) and (color:red){div{color:red}}",
            "@supports (display:flex) and(color:red){div{color:red}}",
            "@supports selector(div > p){div{color:red}}",
            "@supports not(display:flex){div{color:red}}",
            "@supports (display:flex){div{width:25ch}}",
            "@supports (display:bogus){div{color:red}",
            "@media speech{div{color:red}}",
            "@media (prefers-color-scheme:dark){div{color:red}}",
            "@media (min-width:20em){div{color:red}}",
            "@media (min-width:-1px){div{color:red}}",
            "@media (min-width:400px) and (max-width:900px) or (orientation:landscape){div{color:red}}",
            "@media (400px <= width >= 200px){div{color:red}}",
            "@media screen and (width:800px) or (height:600px){div{color:red}}",
            "@media screen{div{color:red}",
            "@media screen,{div{color:red}}",
            "@media print{div{width:25ch}}",
            "div:not(){color:red}", "div:is(.x > .y){color:red}",
            ":where(::before){color:red}", "div:is(.x{color:red}", "div:not(:checked){color:red}",
            "p:first-child{color:blue}",
            "div,span:hover{color:red}", "#x>{color:blue}", ">div{color:red}",
            "div + {color:red}", "div > > div{color:red}", "div/*c*/div{color:red}",
            "#a" * 128 + " > " + "#b" * 128 + "{color:red}",
            " ".join(["div"] * 129) + "{color:red}",
            "div{color:red}[x='unterminated]{color:blue}", "[x='line\nbreak']{color:red}",
            r"[x='\']{color:red}", ".x\\\ny{color:teal}", r"div{color:\72 ed}", "div{color:'red'}", "'div'{color:blue}",
            "div{--a:}", "div{--:red}", "div{color:var()}", "div{color:var(foo)}",
            "div{color:var(--a}", "div{color:var(--a, red) !bad}", "div{anchor-name:var(--t)}",
            "div{width:min()}", "div{width:max(10px, )}", "div{width:clamp(10px, 20px)}",
            "div{width:clamp(10px, 20px, 30px, 40px)}", "div{width:min(10px, 0)}",
            "div{width:min(10px, 5)}", "div{width:calc(10px, 20px)}",
            "div{width:min(10px+5px, 20px)}", "div{width:min(10px / 0, 20px)}",
            "div{width:min(10, 20)}", "div{font-size:clamp(14px, 2vw, 24px)}",
            "div{color:red}" * 1025,
        ]
        documents = [DOCTYPE + "<style>" + css + "</style><div>" for css in invalid]
        documents += ["<style>div{color:red}</style>", DOCTYPE + "<style media=print></style>"]
        documents += [DOCTYPE + "<svg></svg><style>div{color:red}</style>",
                      DOCTYPE + "<style>*{color:red}</style><math></math>"]
        for source in documents:
            for command in ("style", "boxes", "png"):
                with self.subTest(source=source[:60], command=command):
                    result = run([ROOT / "build/chromatic", command], input=source.encode(),
                                 cwd=ROOT, stdout=PIPE, timeout=5)
                    self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_css_math_functions(self):
        source = DOCTYPE + """
            <style>
              html, body { margin: 0; padding: 0; font-size: 16px }
              :root { --cap: 240px; --pad: 12px }
              .wrap { width: 600px }
              .a { width: min(100%, var(--cap)); height: max(20px, 5vh) }
              .b { width: clamp(100px, 50%, 280px); height: clamp(40px, 10px, 20px) }
              .c { width: calc(100% - min(20%, 100px)); height: calc(20px + clamp(10%, 40px, 120px)) }
              .d { width: MIN(100%, 450px, 50vw, 320px); height: MAX(10px, 1rem, 24px, 2vh) }
              .e { font-size: clamp(14px, 1.5em, 24px); width: calc(10em + min(20px, 5%)); height: 2em }
              .f { width: 120px; height: 40px; margin-left: min(10%, 40px); padding: clamp(4px, 2%, 10px) max(8px, var(--pad)); border: max(2px, 1px) solid #111 }
              .g { display: flex; gap: min(20px, 5%); width: 400px }
              .g > div { width: calc(10px * clamp(2, 1 + 4, 8)); height: 20px }
              .h { width: min(-10px, 50px); height: max(-20px, -5px) }
              @supports (width: clamp(10px, 50%, 200px)) {
                @media (min-width: min(700px, 900px)) {
                  .a { color: teal }
                }
              }
            </style>
            <div class=wrap>
              <div class=a></div><div class=b></div><div class=c></div>
              <div class=d></div><div class=e></div><div class=f></div>
              <div class=g><div></div><div></div></div><div class=h></div>
            </div>"""
        # Verify exact subpixel boxes and style on both Native and Psi.
        native_boxes = boxes(source, psi=False)
        psi_boxes = boxes(source, psi=True)
        self.assertEqual(native_boxes, psi_boxes)
        # Check key elements inside .wrap (skip html, body, .wrap)
        items = native_boxes[3:]
        # .a: 240x30
        self.assertEqual(items[0], ["div", 0, 0, 240 * 64, 30 * 64])
        # .b: 280x40 (clamp(40px, 10px, 20px) => 40px)
        self.assertEqual(items[1], ["div", 0, 30 * 64, 280 * 64, 40 * 64])
        # .c: width 600 - min(120, 100) = 500px
        self.assertEqual(items[2][3], 500 * 64)
        # .d: min(600, 450, 400, 320) = 320px, max(10, 16, 24, 12) = 24px
        self.assertEqual(items[3][3:], [320 * 64, 24 * 64])
        # .e: font-size clamp(14, 24, 24) = 24px, width 240 + min(20, 30) = 260px, height 48px
        self.assertEqual(items[4][3:], [260 * 64, 48 * 64])
        # .f: margin-left min(60, 40)=40px, padding-top/bottom clamp(4, 12, 10)=10px,
        #     padding-left/right max(8, 12)=12px, border 2px -> border-box 148x64
        self.assertEqual(items[5][1], 40 * 64)
        self.assertEqual(items[5][3:], [148 * 64, 64 * 64])
        # .g flex items: width 10 * clamp(2, 5, 8) = 50px, gap min(20, 20) = 20px
        self.assertEqual(items[7][3:], [50 * 64, 20 * 64])
        self.assertEqual(items[8][1], 70 * 64)
        self.assertEqual(items[8][3:], [50 * 64, 20 * 64])
        # .h: negative math clamped to 0 on width and height
        self.assertEqual(items[9][3:], [0, 0])
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(styles(source, psi=psi)[5], row("div", "#008080ff"))

    def test_css_color_4_functions(self):
        source = DOCTYPE + """
            <style>
              :root { --brand: oklch(0.65 0.15 260); }
              .a { color: rgb(255 0 128 / 50%); background-color: hsl(0.5turn 100 50) }
              .b { color: hwb(120 20% 30%); background-color: oklab(0.6 0.1 -0.1) }
              .c { color: lab(50 40 30); background-color: lch(50 50 45) }
              .d { color: color(display-p3 0.8 0.4 0.2); background-color: color(srgb-linear 0.5 0.25 0.75) }
              .e { color: var(--brand); border: 2px solid color(xyz-d65 0.4 0.3 0.2) }
              @supports (color: oklch(0.65 0.15 260)) {
                .f { color: color(srgb none 0.5 1) }
              }
            </style>
            <div class=a></div><div class=b></div><div class=c></div>
            <div class=d></div><div class=e></div><div class=f></div>"""
        for psi in (False, True):
            with self.subTest(psi=psi):
                rows = styles(source, psi=psi)
                divs = [r for r in rows if r[0] == "div"]
                self.assertEqual(divs[0], row("div", "#ff008080", "#00ffffff"))
                self.assertEqual(divs[1], row("div", "#33b333ff", "#9f63baff"))
                self.assertEqual(divs[2], row("div", "#bb5846ff", "#b65c3dff"))
                self.assertEqual(divs[3], row("div", "#db5e1fff", "#bc89e1ff"))
                self.assertEqual(divs[4], row("div", "#568de9ff"))
                self.assertEqual(divs[5], row("div", "#0080ffff"))
        # Invalid CSS Color 4 declarations fail closed with exit 65.
        for bad in ("hwb(120, 20%, 30%)", "color(unknown 1 0 0)", "hsl(120, 100, 50)"):
            with self.subTest(invalid=bad):
                bad_doc = DOCTYPE + f"<style>div {{ color: {bad} }}</style><div></div>"
                with self.assertRaises(CalledProcessError) as ctx:
                    styles(bad_doc, psi=False)
                self.assertEqual(ctx.exception.returncode, 65)


if __name__ == "__main__":
    unittest.main()
