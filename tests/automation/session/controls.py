from struct import pack
from subprocess import PIPE, run
import unittest

from .wire import COMMAND, READY, UNSUPPORTED, opening


class ControlsTests(unittest.TestCase):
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
