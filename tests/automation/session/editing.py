from itertools import product
from struct import pack
from subprocess import PIPE, run
import unittest

from .wire import COMMAND, READY, UNSUPPORTED, opening


class EditingTests(unittest.TestCase):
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

    def test_keyboard_extension_keeps_anchor(self):
        # Enumerate every three-key path at each caret in a short field.
        # Query after each step so reads cannot silently reverse direction.
        value = b'abcd'
        size = len(value)
        target = pack('>I', 4)
        request = bytearray(opening(b'<input value=abcd>') + b'S')
        expected = bytearray(READY + pack('>BIIBII', 0, 13 + size, 4, 0, 0, size) + value)
        for anchor in range(size + 1):
            for keys in product((b'1', b'2', b'3', b'4'), repeat=3):
                cursor = anchor
                request.extend(b'u' + target + pack('>II', anchor, anchor))
                expected.extend(READY)
                for key in keys:
                    cursor = {b'1': max(0, cursor - 1), b'2': min(size, cursor + 1),
                              b'3': 0, b'4': size}[key]
                    request.extend(key + target + b'r' + target)
                    expected.extend(READY + pack('>BIII', 0, 8, *sorted((anchor, cursor))))
        result = run(COMMAND, input=bytes(request) + b'Q', stdout=PIPE, timeout=10, check=True)
        self.assertEqual(result.stdout, bytes(expected))
