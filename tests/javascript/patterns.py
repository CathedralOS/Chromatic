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

    # Annex B permits incomplete quantifier prefixes and stray closing
    # delimiters as literals only without the Unicode modes.
    legacy = (']', '}', '{', '{}', '{,3}', 'a{1, x}', 'a{1,2,3}', 'a{1_2}', 'a{3', 'a{{2}', 'a{2}}')
    for flags, body in product(('', 'g', 'u', 'v', 'giu', 'dsv'), legacy):
        yield 'legacy', f'/{body}/{flags}', 'u' in flags or 'v' in flags

    # Target all permutations of the three scoped flags, repeated flags,
    # disallowed global-only flags and a missing modifier on either side.
    parts = ('', 'i', 'm', 's', 'im', 'mi', 'ms', 'sm', 'is', 'si',
             'ims', 'ism', 'mis', 'msi', 'sim', 'smi', 'ii', 'mm', 'ss', 'd', 'g', 'u', 'v', 'y')
    for enable, disable in product(parts, repeat=2):
        flags = enable + disable
        invalid = not flags or len(set(flags)) != len(flags) or bool(set(flags) - set('ims'))
        yield 'scoped', f'/(?{enable}-{disable}:a)/', invalid
    for flags in parts:
        invalid = len(set(flags)) != len(flags) or bool(set(flags) - set('ims'))
        yield 'scoped', f'/(?{flags}:a)/', invalid

if __name__ == '__main__':
    raise SystemExit(verify("compare.javascript_patterns", cases()))
