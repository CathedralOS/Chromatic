"""Check the native one-pass search against an explicitly sorted focus order."""
from itertools import product
from struct import pack
from subprocess import PIPE, run
import unittest

from .wire import COMMAND, READY, UNSUPPORTED, opening


def destination(indices, source, backward):
    # The caller supplies an enabled source. None denotes disabled.
    eligible = [i for i, value in enumerate(indices) if value is not None and value >= 0]
    if indices[source] < 0:
        order = sorted([*eligible, source])
    else:
        order = sorted(eligible, key=lambda i: (indices[i] == 0, indices[i]))
    target = order.index(source) + (-1 if backward else 1)
    return order[target] if 0 <= target < len(order) else None


def snapshot(indices, active):
    records = bytearray()
    for i, value in enumerate(indices):
        flags = 1 + 4 * (value is None) + 16 * (i == active)
        records.extend(pack(">IBII", i + 4, flags, 0, 0))
    return bytes(1) + opening(records)


class TabOrderTests(unittest.TestCase):
    def test_three_control_orders(self):
        for indices in product((None, -1, 0, 1, 2), repeat=3):
            with self.subTest(indices=indices):
                html = ''.join('<input type=checkbox disabled>' if value is None else
                               f'<input type=checkbox tabindex={value}>' for value in indices)
                request = opening(html.encode()) + b'S'
                expected = READY + snapshot(indices, None)
                active = None
                for source in range(3):
                    for command in (b'j', b'k'):
                        request += command + pack(">I", source + 4) + b'S'
                        if indices[source] is None:
                            expected += UNSUPPORTED
                        else:
                            active = destination(indices, source, command == b'k')
                            expected += READY
                        expected += snapshot(indices, active)
                result = run(COMMAND, input=request + b'Q', stdout=PIPE, check=True, timeout=5)
                self.assertEqual(result.stdout, expected)
