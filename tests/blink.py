"""Compare HTML token data and document trees with observations from pinned Blink."""
from html.entities import html5
from itertools import product
import json
from subprocess import PIPE, run
import unittest

from html5lib import ROOT
from tokens import tokenize
from trees import chromium, tree
from corpus import UPSTREAM, wpt_file


class BlinkComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run(["omega", "build", "build.omg"], cwd=ROOT, input=b"", timeout=90, check=True)

    def capture(self, encoded):
        pin = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["chromium"]
        result = run(["node", "tools/reference/chromium.mjs"], cwd=ROOT, input=encoded,
                     stdout=PIPE, timeout=30, check=True)
        reference = json.loads(result.stdout)
        self.assertEqual(reference["revision"], "@" + pin["commit"])
        self.assertEqual(reference["backend"], "chromium")
        self.assertEqual(reference["version"].split("/")[1], pin["version"])
        return reference

    def test_literal_text_states(self):
        payload = "雪\r\n<strong>&amp; x]]y"
        for mode, markup, data in (
            ("plaintext", "<body><plaintext>" + payload, payload),
            ("cdata", "<body><svg><![CDATA[" + payload + "]]></svg>", payload + "]]>"),
        ):
            with self.subTest(mode=mode):
                expected = self.capture(markup.encode())["bodyText"]
                self.assertEqual(expected, payload.replace("\r\n", "\n"))
                self.assertEqual(tokenize(data.encode(), initial=mode),
                                 ([["Character", expected]], []))

    def test_script_data(self):
        # The reference backend disables script execution. The MIME type
        # also marks this script as an inert data block.
        payload = "<!--<ScRiPt >雪&amp;</script>--></scriptX>"
        tail = payload + "</sCrIpT><span>&amp;</span>"
        fixture = '<body><script type="application/json">' + tail
        body = self.capture(fixture.encode())["bodyText"]
        self.assertEqual(body, payload + "&")
        tokens, errors = tokenize(tail.encode(), initial="script", last_tag="script")
        self.assertEqual(errors, [])
        self.assertEqual(tokens[1], ["EndTag", "script"])
        self.assertEqual("".join(t[1] for t in tokens if t[0] == "Character"), body)

    def test_text_elements(self):
        for mode, tag, value in (("rcdata", "textarea", "&©"), ("rawtext", "style", "&amp;&copy;")):
            with self.subTest(mode=mode):
                text = "雪&amp;&copy;<b></" + tag.upper() + "X>"
                tail = text + "</" + tag.upper() + "><i>done</i>"
                body = self.capture(("<body><" + tag + ">" + tail).encode())["bodyText"]
                self.assertEqual(body, "雪" + value + "<b></" + tag.upper() + "X>done")
                tokens, errors = tokenize(tail.encode(), initial=mode, last_tag=tag)
                self.assertEqual(errors, [])
                self.assertEqual(tokens[1], ["EndTag", tag])
                self.assertEqual("".join(t[1] for t in tokens if t[0] == "Character"), body)

    def test_comments(self):
        # No '>' inside the generated payloads. Each fixture closes independently.
        payloads = ["".join(chars) for chars in product("-<!x", repeat=5)]
        source = "".join(f"<!--{data}-->" for data in payloads)
        source += "<!--雪\r\n\0--!><!DOC><!misc></1><!--unfinished"
        encoded = source.encode()
        reference = self.capture(encoded)
        self.assertEqual(len(reference["comments"]), len(payloads) + 5)
        actual, _ = tokenize(encoded)
        self.assertEqual(len(actual), len(reference["comments"]))
        for index, (token, expected) in enumerate(zip(actual, reference["comments"])):
            with self.subTest(index=index):
                self.assertEqual(token, ["Comment", expected])


    def test_numeric_references(self):
        # A visible sentinel avoids document-start whitespace handling.
        points = [0, 9, 10, 12, 13, 32, 38, 60, *range(127, 160),
                  0xD800, 0xFDD0, 0xFFFF, 0x1F30D, 0x10FFFF, 0x110000]
        source = "text:" + "".join(f"&#{n};&#x{n:X};" for n in points)
        encoded = (source + "&&#65!&#x;&#X1f600&").encode()
        reference = self.capture(encoded)
        self.assertTrue(reference["bodyText"].startswith("text:"))
        self.assertEqual(tokenize(encoded)[0], [["Character", reference["bodyText"]]])

    def test_named_references(self):
        # Python supplies spellings only. Blink provides the expected values.
        self.assertEqual(len(html5), 2231)
        source = "text:" + "|".join("&" + name for name in sorted(html5))
        encoded = (source + "|&notindot;&notinva;&notit;&copy=1&bogus;&amp;lt;&notin").encode()
        reference = self.capture(encoded)
        self.assertTrue(reference["bodyText"].startswith("text:"))
        self.assertEqual(tokenize(encoded)[0], [["Character", reference["bodyText"]]])

    def test_attributes(self):
        # Compare simple HTML elements without relying on tag insertion rules.
        source = (
            "<div ID='a' id='ignored' checked data-v='雪&amp;&#x1F30D;' data-q=foo/>"
            "<span x='&notit; &not= &not; &not!' y=&copycat z='&NotEqualTilde;'></span>"
            "<input disabled value=\"a\r\nb\" title=&#65;>"
            "</div>"
        ).encode()
        elements = self.capture(source)["elements"]
        expected = [element for element in elements if element["name"] in ("div", "span", "input")]
        self.assertEqual(len(expected), 3)
        tokens, errors = tokenize(source)
        self.assertEqual(errors, ["duplicate-attribute", "missing-semicolon-after-character-reference"])
        actual = [{"name": t[1], "attributes": [[k, v] for k, v in t[2].items()]}
                  for t in tokens if t[0] == "StartTag"]
        self.assertEqual(actual, expected)

    def test_doctype(self):
        source = """<!DocType HtMl PuBLiC 'Case & 雪' "a\r\nb">""".encode()
        reference = self.capture(source)
        actual, errors = tokenize(source)
        self.assertFalse(errors)
        self.assertEqual(len(actual), 1)
        kind, name, public, system, correct = actual[0]
        self.assertEqual((kind, correct), ("DOCTYPE", True))
        self.assertEqual(reference["doctype"], {
            "name": name, "publicId": public, "systemId": system,
        })

    def test_instructions(self):
        source = "<?pi><?Pi foo??><?_9-Z\r\n\t雪?&<z?><?xml?><?XML-stylesheet?><?x:y><?1?><?unfinished".encode()
        reference = self.capture(source)
        self.assertEqual(len(reference["instructions"]), 3)
        self.assertEqual(len(reference["comments"]), 4)
        expected = [["ProcessingInstruction", item["target"], item["data"]]
                    for item in reference["instructions"]]
        expected.extend(["Comment", data] for data in reference["comments"])
        self.assertEqual(tokenize(source)[0], expected)

    def test_frameset_modes(self):
        inputs = [
            '<!doctype html><title>T</title><frameset cols="*,*"><frame name=left /><frameset><frame name=top></frameset><frame name=right>',
            '<frameset>x \t<div>y\n&#13;\x0c</div><!--inside--><body><frame/>z',
            '<frameset><noframes><p>&amp;</p></NoFrames><frame></frameset><noframes>x&amp;</noframes>',
            '<frameset></frameset> a<frame><!--one--></html>b\t<!--two--><noframes>tail</noframes><frameset>',
            '<frameset></html><frameset/></frame></frameset><frame></frameset></frameset><frame>',
            '<body><frameset><frame></frameset>ok',
            'A<frameset><frame></frameset>B',
            '<frame name=bad><p>after',
            '<input type=text><frameset><frame>',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_body_replacement(self):
        prefixes = [
            '<p><!--gone--><input type=HiDdEn>',
            '<div><b> \n&amp;',
            '<div><b> \n&#13;',
            "<input id=x type='H&#73;DDEN' class=y>",
            '<input type=hidden type=text>',
            '<input type=text type=hidden>',
            "<input type=' hidden'>",
            '<input>',
            '<p></body><!--between-->',
            ' <p><script>content</script>',
            '<p><style>z</style>',
            '<p><title>Title</title>',
            '<p><textarea></textarea>',
            '<p><b></b>',
            '<pre></pre>',
            '<li>',
            '<div><button>',
            '<hr>',
            '<br>',
            '</br>',
            '<p><table></table>',
            '<select>',
            '<body>',
            'A',
            '<img>',
            '<div><span>&Tab;',
        ]
        inputs = [prefix + "<frameset><frame>" for prefix in prefixes]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_element_scope(self):
        inputs = [
            '<span><button>A</span>B',
            '<cite>x<div>y</cite>z',
            '<span><dialog>x</span>y',
            '<span><section>A</span>B',
            '<span><custom>A</span>B',
            '<span><p>A</span>B',
            '<div><section>A</div>B',
            '<h2><div>A</h4>B',
            '<ul><li>A<div>B<li>C',
            '<ul><li>A<section>B<li>C',
            '<dl><dt>A<dd>B<dt>C',
            '<dl><dt>A<div>B<dd>C',
            '<dl><dd>A<section>B<dt>C',
            '<ol><li>A<ul><li>B</li></li>C',
            '<li>A<address>B<li>C',
            '<p><button>A</p>B',
            '<table><td>A</body><!--hello-->B',
            '<div><object>A</div>B',
            '<select><span>A</select>B',
            '<p><span>a</p>b',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_implied_end_tags(self):
        inputs = [
            '<select><option>a<option>b',
            '<select><optgroup><option>one<option>two<optgroup><option>three',
            '<select><option>A<input value=x>B',
            '<select><option>a<select>after',
            '<select><optgroup><option>A<hr><option>B',
            '<select><option><span>A<option>B',
            '<select><option>A<textarea>B</textarea>',
            '<select><p>one<option>two',
            '<optgroup><option>A<optgroup>B',
            '<option>one<option>two',
            '<option><hr>',
            '<input id=x>',
            '<ruby>A<rt>one<rp>(<rt>two<rp>)',
            '<ruby><rb>A<rb>B<rtc><rt>a<rt>b',
            '<ruby><rtc><rt>x<rb>B',
            '<ruby><rt><span>x<rp>y',
            '<rt>x<rt>y',
            '<ruby><p>one<rt>two',
            '<select><optgroup><p>A<hr>B',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_image_alias(self):
        inputs = ["<image>", "<p><image alt='A &amp; B'>after", "<IMAGE a=1 A=2 hidden />x",
                  "<image data-x='雪'></image><img>", "<image><image><span>body"]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_form_pointer(self):
        inputs = [
            '<form id=a><div>one</form>two</div>after',
            '<form><p>A</form>B',
            '<form><div><p>x</form>y</div>Z',
            '<form><form id=inner><input></form><form id=next>',
            '<form><p>a<form>b',
            '<form><div></form><form id=b>x</form>tail',
            '<div><form></div><form id=ignored>x</form><form id=accepted>',
            '<form><table><td></form></table><form>after',
            '<table><form id=first><tr><td>cell</td></tr></form></table><form id=second>',
            '<table><tr><form><td>a</td><td>b</td></table>',
            '<table><td><form><div>1</form>2',
            '<table><colgroup><form><td>a',
            '<form><fieldset><input></form>tail',
            '<form><object></form></object><form id=new>',
            '<p>before<form>after',
            '<form><span>one</form>two</span>three',
            '<form><div><span>one</form>two</span>three</div>end',
            '</form>text',
            '<form><dl><dt>1</form>2',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_table_foster_parenting(self):
        inputs = [
            '<table> a&amp;b <tr> z<td>cell</td>tail</table>after',
            '<table> <tr> \n<td>x</td></tr> \t</table>',
            'before<table> \nX<tr><td>1</td></tr>Y</table>after',
            '<table>A<!--inside--> B</table>',
            '<table> \n<!--inside-->B</table>',
            '<table>\x00X\x00',
            '<table>\n&#13;\t',
            '<table>&Tab;&amp;  ',
            '<table>mixed<unfinished',
            '<table><div id=d>foo<span>bar</span>baz</div><b>hello</b></table>',
            '<table><tr><br><td>here</td></tr></table>',
            '<table><input type=hidden><input type=text></table>',
            '<table><input id=xyz type=HiDDeN><style>text</style><script>x</script></table>',
            '<table><colgroup>  text<col>',
            '<table><image alt=example></table>',
            '<table><tr><td>o<table>i<tr><td>j</table>k</table>',
            '<table>A<td>B</td>C<td>D</td>E',
            '<table><hr>abc</table>',
            '<table><br></br></p></table>',
            '<table>  <!doctype html>x</table>',
            '<table>  <?pi x?>y</table>',
            '<table><td> a <div> z </div> b </table>',
            '<table><tr><td>A</td> B</tr> C</table>',
            '<table>before<caption>cap</caption>after',
            '<table><colgroup><div>foo</div></table>',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_formatting_reconstruction(self):
        inputs = [
            '<p><b>A</p>B',
            "<p><em title='A&amp;B'>a<p>b",
            '<p><i>x</p><!--c--> y',
            '<s><u>1</s>2</u>3',
            '<p><b id=x><i data-z=2>x</p>y</b>z',
            '<p><b><b><b><b><b>1</p>2',
            '<p><b x=1 y=2><b y=2 x=1><b x=1 y=2><b y=2 x=1>1</p>2',
            '<p><b id=a><b id=b><b id=c><b id=d>1</p>2',
            '<p><b><span>A</p><br>B',
            '<p><b>A</p><div>B</div>C',
            '<a href=x>one<a href=y>two',
            '<nobr>one<nobr>two',
            '<button><b>X</button>Y',
            '<object><b>X</object>Y',
            '<marquee><b>X</marquee>Y',
            '<table><td><b>X<td>Y</table>Z',
            '<table><caption><i>A<tr><td>B</table>C',
            '<table><i>one<tr><td>cell</td></tr>two</table>three',
            '<p><b>A</p><input><img>B',
            '<p><b>a</p><select><option>b</select>c',
            '<p><b>1</p><textarea>2</textarea>3',
            '<p><b>1</p><hr>2',
            '<p><b>1</p></b>2',
            '<b><i>1</b>2</i>3',
            '<a><b>1<a>2',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_adoption_agency(self):
        inputs = [
            f"<{fmt} class=one>A{inside}B<{block}>C</{fmt}>D</{block}>E"
            for fmt, inside, block in product(
                ("b", "a", "i"), ("", "<em id=x>", "<span>", "<u><i><em>"), ("div", "button", "p")
            )
        ]
        inputs.extend([
            '<a href=a>a<table><a href=b>b</table>x',
            '<b><p>A</b>B</p>C',
            '<b>1<i>2<div>3</b>4</i>5',
            '<a href=x><p>one<a href=y>two</a>three',
            '<nobr><p>X<nobr>Y',
            '<table><b>1<p>2</b>3</p><tr><td>4</table>',
            '<b>1<u>2<s>3<i>4<strong>5<div>6</b>7</div>8',
            '<b><div><div><div><div><div><div><div><div><div><div>text</b>after',
            '<a><div><p>foo<a>bar',
            '<b><table><tr><td>A</b>B</table>C',
            '<b><div><br><div><i>abc</b>def</i></div>tail',
            '<b><div><!--one-->a<span>b</span>c</b>d',
            '<p><a><b><i>1<div><em>2</a>3</b>4</i>5',
        ])
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_qualified_attributes(self):
        names = ('xlink:actuate xlink:arcrole xlink:href xlink:role xlink:show xlink:title '
                 'xlink:type xml:lang xml:space xmlns xmlns:xlink href lang xml:base '
                 'xlink:other xml:other xmlns:other xml xlink xml! xlink! xmlns!').split()
        attrs = ' '.join(f'{key.upper()}="{i}"' for i, key in enumerate(reversed(names)))
        inputs = [
            f'<{tag} {attrs} xlink:href=duplicate>' for tag in ('svg', 'math', 'div')
        ] + [
            f'<svg><foreignObject><span {attrs}></span><svg {attrs}></svg></foreignObject>',
            f'<math><mi><span {attrs}></span><mglyph {attrs}/></mi>',
            {'context': 'svg path', 'html': f'<g {attrs}/>'},
            {'context': 'math mi', 'html': f'<mglyph {attrs}/>'},
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_foreign_content(self):
        inputs = [
            "<svg><image></image></svg><image>",
            '<svg><g /><path d="a"/><lineargradient gradientunits="1"><desc><i>ok</i></desc></lineargradient></svg>after',
            '<math definitionurl="X"><ms>x<mglyph/><malignmark/><img><svg/></ms><mrow><b>',
            "<math><annotation-xml><svg><circle/></svg></annotation-xml></math>",
            "<svg><a><input><tr><td></a></svg>",
            "<svg><title>Title<b>bold</b></title><script>var f = 1</script>",
            "<svg><font face><image>", "<svg><font><image>", "<svg><font COLOR=red>hi",
            "<math><font size=1>", "<svg><foreignobject><image></foreignObject><image/>",
            "<html><![CDATA[<x>]]><svg><![CDATA[<g> &amp;\0]]>tail",
            "<svg><script><![CDATA[x</script>]]></script><path/>",
            "<table><svg>abc<g/></svg>xyz<tr><td>after", "<div><svg><g></div>X",
            "<p><svg><desc><p>text</p></desc></svg>text",
            "<svg><title><svg><desc><math><mn><b>x", "<svg><title><!--1--></title>2</svg><p>foo",
            "<svg><g></p>tail", "<svg><g></br>tail", "<math><mi><mglyph><mglyph></mi><mo>+<div>",
            "<svg><a><a>foo</a></a>", '<svg><a href="1"><path/><text>Hello</text></a><use/>',
            "<svg><svg/></svg><math/><p/>ok", "<math><svg/><math/><mtext><svg/></mtext></math>",
            "<svg><path><math/><foreignObject><math/></foreignObject></path></svg>",
        ]
        inputs.extend("<svg><![CDATA[" + item for item in (
            "a]", "b]]", "c]]]]", "d]]a]b>e", "a]]]]>b", "e]]>f", "", "]]>", "\0x\0y]"
        ))
        inputs.extend(f"<math><annotation-xml encoding='{enc}'><custom></custom></annotation-xml>"
                      for enc in ("text/html", "application/XHTML+xml", "TEXT/HTML", "other", ""))
        for parent, points in (("svg", ("title", "desc", "foreignObject", "metadata")),
                               ("math", ("mi", "mo", "mn", "ms", "mtext", "mglyph"))):
            inputs.extend(f"<{parent}><{point}><x>hi</x></{point}><x/>" for point in points)
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_integration_point_cdata_null_divergence(self):
        # WPT plain-text-unsafe.dat and HTML tree construction ignore this NUL.
        # Revisit the recorded difference on Chromium updates.
        source = "<svg><desc><![CDATA[\0]]>"
        expected = "| <html>\n|   <head>\n|   <body>\n|     <svg svg>\n|       <svg desc>"
        self.assertEqual(tree(source), expected)
        self.assertEqual(list(chromium([source])), [expected + '\n|         "�"'])

    def test_text_fragments(self):
        inputs = [
            {"context": name, "html": f"\n&amp;<b></{name}>tail"}
            for name in ("textarea", "title", "style", "xmp", "script", "plaintext")
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_mode_table_insertion(self):
        prefixes = [
            '<!doctype html>', '', '</unknown><!doctype html>', '<?sample?><!doctype html>',
            '<!doctype html PUBLIC "html">', '<!doctype other>', '<!doctype html SYSTEM>',
        ]
        prefixes.extend(wpt_file(row).decode() for row in UPSTREAM['wpt']['document_modes'])
        inputs = [prefix + '<p>x<table>' for prefix in prefixes]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_initial_null_divergence(self):
        # NUL is outside the initial insertion mode's whitespace set.
        # The subsequent doctype arrives too late to change the mode.
        source = '\0<!doctype html><p>x<table>'
        shell = '| <html>\n|   <head>\n|   <body>\n|     <p>\n|       "x"\n'
        self.assertEqual(tree(source), shell + '|       <table>')
        self.assertEqual(list(chromium([source])), ['| <!DOCTYPE html>\n' + shell + '|     <table>'])

    def test_rcdata_fragment_null_divergence(self):
        # The RCDATA tokenizer emits a replacement character. Blink drops
        # the NUL in these fragment contexts (plain-text-unsafe.dat 47–48).
        inputs = [{"context": name, "html": "\0"} for name in ("textarea", "title")]
        self.assertEqual(list(chromium(inputs)), ["", ""])
        for source in inputs:
            self.assertEqual(tree(source), '| "�"')

    def test_div_fragments(self):
        inputs = ["<p>document"]
        inputs.extend({"context": "div", "html": html} for html in (
            "", " \n", "</div><p>one<p>two", "<!doctype html><head>head</head><body>body",
            "<!--first--><title>A&amp;B</title>", "<html><body>a</body></html><!--last-->",
            "<p>before<table>text<tr><td>cell</table>", "<frameset><frame>",
            "<script>document.body.textContent = 'changed'</script><b>after</b>",
            "<noscript><div>disabled</div></noscript>", "<svg><![CDATA[<div>]]></svg>",
            "\"'\x24{literal}\\\\\n雪", "<textarea>\ntext</textarea>", "<form><form>inside",
        ))
        inputs.append("")
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_detached_contexts(self):
        cases = [
            ("body", "<frameset><frame></frameset><body><div>A"),
            ("html", "<title>title</title><p>text"),
            ("html", "<head></head><body>A</body></html><!--after-->"),
            ("html", "<frameset><frame></frameset><!--after-->"),
            ("frameset", "</frameset><frameset><frame></frameset><frame>"),
            ("select", "<select><option>X</select>Y"),
            ("select", "<textarea><option>"),
            ("select", "<div><select><option>X</select>Y"),
        ]
        inputs = [{"context": context, "html": html} for context, html in cases]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_select_fragment_input_divergence(self):
        # In-body input tokens are ignored throughout a select fragment,
        # including when the current node is an inserted descendant.
        inputs = [{"context": "select", "html": html}
                  for html in ("<input><option>", "<div><input><option>Z")]
        self.assertEqual(list(chromium(inputs)), [
            '| <input>\n| <option>',
            '| <div>\n|   <input>\n|   <option>\n|     "Z"',
        ])
        self.assertEqual([tree(source) for source in inputs], [
            '| <option>',
            '| <div>\n|   <option>\n|     "Z"',
        ])

    def test_table_fragments(self):
        cases = [
            ('table', 'A<tr>B<td>C</td>D</tr>E'),
            ('table', '<tbody>A<b>B</b>C<td>D'),
            ('table', '<tr><div>one</div><td>two'),
            ('table', '<tr><svg><circle/></svg><td>X'),
            ('table', '<col>X<col>'),
            ('table', '<caption>A</table>B<tr>C<td>D'),
            ('table', '<td>a</table>b<th>c'),
            ('table', '<form>A<input><tr><td>B'),
            ('table', '<tr> \n<td>A</td>X<td>B'),
            ('tbody', '<tr>A<td>B<tr>C<td>D'),
            ('tbody', '<tr><b>x<td>y</td>z'),
            ('tbody', '<td>A<tbody>B<td>C'),
            ('thead', '<th>A<td>B</tr>c<tr><td>d'),
            ('tfoot', '<td>A<tbody>B</td><td>C'),
            ('tr', '<td>A<tr>B<td>C'),
            ('tr', '<td>1</tr>2<th>3'),
            ('tr', '<td><table><tr><td>nested</table><th>two'),
            ('th', '<table><tr><td>child</table><th>after'),
            ('colgroup', 'a &Tab;<!--ok--><div><col id=c></colgroup><col>'),
            ('table', '<a><tr>before<td>inside</td>after'),
            ('tbody', '<tr><svg/><math/>X<td>Y'),
            ('table', '<colgroup>A<tr>B<td>C'),
            ('table', '<tr><image><td>X'),
            ('table', '<tr><!--hi-->A<input type=hidden><input><td>C'),
            ('table', '<tr><a>text<p>y</a>z<td>end'),
            ('table', '<colgroup>\n<col><tbody><td>x'),
            ('table', '<tr><td>1<td>2</tr><tr><td>3'),
            ('table', '<td>A<table>hi<td>1</table>tail<td>B'),
        ]
        sources = [{"context": name, "html": html} for name, html in cases]
        for source, expected in zip(sources, chromium(sources), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_noscript_head_divergence(self):
        source = '<noscript><head><!--x-->'
        start = '| <html>\n|   <head>\n|     <noscript>\n'
        end = '<!-- x -->\n|   <body>'
        self.assertEqual(tree(source), start + '|       ' + end)
        self.assertEqual(list(chromium([source])), [start + '|     ' + end])

    def test_document_wrapper_attributes(self):
        inputs = [
            '<html id=a><body id=b><html ID=x lang=en><body id=y lang=fr>',
            '<p>A<html a><body b>more<body c><html d>',
            '<template><html lang=fr><body x></template><html lang=en><body y>',
            '<form><html x=1><table><body y=2><html x=3>',
            '<html hidden><body class=a><html hidden=yes><body CLASS=b id=1>',
            '<body>x</body><body data-x=1><html data-x=2>',
            '<html a=1><html ab=2><html abc=3 a=4><body a=5>',
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_templates(self):
        inputs = [
            '<template><tr><td>A<template><col></template>B</template><p>C',
            '<table><template><tr>foster<td>x</template><td>y',
            '<body><b><template><i><object><b>x</template>y',
            '<template><style>p{color:red}</style><td>x',
            '<form><template><form><form></template><form>',
            '<template><svg><template/></svg></template>',
            {'context': 'template', 'html': '<template><tr></template><td>x'},
            {'context': 'template', 'html': 'a<!--b--><col>c'},
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_template_fragment_form_divergence(self):
        inputs = [{'context': 'template', 'html': s} for s in ('<form><form>', '<form><div></form>x')]
        self.assertEqual([tree(s) for s in inputs], ['| <form>\n|   <form>', '| <form>\n|   <div>\n| "x"'])
        self.assertEqual(list(chromium(inputs)), ['| <form>', '| <form>\n|   <div>\n|     "x"'])

    def test_table_structure(self):
        inputs = [
            "<table id=x><th>A<td>B<tr><td>C</table>after",
            "<table><caption>one<col><col><thead><th>H<tbody><tr><td>X<tfoot><td>Y",
            "<table><td>outer<table><th>inner</td>X</table>tail<td>end</table>",
            "<table><tbody><td>A</th>B</thead>C</tr><td>D</table>",
            "<td>text<tr><caption>caption<col><colgroup><th>end",
            "<table><tr><table><td>X",
            "<table><caption>c<table><td>inner</table><tr><td>outer",
            "<table><tr><td>x</tbody><tr><td>y</table>",
            "<table><td>1</table></td>2",
            "<table><colgroup> <col id=y></col><col id=z></table>",
        ]
        for source, expected in zip(inputs, chromium(inputs), strict=True):
            with self.subTest(source=source):
                self.assertEqual(tree(source), expected)

    def test_instruction_null_boundary(self):
        # HTML 13.2.5.75 appends this code point to the token. Blink exposes
        # U+FFFD in the DOM. The native tree builder replaces it at that boundary.
        source = b"<?a x\x00y>"
        reference = self.capture(source)
        self.assertEqual(reference["instructions"], [{"target": "a", "data": "x�y"}])
        self.assertEqual(tokenize(source), ([["ProcessingInstruction", "a", "x\x00y"]], []))
        self.assertEqual(tree(source.decode()).splitlines()[0], "| <?a x�y?>")


if __name__ == "__main__":
    unittest.main()
