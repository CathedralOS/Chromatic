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

    # Nested groups and assertions close independently. Only a legacy
    # lookahead allows a trailing quantifier under Annex B.
    prefixes = ('?=', '?!', '?<=', '?<!')
    bodies = ('', '(?:x|y)+', '(?=z)', '(?<!q)')
    for flag, prefix, body, suffix in product(('', 'u', 'v'), prefixes, bodies, quantifiers):
        legacy_lookahead = not flag and prefix in ('?=', '?!')
        yield 'lookaround', f'/({prefix}{body}){suffix}/{flag}', bool(suffix) and not legacy_lookahead

    # A malformed fixed-width escape leaves the letter and its suffix
    # in legacy mode. Braced code points instead expose a possible
    # decimal quantifier there, so test a second quantifier as well.
    fixed = (r'\x00', r'\xFf', r'\x2A', r'\x5b', r'\u0029', r'\uD800',
             r'\uDFFF', r'\uD800\uDC00', r'\0', r'\cA', r'\cz')
    malformed = (r'\x', r'\xA', r'\xQ0', r'\u', r'\uAAA', r'\uAAG0')
    for flag, body, suffix in product(('', 'u', 'v'), fixed + malformed, ('', '+', '{2,3}')):
        yield 'character', f'/{body}{suffix}/{flag}', bool(flag) and body in malformed

    braced = ('0', '10', 'A', '1F600', '10FFFF', 'D800', '000000000F', '110000', 'FFFFFFFF', '', 'Z', '1,2', '2,1')
    for flag, digits, suffix in product(('', 'u', 'v'), braced, ('', '+')):
        if flag:
            invalid = not digits or digits == 'Z' or ',' in digits or int(digits, 16) > 0x10FFFF
        else:
            repeated_count = bool(suffix) and (digits.isdecimal() or digits == '1,2')
            invalid = digits == '2,1' or repeated_count
        yield 'character', f'/\\u{{{digits}}}{suffix}/{flag}', invalid

    for flag, body in product(('u', 'v'), (r'\c', r'\c_', r'\c9', r'\01', r'\09')):
        yield 'character', f'/{body}/{flag}', True

    # ASCII ordering is the same for code points and UTF-16 units.
    # Include an inner slash, an opening bracket and dash endpoints.
    endpoints = (' ', '!', '-', '/', '0', '9', 'A', 'Z', '[', 'a', 'z')
    for flag, invert, low, high in product(('', 'u'), ('', '^'), endpoints, endpoints):
        yield 'class', f'/[{invert}{low}-{high}]+/{flag}', ord(low) > ord(high)
    bodies = ('', '^', '-', '--', '---', 'a-', '-a', 'a-zA-Z', 'a-b-c', '[', '^^', '()|*?')
    for flag, body in product(('', 'u'), bodies):
        yield 'class', f'/[{body}]/{flag}', False

    # The last unit of a pair is the lower endpoint in legacy mode.
    # The first unit is the upper endpoint. Unicode mode uses the scalar.
    singles = {r'\0': 0, r'\cA': 1, r'\b': 8, r'\t': 9, r'\n': 10, r'\f': 12,
               r'\r': 13, r'\-': 45, r'\x41': 65, r'\u0041': 65, r'\\': 92,
               r'\]': 93, r'\uD800': 0xD800, r'\uFFFF': 0xFFFF}
    pair = r'\uD83D\uDE00'
    sets = (r'\d', r'\D', r'\w', r'\W', r'\s', r'\S')
    for flag in ('', 'u'):
        values = dict(singles)
        if flag:
            values.update({r'\u{1F601}': 0x1F601, r'\u{10FFFF}': 0x10FFFF})
        left = {**values, pair: 0x1F600 if flag else 0xDE00}
        right = {**values, pair: 0x1F600 if flag else 0xD83D}
        for low, high in product((*left, *sets), (*right, *sets)):
            invalid = bool(flag) if low in sets or high in sets else left[low] > right[high]
            yield 'class_escape', f'/[{low}-{high}]/{flag}', invalid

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
    # Exact spellings from the pinned ECMA-262 tables listed in the inventory.
    points = """
        AHex ASCII ASCII_Hex_Digit Alpha Alphabetic Any Assigned Bidi_C Bidi_Control Bidi_M
        Bidi_Mirrored CI CWCF CWCM CWKCF CWL CWT CWU Case_Ignorable Cased Changes_When_Casefolded
        Changes_When_Casemapped Changes_When_Lowercased Changes_When_NFKC_Casefolded
        Changes_When_Titlecased Changes_When_Uppercased DI Dash Default_Ignorable_Code_Point Dep
        Deprecated Dia Diacritic EBase EComp EMod EPres Emoji Emoji_Component Emoji_Modifier
        Emoji_Modifier_Base Emoji_Presentation Ext ExtPict Extended_Pictographic Extender Gr_Base Gr_Ext
        Grapheme_Base Grapheme_Extend Hex Hex_Digit IDC IDS IDSB IDST IDS_Binary_Operator
        IDS_Trinary_Operator ID_Continue ID_Start Ideo Ideographic Join_C Join_Control LOE
        Logical_Order_Exception Lower Lowercase Math NChar Noncharacter_Code_Point Pat_Syn Pat_WS
        Pattern_Syntax Pattern_White_Space QMark Quotation_Mark RI Radical Regional_Indicator SD STerm
        Sentence_Terminal Soft_Dotted Term Terminal_Punctuation UIdeo Unified_Ideograph Upper Uppercase
        VS Variation_Selector White_Space XIDC XIDS XID_Continue XID_Start space
    """.split()
    strings = """
        Basic_Emoji Emoji_Keycap_Sequence RGI_Emoji RGI_Emoji_Flag_Sequence RGI_Emoji_Modifier_Sequence
        RGI_Emoji_Tag_Sequence RGI_Emoji_ZWJ_Sequence
    """.split()
    for flag, escape, name in product(('u', 'v'), ('p', 'P'), points + strings):
        invalid = name in strings and (flag != 'v' or escape == 'P')
        yield 'property', f'/\\{escape}{{{name}}}/{flag}', invalid

    # Unicode properties may occur in ordinary Unicode classes as
    # members. They cannot be either endpoint of a character range.
    for escape, name in product(('p', 'P'), points + strings):
        atom = f'\\{escape}{{{name}}}'
        for body in (atom, f'{atom}-z', f'A-{atom}'):
            yield 'class_property', f'/[{body}]/u', name in strings or body != atom


if __name__ == '__main__':
    raise SystemExit(verify("compare.javascript_patterns", cases()))
