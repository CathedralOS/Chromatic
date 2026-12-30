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


if __name__ == '__main__':
    raise SystemExit(verify("compare.javascript_expressions", cases()))
