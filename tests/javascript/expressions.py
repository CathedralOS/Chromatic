"""Compare trusted expression syntax without executing generated code."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json

from ..corpus import INVENTORY
from .native import BATCH, NATIVE, parse
from .reference import capture, compile_bodies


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


def baseline(rows):
    scripts = [text for _, text, _ in rows]
    if len(set(scripts)) != len(scripts):
        raise ValueError("Duplicate expression fixture")
    return {
        "total": len(rows), "invalid": sum(invalid for _, _, invalid in rows),
        "groups": dict(Counter(group for group, _, _ in rows)),
        "sha256": sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest(),
    }


def compare(rows):
    scripts = [text for _, text, _ in rows]
    native = []
    for i in range(0, len(rows), BATCH):
        native.extend(parse(NATIVE, [text.encode() for text in scripts[i:i + BATCH]]))
    chromium = capture(scripts)
    # Firefox parses a FunctionBody. These cases avoid Script-only syntax,
    # return, new.target and other context-sensitive productions.
    firefox = compile_bodies(scripts)
    counts = {}
    failures = []
    for name, actual in (('native', [status for status, _ in native]),
                         ('chromium', chromium), ('firefox_body', firefox)):
        failed = unsupported = 0
        for (group, source, invalid), outcome in zip(rows, actual, strict=True):
            expected = 'SyntaxError' if invalid else None
            if outcome == expected:
                continue
            if outcome == 'unsupported':
                unsupported += 1
            else:
                failed += 1
            failures.append(dict(backend=name, group=group, source=source, expected=expected, actual=outcome))
        counts[name] = dict(passed=len(rows) - failed - unsupported, failed=failed,
                            unsupported=unsupported, unrun=0)
    return counts, failures


def main():
    unit = next(item for item in INVENTORY["units"] if item["id"] == "compare.javascript_expressions")
    rows = list(cases())
    inputs = baseline(rows)
    if inputs != unit["inputs"]:
        raise ValueError(f"Expression corpus drift {inputs}")
    counts, failures = compare(rows)
    print(json.dumps(dict(inputs=inputs, counts=counts, differences=failures)))
    return int(counts != unit["baseline"] or bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
