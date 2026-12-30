"""After omega build build.omg, run with -v for offline tests or --corpus for html5lib."""
from collections import Counter
from subprocess import PIPE, run, SubprocessError
import sys
import unittest

from .html5lib import BINARY, PIN, ROOT, corpus
from .tokens import tokenize


def decode_tags(stream):
    """Decode complete UTF-8 records, preserving accepted attribute order."""
    position = 0

    def field():
        nonlocal position
        end = stream.index(b"\0", position)
        value = stream[position:end].decode("utf-8")
        position = end + 1
        return value

    records = []
    while position < len(stream):
        head = field()
        if len(head) < 2 or head[0] not in "sve":
            raise ValueError(f"invalid tag header {head!r}")
        kind, name = head[0], head[1:]
        attrs = {}
        while key := field():
            if kind == "e" or key in attrs:
                raise ValueError(f"unexpected attribute {key!r} on {head!r}")
            attrs[key] = field()
        if kind == "e":
            records.append(["EndTag", name])
        else:
            records.append(["StartTag", name, attrs] + ([True] if kind == "v" else []))
    return records


def tags(source, *, psi=False):
    command = ["omega", "run", "build.omg", "--"] if psi else [BINARY]
    result = run([*command, "tags"], cwd=ROOT, input=source, stdout=PIPE,
                 timeout=60 if psi else 5, check=True)
    return decode_tags(result.stdout)


class TagTests(unittest.TestCase):
    def test_invalid_records(self):
        for data in (b"xz\0\0", b"s\0\0", b"sp", b"vp\0", b"sp\0a\0\0",
                     b"sp\0a\0x\0a\0y\0\0", b"ep\0a\0x\0\0", b"sp\0x\0\xff\0\0"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode_tags(data)

    def test_mixed(self):
        source = (
            "<!doctype html><!--<a>--><?pi?><DiV Z='first' z=lost ID='&amp;&#65;' hidden>"
            "&lt;p&gt;<Br a='雪' /><x\0y \0='\0' data=foo/></DIV bad/>"
        ).encode()
        expected = [
            ["StartTag", "div", {"z": "first", "id": "&A", "hidden": ""}],
            ["StartTag", "br", {"a": "雪"}, True],
            ["StartTag", "x�y", {"�": "�", "data": "foo/"}],
            ["EndTag", "div"],
        ]
        for psi in (False, True):
            with self.subTest(psi=psi):
                actual = tags(source, psi=psi)
                self.assertEqual(actual, expected)
                self.assertEqual(list(actual[0][2]), ["z", "id", "hidden"])

    def test_image_token_keeps_its_name(self):
        self.assertEqual(tags(b"<IMAGE alt=photo></image>"),
                         [["StartTag", "image", {"alt": "photo"}], ["EndTag", "image"]])

    def test_qualified_spelling_precedes_namespace_adjustment(self):
        records = tags(b'<svg XLINK:HREF=first xlink:href=second XML:lang=en href=other>')
        self.assertEqual(list(records[0][2].items()), [
            ('xlink:href', 'first'), ('xml:lang', 'en'), ('href', 'other')])

    def test_prefixes_splits_and_tag_reset(self):
        # Split an internal edge that already has a sibling and children.
        # Include a terminal edge, distinct UTF-8 continuations, and a
        # replacement character which also arrives as a raw NUL.
        source = (
            "<p abcd=1 x=2 abce=3 ab=4 a=5 abc=6 abcde=7 abç=8 abé=9 "
            "ab�=10 AB\0=lost ABCD=lost X=lost Abc=lost ABCE=lost abcdE=lost "
            "AB=lost A=lost abç=lost abé=lost><p abcd=next ab=last>"
        ).encode()
        expected = ["abcd", "x", "abce", "ab", "a", "abc", "abcde", "abç", "abé", "ab�"]
        for psi in (False, True):
            with self.subTest(psi=psi):
                first, second = tags(source, psi=psi)
                self.assertEqual(list(first[2].items()),
                                 [(key, str(i)) for i, key in enumerate(expected, 1)])
                self.assertEqual(second, ["StartTag", "p", {"abcd": "next", "ab": "last"}])

    def test_wide_tag(self):
        keys = ["x" * 32 + f"{i:04x}" for i in range(8192)]
        fields = [f"{key}={i}" for i, key in enumerate(keys)]
        fields.extend(f"{key.upper()}=lost" for key in reversed(keys))
        record, = tags(("<p " + " ".join(fields) + ">").encode())
        self.assertEqual(list(record[2].items()),
                         [(key, str(i)) for i, key in enumerate(keys)])

    def test_only_committed_tags(self):
        self.assertEqual(tags(b"text<!-- <p> -->&#60;b>"), [])
        for tail in (b"<", b"</", b"</div", b"<a", b"<a x", b"<a x='pending", b"<a x=1 /"):
            with self.subTest(tail=tail):
                self.assertEqual(tags(b"<p>before" + tail), [["StartTag", "p", {}]])

    def test_read_boundaries(self):
        markup = "<X-y a='&notit;' A=lost b=\"&#x96EA;🌐\" /></x-Y>".encode()
        for split in range(1, len(markup)):
            with self.subTest(split=split):
                self.assertEqual(tags(b"." * (4096 - split) + markup), [
                    ["StartTag", "x-y", {"a": "&notit;", "b": "雪🌐"}, True],
                    ["EndTag", "x-y"],
                ])

    def test_large_value_and_tag_reset(self):
        value = "雪" * 65536
        source = f"<p x='{value}' X=lost><p X=next>".encode()
        self.assertEqual(tags(source), [
            ["StartTag", "p", {"x": value}], ["StartTag", "p", {"x": "next"}],
        ])

    def test_assembly_agrees_with_event_trace(self):
        atoms = [b"no-value", b"n=1", b"N='&amp;'", b"n", b"a='&#x0;'", b"\x00='v'",
                 b"b='&notit;'", b"c='&nparsl;'", b"d=&#65;", b"e=>"]
        source = b"".join(b"<P " + first + b" " + second + b" />" for first in atoms for second in atoms)
        tokens, _ = tokenize(source)
        self.assertEqual(tags(source), [t for t in tokens if t[0] == "StartTag"])

    def test_no_extra_arguments(self):
        result = run([BINARY, "tags", "data"], input=b"<p>", stdout=PIPE, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (64, b""))


def check_corpus():
    counts = Counter()
    for pin in PIN["suites"]:
        fixtures = corpus(pin)
        if len(fixtures) != pin["cases"]:
            raise ValueError(f"unexpected fixture count for {pin['path']}")
        for index, case in enumerate(fixtures, 1):
            if "Data state" not in case.get("initialStates", ["Data state"]):
                continue
            counts["data"] += 1
            try:
                source = case["input"].encode()
            except UnicodeEncodeError:
                counts["unsupported"] += 1
                continue
            # Run even cases expecting no tags to catch leaked provisional records.
            expected = [t for t in case["output"] if t[0] in ("StartTag", "EndTag")]
            counts["tags"] += len(expected)
            counts["with_tags"] += bool(expected)
            try:
                actual = tags(source)
                if actual != expected:
                    raise ValueError(f"expected {expected!r}, got {actual!r}")
                counts["passed"] += 1
            except (SubprocessError, ValueError) as error:
                counts["failed"] += 1
                print(f"FAIL {pin['path']} #{index} {case['description']}: {error}")
    print(f"html5lib tags: {counts['data']} Data cases, {counts['passed']} passed, "
          f"{counts['failed']} failed, {counts['unsupported']} unsupported (unpaired surrogates), "
          f"{counts['tags']} expected records in {counts['with_tags']} cases")
    if (counts["data"], counts["unsupported"], counts["tags"], counts["with_tags"]) != (6704, 4, 453, 447):
        raise ValueError("Data-state tag coverage changed")
    return int(counts["failed"] != 0)


if __name__ == "__main__":
    if sys.argv[1:] == ["--corpus"]:
        raise SystemExit(check_corpus())
    unittest.main()
