"""Offline document and fragment checks. Run omega build build.omg first."""
from subprocess import PIPE, run
import unittest

from ..corpus import ROOT
from .trees import tree

SHELL = "| <html>\n|   <head>\n|   <body>"


class DocumentTests(unittest.TestCase):
    def test_document_elements(self):
        for source in ("", "<html>", "<head>", "<body>", "<html><head></head><body></body></html>"):
            with self.subTest(source=source):
                self.assertEqual(tree(source), SHELL)

    def test_repeated_document_wrappers(self):
        source = ('<html ID=a><body id=b><html id=x lang=en lang=es>'
                  '<body ID=y lang=fr><html l=1><body l=2>')
        self.assertEqual(tree(source), '''| <html>
|   id="a"
|   l="1"
|   lang="en"
|   <head>
|   <body>
|     id="b"
|     l="2"
|     lang="fr"''')
        self.assertEqual(tree('<template><html a><body b></template><html c><body d>'), '''| <html>
|   c=""
|   <head>
|     <template>
|       content
|   <body>
|     d=""''')

    def test_interleaved_wrapper_growth(self):
        # Alternate the two roots and a coalescing text node. Force
        # successive relocations while reusing keys with distinct values.
        source = '<p>' + ''.join(f'x<html a{i}=h><body a{i}=b><html A{i}=lost>' for i in range(1024))
        keys = sorted(f'a{i}' for i in range(1024))
        records = ['| <html>', *(f'|   {key}="h"' for key in keys), '|   <head>', '|   <body>',
                   *(f'|     {key}="b"' for key in keys), '|     <p>', '|       "' + 'x' * 1024 + '"']
        self.assertEqual(tree(source), '\n'.join(records))

    def test_doctype_identifiers(self):
        for text, ids in (
            ('', ''),
            (' PUBLIC ""', ''),
            (' SYSTEM ""', ''),
            (' PUBLIC "" ""', ''),
            (' PUBLIC "-//W3C//DTD HTML 4.01//EN"', ' "-//W3C//DTD HTML 4.01//EN" ""'),
            (' SYSTEM "CaseSensitive"', ' "" "CaseSensitive"'),
            (' PUBLIC "pub" "sys"', ' "pub" "sys"'),
            (' PUBLIC "a\0b" "c\0d"', ' "a�b" "c�d"'),
            (' SYSTEM "café', ' "" "café"'),
            (' PUBLIC "abrupt', ' "abrupt" ""'),
        ):
            with self.subTest(text=text):
                self.assertEqual(tree('<!doctype HTML' + text + '>'), '| <!DOCTYPE html' + ids + '>\n' + SHELL)

    def test_native_and_psi(self):
        source = "<!doctype HTML><div>one &amp; two<br/>雪&#33;</div>"
        expected = '''| <!DOCTYPE html>
| <html>
|   <head>
|   <body>
|     <div>
|       "one & two"
|       <br>
|       "雪!"'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_head_noscript_metadata(self):
        source = '<noscript> <meta><!--x--><style>a</style></noscript><title>t</title>'
        self.assertEqual(tree(source), '''| <html>
|   <head>
|     <noscript>
|       " "
|       <meta>
|       <!-- x -->
|       <style>
|         "a"
|     <title>
|       "t"
|   <body>''')

    def test_head_noscript_reprocessing(self):
        start = '| <html>\n|   <head>\n|     <noscript>'
        self.assertEqual(tree('<noscript><noscript></p></br>X'), start + '''
|   <body>
|     <br>
|     "X"''')
        self.assertEqual(tree('<head><noscript>  a<b>b'), start + '''
|       "  "
|   <body>
|     "a"
|     <b>
|       "b"''')
        self.assertEqual(tree('<noscript><template><tr></template></noscript>'), start + '''
|     <template>
|       content
|         <tr>
|   <body>''')

    def test_template_modes(self):
        source = '<template><tr><td>A<template><col></template>B</template><p>C'
        expected = '''| <html>
|   <head>
|     <template>
|       content
|         <tr>
|           <td>
|             "A"
|             <template>
|               content
|                 <col>
|             "B"
|   <body>
|     <p>
|       "C"'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_template_foster_boundary(self):
        self.assertEqual(tree('<table><template><tr>foster<td>x</template><td>y'), SHELL + '''
|     <table>
|       <template>
|         content
|           <tr>
|             <td>
|               "x"
|           "foster"
|       <tbody>
|         <tr>
|           <td>
|             "y"''')

    def test_template_formatting_boundary(self):
        self.assertEqual(tree('<body><b><template><i><object><b>x</template>y'), SHELL + '''
|     <b>
|       <template>
|         content
|           <i>
|             <object>
|               <b>
|                 "x"
|       <i>
|         "y"''')

    def test_table_insertion(self):
        source = "<table id=x><th>A<td>B<tr><td>C</table>after"
        expected = SHELL + """
|     <table>
|       id="x"
|       <tbody>
|         <tr>
|           <th>
|             "A"
|           <td>
|             "B"
|         <tr>
|           <td>
|             "C"
|     "after\""""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_framesets(self):
        source = ("<frameset><frameset><frame></frameset><noframes>&amp;</noframes>"
                  "</frameset>ignored<!--after--></html><!--outside-->")
        expected = """| <html>
|   <head>
|   <frameset>
|     <frameset>
|       <frame>
|     <noframes>
|       "&amp;"
|   <!-- after -->
| <!-- outside -->"""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_implicit_body_replacement(self):
        # The replaced body is followed by a comment under html. Detaching it
        # must preserve that sibling and all nodes outside the removed subtree.
        source = "<p><!--gone--><input id=x type=HiDdEn></body><!--keep--><frameset><frame>"
        expected = """| <html>
|   <head>
|   <!-- keep -->
|   <frameset>
|     <frame>"""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

        self.assertEqual(tree("<p>" * 1000 + "<frameset>"), '| <html>\n|   <head>\n|   <frameset>')
        for prefix in ("<body>", "<input>", "<input type=hiddenx>", "<p>text", "<br>", "<li>"):
            with self.subTest(prefix=prefix):
                self.assertEqual(tree(prefix + "<frameset><frame>"), tree(prefix))

    def test_end_tag_scope(self):
        # A generic end tag cannot cross a button. A scoped block end can.
        self.assertEqual(tree("<span><button>x</span>y"),
                         SHELL + '\n|     <span>\n|       <button>\n|         "xy"')
        self.assertEqual(tree("<div><button>x</div>y"),
                         SHELL + '\n|     <div>\n|       <button>\n|         "x"\n|     "y"')

    def test_implicit_item_closure(self):
        self.assertEqual(tree("<dl><dt>A<dd>B<dt>C"), SHELL + '''
|     <dl>
|       <dt>
|         "A"
|       <dd>
|         "B"
|       <dt>
|         "C"''')
        self.assertEqual(tree("<ul><li><div><li>"), SHELL + "\n|     <ul>\n|       <li>\n|         <div>\n|       <li>")

    def test_select_and_ruby(self):
        self.assertEqual(tree("<select><option>A<input value=x>B"), SHELL + '''
|     <select>
|       <option>
|         "A"
|     <input>
|       value="x"
|     "B"''')
        self.assertEqual(tree("<select><option>a<select>after"), SHELL + '''
|     <select>
|       <option>
|         "a"
|     "after"''')
        self.assertEqual(tree("<select><optgroup><option>A<hr><option>B"), SHELL + '''
|     <select>
|       <optgroup>
|         <option>
|           "A"
|       <hr>
|       <option>
|         "B"''')
        self.assertEqual(tree("<optgroup><option>A<optgroup>B"), SHELL + '''
|     <optgroup>
|       <option>
|         "A"
|       <optgroup>
|         "B"''')
        self.assertEqual(tree("<ruby><rb>A<rb>B<rtc><rt>a<rt>b"), SHELL + '''
|     <ruby>
|       <rb>
|         "A"
|       <rb>
|         "B"
|       <rtc>
|         <rt>
|           "a"
|         <rt>
|           "b"''')

    def test_image_alias(self):
        self.assertEqual(tree('<p><IMAGE Z=last alt="A &amp; B" ALT=lost />after'), SHELL + '''
|     <p>
|       <img>
|         alt="A & B"
|         z="last"
|       "after"''')
        self.assertEqual(tree("<svg><image></image></svg><image>"),
                         SHELL + "\n|     <svg svg>\n|       <svg image>\n|     <img>")

    def test_foreign_integration_points(self):
        source = ('<svg viewbox="0 0 2 2"><lineargradient/><foreignObject><image>'
                  '</foreignObject><image/></svg><math definitionurl="x"><mi><mglyph/>'
                  '<mark>m</mark></mi></math>')
        expected = SHELL + """
|     <svg svg>
|       viewBox="0 0 2 2"
|       <svg linearGradient>
|       <svg foreignObject>
|         <img>
|       <svg image>
|     <math math>
|       definitionURL="x"
|       <math mi>
|         <math mglyph>
|         <mark>
|           "m\""""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_qualified_attributes(self):
        source = ('<svg xmlns="urn:not-svg" xmlns:xlink="wrong" XML:LANG=en XLink:href="#a" '
                  'href="plain" xlink:href="duplicate" xlink! xlink xml:base="raw" xmlns:other>')
        expected = SHELL + '''
|     <svg svg>
|       href="plain"
|       xlink=""
|       xlink href="#a"
|       xlink!=""
|       xml lang="en"
|       xml:base="raw"
|       xmlns xlink="wrong"
|       xmlns xmlns="urn:not-svg"
|       xmlns:other=""'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_qualified_attribute_owners(self):
        attrs = 'xml:space="preserve" xlink:title="xml:space"'
        self.assertEqual(tree(f'<div {attrs}>'), SHELL + '''
|     <div>
|       xlink:title="xml:space"
|       xml:space="preserve"''')
        self.assertEqual(tree({'context': 'math math', 'html': f'<mi {attrs}><span {attrs}>'}), '''| <math mi>
|   xlink title="xml:space"
|   xml space="preserve"
|   <span>
|     xlink:title="xml:space"
|     xml:space="preserve"''')

    def test_foreign_cdata(self):
        source = "<svg>x\0y<desc>x\0y<![CDATA[<x>\0y&]]></desc><![CDATA[a]b]]"
        expected = SHELL + """
|     <svg svg>
|       "x�y"
|       <svg desc>
|         "xy<x>y&"
|       "a]b]]\""""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)
        self.assertEqual(tree("<svg><![CDATA[\0]]></svg><frameset>"),
                         "| <html>\n|   <head>\n|   <frameset>")

    def test_form_removal(self):
        # After </form>, the open div has a DOM parent absent from the stack.
        source = "<form><div><p>x</form>y</div>z"
        expected = SHELL + '''
|     <form>
|       <div>
|         <p>
|           "x"
|         "y"
|     "z"'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_stale_form_pointer(self):
        self.assertEqual(tree("<div><form></div><form id=ignored>x</form><form id=accepted>"),
                         SHELL + '''
|     <div>
|       <form>
|     "x"
|     <form>
|       id="accepted"''')

    def test_table_form(self):
        self.assertEqual(tree("<table><form><td>A</table>"), SHELL + '''
|     <table>
|       <form>
|       <tbody>
|         <tr>
|           <td>
|             "A"''')

    def test_ignored_doctype_ends_table_text(self):
        for declaration in ('<!doctype html>', '<!DOCTYPE>', '<!doctype x PUBLIC "id">'):
            with self.subTest(declaration=declaration):
                source = '<table>  ' + declaration + 'x</table>'
                self.assertEqual(tree(source), SHELL + '''
|     "x"
|     <table>
|       "  "''')
                source = '<table>x' + declaration + '  </table>'
                self.assertEqual(tree(source), SHELL + '''
|     "x"
|     <table>
|       "  "''')

    def test_ignored_doctype_after_pre(self):
        self.assertEqual(tree('<pre><!doctype html>\nX'), SHELL + '\n|     <pre>\n|       "\nX"')

    def test_table_text(self):
        # A nonspace in the second input chunk changes where all preceding
        # spaces in the pending run belong. EOF must flush the final run.
        spaces = " " * 8192
        self.assertEqual(tree("<table>" + spaces + "x"),
                         SHELL + '\n|     "' + spaces + 'x"\n|     <table>')
        self.assertEqual(tree("<table>" + spaces),
                         SHELL + '\n|     <table>\n|       "' + spaces + '"')
        self.assertEqual(tree("<table> <!--x-->y"),
                         SHELL + '\n|     "y"\n|     <table>\n|       " "\n|       <!-- x -->')

    def test_foster_parenting(self):
        source = "A<table>B<div>C</div>D<td>E</td>F</table>G"
        expected = SHELL + '''
|     "AB"
|     <div>
|       "C"
|     "DF"
|     <table>
|       <tbody>
|         <tr>
|           <td>
|             "E"
|     "G"'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_formatting_reconstruction(self):
        source = "<p><b id=x><i>1</p>2</b>3"
        expected = SHELL + '''
|     <p>
|       <b>
|         id="x"
|         <i>
|           "1"
|     <b>
|       id="x"
|       <i>
|         "2"
|     <i>
|       "3"'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_formatting_limit(self):
        # Four equivalent starts remain in the first paragraph. Only the
        # latest three may be reconstructed in the second paragraph.
        source = '<p>' + ('<b x=1 y=2><b y=2 x=1>' * 2) + 'A<p>B'
        first, second = tree(source).split('"A"')
        self.assertEqual((first.count("<b>"), second.count("<b>")), (4, 3))
        self.assertEqual(tree('<p>' + ''.join(f'<b id={i}>' for i in range(4)) + 'A<p>B').count("<b>"), 8)

    def test_cell_marker(self):
        self.assertEqual(tree("<table><td><b>A<td>B</table>C"), SHELL + '''
|     <table>
|       <tbody>
|         <tr>
|           <td>
|             <b>
|               "A"
|           <td>
|             "B"
|     "C"''')

    def test_adoption_agency(self):
        source = '<b id=x>one<div>two<span>three</span>four</b>five</div>six'
        expected = SHELL + '''
|     <b>
|       id="x"
|       "one"
|     <div>
|       <b>
|         id="x"
|         "two"
|         <span>
|           "three"
|         "four"
|       "five"
|     "six"'''
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree(source, psi=psi), expected)

    def test_nested_anchor_across_table(self):
        self.assertEqual(tree('<a href=a>a<table><a href=b>b</table>x'), SHELL + '''
|     <a>
|       href="a"
|       "a"
|       <a>
|         href="b"
|         "b"
|       <table>
|     <a>
|       href="b"
|       "x"''')

    def test_comments(self):
        source = "<!--before--><html><head><!--in head--></head><body>a<!--inside-->b"
        self.assertEqual(tree(source), '''| <!-- before -->
| <html>
|   <head>
|     <!-- in head -->
|   <body>
|     "a"
|     <!-- inside -->
|     "b"''')

    def test_adjacent_text(self):
        source = "<body>a\0b\r\n&amp;&#60;&lt;&#0;z<br>x"
        expected = SHELL + '\n|     "ab\n&<<�z"\n|     <br>\n|     "x"'
        self.assertEqual(tree(source), expected)

    def test_provisional_tags(self):
        for tail in ("<div", "<span id='half", "</unfinished"):
            with self.subTest(tail=tail):
                self.assertEqual(tree("before" + tail), SHELL + '\n|     "before"')

    def test_sorted_attributes_and_siblings(self):
        source = "<DiV Z='last' a='A&amp;B' z=ignored disabled><span>x</span>y</div>z"
        self.assertEqual(tree(source), SHELL + '''
|     <div>
|       a="A&B"
|       disabled=""
|       z="last"
|       <span>
|         "x"
|       "y"
|     "z"''')

    def test_paragraph_end_omitted(self):
        self.assertEqual(tree("<p>One<p>Two"),
                         SHELL + '\n|     <p>\n|       "One"\n|     <p>\n|       "Two"')

    def test_deep_tree_and_long_text(self):
        depth = 96
        text = "雪" * 8192
        source = "<div>" * depth + text + "</div>" * depth + "tail"
        lines = [SHELL]
        for level in range(depth):
            lines.append("|     " + "  " * level + "<div>")
        lines.extend(["|     " + "  " * depth + f'"{text}"', '|     "tail"'])
        self.assertEqual(tree(source), "\n".join(lines))

    def test_text_modes(self):
        source = ("<!doctype html><title>t&amp;x</title><style><b>&amp;</style>"
                  "<script><!--<script>x</script>--></script>"
                  "<textarea>\r\n&amp;<b></TEXTAREA><pre>\nline</pre>")
        self.assertEqual(tree(source), '''| <!DOCTYPE html>
| <html>
|   <head>
|     <title>
|       "t&x"
|     <style>
|       "<b>&amp;"
|     <script>
|       "<!--<script>x</script>-->"
|   <body>
|     <textarea>
|       "&<b>"
|     <pre>
|       "line"''')

    def test_late_metadata(self):
        # Head metadata interrupts storage while text under html stays adjacent.
        source = "<head></head> <meta> <style>a</style> <link> "
        self.assertEqual(tree(source), """| <html>
|   <head>
|     <meta>
|     <style>
|       "a"
|     <link>
|   "    "
|   <body>""")
        self.assertIn('|   "' + " " * 128 + '"\n', tree("<head></head>" + " <meta>" * 128))

    def test_wide_attribute_order_and_scratch_reuse(self):
        keys = ["x" * 32 + f"{i:04x}" for i in reversed(range(4096))]
        fields = " ".join(f"{key}={i}" for i, key in enumerate(keys))
        html = f"<input {fields}><input><input z=last b=middle a=first><input single>"
        lines = ["| <input>"]
        lines.extend(f'|   {keys[i]}="{i}"' for i in reversed(range(len(keys))))
        lines.extend(["| <input>", "| <input>", '|   a="first"', '|   b="middle"',
                      '|   z="last"', "| <input>", '|   single=""'])
        self.assertEqual(tree({"context": "div", "html": html}), "\n".join(lines))

    def test_utf16_attribute_order(self):
        self.assertEqual(tree("<input \ue000=1 🌍=2 a=3>"),
                         SHELL + '\n|     <input>\n|       a="3"\n|       🌍="2"\n|       \ue000="1"')

    def test_div_fragment(self):
        source = (" \n</div><!doctype html><head><title>&amp;</title></head>"
                  "<body><p>before<table>text<tr><td>cell</table></body></html><!--end-->")
        expected = """| " \n"
| <title>
|   "&"
| <p>
|   "before"
| "text"
| <table>
|   <tbody>
|     <tr>
|       <td>
|         "cell"
| <!-- end -->"""
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tree({"context": "div", "html": source}, psi=psi), expected)
        for empty in ("", "<html><head></head><body>", "<!doctype html>", "<frameset><frame>"):
            with self.subTest(empty=empty):
                self.assertEqual(tree({"context": "div", "html": empty}), "")

    def test_text_fragments(self):
        for context in ("textarea", "title", "style", "xmp", "script", "plaintext"):
            source = f"\n&amp;<b>\0</{context}>tail"
            escaped = "&" if context in ("textarea", "title") else "&amp;"
            with self.subTest(context=context):
                self.assertEqual(tree({"context": context, "html": source}),
                                 f'| "\n{escaped}<b>�</{context}>tail"')

    def test_table_fragments(self):
        # A detached context selects the insertion mode but is never
        # an open element. Fostered nodes can be children of the root.
        cases = [
            ('table', 'A<tr>B<td>C</td>D</tr>E',
             '| "A"\n| <tbody>\n|   <tr>\n|     <td>\n|       "C"\n| "BDE"'),
            ('tbody', '<tr><b>x<td>y</td>z',
             '| <tr>\n|   <td>\n|     "y"\n| <b>\n|   "x"\n| <b>\n|   "z"'),
            ('thead', '<th>A<td>B</tr>c<tr><td>d',
             '| <tr>\n|   <th>\n|     "A"\n|   <td>\n|     "B"\n| "c"\n| <tr>\n|   <td>\n|     "d"'),
            ('tfoot', '<td>A<tbody>B</td><td>C',
             '| <tr>\n|   <td>\n|     "A"\n| "B"\n| <tr>\n|   <td>\n|     "C"'),
            ('tr', '<td><table><tr><td>nested</table><th>two',
             '| <td>\n|   <table>\n|     <tbody>\n|       <tr>\n|         <td>\n|           "nested"\n| <th>\n|   "two"'),
            ('td', '<span><tr><td>X',
             '| <span>\n|   "X"'),
            ('th', '<table><tr><td>child</table><th>after',
             '| <table>\n|   <tbody>\n|     <tr>\n|       <td>\n|         "child"\n| "after"'),
            ('caption', '<span><td>X',
             '| <span>\n|   "X"'),
            ('colgroup', 'a &Tab;<!--ok--><div><col id=c></colgroup><col>',
             '| " \t"\n| <!-- ok -->\n| <col>\n|   id="c"\n| <col>'),
            ('tbody', '<tr><svg/><math/>X<td>Y',
             '| <tr>\n|   <td>\n|     "Y"\n| <svg svg>\n| <math math>\n| "X"'),
            ('table', '<tr><a>text<p>y</a>z<td>end',
             '| <tbody>\n|   <tr>\n|     <td>\n|       "end"\n| <a>\n|   "text"\n| <p>\n|   <a>\n|     "y"\n|   "z"'),
        ]
        for context, html, expected in cases:
            with self.subTest(context=context, html=html):
                fragment = {"context": context, "html": html}
                self.assertEqual(tree(fragment), expected)
                if html == "A<tr>B<td>C</td>D</tr>E":
                    self.assertEqual(tree(fragment, psi=True), expected)

    def test_foreign_fragments(self):
        cases = [
            ("svg path", "<lineargradient/><p>A</p><image/>",
             '| <svg linearGradient>\n| <p>\n|   "A"\n| <svg image>'),
            ("svg title", "<![CDATA[&]]><image>", '| "&"\n| <img>'),
            ("math mi", "<mglyph/><mark>x</mark><malignmark/>",
             '| <math mglyph>\n| <mark>\n|   "x"\n| <math malignmark>'),
            ("math annotation-xml", "<svg/><name/>", '| <svg svg>\n| <math name>'),
        ]
        for context, source, expected in cases:
            with self.subTest(context=context):
                record = {"context": context, "html": source}
                self.assertEqual(tree(record), expected)
                if context == "svg path":
                    self.assertEqual(tree(record, psi=True), expected)

    def test_invalid_arguments(self):
        for args in (["extra"], ["span"], ["div", "extra"], ["divx"], ["svg", "path"],
                     ["math annotation-xmlz"], ["table x"], ["col"], [""]):
            with self.subTest(args=args):
                result = run([ROOT / "build/chromatic", "tree", *args], cwd=ROOT,
                             input=b"<p>", stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (64, b""))


if __name__ == "__main__":
    unittest.main()
