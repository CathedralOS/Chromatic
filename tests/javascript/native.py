"""Parse the pinned Test262 Script corpus without running a harness or a browser."""
from collections import Counter
from hashlib import sha256
import json
from struct import Struct
from subprocess import PIPE, run

from ..corpus import INVENTORY, ROOT, UPSTREAM
from .compile import sources

NATIVE = ["build/tests/script/script_probe"]
PSI = ["omega", "run", "--profile", "script_probe", "tests/omega/javascript/build.omg"]
WORD = Struct(">I")
RESPONSE = Struct(">BI")
LABELS = ("SyntaxError", None, "unsupported")
BATCH = 1024
LIMIT = 8192


def pack(sources):
    if not 1 <= len(sources) <= BATCH:
        raise ValueError("Invalid Script batch size")
    batch = bytearray(WORD.pack(len(sources)))
    for source in sources:
        if len(source) > LIMIT:
            raise ValueError("Script exceeds the probe capacity")
        batch += WORD.pack(len(source))
        batch += source
    return batch


def unpack(sources, data):
    if len(data) != RESPONSE.size * len(sources):
        raise ValueError("Incomplete Script response")
    for source, (code, offset) in zip(sources, RESPONSE.iter_unpack(data), strict=True):
        if code >= len(LABELS) or offset > len(source) or (code == 1 and offset != len(source)):
            raise ValueError("Invalid Script response")
        yield LABELS[code], offset


def parse(command, sources):
    data = run(command, cwd=ROOT, input=pack(sources), stdout=PIPE, timeout=300, check=True).stdout
    return list(unpack(sources, data))


def framing():
    single = WORD.pack(1)
    for broken in [b"", WORD.pack(0), WORD.pack(BATCH + 1), single, single + WORD.pack(2) + b"x",
                   single + WORD.pack(LIMIT + 1), single + single + b"\xff", pack([b""]) + b"x"]:
        result = run(NATIVE, cwd=ROOT, input=broken, stdout=PIPE, timeout=10)
        if result.returncode != 65:
            raise ValueError("Expected malformed input rejection")
    # Ensure strict mode and source positions cannot leak between frames.
    scripts = [b"'use strict';var eval", b"var eval", b"", b" " * LIMIT, b"if(x){}", b"class C{}", b"with(x){}", b"var"]
    if parse(NATIVE, scripts) != [("SyntaxError", 17), (None, 8), (None, 0), (None, LIMIT),
                                  (None, 7), (None, 9), ("unsupported", 0), ("SyntaxError", 3)]:
        raise ValueError("Script framing or isolation changed")


def summarize(cases, outcomes, negatives):
    counts = {"negatives": Counter(), "controls": Counter()}
    digest = sha256()
    failures = []
    for (path, mode, expected, _), (actual, offset) in zip(cases, outcomes, strict=True):
        kind = "controls" if expected is None else "negatives"
        if actual == "unsupported":
            status = "unsupported"
        elif expected == actual:
            status = "passed"
        else:
            status = "failed"
            failures.append([path, mode, expected, actual, offset])
        counts[kind][status] += 1
        trace = json.dumps([path, mode, expected, actual, offset], separators=(",", ":"))
        digest.update((trace + "\n").encode())
        print(trace)
    if not counts["controls"] or not 0 < sum(counts["negatives"].values()) <= negatives:
        raise ValueError("Invalid Test262 Script denominators")
    report = {}
    for kind, totals in counts.items():
        ran = sum(totals.values())
        total = negatives if kind == "negatives" else ran
        report[kind] = {"total": total, "passed": totals["passed"], "failed": totals["failed"],
                        "unsupported": totals["unsupported"], "skipped": 0, "unrun": total - ran}
    return {**report, "outcomes_sha256": digest.hexdigest(), "failures": failures}


def sample(cases, outcomes):
    # Two short, stable examples per observed (expectation, outcome) pair.
    # These are agreement checks, never an estimate of suite coverage.
    groups = {}
    for i, ((path, mode, expected, source), (actual, _)) in enumerate(zip(cases, outcomes, strict=True)):
        groups.setdefault((expected, actual), []).append((len(source.encode("utf-8")), path, mode, i))
    return sorted(item[3] for group in groups.values() for item in sorted(group)[:2])


def main():
    framing()
    pin = UPSTREAM["test262"]
    cases = list(sources(pin, ROOT / "build/corpus/test262"))
    inputs = [source.encode("utf-8") for _, _, _, source in cases]
    outcomes = []
    for index in range(0, len(inputs), BATCH):
        outcomes.extend(parse(NATIVE, inputs[index:index + BATCH]))
    summary = summarize(cases, outcomes, pin["inventory"]["variants_by_phase"]["parse"])
    indices = sample(cases, outcomes)
    results = parse(PSI, [inputs[i] for i in indices])
    differences = []
    for i, result in zip(indices, results, strict=True):
        if result != outcomes[i]:
            differences.append([*cases[i][:2], list(outcomes[i]), list(result)])
    summary["psi_sample"] = {"total": len(indices), "agreed": len(indices) - len(differences),
                             "failed": len(differences), "unrun": 0, "differences": differences}
    print(json.dumps({"sample": [cases[i][:2] for i in indices]}))
    print(json.dumps({"backend": "native", "phase": "parse", "revision": pin["commit"], **summary}))
    unit = next(item for item in INVENTORY["units"] if item["id"] == "javascript.native_script_parse")
    if differences or summary != unit["baseline"]:
        raise ValueError("Test262 native Script outcomes changed")


if __name__ == "__main__":
    main()
