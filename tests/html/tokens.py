"""Offline state transitions and failure modes beyond html5lib test1."""
from subprocess import PIPE, run
import unittest

from .html5lib import BINARY, ROOT, decode


def tokenize(source, *, psi=False, status=0, initial=None, last_tag=None):
    command = ["omega", "run", "build.omg", "--"] if psi else [BINARY]
    command.append("tokens")
    if initial is not None:
        command.append(initial)
    if last_tag is not None:
        command.append(last_tag)
    result = run(command, cwd=ROOT, input=source, stdout=PIPE, timeout=60)
    if result.returncode != status:
        raise AssertionError(f"expected exit {status}, got {result.returncode}")
    return decode(result.stdout)


class TokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run(["omega", "build", "build.omg"], cwd=ROOT, input=b"", timeout=90, check=True)

    def test_mixed(self):
        source = "<DiV>雪\r\n<<Br /><x\0Y>\0</DIV/></".encode()
        tokens = [
            ["StartTag", "div", {}],
            ["Character", "雪\n<"],
            ["StartTag", "br", {}, True],
            ["StartTag", "x�y", {}],
            ["Character", "\0"],
            ["EndTag", "div"],
            ["Character", "</"],
        ]
        errors = ["invalid-first-character-of-tag-name", "unexpected-null-character",
                  "unexpected-null-character", "end-tag-with-trailing-solidus",
                  "eof-before-tag-name"]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, psi=psi), (tokens, errors))

    def test_chunk_boundaries(self):
        for split in range(1, 8):
            prefix = "a" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + "<A-X\r\n/>").encode()), (
                    [["Character", prefix], ["StartTag", "a-x", {}, True]], []))

    def test_discard_unfinished_tag(self):
        for tail in (b"<a", b"</p ", b"<x/"):
            self.assertEqual(tokenize(b"before" + tail),
                             ([["Character", "before"]], ["eof-in-tag"]))

    def test_comments(self):
        source = "a<!--雪\r\n\0<!--x--!></1></\0>b".encode()
        tokens = [
            ["Character", "a"], ["Comment", "雪\n�<!--x"],
            ["Comment", "1"], ["Comment", "�"], ["Character", "b"],
        ]
        errors = [
            "unexpected-null-character", "nested-comment", "incorrectly-closed-comment",
            "invalid-first-character-of-tag-name",
            "invalid-first-character-of-tag-name", "unexpected-null-character",
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, psi=psi), (tokens, errors))

    def test_comment_recovery(self):
        for source, data, error in [
            (b"<!-->", "", "abrupt-closing-of-empty-comment"),
            (b"<!--", "", "eof-in-comment"),
            (b"<!--x-", "x", "eof-in-comment"),
            (b"<!--x--", "x", "eof-in-comment"),
            (b"<!--x--!", "x", "eof-in-comment"),
            (b"<!-- <!--", " <!", "eof-in-comment"),
            (b"<!-", "-", "incorrectly-opened-comment"),
            (b"<!DOC>", "DOC", "incorrectly-opened-comment"),
            (b"</1>", "1", "invalid-first-character-of-tag-name"),
            (b"</1", "1", "invalid-first-character-of-tag-name"),
            (b"<![CDATA[<&]]>", "[CDATA[<&]]", "cdata-in-html-content"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(tokenize(source), ([["Comment", data]], [error]))

    def test_comment_chunk_boundaries(self):
        for markup, data, errors in [
            ("<!--x-->", "x", []),
            ("<![CDATA[&x]]>", "[CDATA[&x]]", ["cdata-in-html-content"]),
        ]:
            for split in range(1, len(markup)):
                prefix = "a" * (4096 - split)
                with self.subTest(markup=markup, split=split):
                    self.assertEqual(tokenize((prefix + markup).encode()),
                                     ([["Character", prefix], ["Comment", data]], errors))

    def test_processing_instructions(self):
        source = "a<?Pi><?_9-A\t\f \r\n雪?&<\0??><?1x><?Ab:c><?XmL?>b".encode()
        tokens = [
            ["Character", "a"], ["ProcessingInstruction", "Pi", ""],
            ["ProcessingInstruction", "_9-A", "雪?&<\0?"],
            ["Comment", "?1x"], ["Comment", "?Ab:c"], ["Comment", "?XmL?"],
            ["Character", "b"],
        ]
        errors = [
            "invalid-first-character-of-processing-instruction-target",
            "invalid-processing-instruction-target",
            "disallowed-processing-instruction-target",
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, psi=psi), (tokens, errors))

    def test_processing_instruction_recovery(self):
        first = "invalid-first-character-of-processing-instruction-target"
        invalid = "invalid-processing-instruction-target"
        disallowed = "disallowed-processing-instruction-target"
        for markup, comment, errors in [
            ("<?>", "?", [first]),
            ("<?-x>", "?-x", [first]),
            ("<?雪?>", "?雪?", [first]),
            ("<?\0>", "?�", [first, "unexpected-null-character"]),
            ("<?x\0y>", "?x�y", [invalid, "unexpected-null-character"]),
            ("<?xml.foo>", "?xml.foo", [invalid]),
            ("<?xml>", "?xml", [disallowed]),
            ("<?XmL-StyleSHEET href='x'?>", "?XmL-StyleSHEET href='x'?", [disallowed]),
        ]:
            with self.subTest(markup=markup):
                self.assertEqual(tokenize(markup.encode()), ([["Comment", comment]], errors))

    def test_processing_instruction_eof(self):
        for tail in (b"<?", b"<?xml", b"<?t ", b"<?t value", b"<?t?"):
            with self.subTest(tail=tail):
                self.assertEqual(tokenize(b"before" + tail),
                                 ([["Character", "before"]], ["eof-in-processing-instruction"]))

    def test_long_processing_instruction_target(self):
        target = "xml-stylesheet" + "Z9" * 8192
        self.assertEqual(tokenize(f"<?{target} x >".encode()),
                         ([["ProcessingInstruction", target, "x "]], []))
        self.assertEqual(tokenize(f"<?{target}.>".encode()),
                         ([["Comment", f"?{target}."]], ["invalid-processing-instruction-target"]))

    def test_processing_instruction_chunk_boundaries(self):
        for markup, token, errors in [
            ("<?X\r\n??t?>", ["ProcessingInstruction", "X", "??t"], []),
            ("<?XML-stylesheet?>", ["Comment", "?XML-stylesheet?"],
             ["disallowed-processing-instruction-target"]),
        ]:
            for split in range(1, len(markup)):
                prefix = "a" * (4096 - split)
                with self.subTest(markup=markup, split=split):
                    self.assertEqual(tokenize((prefix + markup).encode()),
                                     ([["Character", prefix], token], errors))

    def test_doctypes(self):
        source = (
            "a<!dOcTyPe\tHtmL PuBLiC 'A&雪' \"x\r\ny\" >"
            "<!DOCTYPE h SyStEm ''><!DOCTYPE h PUBLIC \"\">"
            "<!DOCTYPE \0A\0 PUBLIC \"\0\" '\0'><!DOCTYPE>b"
        )
        tokens = [
            ["Character", "a"],
            ["DOCTYPE", "html", "A&雪", "x\ny", True],
            ["DOCTYPE", "h", None, "", True],
            ["DOCTYPE", "h", "", None, True],
            ["DOCTYPE", "�a�", "�", "�", True],
            ["DOCTYPE", None, None, None, False],
            ["Character", "b"],
        ]
        errors = ["unexpected-null-character"] * 4 + ["missing-doctype-name"]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source.encode(), psi=psi), (tokens, errors))

    def test_doctype_recovery(self):
        for tail, public, system, correct, error in [
            ("H>", None, None, True, "missing-whitespace-before-doctype-name"),
            (" h PUBLI>", None, None, False, "invalid-character-sequence-after-doctype-name"),
            (" h PUBLIC'p'>", "p", None, True, "missing-whitespace-after-doctype-public-keyword"),
            (" h PUBLIC>", None, None, False, "missing-doctype-public-identifier"),
            (" h PUBLIC >", None, None, False, "missing-doctype-public-identifier"),
            (" h PUBLIC x>", None, None, False, "missing-quote-before-doctype-public-identifier"),
            (" h PUBLIC 'p>", "p", None, False, "abrupt-doctype-public-identifier"),
            (" h PUBLIC 'p'\"s\">", "p", "s", True,
             "missing-whitespace-between-doctype-public-and-system-identifiers"),
            (" h PUBLIC 'p' x>", "p", None, False, "missing-quote-before-doctype-system-identifier"),
            (" h SYSTEM\"s\">", None, "s", True, "missing-whitespace-after-doctype-system-keyword"),
            (" h SYSTEM>", None, None, False, "missing-doctype-system-identifier"),
            (" h SYSTEM >", None, None, False, "missing-doctype-system-identifier"),
            (" h SYSTEM x>", None, None, False, "missing-quote-before-doctype-system-identifier"),
            (" h SYSTEM \"s>", None, "s", False, "abrupt-doctype-system-identifier"),
            (" h SYSTEM 's' x>", None, "s", True, "unexpected-character-after-doctype-system-identifier"),
        ]:
            with self.subTest(tail=tail):
                self.assertEqual(tokenize(("<!DOCTYPE" + tail).encode()),
                                 ([["DOCTYPE", "h", public, system, correct]], [error]))

    def test_doctype_eof(self):
        for tail, name, public, system in [
            ("", None, None, None), (" \f", None, None, None),
            (" H", "h", None, None), (" H ", "h", None, None),
            (" H PUBLIC", "h", None, None), (" H PUBLIC ", "h", None, None),
            (" H PUBLIC 'p", "h", "p", None), (' H PUBLIC "p', "h", "p", None),
            (" H PUBLIC 'p'", "h", "p", None), (" H PUBLIC 'p' ", "h", "p", None),
            (" H SYSTEM", "h", None, None), (" H SYSTEM ", "h", None, None),
            (" H SYSTEM 's", "h", None, "s"), (' H SYSTEM "s', "h", None, "s"),
            (" H SYSTEM 's'", "h", None, "s"),
        ]:
            with self.subTest(tail=tail):
                self.assertEqual(tokenize(("<!DOCTYPE" + tail).encode()),
                                 ([["DOCTYPE", name, public, system, False]], ["eof-in-doctype"]))

    def test_bogus_doctype_eof(self):
        # Bogus DOCTYPE preserves force-quirks and emits no additional EOF error.
        self.assertEqual(tokenize(b"<!DOCTYPE h SYSTE"),
                         ([["DOCTYPE", "h", None, None, False]],
                          ["invalid-character-sequence-after-doctype-name"]))
        self.assertEqual(tokenize(b"<!DOCTYPE h SYSTEM 's'\0junk"),
                         ([["DOCTYPE", "h", None, "s", True]],
                          ["unexpected-character-after-doctype-system-identifier",
                           "unexpected-null-character"]))

    def test_doctype_chunk_boundaries(self):
        for markup, public in [
            ("<!DOCTYPE H PUBLIC 'p' 's'>", "p"),
            ("<!DOCTYPE H SYSTEM \"s\">", None),
        ]:
            for split in range(1, len(markup)):
                prefix = "a" * (4096 - split)
                with self.subTest(markup=markup, split=split):
                    self.assertEqual(tokenize((prefix + markup).encode()),
                                     ([["Character", prefix], ["DOCTYPE", "h", public, "s", True]], []))

    def test_control_diagnostics(self):
        controls = [chr(n) for n in range(1, 32) if n not in (9, 10, 12, 13)]
        controls.extend(chr(n) for n in range(127, 160))
        # The first C1 character spans a read. A different lead byte before
        # the same continuation must not report a control.
        data = "a" * 4095 + "\x80À" + "".join(controls)
        error = "control-character-in-input-stream"
        self.assertEqual(tokenize(data.encode()),
                         ([["Character", data]], [error] * (len(controls) + 1)))
        self.assertEqual(tokenize(b"<\x08"), ([["Character", "<\x08"]],
                         [error, "invalid-first-character-of-tag-name"]))

    def test_noncharacters(self):
        points = [*range(0xFDD0, 0xFDF0)]
        for plane in range(17):
            points.extend([(plane << 16) + 0xFFFE, (plane << 16) + 0xFFFF])
        neighbors = [0xFDCF, 0xFDF0, 0xFFFD, 0x1FFFD, 0x10FFFD, 0x1FDD0]
        data = "".join(map(chr, points + neighbors))
        error = "noncharacter-in-input-stream"
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(data.encode(), psi=psi),
                                 ([["Character", data]], [error] * 66))
        for char in ("\ufdd0", "\uffff", "\U0010fffe"):
            for split in range(1, len(char.encode())):
                data = "a" * (4096 - split) + char
                with self.subTest(char=char, split=split):
                    self.assertEqual(tokenize(data.encode()), ([["Character", data]], [error]))
        self.assertEqual(tokenize(b"&#xFDD0;" + "\ufdd0".encode()),
                         ([["Character", "\ufdd0\ufdd0"]], ["noncharacter-character-reference", error]))

    def test_reference_expansion_bytes(self):
        literal = "&CounterClockwiseContourIntegral!"
        source = literal + "&CounterClockwiseContourIntegral;&nparsl;&#x7f;&#128;&#2048;&#65536;&#X;"
        value = literal + "∳⫽\u20e5\x7f€ࠀ𐀀&#X;"
        errors = ["control-character-reference", "control-character-reference",
                  "absence-of-digits-in-numeric-character-reference"]
        for psi in (False, True):
            with self.subTest(psi=psi):
                result = tokenize(f"{source}<a x='{source}'>".encode(), psi=psi)
                self.assertEqual(result, ([["Character", value], ["StartTag", "a", {"x": value}]], errors * 2))

    def test_numeric_references(self):
        source = (b"&&#65;&#X1F30D;&#13;&#x0;&#xD800;&#xFDD0;&#1114112"
                  b"<p>&#x;&#;&#60;&#38;&#65")
        tokens = [
            ["Character", "&A🌍\r��\ufdd0�"], ["StartTag", "p", {}],
            ["Character", "&#x;&#;<&A"],
        ]
        errors = [
            "control-character-reference", "null-character-reference",
            "surrogate-character-reference", "noncharacter-character-reference",
            "missing-semicolon-after-character-reference", "character-reference-outside-unicode-range",
            "absence-of-digits-in-numeric-character-reference",
            "absence-of-digits-in-numeric-character-reference",
            "missing-semicolon-after-character-reference",
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, psi=psi), (tokens, errors))

    def test_reference_recovery(self):
        empty = "absence-of-digits-in-numeric-character-reference"
        missing = "missing-semicolon-after-character-reference"
        for source, text, errors in [
            ("&& &雪&¬;&", "&& &雪&¬;&", []),
            ("&#", "&#", [empty]),
            ("&#X", "&#X", [empty]),
            ("&#xZ&#x&", "&#xZ&#x&", [empty, empty]),
            ("&#65x&#x41G", "AxAG", [missing, missing]),
            ("&#9;&#10;&#12;&#32;", "\t\n\f ", []),
            ("&#0", "�", [missing, "null-character-reference"]),
            ("&#x10ffff;", "\U0010ffff", ["noncharacter-character-reference"]),
        ]:
            with self.subTest(source=source):
                self.assertEqual(tokenize(source.encode()), ([["Character", text]], errors))

    def test_c1_references(self):
        source = "".join(f"&#{value};" for value in range(128, 160))
        # Five values pass through unchanged even though all 32 are errors.
        expected = "€\x81‚ƒ„…†‡ˆ‰Š‹Œ\x8dŽ\x8f\x90‘’“”•–—˜™š›œ\x9džŸ"
        self.assertEqual(tokenize(source.encode()),
                         ([["Character", expected]], ["control-character-reference"] * 32))

    def test_long_numeric_references(self):
        # A long run of leading zeros must preserve the low value. Once out
        # of range, the accumulator must consume every digit without wrapping.
        source = b"&#" + b"0" * 65536 + b"65;&#x" + b"F" * 65536 + b";&#66;"
        self.assertEqual(tokenize(source),
                         ([["Character", "A�B"]], ["character-reference-outside-unicode-range"]))

    def test_reference_chunk_boundaries(self):
        markup = "&#128512;&#X1F600;&#x41!"
        for split in range(1, len(markup)):
            prefix = "a" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + markup).encode()),
                                 ([["Character", prefix + "😀😀A!"]],
                                  ["missing-semicolon-after-character-reference"]))

    def test_named_references(self):
        source = (b"&lt;A&gt;&AMP;&Afr;&NotEqualTilde;&fjlig;&notin;&notit;"
                  b"<p>&amP;&copy=&#65;&amp;lt;&no")
        tokens = [
            ["Character", "<A>&𝔄≂\u0338fj∉¬it;"],
            ["StartTag", "p", {}],
            ["Character", "&amP;©=A&lt;&no"],
        ]
        errors = ["missing-semicolon-after-character-reference",
                  "unknown-named-character-reference",
                  "missing-semicolon-after-character-reference"]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, psi=psi), (tokens, errors))

    def test_longest_named_match(self):
        missing = "missing-semicolon-after-character-reference"
        unknown = "unknown-named-character-reference"
        for source, text, errors in [
            ("&notindot;", "⋵\u0338", []),
            ("&notindot", "¬indot", [missing]),
            ("&notinva;&notin", "∉¬in", [missing]),
            ("&copycat;&copysr;", "©cat;℗", [missing]),
            ("&frac12xy;", "½xy;", [missing]),
            ("&lt&GT", "<>", [missing, missing]),
            ("&1;&f&no;", "&1;&f&no;", [unknown, unknown]),
            ("&unknown-name;&snow雪;", "&unknown-name;&snow雪;", []),
            ("&unknown;;&amp;", "&unknown;;&", [unknown]),
        ]:
            with self.subTest(source=source):
                self.assertEqual(tokenize(source.encode()), ([["Character", text]], errors))

    def test_long_ambiguous_ampersand(self):
        run = b"Z9" * 32768
        source = b"&" + run + b";&amp;<b>&" + run
        tokens = [["Character", "&" + run.decode() + ";&"],
                  ["StartTag", "b", {}], ["Character", "&" + run.decode()]]
        self.assertEqual(tokenize(source), (tokens, ["unknown-named-character-reference"]))

    def test_named_reference_chunk_boundaries(self):
        markup = "&CounterClockwiseContourIntegral;&notit;&acE;&zzz;"
        for split in range(1, len(markup)):
            prefix = "a" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + markup).encode()),
                                 ([["Character", prefix + "∳¬it;∾\u0333&zzz;"]],
                                  ["missing-semicolon-after-character-reference",
                                   "unknown-named-character-reference"]))

    def test_attributes(self):
        source = (
            "<A HREF = 'x&amp;y' href='ignored' TITLE=\"雪\r\n&#x1F30D;\" Hidden>"
            "<B value=&#65; data-x='&fjlig;' />"
            "</A bad/>"
        ).encode()
        tokens = [
            ["StartTag", "a", {"href": "x&y", "title": "雪\n🌍", "hidden": ""}],
            ["StartTag", "b", {"value": "A", "data-x": "fj"}, True],
            ["EndTag", "a"],
        ]
        errors = ["duplicate-attribute", "end-tag-with-attributes", "end-tag-with-trailing-solidus"]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, psi=psi), (tokens, errors))

    def test_attribute_recovery(self):
        for source, attrs, errors in [
            ("<a =x>", {"=x": ""}, ["unexpected-equals-sign-before-attribute-name"]),
            ("<a x'y<z>", {"x'y<z": ""}, ["unexpected-character-in-attribute-name"] * 2),
            ("<a x=>", {"x": ""}, ["missing-attribute-value"]),
            ("<a x=foo=bar<>", {"x": "foo=bar<"}, ["unexpected-character-in-unquoted-attribute-value"] * 2),
            ("<a x='1'y=2>", {"x": "1", "y": "2"}, ["missing-whitespace-between-attributes"]),
            ("<a/b>", {"b": ""}, ["unexpected-solidus-in-tag"]),
            ("<a x=1/>", {"x": "1/"}, []),
            ("<a \0=x\0 y='\0' z=\"\0\">", {"�": "x�", "y": "�", "z": "�"}, ["unexpected-null-character"] * 4),
            ("<a a A='&bogus;' a=3 b>", {"a": "", "b": ""},
             ["duplicate-attribute", "unknown-named-character-reference", "duplicate-attribute"]),
            ("<a Å=1 å=2>", {"Å": "1", "å": "2"}, []),
        ]:
            with self.subTest(source=source):
                self.assertEqual(tokenize(source.encode()), ([["StartTag", "a", attrs]], errors))

    def test_attribute_references(self):
        source = (
            b"<x a='&amp1 &notit; &not= &copy! &notin;' b=\"&copycat;&amp;&AMP\" "
            b"c=&not= d=&noti; e=&#65&#66; f='&bogus;' g=&amp>"
        )
        attrs = {"a": "&amp1 &notit; &not= ©! ∉", "b": "&copycat;&&",
                 "c": "&not=", "d": "&noti;", "e": "AB", "f": "&bogus;", "g": "&"}
        missing = "missing-semicolon-after-character-reference"
        errors = [missing, missing, "unexpected-character-in-unquoted-attribute-value",
                  missing, "unknown-named-character-reference", missing]
        self.assertEqual(tokenize(source), ([["StartTag", "x", attrs]], errors))

    def test_attribute_eof(self):
        for tail in (b" x", b" x ", b" x=", b" x='v", b' x="v', b" x=v", b" x='v'", b" x=&noti"):
            with self.subTest(tail=tail):
                self.assertEqual(tokenize(b"before<a" + tail),
                                 ([["Character", "before"]], ["eof-in-tag"]))
        self.assertEqual(tokenize(b"<a x X"), ([], ["duplicate-attribute", "eof-in-tag"]))

    def test_long_attributes(self):
        name = "a" * 16384
        value = "雪" * 16384
        source = f"<a {name}='{value}' {name}b=2 {name.upper()}=3><a {name}=4>"
        self.assertEqual(tokenize(source.encode()), ([
            ["StartTag", "a", {name: value, name + "b": "2"}],
            ["StartTag", "a", {name: "4"}],
        ], ["duplicate-attribute"]))

    def test_attribute_chunk_boundaries(self):
        markup = "<x A = '&notit;' a=2 b=\"&NotEqualTilde;\" c=&#65; />"
        attrs = {"a": "&notit;", "b": "≂\u0338", "c": "A"}
        for split in range(1, len(markup)):
            prefix = "x" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + markup).encode()),
                                 ([["Character", prefix], ["StartTag", "x", attrs, True]],
                                  ["duplicate-attribute"]))

    def test_script_data(self):
        prefix = "A&amp;<!--<ScRiPt/>&#65;\0</script>--></scriptX>"
        source = (prefix + "</sCrIpT><b>&amp;").encode()
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, initial="script", last_tag="script", psi=psi), ([
                    ["Character", prefix.replace("\0", "�")], ["EndTag", "script"],
                    ["StartTag", "b", {}], ["Character", "&"],
                ], ["unexpected-null-character"]))

    def test_script_eof(self):
        for tail in ("", "-", "--", "<", "</", "</SCRIPT", "<scr", "<script>", "<script></s"):
            source = "<!--" + tail
            with self.subTest(tail=tail):
                self.assertEqual(tokenize(source.encode(), initial="script", last_tag="script"),
                                 ([["Character", source]], ["eof-in-script-html-comment-like-text"]))
        for source in ("<", "</", "</sCrIpT", "<!", "<!-", "<!---->", "<!--<script>-->"):
            with self.subTest(source=source):
                self.assertEqual(tokenize(source.encode(), initial="script", last_tag="script"),
                                 ([["Character", source]], []))
        self.assertEqual(tokenize(b"<!--</script ", initial="script", last_tag="script"),
                         ([["Character", "<!--"]], ["eof-in-tag"]))

    def test_script_boundaries(self):
        escaped = "<!--<SCRIPT\t></ScRiPt/><!--"
        tail = escaped + "</script><p>"
        for split in range(1, len(tail)):
            prefix = "x" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + tail).encode(), initial="script", last_tag="script"),
                                 ([["Character", prefix + escaped], ["EndTag", "script"],
                                   ["StartTag", "p", {}]], []))

    def test_text_elements(self):
        source = "A&copy;<b>雪\0</TeXtAreA!></TeXtArEa><p>&amp;".encode()
        for initial, prefix in (("rcdata", "A©"), ("rawtext", "A&copy;")):
            expected = [
                ["Character", prefix + "<b>雪�</TeXtAreA!>"], ["EndTag", "textarea"],
                ["StartTag", "p", {}], ["Character", "&"],
            ]
            for psi in (False, True):
                with self.subTest(psi=psi, initial=initial):
                    self.assertEqual(tokenize(source, initial=initial, last_tag="TextArea", psi=psi),
                                     (expected, ["unexpected-null-character"]))

    def test_text_prefix_recovery(self):
        def rcdata(source):
            return tokenize(source.encode(), initial="rcdata", last_tag="title")

        for source in ("<", "</", "</Ti", "</TitLE", "</TitleX>", "</title!>",
                       "</title\u00a0>", "</title" + "x" * 16384):
            with self.subTest(source=source[:30]):
                self.assertEqual(rcdata(source), ([["Character", source]], []))
        self.assertEqual(rcdata("</Ti&copy;<<</T</tiTle/>"),
                         ([["Character", "</Ti©<<</T"], ["EndTag", "title"]],
                          ["end-tag-with-trailing-solidus"]))
        self.assertEqual(rcdata("&amp</title bad=x>"),
                         ([["Character", "&"], ["EndTag", "title"]],
                          ["missing-semicolon-after-character-reference", "end-tag-with-attributes"]))
        for delimiter in (" ", "\n", "\t", "\f", "/"):
            with self.subTest(delimiter=delimiter):
                self.assertEqual(rcdata("pre</title" + delimiter),
                                 ([["Character", "pre"]], ["eof-in-tag"]))
        self.assertEqual(tokenize(b"</title><p>", initial="rcdata"),
                         ([["Character", "</title><p>"]], []))

    def test_text_element_boundaries(self):
        tail = "</StYl</sTyLe\r\n><i>"
        for split in range(1, len(tail)):
            prefix = "x" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + tail).encode(), initial="rawtext", last_tag="style"),
                                 ([["Character", prefix + "</StYl"], ["EndTag", "style"],
                                   ["StartTag", "i", {}]], []))

    def test_plaintext(self):
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(b"<p>\r\n&amp;\0</p>", initial="plaintext", psi=psi),
                                 ([["Character", "<p>\n&amp;�</p>"]], ["unexpected-null-character"]))

    def test_cdata(self):
        source = b"\0<&amp;]x]]z]]]]><p a>&amp;"
        expected = [["Character", "\0<&amp;]x]]z]]"], ["StartTag", "p", {"a": ""}], ["Character", "&"]]
        for psi in (False, True):
            with self.subTest(psi=psi):
                self.assertEqual(tokenize(source, initial="cdata", psi=psi), (expected, []))
        for suffix in ("", "]", "]]", "]]]", "]>", "]]x"):
            with self.subTest(suffix=suffix):
                data = "a" + suffix
                self.assertEqual(tokenize(data.encode(), initial="cdata"),
                                 ([["Character", data]], ["eof-in-cdata"]))
        for split in range(1, 5):
            prefix = "x" * (4096 - split)
            with self.subTest(split=split):
                self.assertEqual(tokenize((prefix + "]]]><x>").encode(), initial="cdata"),
                                 ([["Character", prefix + "]"], ["StartTag", "x", {}]], []))
        self.assertEqual(tokenize(b"<![CDATA[x]]>"),
                         ([["Comment", "[CDATA[x]]"]], ["cdata-in-html-content"]))

    def test_no_implicit_command(self):
        for args in ([], ["token"], ["tokens", "extra"], ["preprocess-extra"],
                     ["tokens", "cdata", "extra"], ["preprocess", "cdata"],
                     ["tokens", "rcdata", ""], ["tokens", "rawtext", "x!"],
                     ["tokens", "rcdata", "ninechars"], ["tokens", "rcdata", "title", "extra"]):
            result = run([BINARY, *args], cwd=ROOT, input=b"x", stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (64, b""))


if __name__ == "__main__":
    unittest.main()
