from struct import pack
from subprocess import PIPE, run
import unittest

from .wire import COMMAND, READY, UNSUPPORTED, opening


class LinksTests(unittest.TestCase):
    def test_links_in_document_order(self):
        source = ('<a href="../a b?x=1&amp;y=2">A &amp; B</a>'
                  '<a aria-label="雪" href="Http://0x7f.1:80">Other</a>').encode()
        base = b"https://EXAMPLE.org:443/dir/file#frag"
        query = b"J" + opening(base)
        request = opening(source) + b"J" + opening(b"") + query + b"S" + query + b"Q"
        result = run(COMMAND, input=request, stdout=PIPE, timeout=5, check=True)
        name, href = b"A & B", b"https://example.org/a%20b?x=1&y=2"
        first = pack(">III", 4, len(name), len(href)) + name + href
        name, href = "雪".encode(), b"http://127.0.0.1/"
        second = pack(">III", 6, len(name), len(href)) + name + href
        response = b"\0" + opening(first + second)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + response + UNSUPPORTED + response)

    def test_link_after_parser_storage_release(self):
        # Force the provisional tag buffer to grow before opening a page.
        source = b"<a id='" + b"x" * 262144 + b"' href='https://h/'>Go</a>"
        query = b"J" + opening(b"")
        response = b"\0" + opening(pack(">III", 4, 2, 10) + b"Gohttps://h/")
        result = run(COMMAND, input=opening(source) + query + query + b"Q",
                     stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + response * 2)

    def test_empty_and_absolute_links(self):
        for source, base, href in (
            (b"<main>No links</main>", b"", None),
            (b"<a href=''>X</a>", b"https://h:443/p?x#y", b"https://h/p?x"),
            (b"<a href='https://H:443/./a'>X</a>", b"", b"https://h/a"),
        ):
            with self.subTest(source=source):
                request = opening(source) + b"J" + opening(base) + b"Q"
                result = run(COMMAND, input=request, stdout=PIPE, timeout=5, check=True)
                payload = pack(">III", 4, 1, len(href)) + b"X" + href if href else b""
                self.assertEqual(result.stdout, READY + b"\0" + opening(payload))

    def test_link_rejections_are_atomic(self):
        query = b"J" + opening(b"https://h/")
        first = b"<a href='/'>First</a>"
        for extra in (b"<script></script>", b"<base href='/'>", b"<div hidden></div>",
                      b"<a href='/' target=_blank>X</a>", b"<a href='/' download>X</a>",
                      b"<a href='/'><span>X</span></a>", b"<a href='/'> X</a>",
                      b"<a href='javascript:void(0)'>X</a>", b"<a href='//a:b@h/'>X</a>",
                      b"<a href='file:///tmp'>X</a>", b"<a>X</a>", b"<a href='/'></a>",
                      b"<a href='" + b"x" * 8192 + b"'>X</a>"):
            with self.subTest(extra=extra[:50]):
                result = run(COMMAND, input=opening(first + extra) + query * 2 + b"Q",
                             stdout=PIPE, timeout=5, check=True)
                self.assertEqual(result.stdout, READY + UNSUPPORTED * 2)

    def test_link_budget(self):
        source = b"<a href='https://h/'>X</a>"
        query = b"J" + opening(b"")
        for count in (256, 257):
            result = run(COMMAND, input=opening(source * count) + query + b"Q",
                         stdout=PIPE, timeout=5, check=True)
            payload = b"".join(pack(">III", 4 + i * 2, 1, 10) + b"Xhttps://h/" for i in range(count))
            response = b"\0" + opening(payload) if count == 256 else UNSUPPORTED
            self.assertEqual(result.stdout, READY + response)

    def test_link_base_and_framing(self):
        source = opening(b"<div></div>")
        for base in (b"bad", b"https://h/\xff", b"https://a@h", b"file:///p"):
            with self.subTest(base=base):
                result = run(COMMAND, input=source + b"J" + opening(base) + b"J" + opening(b""),
                             stdout=PIPE, timeout=5, check=True)
                self.assertEqual(result.stdout, READY + UNSUPPORTED + READY)
        for invalid in (b"", pack(">I", 3) + b"PQ", pack(">I", 8193)):
            result = run(COMMAND, input=source + b"J" + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_template_link_isolation(self):
        source = (b'<body><template><template><a href="https://hidden/">Hidden</a>'
                  b'</template></template><a href="https://shown/">Shown</a>')
        result = run(COMMAND, input=opening(source) + b"J" + opening(b"") + b"Q",
                     stdout=PIPE, timeout=5, check=True)
        href = b"https://shown/"
        record = pack(">III", 10, 5, len(href)) + b"Shown" + href
        self.assertEqual(result.stdout, READY + b"\0" + opening(record))
