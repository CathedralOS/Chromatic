"""Compare trusted generated syntax without executing generated code."""
from collections import Counter
from hashlib import sha256
import json

from ..corpus import INVENTORY
from .native import BATCH, NATIVE, parse
from .reference import capture, compile_bodies


def baseline(rows):
    scripts = [text for _, text, _ in rows]
    if len(set(scripts)) != len(scripts):
        raise ValueError("Duplicate syntax fixture")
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


def verify(unit_id, cases):
    unit = next(item for item in INVENTORY["units"] if item["id"] == unit_id)
    rows = list(cases)
    inputs = baseline(rows)
    if inputs != unit["inputs"]:
        raise ValueError(f"{unit_id} corpus drift {inputs}")
    counts, failures = compare(rows)
    print(json.dumps(dict(inputs=inputs, counts=counts, differences=failures)))
    if any(row["backend"] == "native" for row in failures):
        return 1
    return int(counts != unit["baseline"] or failures != unit.get("differences", []))
