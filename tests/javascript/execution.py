"""Run positive raw Script variants directly in the isolated Omega evaluator."""
import json
from struct import pack

from ..corpus import INVENTORY, ROOT, UPSTREAM
from .compile import sources
from .values import evaluate

NATIVE = ["build/tests/script_value/script_value"]
PSI = ["omega", "run", "--profile", "script_value", "tests/omega/javascript/build.omg"]


def select(rows):
    for row in rows:
        if row["modes"] != ["raw"] or "negative" in row:
            continue
        if row["flags"] != ["raw"] or row["includes"]:
            raise ValueError(f"Unexpected raw Script requirements: {row['path']}")
        yield row, "raw", None


def controls():
    # Synthetic checks never contribute to the conformance denominator.
    for source in ("", ";", ";;;", "{}", "{;{}}", "// empty", "#! script\n{}"):
        yield source, "undefined"
    for source, number in [
        ("1\n2\n3", 3), ("1\r\n{2\n3}", 3), ("1/*\n*/2", 2),
        ("1\u20282\u20293", 3), ("'use strict'\n3", 3), ("{8}\n1\n+2", 3),
        ("6\n/ 2", 3), ("8\n- 4", 4), ("1\n~1", -2), ("1\n, 2", 2),
        ("true\n? 3\n: 5", 3), ("(1\n+ 2)\n4", 4),
        ("1;2;3", 3), ("1;{};;", 1), ("1;{2;{3;}}", 3), ("{1} {2}", 2),
        ("1; 2 / 4;", 0.5), ("/* ; */ 8; // ;\n -0", -0.0),
        ("'use strict'; true ? 4 : missing;", 4), ("'a'; Infinity", float("inf")),
        ("1; undefined ?? 5", 5), (";".join(["0"] * 300 + ["2"]), 2),
    ]:
        yield source, pack(">d", number).hex()
    for source, text in [
        ("'one'; {'two'}; {}", "two"), ("'a;{b}';;;", "a;{b}"),
        ("1; 'x' + ('lost', 'y'); /* } */", "xy"), ("'use strict';", "use strict"),
        ("'abc'; {'z'}", "z"), ("'first'; typeof NaN", "number"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "true; void 0; {}", "undefined"
    yield "true; false;", "false"
    yield "1; null; ;", "null"
    yield "1\n'first'\n'last'", "s:" + "last".encode("utf-16be").hex()
    yield "1\n!0", "true"
    yield "1\nmissing", ["unsupported", 2]
    yield "1\nif (true) { 2 }", pack(">d", 2).hex()
    yield "1; if (true) {}", "undefined"
    yield "1; if (true) ;", "undefined"
    yield "1; if (false) { 2 }", "undefined"
    yield "1; if (false) { 2 } else { 3 }", pack(">d", 3).hex()
    yield "1; if (true) { 2; {} } else { 3 }", pack(">d", 2).hex()
    yield "1; if (false) { 2 } else {}", "undefined"
    yield "1; if (false) { 2 } else ;", "undefined"
    yield "1; if (true) { 2; if (false) { 3 } }", "undefined"
    yield "1; if (true) { if (false) { 2 } else { 3 } } else { 4 }", pack(">d", 3).hex()
    yield "if (false) { 1 } else if (true) { 2 } else { 3 }", pack(">d", 2).hex()
    yield "if (false) { 1 } else if (false) { 2 } else { 3 }", pack(">d", 3).hex()
    yield "5; if (false) { 1 } else if (false) { 2 }", "undefined"
    yield "5; if (false) { 1 } else if (true) ;", "undefined"
    yield "if (1, 0) { 'no' } else { 'yes' }", "s:" + "yes".encode("utf-16be").hex()
    yield "if ('a' + 'b') { 'kept' } else { 'other' }", "s:" + "kept".encode("utf-16be").hex()
    yield "1; if (false) { missing }", "undefined"
    yield "1; if (true) { 2 } else { missing }", pack(">d", 2).hex()
    yield "if (false) { throw 1 } else { 4 }", pack(">d", 4).hex()
    yield "if (true) { throw 'stop' } else { 4 }", ["throw", "s:" + "stop".encode("utf-16be").hex()]
    yield "if (missing) { 2 }", ["unsupported", 4]
    yield "if (false) { var x = 1 }", ["unsupported", 13]
    yield "1\nvar x; -2 ** 3", ["invalid", 12]
    yield "1; missing; 3", ["unsupported", 3]
    yield "1; var x = 2;", ["unsupported", 3]
    for source, value in [
        ("throw undefined", "undefined"), ("throw null", "null"),
        ("throw false", "false"), ("throw /**/ true", "true"),
        ("1; throw 2;", pack(">d", 2).hex()), ("throw -0", pack(">d", -0.0).hex()),
        ("throw NaN", "NaN"), ("throw ''", "s:"),
        ("'old'; {throw 'a' + '\\ud800';} 'new'", "s:0061d800"),
        ("throw (0, 'x'); missing", "s:0078"), ("throw 1, false", "false"),
        ("1\nthrow true ? 3 : missing\n4", pack(">d", 3).hex()),
        ("throw 6\n/ 2", pack(">d", 3).hex()), ("throw 1; throw 2;", pack(">d", 1).hex()),
    ]:
        yield source, ["throw", value]
    yield "throw\n2", ["invalid", 6]
    yield "throw /*\n*/ 3", ["invalid", 12]
    yield "throw 0; -2 ** 3", ["invalid", 12]
    yield "throw missing; 3", ["unsupported", 6]
    yield "throw 1; var x", ["unsupported", 9]
    yield "throw " + "!" * 129 + "0", ["limit", 0]
    yield "1; /x/;", ["unsupported", 3]
    yield "1; -2 ** 3", ["invalid", 6]
    yield "missing; -2 ** 3", ["invalid", 12]
    yield "1; " + "!" * 129 + "0", ["limit", 0]
    yield "1; 2;", pack(">d", 2).hex()


def summarize(cases, results, total):
    if not 0 < len(cases) <= total:
        raise ValueError("Missing or inconsistent raw Script cases")
    failed, unsupported = [], []
    for (path, mode, expected, _), outcome in zip(cases, results, strict=True):
        if mode != "raw" or expected is not None:
            raise ValueError("Expected only positive raw Scripts")
        if isinstance(outcome, str):
            continue  # Every normal completion satisfies a positive raw Script.
        if outcome[0] == "unsupported":
            unsupported.append([path, outcome[1]])
        else:
            failed.append([path, *outcome])
    return {"total": total, "selected": len(cases),
            "passed": len(cases) - len(failed) - len(unsupported),
            "failed": len(failed), "unsupported": len(unsupported),
            "skipped": 0, "unrun": total - len(cases),
            "failures": failed, "unsupported_sources": unsupported}


def main():
    pin = UPSTREAM["test262"]
    unit = next(u for u in INVENTORY["units"] if u["id"] == "javascript.raw_execution")
    cases = list(sources(pin, ROOT / "build/corpus/test262", select))
    checks = list(controls())
    # No strict prefix, harness, source rewriting or injected assert calls.
    inputs = [s.encode("utf-8") for s, _ in checks] + [s.encode("utf-8") for _, _, _, s in cases]
    native = evaluate(NATIVE, inputs, script=True)
    psi = evaluate(PSI, inputs, script=True)
    if native != psi:
        raise ValueError(f"Script completion disagreement: {list(zip(native, psi, strict=True))}")
    for (source, expected), actual in zip(checks, native[:len(checks)], strict=True):
        if actual != expected:
            raise ValueError(f"Script control {source!r}: expected {expected}, got {actual}")
    results = native[len(checks):]
    summary = summarize(cases, results, pin["inventory"]["variants"])
    for (path, _, _, _), outcome in zip(cases, results, strict=True):
        print(json.dumps({"path": path, "native": outcome, "psi": outcome}))
    print(json.dumps({"revision": pin["commit"], "controls": len(checks),
                      "psi_agreed": len(results), "native": summary}))
    if summary["failed"] or not summary["passed"] or summary != unit["baseline"]:
        raise ValueError("Raw Script execution baseline changed")


if __name__ == "__main__":
    main()
