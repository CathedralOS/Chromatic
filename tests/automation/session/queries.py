from struct import pack
from subprocess import PIPE, run
import unittest

from .wire import COMMAND, READY, UNSUPPORTED, opening


class QueriesTests(unittest.TestCase):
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
