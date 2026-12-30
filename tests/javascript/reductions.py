"""Local reductions of Script discrepancies. Never call a constructed function."""
import json

from ..corpus import INVENTORY
from ..reference.firefox import firefox
from .compile import capture

# Keep controls for unescaped resource declarations and ordinary rejection.
CONTROLS = ["let a=0", "let = ;", "{using a=null}", "async function g(){await using a=null}"]
CALLS = ["for (f() in o);", "for (f() of o);", "f() -= 0", "f()--", "--f()", "f()=0", "(f()) -= 0", "(f())=0"]
RESOURCES = [
    r"async function g(){\u0061wait using a=null}",
    r"async function g(){await \u0075sing a=null}",
    r"for(\u0075sing a of o);",
    r"for(\u0075sing a=null;;);",
    r"{\u0075sing a=null}",
]


def compile_bodies(cases):
    with firefox() as browser:
        page = browser.new_page(java_script_enabled=False, offline=True)
        return page.evaluate("""inputs => inputs.map(text => {
            try {
                new Function(text);
                return null;
            } catch (error) {
                return error.name;
            }
        })""", cases)


def main():
    reduced = ['"use strict";' + item for item in CALLS + RESOURCES] + RESOURCES
    cases = CONTROLS + reduced
    expected = [None, "SyntaxError", None, None] + ["SyntaxError"] * len(reduced)
    unit = next(item for item in INVENTORY["units"] if item["id"] == "javascript.parse_reductions")
    failed = False
    for name, outcomes in (("chromium_script", capture(cases)), ("firefox_function", compile_bodies(cases))):
        errors = []
        for index, (source, actual, wanted) in enumerate(zip(cases, outcomes, expected, strict=True)):
            if actual != wanted:
                errors.append({"index": index, "source": source, "expected": wanted, "actual": actual})
        counts = {"total": len(cases), "passed": len(cases) - len(errors), "failed": len(errors), "unrun": 0}
        print(json.dumps({"probe": name, **counts, "differences": errors}))
        if counts != unit["baseline"][name]:
            failed = True
        known = [None] * len(reduced) if name == "chromium_script" else ["SyntaxError"] * len(reduced)
        if outcomes != expected[:len(CONTROLS)] + known:
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
