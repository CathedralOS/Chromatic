"""Probe raw and escaped identifier positions without executing declarations."""
import json

from ..corpus import INVENTORY
from .reference import capture, compile_bodies

# Unicode 18 DerivedCoreProperties.txt at the Strings pin. Exercise
# Other_ID_Start, an ID_Start/XID_Start difference, supplementary
# characters, the Small Seal boundary, a joiner and a combining mark.
PROPERTIES = [
    (0x2118, True, True), (0x037A, True, True), (0x03C0, True, True), (0x10400, True, True),
    (0x3D000, True, True), (0x3FC3F, True, True), (0x3FC40, False, False),
    (0x200D, False, True), (0x0301, False, True), (0x1F4A9, False, False),
]


def examples():
    for point, start, part in PROPERTIES:
        for prefix, valid in [("", start), ("a", part)]:
            for text in [chr(point), f"\\u{{{point:x}}}"]:
                yield f"var {prefix}{text};", None if valid else "SyntaxError"


def main():
    cases = list(examples())
    scripts = [text for text, _ in cases]
    unit = next(item for item in INVENTORY["units"] if item["id"] == "javascript.identifier_reference")
    mismatched = False
    for name, outcomes in (("chromium_script", capture(scripts)), ("firefox_function", compile_bodies(scripts))):
        differences = []
        for (script, expected), observed in zip(cases, outcomes, strict=True):
            if observed != expected:
                differences.append([script, expected, observed])
        counts = {"total": len(cases), "passed": len(cases) - len(differences), "failed": len(differences),
                  "skipped": 0, "unrun": 0}
        print(json.dumps({"probe": name, **counts, "differences": differences}))
        if counts != unit["baseline"][name] or differences != unit["differences"]:
            mismatched = True
    return int(mismatched)


if __name__ == "__main__":
    raise SystemExit(main())
