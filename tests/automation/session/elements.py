from struct import pack
from subprocess import PIPE, run
import unittest

from .wire import COMMAND, READY, UNSUPPORTED, opening


class ElementsTests(unittest.TestCase):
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
