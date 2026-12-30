"""Compare file URL constructors to Node offline. Never open fixture paths."""
from itertools import product
import json

from ..corpus import INVENTORY
from .transport import native, reference


def inputs():
    segments = (
        "", "a", "..", "../a", "./a", "C:", "D|", "D|tail", "c:/z", "e|/a/../b",
        "D:/..", "C|/..//a", "b/../D|/../x", "a//c:/../z", "//x", "/./x", "a/../../b/../C|/..",
        "x/..//T|/../", "a b", "user@host/", "X:65/z", "abc:", "x|/..", "x:/..//..",
        "c|/../d|/../y", r"a\b", "x%7C/%2e%2e/z", "x?y#z", "%23", r"\\xy\b",
    )
    tails = ("", "?a=b", "?x='a'#t", "#f")
    absolute = (
        "file:", "file:/", "file:\\", "file://", "file:///", "file://HOST/",
        "FiLe://localhost/", "file://[::1]/", "file://127.1/", "file:////",
    )
    relative = ("", "file:", "/", "//", "\\", "file:/", "file://")
    bases = (
        "file://host/", "file://localhost/dir/app", "file:///C:", "file://host/C:",
        "file:///C:/x/y", "file://H/D:/x/y?q#r", "file:////x", "file:/a:/b",
        "file://[::1]/a", "file:a/../x", "file:///C:a/p",
    )
    for prefix, segment, tail in product(absolute, segments, tails):
        yield prefix + segment + tail, None
    for prefix, segment, tail, base in product(relative, segments, tails, bases):
        yield prefix + segment + tail, base


def main():
    pairs = list(inputs())
    failures = unrun = invalid = 0
    for i in range(0, len(pairs), 4000):
        group = pairs[i:i + 4000]
        expected = reference("node", group)
        rows = [row for j in range(0, len(group), 200)
                for row in native("native", group[j:j + 200])]
        for pair, want, row in zip(group, expected, rows, strict=True):
            invalid += int(want.get("failure", False))
            if row is None:
                print(f"UNRUN {pair!r}")
                unrun += 1
            elif row != want:
                print(f"FAIL {pair!r} expected {want!r}, got {row!r}")
                failures += 1
    counts = dict(total=len(pairs), distinct=len(set(pairs)), node_invalid=invalid,
                  passed=len(pairs) - failures - unrun, failed=failures, unrun=unrun)
    print(json.dumps(counts))
    unit = next(u for u in INVENTORY["units"] if u["id"] == "compare.file_urls")
    return int(not pairs or failures or unrun or counts != unit["baseline"])


if __name__ == "__main__":
    raise SystemExit(main())
