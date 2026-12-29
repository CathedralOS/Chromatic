"""Offline state transitions and failure modes beyond html5lib test1."""
from subprocess import PIPE, run
import unittest

from html5lib import BINARY, ROOT, decode


def tokenize(source, *, psi=False, status=0):
    command = ["omega", "run", "build.omg", "--"] if psi else [BINARY]
    result = run([*command, "tokens"], cwd=ROOT, input=source, stdout=PIPE, timeout=60)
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

    def test_unsupported(self):
        for data in (b"<?pi>", b"<h a>", b"&amp;", b"<!DOCTYPE html>", b"<!dOcTyPe h>", b"<a/b>"):
            with self.subTest(data=data):
                tokenize(data, status=65)

    def test_no_implicit_command(self):
        for args in ([], ["token"], ["tokens", "extra"], ["preprocess-extra"]):
            result = run([BINARY, *args], cwd=ROOT, input=b"x", stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (64, b""))


if __name__ == "__main__":
    unittest.main()
