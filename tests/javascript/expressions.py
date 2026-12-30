"""Compare trusted expression syntax without executing generated code."""
from itertools import product

from .syntax_reference import verify


def cases():
    binary = ('**', '*', '/', '%', '+', '-', '<<', '>>', '>>>', '<', '>', '<=', '>=',
              'in', 'instanceof', '==', '!=', '===', '!==', '&', '^', '|', '&&', '||', '??')
    for left, right in product(binary, repeat=2):
        pair = {left, right}
        mixed = '??' in pair and bool(pair & {'&&', '||'})
        yield 'flat', f'a {left} b {right} c', mixed
        yield 'left', f'(a {left} b) {right} c', False
        yield 'right', f'a {left} (b {right} c)', False

    prefixes = ('+', '-', '!', '~', 'typeof', 'void')
    for prefix, op in product(prefixes, binary):
        # Exponentiation requires an UpdateExpression to the left.
        yield 'prefix', f'{prefix} a {op} b', op == '**'
        yield 'prefix', f'({prefix} a) {op} b', False
        yield 'prefix', f'a {op} {prefix} b', False
    for outer, inner in product(prefixes, repeat=2):
        yield 'prefix', f'{outer} {inner} a ** b', True
        yield 'prefix', f'a ** {outer} {inner} b', False
    for prefix, target in product(prefixes, ('x', 'o.x', 'o[f()]', '(x)', 'f().x')):
        yield 'prefix', f'{prefix} {target} = y', True
        yield 'prefix', f'({prefix} {target}).x = y', False
    for prefix, left, right in product(prefixes, ('??', '&&', '||'), ('??', '&&', '||')):
        mixed = (left == '??') != (right == '??')
        yield 'prefix', f'a {left} {prefix} b + x {right} c', mixed

    targets = ('x', '(x)', '((x))', 'a.b', 'a[b + c]', '(a[b])', '(a + b).x',
               'f().x', 'new C().x', '(x = y).z', '(x, y)[k]')
    restricted = ('eval', '(eval)', 'arguments', '(arguments)')
    values = ('1', 'null', 'this', 'new C', 'new ns.C', '(a, b)', '(x = y)', '(x + y)', '(a && b)')
    assignment = ('=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '>>>=',
                  '&=', '|=', '^=', '&&=', '||=', '??=')
    for strict, target, op in product((False, True), targets + restricted + values, assignment):
        prefix = "'use strict'; " if strict else ''
        invalid = target in values or (strict and target in restricted)
        yield 'strict' if strict else 'sloppy', f'{prefix}{target} {op} x', invalid

    # Each arm starts an AssignmentExpression. A comma is legal
    # inside a call or group but cannot close an unfinished middle arm.
    arms = ('a', 'a = 1', 'a += 2', 'a && b', 'a ?? b', 'a || b',
            'a ? b : c', '(a, b)', 'f(a, b)', 'o[a, b]')
    for test, yes, no in product(('x', 'x || y', 'x ?? y', '!x', 'x + y'), arms, arms):
        yield 'conditional', f'{test} ? {yes} : {no}', False
    for arm in arms:
        yield 'conditional', f'x ? {arm}', True
        yield 'conditional', f'x ? {arm} :', True
        yield 'conditional', f'x ? {arm}, y : z', True
        yield 'conditional', f'(x ? {arm} : y) = z', True
        yield 'conditional', f'(x ? y : {arm}).z = w', False
    for op, left in product(assignment, ('a', 'o.x', 'a + b', 'null')):
        invalid = left in ('a + b', 'null')
        yield 'conditional', f'x ? {left} {op} y : z', invalid
        yield 'conditional', f'x ? y : {left} {op} z', invalid

    # Only parse these import calls. No loader or evaluation is involved.
    specifiers = ("'m'", 'x', 'f(x,y)', '(a,b)', 'x ? y : z', 'o[x,y]', 'import(x)', '/x/')
    options = ('', ',', ', opts', ', opts,', ', f(a,b)', ', a = b', ', ...opts', ',,', ', x, y')
    for name, suffix in product(specifiers, options):
        invalid = suffix in (', ...opts', ',,', ', x, y')
        call = f'import({name}{suffix})'
        yield 'import', call, invalid
        yield 'import', f'f({call}, z)', invalid
        yield 'import', f'{call}.x = y', invalid
        yield 'import', f'{call} = y', True
        yield 'import', f'new {call}.C', True
    for name in specifiers:
        yield 'import', f'import(...{name})', True


if __name__ == '__main__':
    raise SystemExit(verify("compare.javascript_expressions", cases()))
