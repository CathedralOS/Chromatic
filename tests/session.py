"""Native session framing and lifetime tests, with no reference browser."""
import os
from select import select
from struct import pack, unpack
from subprocess import PIPE, Popen, run
import time
import unittest

from rendering.png import decode
from corpus import ROOT

COMMAND = [ROOT / "build/chromatic", "session"]
READY = bytes(5)
UNSUPPORTED = pack(">BI", 65, 0)
DOCUMENT = b'<!doctype html><!--PQ\x00P--><body style="background-color:#005580">'


def opening(document):
    return pack(">I", len(document)) + document


def exact(stream, length):
    deadline = time.monotonic() + 15
    data = bytearray()
    while len(data) < length:
        if not select([stream], [], [], max(0, deadline - time.monotonic()))[0]:
            raise TimeoutError("No session response")
        part = os.read(stream.fileno(), length - len(data))
        if not part:
            raise EOFError("Truncated response")
        data.extend(part)
    return bytes(data)


class SessionTests(unittest.TestCase):
    def test_title(self):
        for html, expected in [
            (b"<p>No title", b""),
            (b"<title> </title><title>Later</title>", b""),
            (b"<template><title>Hidden</title></template><title>Live</title>", b"Live"),
            (b"<title>  A&#12;B\t &amp; C\n&#13;D&nbsp;</title>", b"A B & C D\xc2\xa0"),
            (b"<title>\xef\xbb\xbf" + b" " * 70000 + b"Q</title>", b"\xef\xbb\xbf Q"),
            (b"<title>" + b"x" * 65536 + b"  </title>", b"x" * 65536),
        ]:
            with self.subTest(html=html[:50]):
                result = run(COMMAND, input=opening(html) + b"IIQ", stdout=PIPE, timeout=5, check=True)
                self.assertEqual(result.stdout, READY + (b"\0" + opening(expected)) * 2)
        long = b"<title>" + b"x" * 65535 + b" y</title>"
        result = run(COMMAND, input=opening(long) + b"IF" + opening(b"p") + b"Q",
                     stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + READY)

    def test_document_queries(self):
        source = b"<table><div id=Q></div></table><template><div id=Q></div></template>"
        command = b"F" + opening(b"table, #q, div")
        # Foster parenting puts the later div before the earlier table.
        expected = opening(pack(">IIII", 5, 3, 4, 4))
        requests = command + b"F" + opening(b"#absent") + command + b"Q"
        result = run(COMMAND, input=opening(source) + requests, stdout=PIPE,
                     timeout=5, check=True)
        self.assertEqual(result.stdout, READY + b"\0" + expected + READY + b"\0" + expected)

    def test_fragment_target(self):
        source = opening(b'<p id=anchor>Text')
        target = b'Z' + opening(b'anchor')
        query = b'M' + opening(b':target')
        expected = b'\0' + opening(pack('>II', 4, 3))
        commands = (query + target + query + b'Z' + opening(b'\xff') + query
                    + b'Z' + opening(b'') + query + b'Q')
        result = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY * 3 + expected + UNSUPPORTED + expected + READY * 2)
        for invalid in (target[:-1], b'Z' + pack('>I', 1025)):
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_elements_by_class(self):
        def classes(names):
            return b'c' + opening(names)
        source = opening(b'<svg class="a B"></svg><div class=a></div>')
        commands = classes(b'b a') + classes(b'\xff') + classes(b' \t') + classes(b'a a') + b'Q'
        result = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + b'\0' + opening(pack('>II', 4, 3))
                         + UNSUPPORTED + READY + b'\0' + opening(pack('>IIII', 4, 3, 5, 4)))
        for invalid in (classes(b'x')[:-1], b'c' + pack('>I', 1025)):
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_elements_by_tag(self):
        def tags(name):
            return b'W' + opening(name)
        source = opening(b'<svg><path/></svg><path></path>')
        commands = tags(b'PATH') + tags(b'\xff') + tags(b'') + tags(b'path') + b'Q'
        result = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + b'\0' + opening(pack('>II', 6, 5))
                         + UNSUPPORTED + READY + b'\0' + opening(pack('>IIII', 5, 4, 6, 5)))
        for invalid in (tags(b'path')[:-1], b'W' + pack('>I', 1025)):
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_elements_by_namespace(self):
        def find(uri, local):
            return b'U' + opening(uri) + opening(local)
        source = opening(b'<svg><path/></svg><path></path>')
        svg = b'http://www.w3.org/2000/svg'
        commands = (find(svg, b'path') + find(b'', b'*') + find(b'\xff', b'Q')
                    + find(svg, b'\xff') + find(b'*', b'path') + b'Q')
        result = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + b'\0' + opening(pack('>II', 5, 4))
                         + READY + UNSUPPORTED * 2 + b'\0' + opening(pack('>IIII', 5, 4, 6, 5)))
        for invalid in (find(svg, b'path')[:-1], b'U' + pack('>I', 1025),
                        b'U' + opening(svg) + pack('>I', 1025)):
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_exact_id(self):
        source = opening(b'<svg id=X viewbox="0 0 8 8"></svg><p id=x><i id=X>')
        def by_id(key):
            return b'Y' + opening(key)
        def attribute(name):
            return b'V' + pack('>I', 4) + opening(name)
        commands = (by_id(b'') + by_id(b'X') + attribute(b'viewBox') + attribute(b'viewbox')
                    + by_id(b'\xff') + by_id(b'x') + by_id(b'x\0') + b'Q')
        reply = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(reply.stdout, READY * 2 + b'\0' + opening(pack('>II', 4, 3)) +
                         b'\0' + opening(b'\1' + b'0 0 8 8') + b'\0' + opening(b'\0') +
                         UNSUPPORTED + b'\0' + opening(pack('>II', 5, 4)) + READY)
        for invalid in (by_id(b'X')[:-1], b'Y' + pack('>I', 1025)):
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_query_within(self):
        source = opening(b'<p></p><main><i></i><b></b></main><i></i><div>' + b'<br>' * 257 + b'</div>')
        def scoped(command, node, selector):
            return command + pack('>I', node) + opening(selector)
        commands = (scoped(b'q', 5, b'*') + scoped(b'f', 5, b'body > :scope > *') +
                    scoped(b'f', 5, b':scope, p, main + i') + scoped(b'f', 6, b'*') +
                    scoped(b'q', 0, b'i') + scoped(b'f', 9999, b'i') + scoped(b'f', 5, b'i, [') +
                    scoped(b'f', 9, b'br') + scoped(b'q', 9, b'br') + b'IQ')
        reply = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(reply.stdout, READY + b'\0' + opening(pack('>II', 6, 5)) +
                         b'\0' + opening(pack('>IIII', 6, 5, 7, 6)) + READY * 2 +
                         UNSUPPORTED * 4 + b'\0' + opening(pack('>II', 10, 9)) + READY)
        for partial in (b'q', b'f\0\0', b'f' + pack('>I', 1048577), b'q' + pack('>II', 5, 1025)):
            result = run(COMMAND, input=source + partial, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_closest(self):
        source = opening(b'<main><div>gap<i></i></div></main><div></div>')
        def closest(node, selector):
            return b'l' + pack('>I', node) + opening(selector)
        commands = (closest(7, b':scope') + closest(7, b'main, div') + closest(7, b'main > :scope') +
                    closest(7, b':root') + closest(6, b'*') + closest(0, b'i') + closest(7, b'*, [') +
                    closest(7, b'main') + b'Q')
        reply = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        def found(node, position):
            return b'\0' + opening(pack('>II', node, position))
        self.assertEqual(reply.stdout, READY + found(7, 5) + found(5, 4) + READY + found(1, 0) +
                         UNSUPPORTED * 3 + found(4, 3))
        for partial in (b'l', b'l\0\0', b'l' + pack('>I', 1048577), b'l' + pack('>II', 7, 1025)):
            result = run(COMMAND, input=source + partial, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_matches_element(self):
        source = opening(b'<main id=m><p></p><i></i></main>' + b'<br>' * 257)
        def matches(node, selector):
            return b'm' + pack('>I', node) + opening(selector)
        subject = b'\0' + opening(pack('>II', 6, 5))
        commands = (matches(6, b':root > body > main > p + :scope') + matches(6, b':scope > i') +
                    matches(6, b'*') + matches(0, b'*') + matches(1048576, b'xyz') +
                    matches(6, b'*, [') + matches(6, b'') + matches(6, b'i') + b'IQ')
        reply = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(reply.stdout, READY + subject + READY + subject + UNSUPPORTED * 4 + subject + READY)
        for partial in (b'', b'\0\0', pack('>I', 1048577), pack('>II', 6, 1025), pack('>II', 6, 3) + b'IQ'):
            result = run(COMMAND, input=source + b'm' + partial, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_first_match(self):
        source = opening(b'<table><div id=Q></div></table>' + b'<br>' * 257)
        def first(selector):
            return b'M' + opening(selector)
        commands = (first(b'table, div') + first(b'#absent') + first(b'*, [') +
                    b'F' + opening(b'br') + first(b'br') + b'Q')
        reply = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(reply.stdout, READY + b'\0' + opening(pack('>II', 5, 3)) + READY +
                         UNSUPPORTED * 2 + b'\0' + opening(pack('>II', 6, 5)))
        commands = first(b'p') + first(b'p, :checked()') + first(b'svg[id]') + b'IQ'
        reply = run(COMMAND, input=opening(b'<p><svg id=mark></svg>') + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(reply.stdout, READY + b'\0' + opening(pack('>II', 4, 3))
                         + UNSUPPORTED + b'\0' + opening(pack('>II', 5, 4)) + READY)
        for invalid in (b'', pack('>I', 3) + b'PQ', pack('>I', 1025)):
            result = run(COMMAND, input=source + b'M' + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_element_text(self):
        source = opening(b"<div>A<span>B</span>C</div>D")
        def get(node):
            return b"G" + pack(">I", node)
        commands = get(0) + get(5) + get(1048576) + get(6) + get(4)
        result = run(COMMAND, input=source + commands + b"Q", stdout=PIPE,
                     timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED * 3 +
                         b"\0" + opening(b"B") + b"\0" + opening(b"ABC"))
        for invalid in [get(4)[:length] for length in range(1, 5)] + [get(1048577), get(0xffffffff)]:
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_element_text_rejects_detached_nodes(self):
        source = opening(b"<div><template><b>hidden</b></template>live</div>")
        # 5 is the template host, 6 its fragment, 7 the detached b.
        commands = b"".join(b"G" + pack(">I", i) for i in (7, 6, 5, 4))
        result = run(COMMAND, input=source + commands + b"Q", stdout=PIPE,
                     timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED * 2 + READY +
                         b"\0" + opening(b"live"))

    def test_attribute_frames(self):
        source = opening(b"<p title=a&amp;b hidden><template><i id=x></i></template>")

        def get(node, name):
            return b"V" + pack(">I", node) + opening(name)

        commands = (get(7, b"id") + get(0, b"Q") + get(4, b"none") +
                    get(4, b"hidden") + get(4, b"TITLE"))
        result = run(COMMAND, input=source + commands + b"Q", stdout=PIPE,
                     timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED * 2 +
                         b"\0" + opening(b"\0") + b"\0" + opening(b"\1") +
                         b"\0" + opening(b"\1a&b"))
        complete = get(4, b"title")
        for invalid in [complete[:i] for i in range(1, len(complete))] + [b"V" + pack(">II", 4, 1025)]:
            result = run(COMMAND, input=source + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_namespace_frames(self):
        source = opening(b'<svg xlink:href="x" href="y"></svg>')
        def get(node, uri, name):
            return b'N' + pack('>I', node) + opening(uri) + opening(name)
        plain = get(4, b'', b'href')
        linked = get(4, b'http://www.w3.org/1999/xlink', b'href')
        commands = (get(0, b'Q', b'PQ') + get(4, b'\xff', b'Q') +
                    get(4, b'', b'\xff') + linked + plain + b'Q')
        reply = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(reply.stdout, READY + UNSUPPORTED * 3 +
                         b'\0' + opening(b'\1x') + b'\0' + opening(b'\1y'))
        for malformed in (linked[:7], linked[:-1], b'N' + pack('>II', 4, 1025),
                          b'N' + pack('>III', 4, 0, 1025)):
            result = run(COMMAND, input=source + malformed, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_find_does_not_activate_controls(self):
        source = opening(b"<input type=checkbox>")
        search = b"F" + opening(b"input")
        hit = b"\0" + opening(pack(">II", 4, 3))
        click = b"C" + pack(">I", 4)
        snapshot = b"\0" + opening(pack(">IBII", 4, 1, 0, 0))
        reply = run(COMMAND, input=source + search + click + b"S" + search + click + b"Q",
                    stdout=PIPE, check=True, timeout=5)
        self.assertEqual(reply.stdout, READY + hit + UNSUPPORTED + snapshot + hit + READY)

    def test_find_limits_and_recovery(self):
        source = opening(b"<br>" * 256)
        full = b"F" + opening(b" " * 1022 + b"br")
        expected = b"\0" + opening(b"".join(pack(">II", i + 4, i + 3) for i in range(256)))
        commands = full + b"F" + opening(b"*") + b"F" + opening(b"") + b"F" + opening(b"[Q]PS") + full
        result = run(COMMAND, input=source + commands + b"Q", stdout=PIPE,
                     timeout=5, check=True)
        self.assertEqual(result.stdout, READY + expected + UNSUPPORTED * 3 + expected)
        for invalid in (b"", pack(">I", 3) + b"PQ", pack(">I", 1025)):
            result = run(COMMAND, input=source + b"F" + invalid, stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_linked_offline_session(self):
        # Tree slots here are document, doctype, html, head and link.
        source = b'<!doctype html><link rel=stylesheet href="style"><body><div></div>'
        css = b"body{background-color:navy}div{background-color:red;height:8px}"
        sheet = pack(">I", 4) + opening(css)
        linked = [COMMAND[0], "linked"]
        rendered = run(linked, input=opening(source) + pack(">I", 1) + sheet + b"PPQ",
                       capture_output=True, check=True, timeout=15).stdout
        inline = b"<!doctype html><style>" + css + b"</style><body><div></div>"
        expected = run(COMMAND, input=opening(inline) + b"PPQ", capture_output=True, check=True, timeout=15).stdout
        self.assertGreater(len(expected), 2_000_000)
        self.assertEqual(rendered, expected)
        for bad in (b"", pack(">I", 0), pack(">I", 9), pack(">III", 1, 2, 0),
                    pack(">III", 1, 4, 65537), pack(">I", 1) + sheet[:-1],
                    pack(">I", 2) + sheet + sheet, pack(">III", 1, 999, 0)):
            result = run(linked, input=opening(source) + bad, capture_output=True, timeout=5)
            self.assertIn(result.returncode, (64, 65))
            self.assertEqual(result.stdout, b"")

    def test_command_boundaries(self):
        with Popen(COMMAND, stdin=PIPE, stdout=PIPE, bufsize=0) as child:
            try:
                # Fragments of the header and HTML can arrive on separate reads.
                for byte in opening(DOCUMENT):
                    child.stdin.write(bytes([byte]))
                self.assertEqual(exact(child.stdout, 5), READY)
                for _ in range(2):
                    child.stdin.write(b"P")
                    status, size = unpack(">BI", exact(child.stdout, 5))
                    self.assertEqual((status, size), (0, 1443663))
                    self.assertEqual(decode(exact(child.stdout, size), 800, 600),
                                     bytes.fromhex("005580") * 800 * 600)
                child.stdin.write(b"Q")
                self.assertEqual(child.wait(timeout=5), 0)
                self.assertEqual(child.stdout.read(), b"")
            finally:
                if child.poll() is None:
                    child.kill()

    def test_coalesced_commands(self):
        source = b"<!doctype html><!--" + b"Q\r\nP" * 2050 + b"-->"
        png = run([COMMAND[0], "png"], input=source, stdout=PIPE, timeout=10, check=True).stdout
        response = run(COMMAND, input=opening(source) + b"PPQ", stdout=PIPE,
                       timeout=15, check=True).stdout
        self.assertEqual(response, READY + 2 * (pack(">BI", 0, len(png)) + png))

    def test_unsupported_is_recoverable(self):
        for source in (b"", b"<input>", b"<!doctype html>text",
                       b'<!doctype html PUBLIC "html"><div>',
                       b'<!doctype html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN"><div>'):
            with self.subTest(source=source):
                result = run(COMMAND, input=opening(source) + b"PP", stdout=PIPE,
                             timeout=10, check=True)
                self.assertEqual(result.stdout, READY + UNSUPPORTED * 2)

    def test_control_records(self):
        source = '<input aria-label="A &amp; B" value="雪"><input checked type=checkbox>'.encode()
        result = run(COMMAND, input=opening(source) + b"SPSQ", stdout=PIPE, timeout=5, check=True)
        label, value = b"A & B", "雪".encode()
        first = pack(">IBII", 4, 0, len(label), len(value)) + label + value
        second = pack(">IBII", 5, 3, 0, 0)
        response = pack(">BI", 0, len(first + second)) + first + second
        self.assertEqual(result.stdout, READY + response + UNSUPPORTED + response)

    def test_flat_names_preserve_values_and_record_boundaries(self):
        source = (b'<input placeholder=" " value="A  B"><input aria-label=" PSQ\t &#13; Q " type=checkbox>'
                  b'<input placeholder="X\nY" value="  "><input aria-placeholder="X\nY">')
        records = (pack(">IBII", 4, 0, 2, 4) + b"  A  B"
                   + pack(">IBII", 5, 1, 7, 0) + b" PSQ Q "
                   + pack(">IBII", 6, 0, 2, 2) + b"XY  "
                   + pack(">IBII", 7, 0, 3, 0) + b"X Y")
        response = pack(">BI", 0, len(records)) + records
        result = run(COMMAND, input=opening(source) + b"SSQ", stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + response * 2)

    def test_snapshot_charset_labels(self):
        for html, query in ((b"<input aria-label=Task>", b"S"),
                            (b"<a href='https://h/'>Link</a>", b"J" + opening(b""))):
            def snapshot(label):
                source = b"<meta charset='" + label + b"'>" + html
                return run(COMMAND, input=opening(source) + query + b"Q",
                           stdout=PIPE, timeout=5, check=True).stdout

            expected = snapshot(b"utf-8")
            self.assertEqual(expected[:len(READY) + 1], READY + b"\0")
            for label in (b"Utf8", b"unicode-1-1-utf-8", b"unicode11utf8",
                          b"unicode20utf8", b" \tX-Unicode20Utf8\r\n", b"uTf&#45;8"):
                with self.subTest(html=html, label=label):
                    self.assertEqual(snapshot(label), expected)
            for label in (b"ascii", b"utf-16", b"utf-8\v", b"latin1", b"", b"unknown"):
                with self.subTest(html=html, label=label):
                    self.assertEqual(snapshot(label), READY + UNSUPPORTED)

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

    def test_template_control_isolation(self):
        source = (b'<body><input><template id=ignored><input><input type=checkbox>'
                  b'</template><input type=checkbox>')
        # IDs 7 and 8 belong to the detached fragment. Request them
        # directly, including a framed edit, then act on visible ID 9.
        hidden = (b"B" + pack(">I", 7) + b"T" + pack(">I", 7) + opening(b"SQ")
                  + b"C" + pack(">I", 8) + b"K" + pack(">I", 8))
        visible = b"B" + pack(">I", 9) + b"C" + pack(">I", 9)
        request = opening(source) + b"S" + hidden + b"S" + visible + b"SQ"
        result = run(COMMAND, input=request, stdout=PIPE, timeout=5, check=True)

        def snapshot(flags):
            records = pack(">IBII", 4, 0, 0, 0) + pack(">IBII", 9, flags, 0, 0)
            return b"\0" + opening(records)

        bounds = b"\0" + opening(pack(">IIII", 197, 11, 13, 13))
        self.assertEqual(result.stdout, READY + snapshot(1) + UNSUPPORTED * 4
                         + snapshot(1) + bounds + READY + snapshot(19))

    def test_template_link_isolation(self):
        source = (b'<body><template><template><a href="https://hidden/">Hidden</a>'
                  b'</template></template><a href="https://shown/">Shown</a>')
        result = run(COMMAND, input=opening(source) + b"J" + opening(b"") + b"Q",
                     stdout=PIPE, timeout=5, check=True)
        href = b"https://shown/"
        record = pack(">III", 10, 5, len(href)) + b"Shown" + href
        self.assertEqual(result.stdout, READY + b"\0" + opening(record))

    def test_required_value(self):
        node = pack('>I', 4)
        missing = b'M' + opening(b'input:required:invalid')
        original = b'M' + opening(b'input[value=x]')
        hit = b'\0' + opening(pack('>II', 4, 3))
        # Accepted edits publish only the committed result. A refused insert
        # leaves both the value and its validity unchanged.
        source = opening(b'<input required value=x>')
        snapshot = b'\0' + opening(pack('>IBII', 4, 0, 0, 1) + b'x')
        commands = (missing + b'SD' + node + missing + original + b'T' + node + opening(b'\n')
                    + missing + b'T' + node + opening(b' ') + missing + b'A' + node + missing + b'Q')
        result = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY * 2 + snapshot + READY + hit * 2 + UNSUPPORTED
                         + hit + READY * 3 + hit)

    def test_checked_query_state(self):
        source = opening(b'<input type=checkbox checked>')
        first = b'M' + opening(b':checked')
        all_checked = b'F' + opening(b':checked')
        original = b'F' + opening(b'[checked]')
        node = pack('>I', 4)
        hit = b'\0' + opening(pack('>II', 4, 3))
        snapshot = b'\0' + opening(pack('>IBII', 4, 3, 0, 0))
        commands = (first + b'C' + node + b'SC' + node + first + all_checked + original
                    + b'K' + node + all_checked + first + b'Q')
        result = run(COMMAND, input=source + commands, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + hit + UNSUPPORTED + snapshot + READY
                         + READY * 2 + hit + READY + hit * 2)

        # A failed projection can leave partial rows. Selectors still read markup.
        source = opening(b'<input type=checkbox><div hidden></div><input type=checkbox checked>')
        result = run(COMMAND, input=source + b'S' + first + b'Q', stdout=PIPE, timeout=5,
                     check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + b'\0' + opening(pack('>II', 6, 5)))

    def test_focus_requires_an_enabled_projected_control(self):
        source = opening(b'<input readonly value=a><input type=checkbox><input disabled>')

        def focus(index):
            return b'O' + pack('>I', index)

        def snapshot(index):
            text = pack('>IBII', 4, 8 + 16 * (index == 4), 0, 1) + b'a'
            box = pack('>IBII', 5, 1 + 16 * (index == 5), 0, 0)
            disabled = pack('>IBII', 6, 4, 0, 0)
            return bytes(1) + opening(text + box + disabled)

        # Before the first snapshot even a valid index has no authority.
        invalid = b''.join(map(focus, (0, 1, 6, 999)))
        actions = focus(4) + b'S' + focus(4) + invalid + b'S' + focus(5) * 2 + b'SQ'
        result = run(COMMAND, input=source + actions, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0) + READY
                         + UNSUPPORTED * 4 + snapshot(4) + READY * 2 + snapshot(5))

    def test_blur_requires_a_projected_target_and_clears_only_its_focus(self):
        source = opening(b'<input readonly><input type=checkbox checked><input disabled>')

        def blur(index):
            return b'o' + pack('>I', index)

        def snapshot(focused):
            text = pack('>IBII', 4, 8 + 16 * focused, 0, 0)
            box = pack('>IBII', 5, 3, 0, 0)
            disabled = pack('>IBII', 6, 4, 0, 0)
            return bytes(1) + opening(text + box + disabled)

        invalid = b''.join(map(blur, (0, 1, 6, 999)))
        actions = blur(4) + b'SO' + pack('>I', 4) + invalid + blur(5) + b'S' + blur(4) * 2 + b'SQ'
        result = run(COMMAND, input=source + actions, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(False) + READY
                         + UNSUPPORTED * 4 + READY + snapshot(True) + READY * 2 + snapshot(False))

    def test_tab_preserves_focus_on_invalid_request_or_destination(self):
        oversized = b'x' * 4097
        source = opening(b'<input><input disabled><input type=checkbox><input value="' + oversized + b'">')

        def snapshot(active):
            return bytes(1) + opening(
                pack('>IBII', 4, 16 * (active == 4), 0, 0) +
                pack('>IBII', 5, 4, 0, 0) +
                pack('>IBII', 6, 1 + 16 * (active == 6), 0, 0) +
                pack('>IBII', 7, 0, 0, len(oversized)) + oversized)

        def key(code, target):
            return code + pack('>I', target)

        forward = key(b'j', 4)
        invalid = b''.join(key(code, index) for code in (b'j', b'k') for index in (0, 1, 5, 999))
        actions = (forward + b'S' + forward + b'S' + invalid + b'S' + key(b'k', 6) + b'S'
                   + key(b'j', 6) + b'S' + key(b'k', 4) + b'SQ')
        result = run(COMMAND, input=source + actions, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0) + READY + snapshot(6)
                         + UNSUPPORTED * 8 + snapshot(6) + READY + snapshot(4)
                         + UNSUPPORTED + snapshot(4) + READY + snapshot(0))

    def test_truncated_control_target(self):
        for command in (b'O', b'o', b'+', b'-', b's', b'r', b'j', b'k'):
            for size in range(4):
                result = run(COMMAND, input=opening(b'<input>') + command + bytes(size), stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_set_checked_uses_live_state_and_skips_repeated_activation(self):
        source = opening(b'<input type=checkbox checked><input type=checkbox disabled><input>')
        check = b'+' + pack('>I', 4)
        uncheck = b'-' + pack('>I', 4)
        focus = b'O' + pack('>I', 6)

        def snapshot(box, text):
            return (pack('>BI', 0, 39) + pack('>IBII', 4, box, 0, 0)
                    + pack('>IBII', 5, 5, 0, 0) + pack('>IBII', 6, text, 0, 0))

        rejected = b'-' + pack('>I', 5) + b'+' + pack('>I', 6) + b'-' + pack('>I', 999)
        actions = check + b'S' + rejected + check + b'S' + uncheck + b'S' + focus + uncheck + b'S' + check + b'SQ'
        result = run(COMMAND, input=source + actions, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(3, 0)
                         + UNSUPPORTED * 3 + READY + snapshot(3, 0) + READY + snapshot(17, 0)
                         + READY * 2 + snapshot(1, 16) + READY + snapshot(19, 0))

    def test_checkbox_commands(self):
        source = b"<input type=checkbox><input type=checkbox disabled>"
        click = b"C" + pack(">I", 4)
        space = b"K" + pack(">I", 4)
        disabled = b"C" + pack(">I", 5)
        actions = click + b"S" + disabled + click + b"S" + space + b"SQ"
        result = run(COMMAND, input=opening(source) + actions, stdout=PIPE, timeout=5, check=True)

        def snapshot(flags):
            return (pack(">BI", 0, 26) + pack(">IBII", 4, flags, 0, 0)
                    + pack(">IBII", 5, 5, 0, 0))

        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(1) + UNSUPPORTED
                         + READY + snapshot(19) + READY + snapshot(17))

    def test_text_commands(self):
        source = b"<input value=abc><input readonly>"
        field = pack(">I", 4)

        def insert(data, index=4):
            return b"T" + pack(">II", index, len(data)) + data

        # A rejected command consumes the whole payload even if its target
        # is invalid. No control byte inside text can become another request.
        bad = (insert(b"QPST", 5) + insert(b"SQQ", 999) + insert(b"x\x00P")
               + insert(b"\xf4\x90\x80\x80") + insert(b"line\nbreak"))
        keys = b"R" + field + insert(b"x") + b"A" + field + b"E" + field
        request = opening(source) + insert(b"Q") + b"S" + bad + keys + insert("雪".encode()) + b"SQ"

        def snapshot(flags, value):
            text = pack(">IBII", 4, flags, 0, len(value)) + value
            locked = pack(">IBII", 5, 8, 0, 0)
            return pack(">BI", 0, len(text + locked)) + text + locked

        result = run(COMMAND, input=request, stdout=PIPE, timeout=10, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0, b"abc") +
                         UNSUPPORTED * 5 + READY * 5 + snapshot(16, "abc雪".encode()))

    def test_single_line_initial_values_and_edit_limits(self):
        field = pack('>I', 4)
        select = b's' + field
        insert = b'T' + field

        def snapshot(flags, value):
            return bytes(1) + opening(pack('>IBII', 4, flags, 0, len(value)) + value)

        # The edit limit applies after dropping line breaks. Oversized
        # values remain readable even if a slot cannot hold them.
        for size in (4096, 4097):
            value = b'x' * size
            source = opening(b'<input value="\n' + value + b'&#13;">')
            result = run(COMMAND, input=source + b'S' + select + insert + opening(b'new') + b'SQ',
                         stdout=PIPE, timeout=5, check=True)
            final = (READY * 2 + snapshot(16, b'new') if size == 4096
                     else UNSUPPORTED * 2 + snapshot(0, value))
            self.assertEqual(result.stdout, READY + snapshot(0, value) + final)

        # Reject line breaks in user edits without publishing a dirty slot.
        source = opening(b'<input value="a\nb&#13;c">')
        result = run(COMMAND, input=source + insert + opening(b'\n') + b'S'
                     + insert + opening(b'Q') + b'SQ', stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0, b'abc')
                         + READY + snapshot(16, b'Qabc'))

    def test_select_text_preserves_selection_on_invalid_edits(self):
        source = opening(b'<input value=abc><input readonly>')
        select = b's' + pack('>I', 4)
        insert = b'T' + pack('>I', 4)

        def snapshot(flags, value):
            text = pack('>IBII', 4, flags, 0, len(value)) + value
            locked = pack('>IBII', 5, 8, 0, 0)
            return bytes(1) + opening(text + locked)

        rejected = b's' + pack('>I', 5) + insert + opening(b'bad\nedit')
        edits = insert + opening(b'x' * 4096) + select + insert + opening(b'new')
        result = run(COMMAND, input=source + select + b'S' + select + rejected + b'S' + edits + b'SQ',
                     stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0, b'abc') + READY
                         + UNSUPPORTED * 2 + snapshot(16, b'abc') + READY * 3 + snapshot(16, b'new'))

    def test_selection_reads_utf16_offsets_without_focus_or_mutation(self):
        source = opening(b'<input value=abc><input readonly><input disabled><input type=checkbox>')

        def read(index):
            return b'r' + pack('>I', index)

        def selection(start, end):
            return pack('>BIII', 0, 8, start, end)

        records = (pack('>IBII', 4, 0, 0, 3) + b'abc' + pack('>IBII', 5, 8, 0, 0)
                   + pack('>IBII', 6, 4, 0, 0) + pack('>IBII', 7, 1, 0, 0))
        snapshot = bytes(1) + opening(records)
        rejected = b''.join(read(i) for i in [0, 5, 6, 7, 0x100000])
        # IDs above the framing limit terminate the session before dispatch.
        for invalid in [0x100001, 0xffffffff]:
            bad = run(COMMAND, input=source + b'S' + read(invalid) + b'Q', stdout=PIPE, timeout=5)
            self.assertEqual((bad.returncode, bad.stdout), (65, READY + snapshot))
        target = pack('>I', 4)
        value = 'a😀e\u0301雪'.encode()
        actions = (read(4) + b'S' + read(4) + rejected + b'S'
                   + b't' + target + opening(value) + read(4) + b's' + target + read(4)
                   + b'T' + target + opening(b'bad\n') + read(4) + b'L' + target + read(4)
                   + b't' + target + opening(b'x' * 4096) + read(4) + b'Q')
        result = run(COMMAND, input=source + actions, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot + selection(0, 0)
                         + UNSUPPORTED * 5 + snapshot + READY + selection(6, 6) + READY
                         + selection(0, 6) + UNSUPPORTED + selection(0, 6)
                         + READY + selection(0, 0) + READY + selection(4096, 4096))

    def test_range_requests_validate_both_offsets_before_publication(self):
        source = opening(b'<input value=abcdef>')
        target = pack('>I', 4)
        read = b'r' + target
        insert = b'T' + target

        def select(start, end, index=4):
            return b'u' + pack('>III', index, start, end)

        def offsets(start, end):
            return pack('>BIII', 0, 8, start, end)

        def snapshot(flags, value):
            return pack('>BIIBII', 0, 13 + len(value), 4, flags, 0, len(value)) + value

        # The target and both offsets are consumed even on rejection.
        bad = select(2, 1) + select(0, 7) + select(0, 0, 100) + select(4097, 4097)
        actions = (select(0, 2) + b'S' + select(1, 4) + bad + read
                   + insert + opening(b'x' * 4094) + read + b'S'
                   + insert + opening(b'XY') + read + b'S'
                   + select(1, 3) + insert + opening(b'') + read + b'SQ')
        result = run(COMMAND, input=source + actions, stdout=PIPE, timeout=5, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0, b'abcdef')
                         + READY + UNSUPPORTED * 4 + offsets(1, 4) + UNSUPPORTED
                         + offsets(1, 4) + snapshot(16, b'abcdef') + READY
                         + offsets(3, 3) + snapshot(16, b'aXYef')
                         + READY * 2 + offsets(1, 1) + snapshot(16, b'aef'))

        command = select(1, 3)
        for size in range(1, len(command)):
            result = run(COMMAND, input=source + command[:size], stdout=PIPE, timeout=5)
            self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_replace_field(self):
        def replace(value, index=4):
            return b"t" + pack(">II", index, len(value)) + value

        def snapshot(flags, value):
            return pack(">BIIBII", 0, 13 + len(value), 4, flags, 0, len(value)) + value

        # Reject an unprojected handle, malformed text and stale indices
        # without interpreting any bytes in the payload as commands.
        bad = replace(b"tSQ", 100) + replace(b"\xed\xa0\x80") + replace(b"a\rb") + replace(b"t\x00Q")
        limit = "雪".encode() * 1365 + b"!"
        insert = b"T" + pack(">II", 4, 1) + b"?"
        request = (opening(b"<input value=abc>") + replace(b"SQ") + b"S" + bad + b"S"
                   + replace(limit) + b"S" + replace(b"tSQ") + insert + b"S" + replace(b"") + b"SQ")
        result = run(COMMAND, input=request, stdout=PIPE, timeout=10, check=True)
        self.assertEqual(result.stdout, READY + UNSUPPORTED + snapshot(0, b"abc")
                         + UNSUPPORTED * 4 + snapshot(0, b"abc") + READY + snapshot(16, limit)
                         + READY * 2 + snapshot(16, b"tSQ?") + READY + snapshot(16, b""))

    def test_long_edit_session(self):
        field = pack(">I", 4)
        edit = b"T" + field + pack(">I", 1) + b"aA" + field
        packet = opening(b"<input>") + b"S" + edit * 5000 + b"SQ"
        result = run(COMMAND, input=packet, stdout=PIPE, timeout=30, check=True)
        initial = pack(">BIIBII", 0, 13, 4, 0, 0, 0)
        focused = pack(">BIIBII", 0, 13, 4, 16, 0, 0)
        self.assertEqual(result.stdout, READY + initial + READY * 10000 + focused)

    def test_malformed_text_frame(self):
        for command in (b"T", b"t"):
            for suffix in (b"", bytes(5), pack(">II", 4, 2) + b"a", pack(">II", 4, 4097)):
                with self.subTest(command=command, suffix=suffix):
                    result = run(COMMAND, input=opening(b"<input>") + command + suffix, stdout=PIPE, timeout=5)
                    self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_opening_errors(self):
        for data in (b"", bytes(1), bytes(2), bytes(3), pack(">I", 1),
                     pack(">I", 4097) + b" " * 4096, pack(">I", 1048577), b"\xff" * 4):
            with self.subTest(prefix=data[:4], size=len(data)):
                result = run(COMMAND, input=data, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_maximum_document(self):
        result = run(COMMAND, input=opening(b" " * 1048576), stdout=PIPE, timeout=10, check=True)
        self.assertEqual(result.stdout, READY)

    def test_unknown_opcode_stops_session(self):
        result = run(COMMAND, input=opening(DOCUMENT) + b"XP", stdout=PIPE, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (65, READY))

    def test_extra_argument(self):
        result = run([*COMMAND, "extra"], input=b"", stdout=PIPE, timeout=5)
        self.assertEqual((result.returncode, result.stdout), (64, b""))


if __name__ == "__main__":
    unittest.main()
