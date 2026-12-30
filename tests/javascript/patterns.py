"""Generate regular expression literals without matching against input."""
from itertools import product

from .syntax_reference import verify


def cases():
    atoms = ('a', '.', r'\d', r'\/', r'\.', r'\w', '(a|b)', '(?:)', '(?:a+)', '(ab)', 'π')
    quantifiers = ('', '?', '+', '*', '??', '+?', '*?', '{1}', '{0,}', '{3,5}', '{2,3}?')
    for flags, atom, suffix in product(('', 'u', 'v'), atoms, quantifiers):
        yield 'atom', f'/^{atom}{suffix}$/{flags}', False

    for flags, assertion, suffix in product(('', 'u', 'v'), ('^', '$', r'\b', r'\B'), quantifiers):
        yield 'assertion', f'/{assertion}{suffix}/{flags}', bool(suffix)

    repeated = sorted({a + b for a, b in product(quantifiers[1:], repeat=2)})
    lazy = {q + '?' for q in ('?', '+', '*', '{1}', '{0,}', '{3,5}')}
    for suffix in repeated:
        yield 'repeated', f'/a{suffix}/', suffix not in lazy

    counts = ('0', '00', '1', '09', '10', '010', '65535', '65536', '2147483646', '2147483647', '2147483648',
              '9007199254740992', '9007199254740993', '18446744073709551616', '18446744073709551617')
    for low, high in product(counts, repeat=2):
        yield 'counted', f'/a{{{low},{high}}}/', int(low) > int(high)


if __name__ == '__main__':
    raise SystemExit(verify("compare.javascript_patterns", cases()))
