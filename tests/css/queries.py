"""Native and Psi checks for the document query diagnostic."""
from subprocess import PIPE, run
import unittest

from ..corpus import ROOT


def query(source, selector, *, psi=False):
    command = ["omega", "run", "build.omg", "--"] if psi else [ROOT / "build/chromatic"]
    result = run([*command, "query", selector], cwd=ROOT, input=source.encode(),
                 stdout=PIPE, timeout=90 if psi else 10, check=True)
    if result.stdout and not result.stdout.endswith(b"\n"):
        raise ValueError("query diagnostic missing final LF")
    return [int(line) for line in result.stdout.splitlines()]


class SelectorQueries(unittest.TestCase):
    def test_static_document_has_no_focused_control(self):
        source = '<input><input type="checkbox" checked>'
        self.assertEqual(query(source, ':focus'), [])
        self.assertEqual(query(source, 'input:not(:FOCUS)'), [3, 4])
        self.assertEqual(query(source, 'body:has(> :focus)'), [])
        self.assertEqual(query(source, ':focus-within'), [])
        self.assertEqual(query(source, 'html:not(:focus-within) body'), [2])

    def test_foreign_elements(self):
        source = ('<!doctype html><a>HTML</a><svg><a class=Blue></a><lineargradient/>'
                  '<a id=Two></a><foreignObject><div></div></foreignObject></svg>'
                  '<math><mi>x</mi></math><template><svg/></template>')
        for selector, expected in [
            ('*', list(range(13))), ('SVG > A', []), ('svg > a', [5, 7]), ('*|linearGradient', [6]),
            (r'linear\47 radient', [6]), ('foreignObject > DIV', [9]), ('FOREIGNOBJECT > DIV', []), ('|svg', []),
            ('math > mi:only-child', [11]), ('svg :is(a, div):empty', [5, 7, 9]),
            ('a:nth-of-type(2)', [7]), ('a:nth-last-of-type(2)', [5]),
            ('a + svg > .Blue + linearGradient', [6]), ('svg > a ~ #Two', [7]),
            ('#two, .blue', []), ('div:only-of-type, svg:only-of-type', [4, 9]),
            ('svg > :nth-child(odd)', [5, 7]), ('svg + math', [10]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)
        self.assertEqual(query('<div><svg/>', '*'), [0, 1, 2, 3, 4])
        self.assertEqual(query('<body><math></math>', 'html'), [0])
        self.assertEqual(query('<div></div><svg/>', ':only-of-type'), [0, 1, 2, 3, 4])

    def test_foreign_attributes(self):
        source = ('<!doctype html><a xlink:href="html"></a><svg viewBox="1" xmlns="svg">'
                  '<a xlink:href="XL" href="plain" xml:lang="EN"></a>'
                  '<a href="plain" xlink:href="XL"></a><a xlink:href="XL" foo:bar=""></a></svg>'
                  '<math definitionurl="test"><mi xml:lang="EN"></mi></math>')
        for selector, expected in [
            ('[viewBox]', [4]), ('[VIEWBOX]', []), ('[xmlns]', []), ('[*|xmlns]', [4]),
            ('[*|href="plain"]', [5, 6]), ('[*|href=XL]', [5, 6, 7]), ('[|href=XL]', []),
            ('[href]', [5, 6]), ('[lang]', []), ('[*|lang=en i]', [5, 9]), ('[*|lang=en]', []),
            (r'[xlink\:href]', [3]), (r'[foo\:bar]', [7]), ('[*|bar]', []),
            ('svg > :is([*|href]):not([href])', [7]), ('[definitionURL]', [8]),
            ('[definitionurl]', []), (r'[*|href="\58 L"]', [5, 6, 7]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)
        self.assertEqual(query('<div><svg/>', '[x]'), [])
        self.assertEqual(query('<body><math></math>', 'html, :is([id])'), [0])
        self.assertEqual(query('<div></div><svg/>', ':only-of-type, [id]'), [0, 1, 2, 3, 4])

    def test_query_modes(self):
        source = '<div id=AnChOr class="one NEXT"><span class=Next></span>'
        strict = '<!doctype html>'
        limited = '<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN">'
        for prefix in (strict, limited):
            self.assertEqual(query(prefix + source, 'DIV#anchor.next, span.NEXT'), [])
            self.assertEqual(query(prefix + source, 'DIV#AnChOr.NEXT, span.Next'), [3, 4])
        for psi in (False, True):
            self.assertEqual(query(source, 'DIV#anchor.next, span.NEXT', psi=psi), [3, 4])

    def test_query_document_order(self):
        source = ('<body><!-- start --><table><div id=d class=x></div><td class=x>'
                  '<template><svg/><span class=x></template></table><p class=x>')
        self.assertEqual(query(source, 'td, #d, .x, div'), [3, 7, 9])
        self.assertEqual(query(source, 'template'), [8])
        self.assertEqual(query(source, '*'), list(range(10)))
        self.assertEqual(query('<p><frameset>', 'body, p, frameset'), [2])
        self.assertEqual(query('<div id=x><div id=x>', '#x'), [3, 4])

    def test_namespace_prefixes(self):
        source = '<main><div TITLE="a-b"></div><p title=a><span></span>'
        for selector, expected in [
            ('*|DIV', [4]), ('|div', []), ('|*', []),
            ('main > *|*', [4, 5]), ('main :not(|*)', [4, 5, 6]),
            ('div + *|p > |span', []), ('|*, *|span', [6]),
            ('*/**/|/**/div', [4]), (r'*|\64 iv[|title|=a]', [4]),
            ('[ |TITLE ]', [4, 5]), ('[*|title=a]', [5]),
            ('[*/**/|/**/title |= a]', [4, 5]), ('*|p[*|title] span', [6]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)
        for invalid in ('*|', '|', '||div', '*||div', 'ns|div', '*|.note', '|#id',
                        '*| div', '| *', '*|/**/:first-child', 'div|*', 'p*|div',
                        '[|*]', '[*|*]', '[|]', '[*| title]', '[* |title]',
                        '[ns|title]', '[title||=a]', '[*|title|]', '*|/*'):
            with self.subTest(selector=invalid):
                result = run([ROOT / 'build/chromatic', 'query', 'main, ' + invalid],
                             input=source.encode(), cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_query_ancestors(self):
        source = '<main><div><div><i id=one></i></div></div><i id=two>'
        self.assertEqual(query(source, 'main > div i'), [6])
        self.assertEqual(query(source, 'main > div > i'), [])
        self.assertEqual(query(source, 'main i, main > i, #one'), [6, 7])
        self.assertEqual(query(source, 'main/**/ > /**/div [ id ]'), [6])
        self.assertEqual(query(source, 'main [ id /**/]'), [6, 7])
        self.assertEqual(query(source, 'main [ id /**/'), [6, 7])
        self.assertEqual(query('<div><span>', 'div span'), [4])
        self.assertEqual(query('<p>', '* ' * 512), [])
        for selector in ('main >', 'main/**/div', 'main > > div', 'main > , div',
                         'main div, > p', 'main div /*', 'main [ id /**/=', 'main, div ++ i', 'main ~ + div', 'i ~', 'i + /*'):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', selector], input=source.encode(),
                             cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_query_siblings(self):
        source = ('<main><b></b>gap<!--c--><?pi x?><i></i><i></i><em></em>'
                  '<template><i></i></template><em></em></main><em></em>')
        self.assertEqual(query(source, 'b + i'), [5])
        self.assertEqual(query(source, 'main > b + i ~ em'), [7, 9])
        self.assertEqual(query(source, 'b + i + em'), [])
        self.assertEqual(query(source, 'i + em, i ~ em'), [7, 9])
        self.assertEqual(query(source, 'i+template+em'), [])
        self.assertEqual(query(source, 'em/**/ + template + em'), [9])
        self.assertEqual(query(source, 'main + em'), [10])
        self.assertEqual(query('<div><span>', 'div + span'), [])

    def test_form_state(self):
        source = ('<fieldset disabled><input><legend><input><fieldset disabled>'
                  '<legend><input></legend><input></fieldset></legend><legend><input></legend>')
        self.assertEqual(query(source, ':enabled'), [6, 9])
        self.assertEqual(query(source, ':disabled'), [3, 4, 7, 10, 12])
        self.assertEqual(query(source, 'legend:disabled, legend:enabled'), [])
        source = ('<fieldset disabled><option></option><optgroup><option></optgroup>'
                  '<button></button><output disabled></output></fieldset>')
        self.assertEqual(query(source, ':enabled'), [4, 5, 6])
        self.assertEqual(query(source, ':disabled'), [3, 7])
        self.assertEqual(query('<div disabled><a href disabled><input readonly type=hidden>', ':enabled'), [5])
        self.assertEqual(query('<select disabled><option><optgroup><option></select>',
                               ':disabled'), [3, 4, 5, 6])

    def test_matches_any(self):
        source = ('<!doctype html><main lang=en><p class=x></p><b></b>'
                  '<p id=y hidden></p><p></p><a href=x></a></main>')
        for fn in ('is', 'WHERE', r'\69 s', r'whe\72 e'):
            for args, expected in [
                ('p, b', [4, 5, 6, 7]), ('.x, [hidden], #y', [4, 6]),
                (':not(p), :nth-of-type(2)', [5, 6, 8]), ('p:not([hidden])', [4, 7]),
                (':is(.x, #y), :where(:any-link)', [4, 6, 8]),
                (':lang(en):nth-last-child(2)', [7]), (', /**/, p,', [4, 6, 7]),
                ('', []), ('/**/', []), (',,', []), ('|p, *|b', [5]),
            ]:
                selector = f'main > :{fn}({args})'
                with self.subTest(selector=selector):
                    self.assertEqual(query(source, selector), expected)
        self.assertEqual(query(source, 'b:is(p, a), p:where(.x, #y):not(.x)'), [6])
        self.assertEqual(query(source, ':is(p, b) + :where(b, [hidden])'), [5, 6])
        self.assertEqual(query(source, 'main > :not(:is(p, :where(a)))'), [5])
        self.assertEqual(query(source, ':is(' * 16 + 'p' + ')' * 16), [4, 6, 7])
        self.assertEqual(query(source, '::slotted(:is(p, b))'), [])
        self.assertEqual(query('<p>', ':is(p, div > i)'), [3])

    def test_complex_arguments(self):
        source = ('<!doctype html><main><p class=x></p><div><i></i></div><div><i></i></div>'
                  '<input type=checkbox required></main>')
        for selector, expected in [
            (':is(p, div > i)', [4, 6, 8]), ('main > :not(.x > b)', [4, 5, 7, 9]),
            (r'i:\69 s(.x ~ div > i)', [6, 8]), ('i:not(.x + div > i)', [8]),
            ('div:has(:is(.x ~ div i))', [5, 7]), ('main:has(> :where(.x + div) > i)', [3]),
            ('div:has(> :is(div > i):not(.x + div i))', [7]),
            ('div:has(i):where(.x ~ div):not(.x + div)', [7]),
            ('div:is(.x + div):has(i), i:where(.x + div + div i)', [5, 8]),
            ('div:has(> :is(div:nth-of-type(2) i:first-child))', [7]),
            (':is(div + input:invalid)', [9]), ('main:has(:where(div + :invalid))', [3]),
            ('i:is([id=">"] i, p/**/+/**/div > i)', [6]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)

    def test_complex_argument_limits(self):
        args = ','.join(['p > i'] * 32)
        self.assertEqual(query('<p><i>', f':is({args})'), [4])
        self.assertEqual(query('<p><i>', 'p:has(:where(p > i))' + ':has(i)' * 62), [3])
        for selector in (f':not({args},p)', ':is(p > i, i::before)', ':has(:is(p > :has(i)))',
                         ':is(p > i):where(p > i, + b)', ':has(:where(p > i))' + ':has(i)' * 63):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', '*, ' + selector],
                             input=b'<p><i>', stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_matches_any_limits(self):
        for selector in (':is(p, div > > i)', ':where(p, :unknown)', ':is(p, [x=])',
                         ':where(p::before)', ':not(:is(.x),)',
                         ':is(p', ':where(p))', '::is(p)', ':is(p,) b,', ':where(' * 17 + 'p' + ')' * 17):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', '*, ' + selector],
                             input=b'<p>', cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_negation(self):
        html = ('<!doctype html><main lang=en><p class=x></p><div data-k="),("></div>'
                '<p id=y hidden></p><p></p></main>')
        for selector, expected in [
            (':not(*)', []), (':not(*|*)', []), ('main > :NOT( div )', [4, 6, 7]),
            ('main > *|*:not(p.x, #y)', [5, 7]), ('p:not([hidden]):not(.x)', [7]),
            ('p:not(:not(:nth-child(3)))', [6]), ('p:not(:lang(en))', []),
            ('p:not(:first-of-type, :last-of-type)', [6]), ('p:not(.x) + p', [7]),
            ('main > :not([data-k="),("])', [4, 6, 7]),
            ('main > :not(.x/**/) ~ p:not(#y)', [7]),
            ('p:not(:nth-child(2n+1), :nth-of-type(2))', [7]),
            ('p:not(:first-child), div:not(:last-child)', [5, 6, 7]),
            ('p:not(:visited)', [4, 6, 7]), ('p:not([hidden])::before', []),
            ('main > :not(.x, .y/**/) + :not(#y)', [7]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(html, selector), expected)
        self.assertEqual(query(html, ':not(' * 16 + 'p' + ')' * 16), [4, 6, 7])
        self.assertEqual(query('<p>', ':not(.x > b)'), [0, 1, 2, 3])

    def test_negation_refusal(self):
        for selector in (':not()', ':not(/**/)', ':not(,p)', ':not(p,)', ':not(p,,i)',
                         ':not(p:not())', ':not(:before)', ':not(i::after)', ':not(i::after, p)',
                         ':not([a=])', ':not(.x, :unknown)', ':not(>)', ':not(.x > > b)',
                         ':not(p))', ':not(p', ':not(' * 17 + 'p' + ')' * 17):
            with self.subTest(selector=selector):
                result = run([ROOT / "build/chromatic", "query", f'*, {selector}'],
                             cwd=ROOT, input=b'<p>', stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_foreign_language(self):
        source = ('<!doctype html><html lang=en><body xml:lang=it><svg lang=fr>'
                  '<g xml:lang=es lang=de><a/><text lang="">x</text>'
                  '<foreignObject><p xml:lang=it>hi</p></foreignObject></g></svg>'
                  '<math lang=ja><mi>y</mi><mi xml:lang=zh>z</mi><mi lang=de xml:lang=fr>a</mi></math>')
        for selector, expected in [
            (':lang(en)', [0, 1, 2, 9, 10]), (':lang(it)', []), (':lang(fr)', [3, 12]),
            (':lang(es)', [4, 5, 7, 8]), (':lang(ja)', []), (':lang(de)', []), (':lang(zh)', [11]),
            ('foreignObject:lang(es) > p:lang(es)', [8]), ('mi:lang(zh) + mi:lang(fr)', [12]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)
        self.assertEqual(query('<svg/>', 'body > svg:lang(en)'), [])
        self.assertEqual(query('<html lang=en><svg lang=de xml:lang=""><a/></svg>', ':lang(de), a:lang(en)'), [])

    def test_language(self):
        html = ('<!doctype html><html lang="en-US"><body><main><p></p>'
                '<p lang="FR-ca"><i></i></p><p lang=""><i></i></p>'
                '<p xml:lang=fr></p><p lang=english></p><p lang=en-us-conf></p></main>')
        self.assertEqual(query(html, 'p:lang(en)'), [4, 9, 11])
        self.assertEqual(query(html, 'p:LANG( eN-Us )'), [4, 9, 11])
        self.assertEqual(query(html, 'p:lang(fr):lang(FR-ca) > i:lang(fr)'), [6])
        self.assertEqual(query(html, 'p:lang(en) + p:lang(fr)'), [5])
        self.assertEqual(query(html, 'p:lang(en) i, p:lang(english)'), [10])
        self.assertEqual(query(html, 'p:lang(fr-CA) + p > i:lang(en)'), [])
        for value in ('', 'en-US-', 'en--US', 'en-123456789', ' en ', 'en_uk'):
            self.assertEqual(query(f'<div lang=en><p lang="{value}">', 'p:lang(en)'), [])

    def test_language_pragma(self):
        en = '<meta http-equiv=Content-Language content=en-US>'
        fr = '<meta content=fr http-equiv=content-language>'
        self.assertEqual(query(en + '<body><p>', 'p:lang(en)'), [4])
        self.assertEqual(query(en + fr + '<p>', 'p:lang(fr)'), [5])
        self.assertEqual(query(fr + '<body>' + en + '<p>', 'p:lang(en-us)'), [5])
        self.assertEqual(query(en + '<template>' + fr + '</template><p>', 'p:lang(fr)'), [])
        self.assertEqual(query('<html lang="">' + en + '<p>', 'p:lang(en)'), [])
        self.assertEqual(query(fr + '<meta http-equiv=content-language><p>', 'p:lang(fr)'), [5])

    def test_validation(self):
        html = ('<!doctype html><input required form=f><form id=f><fieldset>'
                '<input type=checkbox required checked><input required readonly>'
                '<select required><option value="">choose<option selected>ok</select>'
                '</fieldset></form>')
        self.assertEqual(query(html, ':invalid'), [3, 4])
        self.assertEqual(query(html, ':valid'), [5, 6, 8])
        self.assertEqual(query(html, 'form:has(:invalid)'), [])
        self.assertEqual(query(html, 'form:invalid > fieldset:valid'), [5])
        self.assertEqual(query('<form><input type=checkbox required readonly>', ':valid'), [3])
        self.assertEqual(query('<input value="&#13;" required>', 'input:invalid'), [3])
        self.assertEqual(query('<select required><option value="">a</select>', ':invalid'), [3])
        self.assertEqual(query('<select required><option>  x  </select>', ':valid'), [3])
        self.assertEqual(query('<select required><option value=x disabled><option value="">b', ':valid'), [3])
        self.assertEqual(query('<input type=unknown required>', ':invalid'), [3])

    def test_radio_validation(self):
        prefix = '<form><fieldset><input type=radio name=x></fieldset>'
        required = '<input type=radio name=x required disabled>'
        self.assertEqual(query(prefix + required, ':invalid'), [3, 4, 5])
        self.assertEqual(query(prefix + required, ':optional:invalid'), [5])
        self.assertEqual(query(prefix + required + '<input type=radio name=x checked disabled>', ':invalid'), [])
        self.assertEqual(query(prefix + required + '<input type=radio name=X checked>', ':invalid'), [3, 4, 5])
        for name in ('', ' name=""'):
            standalone = f'<input type=radio{name} required>'
            self.assertEqual(query(standalone, ':required:valid'), [3])
            self.assertEqual(query(standalone, ':invalid'), [])
        # Reassigning a previously cleared radio to a future form cannot
        # restore its checked state. That form still requires a choice.
        html = ('<input type=radio name=x required form=f checked>'
                '<input type=radio name=x checked><form id=f></form>')
        self.assertEqual(query(html, ':invalid'), [3, 5])
        self.assertEqual(query(html, ':checked:valid'), [4])

    def test_radio_validation_limits(self):
        groups = ''.join(f'<input name=g{i} type=radio>' for i in range(256))
        self.assertEqual(query(groups + '<input name=g255 type=radio required>', ':invalid'), [258, 259])
        refs = ''.join(f'<input form=f{i} name=x type=radio>' for i in range(64))
        self.assertEqual(query(refs + '<input form=f0 name=x type=radio required>', ':invalid'),
                         list(range(3, 68)))
        for source in (groups + '<input type=radio name=overflow>',
                       refs + '<input form=overflow type=radio name=x>'):
            self.assertEqual(query(source, ':checked'), [])
            result = run([ROOT / 'build/chromatic', 'query', '*, :invalid'],
                         input=source.encode(), stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_placeholder_controls(self):
        html = ('<!doctype html><form><input placeholder><input placeholder=x value=" ">'
                '<input placeholder=x value="&#13;&#10;" required><textarea placeholder=x>\n</textarea>'
                '<input type=checkbox checked placeholder=x><input aria-placeholder=x></form>')
        self.assertEqual(query(html, ':placeholder-shown'), [4, 6, 7])
        self.assertEqual(query(html, r':\70 laceholder-shown:invalid'), [6])
        self.assertEqual(query(html, 'input:checked, :placeholder-shown'), [4, 6, 7, 8])
        self.assertEqual(query(html, 'form:has(> textarea:placeholder-shown)'), [3])
        self.assertEqual(query(html, ':is(input + :placeholder-shown)'), [6, 7])
        self.assertEqual(query('<input type=number value=123>', ':placeholder-shown'), [])
        self.assertEqual(query('<input type=url placeholder=x value="&#9;">', ':placeholder-shown'), [3])
        populated = html + '<input type=number value=3 placeholder=x>'
        self.assertEqual(query(populated, '*, :placeholder-shown'), list(range(11)))
        self.assertEqual(query(populated, 'form:has(:placeholder-shown)'), [3])
        self.assertEqual(query(populated, ':is(form > :placeholder-shown)'), [4, 6, 7])

    def test_numeric_placeholder(self):
        from itertools import product
        from math import isfinite
        from re import fullmatch

        # Use host binary64 conversion for an independent overflow oracle.
        # Both browser references also accept a point before an exponent.
        def cleared(text):
            shape = r'-?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?'
            return not fullmatch(shape, text) or text.endswith('.') or not isfinite(float(text))

        variations = product(
            ('', '-', '+', ' '), ('', '0', '00', '1', '2', '001', '999'), ('', '.', '.0', '.2', '..1'),
            ('', 'e', 'E+', 'e-1', 'e309', 'e+308', 'E-400', 'e99999999999999999999999'))
        values = [''.join(parts) for parts in variations]
        midpoint = (1 << 1024) - (1 << 970)
        for n in (midpoint - 1, midpoint, midpoint + 1):
            digits = str(n)
            values.extend((digits, '-' + digits, digits + '.1', '0.' + digits + 'e309',
                           digits + '0e-1', digits[:1] + '.' + digits[1:] + 'E308'))
        self.assertEqual(len(values), 1138)
        for start in range(0, len(values), 64):
            batch = values[start:start + 64]
            html = ''.join(f'<input type=number placeholder=x value="{text}">' for text in batch)
            expected = [i for i, text in enumerate(batch, 3) if cleared(text)]
            self.assertEqual(query(html, ':placeholder-shown'), expected, start)

    def test_unsupported_validation(self):
        for attrs in ('type=email', 'type=url', 'type=date', 'pattern=x', 'type=number'):
            source = '<input required><input ' + attrs + '>'
            for selector in ('*, :valid', 'input:invalid', 'body:has(:invalid)'):
                with self.subTest(attrs=attrs, selector=selector):
                    result = run([ROOT / "build/chromatic", "query", selector], input=source.encode(),
                                 cwd=ROOT, stdout=PIPE, timeout=5)
                    self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_required_controls(self):
        html = ('<!doctype html><form><input required=false disabled><input type=hidden required>'
                '<button></button><input type=" button "><select required></select>'
                '<textarea readonly></textarea><input type=range><input type=COLOR required></form>')
        self.assertEqual(query(html, ':required'), [4, 8])
        self.assertEqual(query(html, r':\6f ptional'), [7, 9])
        self.assertEqual(query(html, 'input:not(:required, :optional)'), [5, 10, 11])
        self.assertEqual(query(html, 'form:has(:required:disabled)'), [3])
        self.assertEqual(query(html, 'button:optional'), [])

    def test_foreign_controls(self):
        source = ('<!doctype html><form><input type=radio name=x checked>'
                  '<svg><input type="checkbox" checked="" disabled=""/><foreignObject>'
                  '<input type=radio name=x checked></foreignObject></svg></form>'
                  '<input type=radio name=x checked>')
        self.assertEqual(query(source, ':checked'), [8, 9])
        self.assertEqual(query(source, ':enabled'), [4, 8, 9])
        self.assertEqual(query(source, ':disabled'), [])
        self.assertEqual(query(source, 'svg input[disabled]:not(:checked)'), [6])
        for markup, selector, expected in [
            ('<div><svg/>', ':checked', []),
            ('<body><math></math>', 'html, :is(:enabled)', [0]),
            ('<div></div><svg/>', ':only-of-type, :enabled', [0, 1, 2, 3, 4]),
            ('<svg/>', 'html, svg:disabled', [0]),
            ('<svg/>', 'body > svg:checked', []),
            ('<input disabled><svg/>', 'input:disabled', [3]),
            ('<p><math></math>', 'p, :not(:checked)', [0, 1, 2, 3, 4]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(markup, selector), expected)

    def test_foreign_links(self):
        source = ('<!doctype html><a href></a><a xlink:href></a><svg><a xlink:href=""/>'
                  '<a href="#dest"/><a/><image href="#dest"/><a foo:href=""/>'
                  '<foreignObject><area href></foreignObject></svg>'
                  '<math href=""><mi href="#x">x</mi><a href="#y">y</a></math>')
        for selector, expected in [
            (':link', [3, 6, 7, 12]), (':any-link', [3, 6, 7, 12]), (':visited', []),
            ('svg a:link:not([href])', [6]), ('svg :is(:any-link) + :link', [7]),
            ('a:link:not([*|href])', []), ('svg > :link', [6, 7]), ('math :link', []),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)
        self.assertEqual(query('<div><svg/>', ':link'), [])
        self.assertEqual(query('<body><math></math>', 'html, :is(:link)'), [0])
        self.assertEqual(query('<svg/>', 'html, svg:any-link'), [0])

    def test_link_state(self):
        source = ('<link href="#frag"><main><a name="target"></a><a href></a>'
                  '<area href="#test" nohref><a href="http://["></a>'
                  '<div href></div><area><a href="#frag"></a></main>')
        self.assertEqual(query(source, '[href]'), [2, 6, 7, 8, 9, 11])
        self.assertEqual(query(source, ':link'), [6, 7, 8, 11])
        self.assertEqual(query(source, ':any-link'), [6, 7, 8, 11])
        self.assertEqual(query(source, ':visited'), [])
        self.assertEqual(query(source, 'a:link + area:any-link'), [7])
        self.assertEqual(query(source, 'main > :LINK, :visited'), [6, 7, 8, 11])

    def test_empty(self):
        source = ('<main><p></p><p> </p><p>\t\n</p><p><!--x--><?pi abc?></p>'
                  '<p><i></i></p><template><i></i></template></main>')
        self.assertEqual(query(source, ':empty'), [1, 4, 7, 9, 10])
        self.assertEqual(query(source, 'p:EMPTY'), [4, 7])
        self.assertEqual(query(source, 'p:empty + p > :only-child:empty'), [9])
        self.assertEqual(query(source, 'template:empty'), [10])
        self.assertEqual(query('<p><!--x-->' + '<!--x-->' * 512 + ' ', 'p:empty'), [])

    def test_structural_queries(self):
        source = ('<!--c--><main>before<i></i>text<b>gap<!--c--><i></i></b>'
                  '<!--c--><template><i></i></template>after</main>')
        self.assertEqual(query(source, ':ROOT:scope:only-child'), [0])
        self.assertEqual(query(source, ':root > :last-child > main:only-child'), [3])
        self.assertEqual(query(source, 'main > i:first-child + b i:only-child'), [6])
        self.assertEqual(query(source, 'main > :first-child, main > :last-child'), [4, 7])
        self.assertEqual(query(source, 'i:only-child'), [6])
        self.assertEqual(query(source, 'template > :first-child'), [])
        self.assertEqual(query(source, ':scope/**/ > head:first-child'), [1])

    def test_checked(self):
        html = ('<input type=CHECKBOX checked=false><input type=text checked>'
                '<input type=radio name=x checked><input type=radio name=x checked disabled>'
                '<input type=radio name=X checked><input type=radio checked>'
                '<input type=radio checked><input type=checkbox>')
        self.assertEqual(query(html, ':CHECKED'), [3, 6, 7, 8, 9])
        self.assertEqual(query(html, '[checked]:not(:checked)'), [4, 5])
        self.assertEqual(query(html, ':checked:disabled + :checked:nth-child(5)'), [7])
        self.assertEqual(query(html, ':not(:checked) ~ input:checked:nth-of-type(4)'), [6])
        html = ('<select disabled><optgroup disabled><option>A</optgroup><option>B</select>'
                '<select><option selected>C<option disabled selected>D</select>'
                '<select multiple><option selected>E<option selected>F</select>')
        self.assertEqual(query(html, ':checked'), [6, 9, 11, 12])
        self.assertEqual(query(html, '[selected]:not(:checked)'), [8])
        self.assertEqual(query(html, 'select:disabled > option:checked'), [6])

    def test_radio_form_owner(self):
        radio = '<input type=radio name=x checked>'
        linked = '<input type=radio name=x checked form=f>'
        form = '<form id=f>'
        self.assertEqual(query(form + '</form>' + linked, ':checked'), [4])
        self.assertEqual(query(form + radio + '</form>' + linked, ':checked'), [5])
        self.assertEqual(query('<b id=f></b>' + form + radio + '</form>' + linked, ':checked'),
                         [5, 6])
        for attrs, expected in [('checked form=""', [6]), ('form="" checked', [4, 6])]:
            html = form + radio + f'<input type=radio name=x {attrs}></form>' + radio
            self.assertEqual(query(html, ':checked'), expected)
        fostered = ('<table><tr><td><input name=x checked type=radio></td></tr>'
                    '<input type=radio name=x checked></table>')
        self.assertEqual(query(fostered, ':checked'), [3])
        # A future form cannot restore checkedness lost before its insertion.
        self.assertEqual(query(linked + radio + form + '</form>', ':checked'), [4])
        self.assertEqual(query(linked + form + '</form>' + radio, ':checked'), [3, 5])

    def test_checked_limits(self):
        groups = ''.join(f'<input type=radio name=g{i} checked>' for i in range(256))
        self.assertEqual(query(groups, ':checked'), list(range(3, 259)))
        self.assertEqual(query(groups + '<input type=radio name=g255 checked>', ':checked'),
                         [*range(3, 258), 259])
        refs = ''.join(f'<input type=radio name=x checked form=f{i}>' for i in range(64))
        self.assertEqual(query(refs, ':checked'), [66])
        self.assertEqual(query(refs + '<input type=radio name=x checked form=f0>', ':checked'),
                         [67])
        for html in (groups + '<input type=radio name=overflow checked>',
                     refs + '<input type=radio name=x checked form=overflow>'):
            self.assertEqual(query(html, 'html'), [0])
            result = run([ROOT / 'build/chromatic', 'query', 'html, :checked'],
                         input=html.encode(), stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_slotted(self):
        html = '<main><slot></slot><p class=x></p></main>'
        for selector in ('::slotted(p)', 'slot::SLOTTED(p.x)', 'main > ::slotted( * )',
                         'slot::slotted([title=")"])', '::slotted(p', '::slotted(.x/**/',
                         '::slotted(:not(.a, .b))'):
            with self.subTest(selector=selector):
                self.assertEqual(query(html, selector), [])
                self.assertEqual(query(html, 'p, ' + selector), [5])
        for selector in ('::slotted', ':slotted(p)', '::slotted()', '::slotted(',
                         '::slotted(.x, p)', '::slotted(> p)', '::slotted(p .x)',
                         '::slotted(p) + p', '::slotted(p).x', ':not(::slotted(p))',
                         '::slotted(p::before)', '::slotted(::slotted(p))', '::slotted(p))'):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', '*, ' + selector],
                             input=html.encode(), cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_pseudo_identifiers(self):
        html = ('<!doctype html><main lang=en><p>one</p><p></p>'
                '<input type=checkbox checked><a href=x></a><slot></slot></main>')
        for selector, expected in [
            (r':\72 oot:\73 cope', [0]),
            (r'main > :\66 irst-child', [4]),
            (r'p:n\74 h-child(2):e\6D pty', [5]),
            (r'p:\00004eOT(:\65 mpty)', [4]),
            (r'p:\6c ang(en):n\6ft(:last-of-type)', [4]),
            (r':\63 hecked:\65nabled', [6]),
            (r':any\2d link:\6e ot(:v\69 sited)', [7]),
            (r'p::be\66 ore, a, slot::\73 lotted(p)', [7]),
            (r'main:\6e ot(:\6e ot(:\6c ang(en)))', [3]),
            (r'p:\6c ast-of-type + input', [6]),
            (':\\72\r\noot > body', [2]),
            (r':\72 oot  p', [4, 5]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(html, selector), expected)

    def test_invalid_pseudo_identifiers(self):
        for selector in (r':\72 ootx', r'::\72 oot', r':\6e ot (p)', r':\6e ot\28 p)',
                         r':n\6f t()', r':\6e ot(::b\65 fore)', r'::\73 lotted(p,div)',
                         r':\73 lotted(p)', r'::\6e ot(p)', r':\65mpty()', r':\0 oot',
                         r':\72 oot\:empty', r'p::a\66 ter + p', ':ro\\\not', ':\\'):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', '*, ' + selector],
                             input=b'<p>', cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_pseudo_elements(self):
        source = '<!doctype html><main><p>text</p><b></b></main>'
        for prefix in (':', '::'):
            for name in ('before', 'AFTER', 'First-Line', 'first-letter'):
                selector = 'main > p' + prefix + name + '/**/'
                self.assertEqual(query(source, selector), [])
                self.assertEqual(query(source, f'{selector}, b, ::before, p'), [4, 5])

    def test_child_positions(self):
        html = '<!doctype html><main>' + 'text<!--gap-->'.join(
            f'<{t}></{t}>' for t in ('i', 'b', 'i', 'i', 'b', 'i', 'i')) + '</main>'
        for formula, positions in [
            ('2n - 1', [1, 3, 5, 7]), ('even', [2, 4, 6]), (' ODD ', [1, 3, 5, 7]),
            ('+N', list(range(1, 8))), ('-n+3', [1, 2, 3]), ('-2n + 6', [2, 4, 6]),
            ('3n-5', [1, 4, 7]), ('0n+3', [3]), ('-0n + 4', [4]), ('0002N', [2, 4, 6]),
            ('+003', [3]), ('-5', []), ('0', []), ('-n-2', []), ('-n', []),
            ('2147483647n-2147483646', [1]), ('-2147483647n + 5', [5]),
            ('2n/**/+/**/3', [3, 5, 7]), ('n- 2', list(range(1, 8))),
        ]:
            with self.subTest(formula=formula):
                self.assertEqual(query(html, f'main > :nth-child({formula})'),
                                 [3 + pos for pos in positions])
                self.assertEqual(query(html, f'main > :nth-last-child({formula})'),
                                 [11 - pos for pos in reversed(positions)])
        self.assertEqual(query(html, ':root:nth-child(1):nth-last-child(1)'), [0])
        self.assertEqual(query(html, 'i:nth-child(3):nth-last-child(5) + i'), [7])
        self.assertEqual(query(html, 'main > :nth-child(2n):first-of-type'), [5])
        self.assertEqual(query('<main>' + '<b></b>' * 4097, 'b:nth-last-child(4097)'), [4])

    def test_invalid_child_positions(self):
        for formula in ('', '2 n', '+ 1', '- n', '2/**/n', '++n', 'n + +1', 'n 1',
                        'n--2', 'n-', 'n+1.0', 'n+1 2', 'even+1', 'oddly', 'n, 2',
                        '2n + (1)', '2n of i', '2147483648', 'n+2147483648',
                        '999999999999999999999999999999999999999n'):
            with self.subTest(formula=formula):
                selector = f'*, b:nth-child({formula})'
                result = run([ROOT / "build/chromatic", "query", selector], input=b'<b>',
                             cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_typed_siblings(self):
        html = ('<!doctype html><main><I></i>gap<!--c--><b></b><i class=x></i>'
                '<em><i></i></em><x-É></x-É><x-é></x-é></main>')
        self.assertEqual(query(html, ':root:only-of-type'), [0])
        self.assertEqual(query(html, 'main > i:FIRST-of-Type'), [4])
        self.assertEqual(query(html, 'i:last-of-type'), [6, 8])
        self.assertEqual(query(html, 'i:only-of-type'), [8])
        self.assertEqual(query(html, '.x:first-of-type'), [])
        self.assertEqual(query(html, 'main > :only-of-type'), [5, 7, 9, 10])
        self.assertEqual(query(html, 'i:first-of-type ~ i:last-of-type + em:only-of-type'), [7])
        self.assertEqual(query('<div><template><p></p></template><p>', 'p:only-of-type'), [5])
        self.assertEqual(query('<p></p>' + '<b></b>' * 512 + '<P>', 'p:last-of-type'), [516])

    def test_type_positions(self):
        html = '<main><i></i><b></b><i class=x></i><i></i>text<b></b><i></i></main>'
        self.assertEqual(query(html, 'main > :nth-of-type(2)'), [6, 8])
        self.assertEqual(query(html, 'main > :nth-last-of-type(2)'), [5, 7])
        self.assertEqual(query(html, 'i.x:nth-of-type(2):nth-child(3)'), [6])
        self.assertEqual(query(html, 'i.x:nth-of-type(1)'), [])
        self.assertEqual(query(html, 'i:nth-of-type(-n+3):nth-last-of-type(odd)'), [6])
        self.assertEqual(query(html, 'i:nth-of-type(2n) + i:nth-last-of-type(2)'), [7])
        self.assertEqual(query(html, ':root:nth-of-type(1):nth-last-of-type(1)'), [0])
        self.assertEqual(query('<main>' + '<b></b>' * 4097, 'b:nth-last-of-type(4097)'), [4])

    def test_type_groups_in_tree_order(self):
        # Cross binary merge boundaries, with shared prefixes and interleaved
        # children. The DOM can allocate siblings out of tree order.
        for count in (1, 2, 3, 7, 8, 9, 255, 256, 257, 4095, 4096, 4097):
            tags = [f'x-shared-{(n * 73) % 263}' for n in range(count)]
            html = '<main>' + '<!--gap-->'.join(f'<{tag}><i></i></{tag}>' for tag in tags) + '</main>'
            first, last = {}, {}
            for n, tag in enumerate(tags):
                first.setdefault(tag, 4 + 2 * n)
                last[tag] = 4 + 2 * n
            with self.subTest(count=count):
                self.assertEqual(query(html, 'main > :first-of-type'), sorted(first.values()))
                self.assertEqual(query(html, 'main > :last-of-type'), sorted(last.values()))
                self.assertEqual(query(html, 'main > :only-of-type'),
                                 sorted(pos for tag, pos in first.items() if last[tag] == pos))
                self.assertEqual(query(html, 'main > :nth-of-type(3)'),
                                 [4 + 2 * n for n in range(526, min(count, 789))])
                self.assertEqual(query(html, 'main > :nth-last-of-type(2)'),
                                 [4 + 2 * n for n in range(max(0, count - 526), count - 263)])
                self.assertEqual(query(html, 'main > :last-of-type > i:only-of-type'),
                                 sorted(pos + 1 for pos in last.values()))
        fostered = '<table><div></div><tr><td><div></div></table><div>'
        self.assertEqual(query(fostered, 'body > div:first-of-type + table:only-of-type'), [4])
        self.assertEqual(query(fostered, 'body > div:last-of-type'), [9])

    def test_utf8_identifiers(self):
        source = ('<div id=Ω class="Éco -猫" DATA-中文=中文></div>'
                  '<p class="éco 🚀"></p><span class="e&#769;co">')
        self.assertEqual(query(source, 'body > #Ω.Éco.-猫[DATA-中文=中文]'), [3])
        self.assertEqual(query(source, '#ω'), [])
        self.assertEqual(query(source, '.éco'), [4])
        self.assertEqual(query(source, '.🚀 + .e\u0301co'), [5])
        self.assertEqual(query(source, '[class~=ÉCO i]'), [3])
        for selector in (b'*, #\x80', b'.\xc3', b'[x=\xed\xa0\x80]'):
            result = run([ROOT / "build/chromatic", "query", selector], input=source.encode(),
                         cwd=ROOT, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_attribute_presence(self):
        source = '<a HREF data-a class=x>1</a><a href="">2</a><a>3</a>'
        self.assertEqual(query(source, "a[ HreF ]"), [3, 4])
        self.assertEqual(query(source, "[data-a].x[href]"), [3])
        self.assertEqual(query(source, "[missing]"), [])
        self.assertEqual(query("<p>", "*, [hidden]"), [0, 1, 2, 3])

    def test_attribute_at_eof(self):
        source = '<!doctype html><main><p data-v="abc"></p><p></p></main>'
        for suffix in ('[data-v', '[data-v   ', '[data-v/**/', '[data-v=abc',
                       '[data-v="abc"', '[data-v="ABC" i', '[data-v~=abc',
                       '[data-v|=abc', '[data-v^=a', '[data-v$=c', '[data-v*=b',
                       r'[data-v="a\62 c"'):
            with self.subTest(suffix=suffix):
                self.assertEqual(query(source, f'main > p{suffix}'), [4])
        self.assertEqual(query(source, 'p[data-v="ABC"'), [])
        self.assertEqual(query(source, 'main, [missing'), [3])
        for selector in ('[', '[data-v=', '[data-v~', '[data-v^=', '[data-v, p',
                         '[data-v=abc, p', '[data-v=abc i x', ':not([data-v)'):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', '*, ' + selector],
                             input=source.encode(), cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_attribute_equality(self):
        source = '<div id=X class=Y title="A] ,>~+/* B" data-name="café"></div><p title="">'
        self.assertEqual(query(source, "body > div[title='A] ,>~+/* B']"), [3])
        self.assertEqual(query(source, "div[data-name='CAFé' i]"), [3])
        self.assertEqual(query(source, "[data-name='CAFÉ' i]"), [])
        self.assertEqual(query(source, '[title=""]'), [4])
        self.assertEqual(query(source, '[class=y], [id=x], [missing=""]'), [])
        self.assertEqual(query(source, 'div[id /**/ =x i]'), [3])
        self.assertEqual(query('<p>', '*, [hidden=yes]'), [0, 1, 2, 3])
        for selector in ('*, [x=]', '[id="x" ii]', '[id=0]', '[x="line\nbreak"]',
                         '[title="unterminated]', r'[data-name="caf\"]'):
            with self.subTest(selector=selector):
                result = run([ROOT / 'build/chromatic', 'query', selector], input=source.encode(),
                             cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))

    def test_escaped_names(self):
        html = ('<!doctype html><div id="10" class="x:y a+b a,b x[1]"><i class="a.b"></i></div>'
                '<p id="a b" class="�"><b></b></p><p id="a>b" class="🚀">')
        for selector, expected in [
            (r'#\31 0', [3]), (r'.x\:y', [3]), (r'.a\+b, #a\>b', [3, 7]),
            (r'.a\,b > .a\.b', [4]), (r'.x\[1\] + p', [5]), (r'#a\ b', [5]),
            (r'#a\20 b > b', [6]), (r'.\0  b', [6]), (r'.\0 b', []),
            (r'd\69 v > \69', [4]), (r'.\1F680', [7]), ('.\\', [5]),
            (r'\.x', []), (r'#\0000310', [3]), (r'.\🚀', [7]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(html, selector), expected)
        for newline in ('\r\n', '\r', '\n', '\f'):
            self.assertEqual(query(html, '#\\31' + newline + '0'), [3])
            result = run([ROOT / 'build/chromatic', 'query', '*, #a\\' + newline + 'b'],
                         cwd=ROOT, input=html.encode(), stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, b''))
        # A terminal escape can add two bytes to a type name.
        longest = 'x' + r'\0' * 511 + '\\'
        self.assertEqual(len(longest), 1024)
        self.assertEqual(query('<x' + '�' * 512 + '>', longest), [3])

    def test_attribute_identifiers(self):
        html = ('<!doctype html><div data:key="1 a" x]y="a,b" a|b="x=y" type=ABC></div>'
                '<p 1st="a]b" title="🚀" a+b="}"></p><i data-x="�"><b data-x=abc>')
        for selector, expected in [
            (r'[data\:key]', [3]), (r'[DATA\3a key=\31 \ a]', [3]),
            (r'[x\]y=a\,b]', [3]), (r'[a\|b=x\=y]', [3]), (r'[\74 ype=a\62 c]', [3]),
            (r'[*|x\]y$=\,b] + p', [4]), (r'[|a\+b=\}]', [4]),
            (r'[\31 st=a\]b]', [4]), (r'[title=\1f680]', [4]),
            (r'[data-x=\0]', [5]), (r'[data-x=\D800]', [5]),
            (r'[data-x=a\62 c]', [6]), (r'[data-x=a\62c]', []),
            (r'[data-x=a\62 c', [6]), (r'[data-x=a\62 c i]', [6]),
            ('[data-x=\\', [5]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(html, selector), expected)
        invalid = [r'data-x=a\62  c']
        for newline in ('\n', '\r', '\r\n', '\f'):
            invalid.extend(['x\\' + newline + 'y', 'x=y\\' + newline + 'z'])
        for text in invalid:
            with self.subTest(invalid=text):
                result = run([ROOT / 'build/chromatic', 'query', '*, [' + text + ']'],
                             input=html.encode(), cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b''))
        # A long name and a value may both need decoded storage at once.
        selector = '[' + r'\0' * 255 + '=' + r'\0' * 255 + ']'
        self.assertEqual(query('<p ' + '�' * 255 + '=' + '�' * 255 + '>', selector), [3])

    def test_attribute_escapes(self):
        source = ('<p title="a&quot;] ,+b" data-v="café"></p><p title="🚀" data-v="ab"></p>'
                  '<p title="�" data-v="&#92;"></p><p title="a b">')
        for selector, expected in [
            (r'[title="a\"] ,+b"]', [3]),
            (r'[data-v="caf\e9"]', [3]),
            (r'[data-v$="\0000E9"] + p', [4]),
            (r'[title="\1f680"]', [4]),
            (r'[title="\0"]', [5]),
            (r'[title="\dfff"]', [5]),
            (r'[title="\110000"]', [5]),
            (r'[data-v="\\"]', [5]),
            (r'[title="\61  b"]', [6]),
            (r'[data-v="\000061b"]', [4]),
            (r'[data-v="\61b"]', []),
            (r'[data-v^="\cA"]', []),
            (r'[title="\🚀"]', [4]),
        ]:
            with self.subTest(selector=selector):
                self.assertEqual(query(source, selector), expected)
        for newline in ('\r\n', '\r', '\n', '\f'):
            self.assertEqual(query(source, '[data-v="a\\' + newline + 'b"]'), [4])
            self.assertEqual(query(source, '[data-v="\\61' + newline + 'b"]'), [4])

        # A maximum-length CLI selector can expand each two-byte escape.
        selector = '[x="' + r'\0' * 509 + '"]'
        self.assertEqual(len(selector), 1024)
        self.assertEqual(query('<p x="' + '�' * 509 + '">', selector), [3])

    def test_attribute_operators(self):
        source = ('<div class="ABC&#12;xyz" data-key="ab-cd"></div>'
                  '<p data-key="ab"></p><p data-key="-ab"></p><p data-key=""><p>')
        self.assertEqual(query(source, 'body > [class~=abc i][class~=xyz]'), [3])
        self.assertEqual(query(source, '[data-key|=ab]'), [3, 4])
        self.assertEqual(query(source, '[data-key|=""]'), [5, 6])
        self.assertEqual(query(source, '[data-key^=ab][data-key$=CD i]'), [3])
        self.assertEqual(query(source, '[data-key*="b-"]'), [3])
        self.assertEqual(query(source, '[data-key*="ab"]'), [3, 4, 5])
        for op in ('~=', '^=', '$=', '*='):
            self.assertEqual(query(source, f'[data-key{op}""]'), [])

    def test_relative_limits(self):
        # The last index bit belongs to the only matching selector.
        selectors = [':has(z)'] * 63 + ['body:has(p)']
        self.assertEqual(query('<p>', ','.join(selectors)), [2])
        self.assertEqual(query('<p>', 'body:has(' + ', '.join(['z'] * 63 + ['p']) + ')'), [2])
        self.assertEqual(query('<main>' + '<div>' * 64,
                               'main:has(' + '> div' * 64 + ')'), [3])
        self.assertEqual(query('<p><i></i></p><div></div>', 'body:has(> p + div), p:has(> i, + div)'), [2, 3])
        self.assertEqual(query('<p><div>', 'body:has(p):has(div)'), [2])
        self.assertEqual(query('<p>', 'body:has(p):has(div)'), [])
        self.assertEqual(query('<p>', 'body' + ':has(p)' * 64), [2])
        self.assertEqual(query('<p>', 'body' + ':has(p)' * 63 + ':has(i)'), [])
        self.assertEqual(query('<p>', 'body:has(i)' + ':has(p)' * 63), [])
        self.assertEqual(query('<p>', ':has(i), body:has(i, p):has(p, i)'), [2])
        for invalid in [':has()', ':has(> )', ':has(::after)', ':has(:has(i))',
                        ':has(div:unknown)', ':has(p, )', ':has(, p)', ':has(p,,i)', ':has(div > )',
                        ':has(> > i)', ':has(div + ~ p)', ':has(p, i::before)', ':has(p, :has(i))',
                        ':has(p, :unknown)', ':has(p) >', ':has(' + ' '.join(['i'] * 65) + ')',
                        ':has(p)' * 65, ':has(p):has(:has(div))', ':has(p))', ':has(+ i', ','.join(selectors + [':has(i)'])]:
            with self.subTest(selector=invalid):
                result = run([ROOT / "build/chromatic", "query", "*, " + invalid], input=b"<p>",
                             cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_query_rejection_is_atomic(self):
        for args, html, code in [
            ([], b"", 64), (["*", "extra"], b"", 64), (["x" * 1025], b"", 64),
            ([""], b"", 65), (["*, [hidden==yes]"], b"<p>", 65),
            (["*, [x~ =y]"], b"<p>", 65), (["[x^=]"], b"<p>", 65),
            ([":scope, :only-child()"], b"<p>", 65), ([":first-child-x"], b"<p>", 65),
            (["*, :first-of-type()"], b"<p>", 65), ([":only-of-type-x"], b"<p>", 65),
            ([": :last-child"], b"<p>", 65), ([":root, ::root"], b"<p>", 65),
            (["*, p::after.x"], b"<p>", 65), (["*, p:after::before"], b"<p>", 65),
            (["*, p::after i"], b"<p>", 65), (["*, ::before/**/>p"], b"<p>", 65),
            (["*, ::before()"], b"<p>", 65), (["*, :::before"], b"<p>", 65),
            (["*, ::after-x"], b"<p>", 65), (["*, ::first-child"], b"<p>", 65),
            (["*, :lang()"], b"<p>", 65), (["*, :lang(en,fr)"], b"<p>", 65),
            (["*, :lang(en-)"], b"<p>", 65), (["*, :lang(*)"], b"<p>", 65),
            (["div || span"], b"<div><span>", 65), ([":checked()"], b"<div><svg/>", 65),
            (["html, :is(:enabled())"], b"<body><math></math>", 65),
            ([":only-of-type, :enabled()"], b"<div></div><svg/>", 65),
            (["*, input:required()"], b"<input required>", 65),
            (["*, :optional(x)"], b"<textarea>", 65),
            (["html, svg:disabled()"], b"<svg/>", 65),
            (["body > svg:checked()"], b"<svg/>", 65),
            (["input:disabled()"], b"<input disabled><svg/>", 65),
            (["p, :not(:checked())"], b"<p><math></math>", 65),
        ]:
            with self.subTest(args=args):
                result = run([ROOT / "build/chromatic", "query", *args], input=html,
                             cwd=ROOT, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (code, b""))


if __name__ == "__main__":
    unittest.main()
