"""Compare style diagnostics to getComputedStyle and querySelectorAll on the pinned Chromium backend."""
import json
from itertools import product
from random import Random
from subprocess import PIPE, run
import unittest

from styles import ROOT, query, styles
from corpus import UPSTREAM


def reference(inputs, *, queries=False):
    flags = ["--queries"] if queries else []
    result = run(["node", "tools/reference/styles.mjs", *flags], cwd=ROOT,
                 input=json.dumps(inputs).encode(), stdout=PIPE, timeout=75, check=True)
    output = json.loads(result.stdout)
    pin = UPSTREAM["chromium"]
    if (output["backend"] != "chromium" or output["revision"] != "@" + pin["commit"]
            or output["version"].split("/")[1] != pin["version"]):
        raise ValueError("Chromium reference revision drift")
    return output["queries" if queries else "styles"]


class DocumentQueries(unittest.TestCase):
    def test_documents(self):
        doctypes = ("", "<!doctype html>",
                    '<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN">')
        fixtures = [
            ('<fieldset disabled><input><legend><input><fieldset disabled>'
             '<legend><input></legend><input></fieldset></legend><legend><input></legend>'
             '</fieldset><input type=hidden readonly><a href disabled></a><output disabled></output>',
             [':enabled', ':DISABLED', ':enabled:only-child', 'legend:enabled, legend:disabled',
              'fieldset:disabled input:enabled', 'input:disabled + legend']),
            ('<link href="#frag"><main><a name="target"></a><a href></a>'
             '<area href="#test" nohref><a href="http://["></a>'
             '<div href></div><area><a href="#frag"></a></main>',
             ['[href]', ':link', ':any-link', ':visited', 'a:link + area:any-link',
              'main > :LINK, :visited']),
            ('<main><p></p><p> </p><p>\t\n</p><p><!--x--><?pi abc?></p>'
             '<p><i></i></p><template><i></i></template></main>',
             [':empty', 'p:EMPTY', 'p:empty + p > :only-child:empty', 'template:empty',
              'main > :first-child:empty', 'main:empty, :empty > *']),
            ('<!--c--><main>before<i></i>text<b>gap<!--c--><i></i></b>'
             '<!--c--><template><i></i></template>after</main>',
             [':ROOT:scope:only-child', ':root > :last-child > main:only-child',
              'main > i:first-child + b i:only-child', 'main > :first-child, main > :last-child',
              'i:only-child', 'template > :first-child']),
            ('<div id=Ω class="Éco -猫" DATA-中文=中文></div>'
             '<p class="éco 🚀"></p><span class="e&#769;co">',
             ['body > #Ω.Éco.-猫[DATA-中文=中文]', '#ω', '.éco', '.🚀 + .e\u0301co',
              '[class~=ÉCO i]', '.ÉCO, [data-中文*=文]']),
            ('<div id=abc-def class="ABC&#12;xyz"></div><p id=abc><p id=Abcd>',
             ['body > [class~=abc i][class~=xyz]', '[id|=abc]', '[id^=ab][id$=CD i]',
              '[id*="c-"] + p', '[id^=ABC]', '[class~=ABC] ~ [id*=bc]']),
            ('<div id=X class=Y title="A] ,>~+/* B" data-name="café"></div><p title="">',
             ["body > div[title='A] ,>~+/* B']", "div[data-name='CAFé' i]", "[data-name='CAFÉ' i]",
              '[title=""]', '[class=y], [id=x], [missing=""]', 'div[id /**/ =x i]']),
            ('<main><b></b>gap<!--c--><?pi x?><i class=X></i><i></i><em></em>'
             '<template><i></i></template><em></em></main><em></em>',
             ["b + i.x", "main > b + i ~ em", "b + i + em", "i + em, i ~ em",
              "em/**/ + template + em", "main + em"]),
            ('<main><div id=A><div><i id=one class=X></i></div></div><i id=two></i>'
             '<template><i class=x></i></template></main>',
             ["main > div i", "main > div > i", "main i, main>i, #one", "main * > i.X",
              "html/**/ > BODY #a > div [ ID ]", "main template i, main>template"]),
            ('<a HREF data-a class=X></a><a href=""></a><a></a>'
             '<div id=a class=x DATA-A><template><a href></a></template></div>',
             ["a[ HREF ]", "[data-a].X[href]", "[missing]", "[href], [class]",
              "div[/**/ID/**/].x", "A[data-A][HREF], #A"]),
            ('<div id=Ab class="one NEXT"><span class=Next></span><p id=Ab>',
             ["*", "DIV#ab.next, span.NEXT", "#Ab", ".next", ".one.NEXT", "p, div, #Ab"]),
            ('<body><body class=x><!--a--><table><div id=D class=x></div><td class=X>'
             '<template><span class=x></template></table><p class=x>',
             ["*", "td, #d, .x, div", "template", ".X", "body.x", "span, tr"]),
            ('<div class=x></div><frameset><frame id=F>',
             ["*", ".x", "frame#f", "FRAME#F", "body, frameset", "#F, html"]),
        ]
        inputs = [{"html": prefix + html, "selectors": selectors}
                  for prefix in doctypes for html, selectors in fixtures]
        self.compare(inputs)

    def test_generated_relationships(self):
        # Nested candidates, foster parenting and detached contents in
        # both quirks and standards mode. Keep the order reproducible.
        trees = [
            '<div class=A><p><i></i></p><div class=a><div data-x><span><i class=A></i></span>'
            '</div><div><i></i></div></div><i data-x></i></div><i></i>',
            '<table><div data-x><span><i class=A></i></span></div><tr><td><div><i></i></div>'
            '</table><template><i></i></template>',
        ]
        rng = Random(20261230)
        links = [' > ', ' ', '>', ' /**/ ', '/**/ >/**/', '\t']
        parts = ['html', 'body', 'div', 'DIV', 'i', '*', '[data-x]', '.A', '.a',
                 'span', 'p', 'table', 'td', 'div.a']

        def group():
            count = rng.randrange(1, 7)
            return rng.choice(parts) + ''.join(rng.choice(links) + rng.choice(parts)
                                               for _ in range(1, count))

        inputs = []
        for html, prefix in product(trees, ['', '<!doctype html>']):
            selectors = [', '.join(group() for _ in range(rng.randint(1, 3))) for _ in range(100)]
            inputs.append({"html": prefix + html, "selectors": selectors})
        self.compare(inputs)

    def test_pseudo_elements(self):
        queries = [f'main > p{prefix}{name}/**/{tail}'
                   for prefix in (':', '::')
                   for name in ('before', 'AFTER', 'First-Line', 'first-letter')
                   for tail in ('', ', b', ', b, ::before, p')]
        self.compare([{"html": "<!doctype html><main><p>text</p><b></b></main>",
                       "selectors": queries}])

    def test_child_positions(self):
        html = ('<!doctype html><main><i>t</i><!--gap--><b></b><i></i>'
                '<table><b></b><i></i><tr><td><i></i><i></i></td></tr></table>'
                '<template><u></u></template><i></i></main>')
        formulas = ['odd', 'EVEN', 'n', '+N', '-n', '0', '+2', '-1', '0n+3',
                    'n- 2', '2n/**/+/**/3', '3n-5', '-2n + 7', '-n+3', '4N-1']
        formulas += [f'{a}n{b:+d}' for a in range(-3, 4) for b in range(-4, 7)]
        selectors = [f':{fn}({f})' for fn in
                     ('nth-child', 'nth-last-child', 'nth-of-type', 'nth-last-of-type')
                     for f in formulas]
        selectors.extend(['main > :nth-child(2n):first-of-type', 'i:nth-child(odd) ~ i',
                          'table:nth-last-child(-n+4) td', 'i:nth-child(n+3):nth-last-child(n+2)',
                          ':root:nth-child(1)', ':only-of-type, :nth-last-child(2)',
                          'i:nth-child(odd):nth-of-type(even)', 'i:nth-last-of-type(-n+4) + table',
                          'main > :nth-of-type(2) ~ :nth-last-of-type(1)', ':nth-of-type(2)::before'])
        self.compare([{"html": html, "selectors": selectors}])

    def test_typed_siblings(self):
        names = ('i', 'b', 'x-a')
        groups = []
        for tags in product(names, repeat=4):
            siblings = 'gap<!--c-->'.join(f'<{tag}></{tag}>' for tag in tags)
            groups.append('<section>' + siblings + '</section>')
        queries = [f'section > {tag}:{position}-of-type'
                   for tag in ('*', *names) for position in ('first', 'last', 'only')]
        queries.extend(['i:first-of-type + b', 'b:last-of-type ~ x-a:only-of-type',
                        ':first-child:only-of-type', 'i:first-of-type:last-of-type',
                        'b:first-of-type, x-a:last-of-type', 'section:only-of-type'])
        self.compare([{"html": "<!doctype html>" + "".join(groups), "selectors": queries}])

    def test_control_products(self):
        # Compare the whole ordered result set for all 64 combinations
        # of six independent boolean attributes in a single document.
        groups = []
        for outer, inner, field, select, group, option in product(('', ' disabled=false'), repeat=6):
            groups.append(
                f'<fieldset{outer}><span></span><legend><fieldset{inner}><legend><input{field}></legend>'
                f'<textarea{field}></textarea></fieldset></legend><legend><input{field}></legend>'
                f'<select{select}><option{option}><optgroup{group}><option{option}></select>'
                f'<button{field}></button></fieldset>')
        selectors = [f'{name}:{state}' for name in ('', 'input', 'button', 'textarea', 'fieldset',
                                                    'select', 'optgroup', 'option')
                     for state in ('enabled', 'disabled')]
        self.compare([{"html": "<!doctype html>" + "".join(groups), "selectors": selectors}])

    def test_escaped_names(self):
        html = ('<div id="10" class="x:Y a+b a,b x[1]"><i class="a.b"></i></div>'
                '<p id="a b" class="�"><b></b></p><p id="a>b" class="🚀">'
                '<p id="#foo:bar" class="test.foo[5]bar -1">')
        queries = [r'#\31 0', r'.x\:y', r'.x\3a Y', r'.a\+b, #a\>b',
                   r'.a\,b > .a\.b', r'.x\[1\] + p', r'#a\ b', r'#a\20 b > b',
                   r'.\0  b', r'.\0 b', r'd\69 v > \69', r'.\1F680',
                   '.\\', r'\.x', r'#\0000310', r'.\🚀', r'#\#foo\:bar',
                   r'.test\.foo\[5\]bar', r'.-\31', r'.\2d 1']
        for newline in ('\r\n', '\r', '\n', '\f'):
            queries.append('#\\31' + newline + '0')
        self.compare([{"html": prefix + html, "selectors": queries}
                      for prefix in ('', '<!doctype html>')])

    def test_attribute_escapes(self):
        html = ('<!doctype html><p title="a&quot;] ,+b" data-v="café"></p>'
                '<p title="🚀" data-v="ab"></p><p title="�" data-v="&#92;"></p><p title="a b">')
        queries = [r'[title="a\"] ,+b"]', r'[data-v="caf\e9"]', r'[data-v$="\0000E9"] + p',
                   r'[title="\1f680"]', r'[title="\0"]', r'[title="\dfff"]', r'[title="\110000"]',
                   r'[data-v="\\"]', r'[title="\61  b"]', r'[data-v="\000061b"]', r'[data-v="\61b"]',
                   r'[title="\🚀"]']
        for newline in ('\r\n', '\r', '\n', '\f'):
            queries.extend(['[data-v="a\\' + newline + 'b"]', '[data-v="\\61' + newline + 'b"]'])
        self.compare([{"html": html, "selectors": queries}])

    def test_attribute_value_case(self):
        # HTML 4.16.2 plus case-sensitive controls, on a non-special element.
        names = """accept accept-charset align alink axis bgcolor charset checked clear codetype
                   color compact declare defer dir direction disabled enctype face frame hreflang
                   http-equiv lang language link media method multiple nohref noresize noshade
                   nowrap readonly rel rev rules scope scrolling selected shape target text type
                   valign valuetype vlink id class title data-x value""".split()
        self.assertEqual(len(set(names)), 51)
        html = '<div ' + ' '.join(f'{name}=MiXeD' for name in names) + '>'
        queries = [f'[{name.upper()}=mixed{flag}]' for name in names for flag in ('', ' i')]
        self.compare([{"html": prefix + html, "selectors": queries}
                      for prefix in ('', '<!doctype html>')])

    def test_attribute_operators(self):
        values = ('', '-ab', 'ab', 'AB-cd', 'abc', 'xabab', 'ab cd', 'ab&#9;CD', 'éAb')
        html = '<!doctype html><p>' + ''.join(f'<p data-key="{v}">' for v in values)
        queries = [f'[data-key{op}"{word}"{flag}]'
                   for op, word, flag in product(('=', '~=', '|=', '^=', '$=', '*='),
                                                  ('', 'ab', 'ab-', 'B', 'AB', 'ab cd', ' ', 'é', 'É', 'abab'),
                                                  ('', ' i'))]
        self.compare([{"html": html, "selectors": queries}])

    def test_combinator_products(self):
        # All four relationships at each of three boundaries. Include
        # repeated candidates where the nearest partial match fails.
        html = ('<!doctype html><main><b></b>gap<i></i><i></i><em><b></b><i></i>'
                '<em><div><b></b><i></i><i></i><em></em></div></em></em>'
                '<div><div><b></b><i></i></div><!--c--><em><i></i></em></div></main>')
        patterns = [('main', 'div', 'b', 'i'), ('b', 'i', 'em', 'i'),
                    ('*', 'i', '*', 'em'), ('div', '*', '*', '*')]
        queries = [a + x + b + y + c + z + d
                   for a, b, c, d in patterns
                   for x, y, z in product((' ', '>', '+', '~'), repeat=3)]
        self.compare([{"html": html, "selectors": queries}])

    def compare(self, inputs):
        for item, rows in zip(inputs, reference(inputs, queries=True), strict=True):
            for selector, expected in zip(item["selectors"], rows, strict=True):
                with self.subTest(source=item["html"], selector=selector):
                    self.assertEqual(query(item["html"], selector), expected)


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
