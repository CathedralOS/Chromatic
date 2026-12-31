"""Evaluate a fixed corpus of closed literal expressions in independent engines."""
from collections import Counter
from hashlib import sha256
import json
from math import isnan
from struct import Struct, unpack
from subprocess import PIPE, run

from ..corpus import INVENTORY, ROOT, UPSTREAM
from .native import BATCH, LIMIT, pack

NATIVE = ["build/tests/values/value_probe"]
PSI = ["omega", "run", "--profile", "value_probe", "tests/omega/javascript/build.omg"]
RESPONSE = Struct(">B8s")
CONSTANTS = ("undefined", "null", "false", "true")


def digest(data):
    return sha256(json.dumps(data, separators=(',', ':')).encode()).hexdigest()


def evaluate(command, sources, *, script=False):
    result = run(command, cwd=ROOT, input=pack(sources), stdout=PIPE, timeout=300, check=True)
    return decode(result.stdout, sources, script=script)


def decode(data, sources, *, script=False):
    cursor = 0
    values = []
    for source in sources:
        if len(data) - cursor < RESPONSE.size:
            raise ValueError("Incomplete value batch")
        tag, payload = RESPONSE.unpack_from(data, cursor)
        cursor += RESPONSE.size
        thrown = bool(tag & 16)
        if thrown:
            if not script or tag not in (16, 17, 18, 19, 20, 24):
                raise ValueError("Invalid throw tag")
            tag -= 16
        if tag < len(CONSTANTS) and not any(payload):
            values.append(CONSTANTS[tag])
        elif tag == 4:
            values.append("NaN" if isnan(unpack(">d", payload)[0]) else payload.hex())
        elif tag in (5, 6) and int.from_bytes(payload, "big") <= len(source):
            values.append(["invalid" if tag == 5 else "unsupported", int.from_bytes(payload, "big")])
        elif tag == 7 and not any(payload):
            values.append(["limit", 0])
        elif tag == 8:
            count = int.from_bytes(payload, "big")
            stop = cursor + 2 * count
            # Addition, calls, and script evaluation can expand output beyond source length.
            # The probe owns LIMIT UTF-16 slots regardless of input size.
            capacity = LIMIT if (script or b"+" in source or b"(" in source) else min(len(source), LIMIT)
            if count > capacity or stop > len(data):
                raise ValueError("Invalid UTF-16 payload")
            values.append("s:" + data[cursor:stop].hex())
            cursor = stop
        else:
            raise ValueError("Invalid value response")
        if thrown:
            values[-1] = ["throw", values[-1]]
    if cursor != len(data):
        raise ValueError("Trailing value response")
    return values


def check_native(unit_id, cases, expected_count):
    unit = next(u for u in INVENTORY["units"] if u["id"] == unit_id)
    rows = list(cases)
    actual_digest = digest(rows)
    if len(rows) != expected_count or actual_digest != unit["inputs_sha256"]:
        raise ValueError(f"{unit_id} fixtures changed {actual_digest}")

    failures = []
    for start in range(0, len(rows), BATCH):
        batch = rows[start:start + BATCH]
        results = evaluate(NATIVE, [source.encode() for source, _ in batch])
        for (source, expected), actual in zip(batch, results, strict=True):
            if actual != expected:
                failures.append(dict(source=source, expected=expected, actual=actual))
    counts = dict(total=len(rows), passed=len(rows) - len(failures),
                  failed=len(failures), skipped=0, unrun=0)
    print(json.dumps(dict(native=counts, differences=failures)))
    return int(bool(failures) or counts != unit["baseline"])


def check_frames():
    cases = [b"1", b"2 ** 3", b"-1 ** 2", b"!" * 129 + b"0", b"null"]
    expected = ["3ff0000000000000", ["unsupported", 2], ["invalid", 3], ["limit", 0], "null"]
    cases += [b"'a\\0'", b"''", b"'\\ud800'", b"false"]
    expected += ["s:00610000", "s:", "s:d800", "false"]
    cases.append(b"''+!1+!1")
    expected.append("s:" + "falsefalse".encode("utf-16be").hex())
    oversized = RESPONSE.pack(8, (LIMIT + 1).to_bytes(8, "big")) + bytes(2 * (LIMIT + 1))
    try:
        decode(oversized, [cases[-1]])
    except ValueError:
        pass
    else:
        raise ValueError("Accepted a string beyond the probe buffer")
    header = RESPONSE.pack(8, (1).to_bytes(8, "big"))
    for malformed in (header[:-1], header, header + b"x", header + b"xyz",
                      RESPONSE.pack(8, (3).to_bytes(8, "big")) + bytes(6)):
        try:
            decode(malformed, [b"''"])
        except ValueError:
            continue
        raise ValueError("Accepted malformed value response")
    if evaluate(NATIVE, cases) != expected:
        raise ValueError("Value tags, offsets or isolation changed")


def references(unit, *, script=False):
    from ..reference.firefox import firefox

    generator = "scripts" if script else "expressions"
    capture = run(["node", f"tests/javascript/primitives/{generator}.mjs"], cwd=ROOT, stdout=PIPE,
                  timeout=60, check=True)
    data = json.loads(capture.stdout)
    rows, batches, chromium = data["rows"], data["batches"], data["chromium"]
    inputs = dict(total=len(rows), groups=dict(Counter(group for group, _ in rows)),
                  sha256=digest(rows), batches_sha256=digest(batches))
    if inputs != unit["inputs"] or len(set(source for _, source in rows)) != len(rows):
        raise ValueError(f"Primitive fixtures changed {inputs}")
    pin = UPSTREAM["chromium"]
    if chromium["revision"] != "@" + pin["commit"] or chromium["version"].split("/")[-1] != pin["version"]:
        raise ValueError("Chromium reference drift")

    # Only the digest-checked programs from the local generator reach
    # Firefox. Neither a browser result nor a page supplies any source.
    with firefox() as browser:
        page = browser.new_page(java_script_enabled=False, offline=True)
        gecko = [value for batch in batches for value in page.evaluate(batch)]
    if len(chromium["outcomes"]) != len(rows) or len(gecko) != len(rows):
        raise ValueError("Incomplete browser results")
    return rows, chromium["outcomes"], gecko


def compare(unit_id, native_command, psi_command, *, script=False):
    def valid(value):
        if isinstance(value, str):
            return True
        return (script and isinstance(value, list) and len(value) == 2
                and value[0] == "throw" and isinstance(value[1], str))

    unit = next(item for item in INVENTORY["units"] if item["id"] == unit_id)
    rows, chromium, gecko = references(unit, script=script)
    sources = [source.encode() for _, source in rows]
    differences = []
    psi_failed = 0
    passed = 0
    for start in range(0, len(rows), BATCH):
        batch = sources[start:start + BATCH]
        native = evaluate(native_command, batch, script=script)
        psi = evaluate(psi_command, batch, script=script)
        for i, (n, p) in enumerate(zip(native, psi, strict=True), start):
            c, f = chromium[i], gecko[i]
            if not valid(c) or not valid(f):
                raise ValueError("Malformed reference value")
            psi_failed += n != p
            if n == c == f == p:
                passed += 1
            else:
                differences.append(dict(source=rows[i][1], native=n, psi=p, chromium=c, firefox=f))
    baseline = dict(total=len(rows), passed=passed, failed=len(differences),
                    unrun=0, skipped=0, outcomes_sha256=digest(chromium),
                    psi_checked=len(rows), psi_failed=psi_failed, psi_unrun=0)
    print(json.dumps(dict(baseline=baseline, differences=differences)))
    return int(bool(differences) or baseline != unit["baseline"])


if __name__ == "__main__":
    check_frames()
    raise SystemExit(compare("compare.javascript_values", NATIVE, PSI))
