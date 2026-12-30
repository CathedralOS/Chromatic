"""Compare native query results with querySelectorAll on pinned Chromium."""
from itertools import permutations, product
from random import Random
import unittest

from ..corpus import ROOT, UPSTREAM
from .queries import query
from .foreign import mixed_attributes, mixed_controls, mixed_elements, mixed_language, mixed_links
from .form_cases import constraint_validation, number_controls, placeholder_controls, radio_validation, required_controls
from ..rendering.reference import capture


class DocumentQueries(unittest.TestCase):
    def test_foreign_elements(self):
        # HTML 4.16.2 and Firefox 153 preserve foreign type case.
        # Pin *both* ordered results for every observed Chromium difference.
        differences = {
            'A': ([3], [3, 5, 7]), 'SVG': ([], [4]), 'MI': ([], [11, 12]),
            'lineargradient': ([], [6]), 'LINEARGRADIENT': ([], [6]),
            'FOREIGNOBJECT': ([], [8]), 'svg > A': ([], [5, 7]), '*|SVG': ([], [4]),
            'svg > a + lineargradient': ([], [6]), ':root > body > :where(SVG,MATH)': ([], [4, 10]),
            'foreignobject > div:only-child': ([], [9]),
            ':not(A, div)': ([0, 1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13], [0, 1, 2, 4, 6, 8, 10, 11, 12, 13]),
        }
        inputs = mixed_elements()
        for item in inputs:
            self.assertTrue(differences.keys() <= set(item["selectors"]))
        self.compare(inputs, differences=differences)

    def test_foreign_attributes(self):
        differences = {
            '[VIEWBOX]': ([], [4]), '[*|HREF="xl" i]': ([], [5, 6, 7]),
            '[definitionurl]': ([], [8]), '[definitionUrl]': ([], [8]),
            '[|type=abc]': ([3], []),
        }
        inputs = mixed_attributes()
        self.assertTrue(differences.keys() <= set(inputs[0]["selectors"]))
        self.compare(inputs, differences=differences)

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
        # Bound each Chromium session to one document mode. A slow
        # capture in one mode must not consume the next mode's deadline.
        for prefix in doctypes:
            with self.subTest(doctype=prefix):
                self.compare([{"html": prefix + html, "selectors": selectors}
                              for html, selectors in fixtures])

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

    def test_namespace_prefixes(self):
        html = '<main><div title="a-b"></div><p TITLE=a><b title></b><i></i>'
        types = ['*|div', '|div', '*|*', '|*', r'*/**/|/**/\64 iv', '*|P']
        filters = ['[|title]', '[*|TITLE]', '[ |title|=a]', '[*/**/|/**/title="a"]',
                   ':not(|div)', ':not(*|div, |*)']
        selectors = ['main ' + tag + condition for tag, condition in product(types, filters)]
        self.compare([{"html": html, "selectors": selectors}])

    def test_matches_any(self):
        html = ('<main lang=en><p class=X></p><b data-k="),("></b><p id=y hidden></p>'
                '<p></p><input type=checkbox checked><a href=x></a><i class="a)b"></i></main>')
        args = ['p, b', '*', '.x, #y', ':lang(en):nth-last-child(2)', ':empty, [hidden]',
                ':is(:first-child, #y)', ':where(.x, :nth-of-type(2)), :not(p)',
                ':checked, :link', r'.a\)b, [data-k="),("]', '*|p, |b',
                '', '/**/', ',,', ',p,, b,']
        selectors = [f'{prefix}:{fn}({arg})'
                     for prefix, fn, arg in product(('', 'main > ', 'p'), ('is', 'WHERE'), args)]
        selectors += [r':\69 s(p, b)', r':whe\72 e(.x)', 'p:where(.x, #y):not(.x)',
                      ':is(p, b) + :where(b, [hidden])', 'main > :not(:is(p, :where(a)))',
                      '::slotted(:is(p, b))']
        self.compare([{"html": prefix + html, "selectors": selectors}
                      for prefix in ('', '<!doctype html>')])

    def test_negation(self):
        html = ('<main lang=en><p class=X></p><b data-k="),("></b><p id=y hidden></p>'
                '<p></p><fieldset disabled><input><input disabled></fieldset>'
                '<a href=x></a><i class="a)b"></i></main>')
        arguments = ['*', '*|*', 'p', 'p.x', '.x, #y', '[hidden]', '[data-k="),("]',
                     ':first-child', ':last-of-type, .x', ':nth-child(2n + 1)',
                     ':nth-last-of-type(-n+2)', ':disabled', ':any-link', ':empty',
                     ':not(.x)', ':not(:first-child, [hidden])', ':lang(en)', r'.a\)b']
        queries = [f'{prefix}:not({arg})' for prefix in ('', 'main > ', 'p', 'p + ')
                   for arg in arguments]
        queries += ['p:not(.x) + p:not([hidden])', 'p:not([hidden])::before',
                    ':not(:root) > :not(:only-of-type)', 'p:NOT( div )', 'p:not(:visited)']
        self.compare([{"html": prefix + html, "selectors": queries}
                      for prefix in ('', '<!doctype html>')])

    def test_complex_arguments(self):
        html = ('<!doctype html><main><p class=x></p><div><i></i></div><div><i></i></div>'
                '<input type=checkbox required><template><div><i></i></div></template></main>')
        chains = ['.x ~ div i', '.x + div > i', 'div + div i', 'div:nth-child(3) i',
                  '.x ~ div > :first-of-type', 'div + :invalid', 'div > i, .x + div',
                  'div > i:not([hidden]), main > p.x']
        selectors = [
            template.format(predicate=f':{fn}({chain})')
            for fn, chain, template in product(
                ['is', 'where', 'not'], chains,
                ['{predicate}', 'main {predicate}', 'div:has({predicate})', 'main:has(> {predicate})',
                 'div:has(> i){predicate}', 'main:has(> {predicate} > i)', 'main:has({predicate}, .none)',
                 'div:has(:is(div > i){predicate})'])
        ]
        self.assertEqual(len(set(selectors)), 192)
        self.compare([{"html": html, "selectors": selectors}])

    def test_number_controls(self):
        fixtures = number_controls()
        self.assertEqual(len(fixtures[0]["selectors"]), 64)
        self.compare(fixtures)

    def test_placeholder_controls(self):
        fixtures = placeholder_controls()
        self.assertEqual(sum(len(f["selectors"]) for f in fixtures), 72)
        self.compare(fixtures)

    def test_radio_validation(self):
        fixtures = radio_validation()
        self.assertEqual(sum(len(f["selectors"]) for f in fixtures), 192)
        self.compare(fixtures[:8])
        self.compare(fixtures[8:])

    def test_constraint_validation(self):
        fixtures = constraint_validation()
        self.assertEqual(sum(len(f["selectors"]) for f in fixtures), 168)
        # Image buttons participate under HTML. Chromium excludes this one.
        pairs = {
            ':valid': ([3, 4, 6, 8], [3, 4, 6]),
            ':not(:valid,:invalid)': ([0, 1, 2, 5, 7], [0, 1, 2, 5, 7, 8]),
        }
        self.assertTrue(pairs.keys() <= set(fixtures[10]["selectors"]))
        self.compare(fixtures[:10] + fixtures[11:])
        self.compare([fixtures[10]], differences=pairs)

    def test_required_controls(self):
        # Chromium includes inputs outside required's applicability and
        # buttons in :optional. HTML and Firefox exclude them. Pin both.
        odd = list(range(3, 33, 2))
        even = list(range(4, 33, 2))
        extra = list(range(33, 47))
        optional = (odd + [47, 49], odd + extra + [47, 49])
        differences = [
            {
                ':optional': optional,
                ':enabled:optional': optional,
                ':is(:optional, :required)': (list(range(3, 33)) + [47, 48, 49, 50], list(range(3, 51))),
                'input:not(:optional)': (even + extra + [48, 50], even + [48, 50]),
                'input:required + input:optional': (odd[1:] + [49], odd[1:] + [33, 49]),
            },
            {
                ':optional': ([5, 8, 14], [5, 8, 11, 13, 14]),
                ':enabled:optional': ([5, 14], [5, 11, 13, 14]),
                ':is(:optional, :required)': ([4, 5, 7, 8, 9, 12, 14, 15], [4, 5, 7, 8, 9, 11, 12, 13, 14, 15]),
                'input:not(:optional)': ([4, 7, 12, 13], [4, 7, 12]),
                'input:required + input:optional': ([5], [5, 13]),
            },
            {},
        ]
        for item, delta in zip(required_controls(), differences, strict=True):
            self.assertEqual(len(set(item["selectors"])), 16)
            self.assertTrue(delta.keys() <= set(item["selectors"]))
            self.compare([item], differences=delta)

    def test_foreign_controls(self):
        self.compare(mixed_controls())

    def test_foreign_links(self):
        self.compare(mixed_links())

    def test_foreign_language(self):
        self.compare(mixed_language())

    def test_language(self):
        values = ('en', 'en-US', 'EN-us', 'en_US', 'en-', 'en--US', 'en-Latn-US',
                  'en-US-x-foo', 'en-cyrl', 'en-mUS', 'english', ' en ', 'fr', '',
                  'en-a-US', 'en-123456789', 'en-9', 'en-é', 'fr-CA', 'en-123')
        body = ''.join(f'<p lang="{value}"><i></i></p>' for value in values)
        body += '<p xml:lang=fr></p><p></p><div lang=fr><p><i></i></p></div>'
        en = '<meta http-equiv=Content-Language content=en-US>'
        fr = '<meta content=fr http-equiv=content-language>'
        prefixes = ('', '<html lang=en>', '<html lang="">' + fr, en, en + fr,
                    fr + '<body>' + en, '<template>' + fr + '</template>',
                    fr + '<meta http-equiv=content-language>',
                    fr + '<meta http-equiv=content-language content="">',
                    '<meta http-equiv=content-language content=" en ">',
                    '<meta http-equiv=content-language content="en fr">',
                    '<meta http-equiv=content-language content="en,fr">')
        queries = [f'{subject}:lang({language})' for subject in ('p', 'i') for language in
                   ('en', 'en-us', 'en-latn', 'fr', 'fr-CA', 'english', 'en-9')]
        queries.extend([':root:lang(en)', 'p:LANG( Fr ) + p:lang(en)', 'p:lang(en):lang(en-us)',
                        'p:lang(en) > i:nth-child(1)', 'div:lang(fr) p:lang(fr)'])
        self.compare([{"html": "<!doctype html>" + prefix + body, "selectors": queries}
                      for prefix in prefixes])

    def test_radio_attribute_order(self):
        # Chromium can clear an ancestor group's existing selection before
        # applying form= to a checked, named radio. Cover each token order.
        attrs = ('type=radio', 'name=x', 'checked', 'form=g')
        inputs = []
        for nested in (False, True):
            parts = []
            selectors = []
            for i, order in enumerate(permutations(attrs)):
                radios = ('<input type=radio name=x checked><input ' + ' '.join(order) + '>')
                if nested:
                    radios = '<form>' + radios + '</form>'
                fixture = f'<div id=d{i}><form id=g></form>{radios}</div>'
                parts.append(fixture.replace('name=x', f'name=x{i}')
                             .replace('id=g', f'id=g{i}').replace('form=g', f'form=g{i}'))
                selectors.append(f'#d{i} :checked')
            inputs.append({'html': '<!doctype html>' + ''.join(parts), 'selectors': selectors})
        self.compare(inputs)

    def test_radio_form_owner(self):
        radio = '<input type=radio name=x checked>'
        linked = '<input type=radio name=x checked form=f>'
        form = '<form id=f>'
        fixtures = [
            form + radio + '</form>' + linked,
            linked + form + radio + '</form>',
            linked + radio + form + '</form>',
            radio + linked + form + '</form>',
            form + radio + '<input type=radio name=x checked form=""></form>' + radio,
            '<div id=f></div>' + form + radio + '</form>' + linked,
            linked + '<input type=radio name=x checked form=missing>',
            linked + '<input type=radio name=x checked form=g>' + form + '</form><form id=g></form>',
            linked + form + '</form>' + radio,
            form + radio + '</form><input type=radio name=x checked form=F>',
            '<template><div id=f></div></template>' + form + radio + '</form>' + linked,
            form + radio + '</form>' + form + radio + '</form>' + linked,
            '<form id=雪>' + radio + '</form><input type=radio name=x checked form=&#38634;>',
            form + radio + '</form><form>' + linked + radio + '</form>',
            '<table><form id=f></form><div id=f></div></table>' + linked + radio,
            linked + form + '</form>' + radio + linked,
            '<table><tr><td>' + radio + '</td></tr>' + radio + '</table>',
        ]
        selectors = [':checked', 'input:not(:checked)', '[form]:checked', 'form :checked',
                     ':checked ~ input', ':checked:last-of-type']
        for prefix in ('', '<!doctype html>'):
            self.compare([{'html': prefix + html, 'selectors': selectors} for html in fixtures])

    def test_checked(self):
        sizes = ('', '0', '1', '+02x', '-2', '02', '2px', ' 2', '1.2', '2147483647',
                 '2147483648', '4294967295', '4294967296', '999999999999999999999')
        fixtures = [
            '<input type=" CHECKBOX" checked><input type=checkbox checked=false>'
            '<input type=CHECKBOX disabled><input checked><div checked></div>',
            '<input type=radio checked><input type=radio checked name="">'
            '<input type=radio name=x checked><input type=radio name=X checked>'
            '<input type=radio name=&#120; checked disabled>',
            '<input type=radio name=q checked><form><input type=radio name=q checked>'
            '<div><input type=radio name=q checked></div></form>'
            '<form><input type=radio name=q checked></form>',
            '<select disabled><optgroup disabled><option>A</optgroup><option>B</select>'
            '<select><option selected>C<option disabled selected>D</select>',
            '<select multiple><option selected>A<option selected>B</select>'
            '<select multiple><option>C</select><option selected>D</option>'
            '<datalist><option selected>E</option></datalist>',
            ''.join(f'<select size="{s}"><option>A<option>B</select>' for s in sizes),
            '<select><option disabled>A<option disabled>B</select>'
            '<select><optgroup><option disabled>C<option>D</optgroup></select>',
            '<template><input type=radio name=a checked><option selected></template>'
            '<input type=radio name=a checked><select><option>Visible</select>',
        ]
        selectors = [':checked', 'input:CHECKED', 'option:checked', '[checked]:not(:checked)',
                     '[selected]:not(:checked)', ':checked:disabled', ':enabled:checked',
                     ':checked + :checked', ':checked ~ input', ':checked:nth-child(odd)',
                     ':checked:last-of-type', 'body :not(:checked)']
        for prefix in ('', '<!doctype html>'):
            self.compare([{'html': prefix + html, 'selectors': selectors} for html in fixtures])

    def test_slotted(self):
        html = '<!doctype html><main><slot></slot><p class=x></p></main>'
        selectors = [prefix + 'slot::slotted(' + arg + end
                     for prefix in ('', 'p, ', 'main > ')
                     for arg in ('p', 'p.x', ' * ', '[title=")"]', ':not(.a, .b)', 'p:nth-child(1)')
                     for end in ('', ')')]
        self.compare([{"html": html, "selectors": selectors}])

    def test_pseudo_identifiers(self):
        html = ('<!doctype html><main lang=en><p>one</p><p></p><input type=checkbox checked>'
                '<input disabled><a href=x></a><slot></slot></main>')
        names = [r':\72 oot', r':\73 cope', r':\6c ink', r':\61 ny-link', r':\76 isited',
                 r':\74 arget', r':\63 hecked', r':\65 nabled', r':\64 isabled', r':e\6d pty',
                 r':\66 irst-child', r':l\61 st-child', r':on\6c y-child', r':nth\2d child(2n)',
                 r':n\74 h-last-child(-n+2)', r':nth\2d of-type(2)', r':nth-\6c ast-of-type(1)',
                 r':first\2d of-type', r':last-of-\74 ype', r':\6f nly-of-type',
                 r':\4c ANG(en)', r':n\6f t(p)', r':\6e ot(:n\6f t(:\65 mpty))',
                 r':\62 efore', r'::\61 fter', r':first\2d line', r'::first\2d letter',
                 r'::\73 lotted(p)']
        selectors = [prefix + name for name in names for prefix in ('', 'a, main > ')]
        self.compare([{"html": html, "selectors": selectors}])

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

    def test_attribute_at_eof(self):
        html = '<main><p data-v="abc"></p><p></p><div align=center></div></main>'
        trailing = ['[data-v', '[missing', '[data-v /**/', '[data-v=abc', '[data-v="ABC" i',
                    '[data-v~=abc', '[data-v|=abc', '[data-v^=a', '[data-v$=c',
                    '[data-v*="b"', '[align="CENTER"', r'[data-v="a\62 c"']
        selectors = [prefix + suffix for prefix in ('', 'main > ', 'main, ') for suffix in trailing]
        self.compare([{"html": "<!doctype html>" + html, "selectors": selectors}])

    def test_attribute_identifiers(self):
        html = ('<!doctype html><div data:key="1 a" x]y="a,b" a|b="x=y" type=ABC></div>'
                '<p 1st="a]b" title="🚀" a+b="}"></p><i data-x="�"><b data-x=abc>')
        selectors = [
            r'[data\:key]', r'[DATA\3a key=\31 \ a]', r'[x\]y=a\,b]',
            r'[a\|b=x\=y]', r'[\74 ype=a\62 c]', r'[*|x\]y$=\,b] + p',
            r'[|a\+b=\}]', r'[\31 st=a\]b]', r'[title=\1f680]', r'[data-x=\0]',
            r'[data-x=\d800]', r'[data-x=a\62 c]', r'[data-x=a\62c]',
            r'[data-x=a\62 c', r'[data-x=a\62 c i]', '[data-x=\\',
            r'[data\:key^=\31]', r'[data\:key~=\61]', r'[a\|b*=x\=]',
            r':not([x\]y]) > [\31 st]', r'[title=\🚀]', r'[title=\1f681]',
            r'[x\]y=a\,B i]', r'[d\61ta-x=\110000]',
        ]
        self.compare([{"html": html, "selectors": selectors}])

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

    def test_relative_selectors(self):
        html = ('<!doctype html><main lang=en><div id=a></div>gap<!--c--><div class=x>'
                '<div><i title=") > ,"></i></div><input type=checkbox checked></div>'
                '<div><i></i><i></i></div><template><p></p></template>'
                '<svg><a href="ok"/></svg><math><mi>x</mi></math></main>')
        arms = ['i', '.x', ':is(div, i)', ':nth-child(2)', ':last-of-type',
                ':checked', ':link', '[title=") > ,"]', ':lang(en)', 'p']
        selectors = [f'{head}:has({axis}{arm})'
                     for head, axis, arm in product(('*', 'div'), ('', '> ', '+ ', '~ '), arms)]
        selectors += ['main:has(i) > div:has(> i)', 'div:not(:has(i))', 'div:has(+ div) ~ div:has(i)',
                      'div:has(i), div:has(+ template)',
                      r'div:\68 as( > /**/ i )', 'div:has(> i).x', 'main:HAS(> svg) > math:has(mi)']
        self.assertEqual(len(set(selectors)), 87)
        self.compare([{"html": html, "selectors": selectors}])

        # Both alternatives need their own predicate result.
        selector = ':is(div:has(input), svg:has(a))'
        inputs = [{"html": html, "selectors": [selector]}]
        self.assertEqual(capture("queries", inputs, root=ROOT, pin=UPSTREAM["chromium"]), [[[5, 13]]])
        self.assertEqual(query(html, selector), [5, 13])

    def test_repeated_relative_predicates(self):
        html = ('<!doctype html><main><div><i></i><b></b></div><div><i></i></div>'
                '<div><b></b></div><div></div><aside><i><b></b></i></aside>'
                '<svg><a href="ok"/></svg></main>')
        arms = ['i', '> b', '+ div', '~ aside', '> i + b', '> b, + aside', 'em, i > b', ':link']
        selectors = [f'div:has({a}):has({b})' for a, b in product(arms, repeat=2)]
        selectors += [f':is(div:has({a}), aside:has({b}))' for a, b in product(arms, repeat=2)]
        selectors += [f':has({a}):not(:has({b}))' for a, b in product(arms, repeat=2)]
        selectors += ['main:has(i):has(b) div:has(> i):not(:has(b))',
                      'div:has(> i, + aside):has(~ svg, i):has(b)',
                      ':where(div:has(i), svg:has(a)):not(:has(b))',
                      ':has(svg):is(:has(aside), :has(i)):not(:has(em))']
        self.assertEqual(len(set(selectors)), 196)
        self.compare([{"html": html, "selectors": selectors}])

    def test_relative_chains(self):
        html = ('<!doctype html><main><div><b></b><i></i>gap<!--c--><em></em></div>'
                '<div><b><i></i><em></em></b></div><div><b></b><i><em></em></i></div>'
                '<div><b><i><em></em></i></b></div><b></b><i></i><em></em>'
                '<template><b><i><em></em></i></b></template><svg><a href="ok"/></svg></main>')
        patterns = [('b', 'i', 'em'), ('*', 'i', '*'), ('div', 'b', 'i'), ('div', '*', ':link')]
        selectors = [f':has({x}{a}{y}{b}{z}{c})'
                     for a, b, c in patterns
                     for x, y, z in product((' ', '>', '+', '~'), repeat=3)]
        selectors += ['div:has(> b + i, > i > em)', 'div:has(> b i em, + div > b)',
                      'b:has(> i, + i em) ~ em', 'div:has(> b):not(.x) > b:has(i + em)',
                      'main:has(> div > i + em, svg :link) > div:has(i + em, i em)',
                      'div:not(:has(> i + em, + b))', 'div:has(:is(i, b) + em, + svg)',
                      'div:has(> b /**/ + i, > b > i)']
        self.assertEqual(len(set(selectors)), 264)
        self.compare([{"html": html, "selectors": selectors}])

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

    def compare(self, inputs, *, differences=None):
        expected_rows = capture("queries", inputs, root=ROOT, pin=UPSTREAM["chromium"])
        for item, rows in zip(inputs, expected_rows, strict=True):
            for selector, expected in zip(item["selectors"], rows, strict=True):
                with self.subTest(source=item["html"], selector=selector):
                    actual = query(item["html"], selector)
                    if differences and selector in differences:
                        self.assertEqual((actual, expected), differences[selector])
                    else:
                        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
