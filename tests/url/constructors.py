"""Compare offline URL constructor results to the pinned WPT data.

WPT contributors, BSD-3-Clause. Use the JSON as data only. Never request
a fixture URL. Case numbers are one-based, excluding comment strings.
"""
import argparse
from hashlib import sha256
import json

from ..corpus import INVENTORY, UPSTREAM, wpt_file
from .transport import FIELDS, REQUIRED, native, reference


def fixtures():
    suite = UPSTREAM["wpt"]["url"]
    data = json.loads(wpt_file(suite).decode("utf-8"))
    cases = []
    invalid = 0
    for item in data:
        if isinstance(item, str):
            continue
        if not isinstance(item["input"], str) or not isinstance(item["base"], (str, type(None))):
            raise ValueError("Malformed WPT URL input")
        expected = {k: v for k, v in item.items() if k not in ("input", "base", "comment", "relativeTo")}
        if expected.get("failure") is True and len(expected) == 1:
            invalid += 1
        elif (not set(REQUIRED) <= expected.keys() <= set(FIELDS)
              or not all(isinstance(v, str) for v in expected.values())):
            raise ValueError("Unknown WPT URL expectation")
        cases.append(((item["input"], item["base"]), expected))
    if (not cases or len(cases) != suite["cases"] or invalid != suite["failures"]
            or len(cases) - invalid != suite["successes"] or len(data) - len(cases) != suite["comments"]):
        raise ValueError("URL fixture counts changed")
    return cases


def compare(cases, rows):
    failures = []
    unsupported = []
    for number, ((pair, expected), actual) in enumerate(zip(cases, rows, strict=True), 1):
        if actual is None:
            unsupported.append(number)
            continue
        if any(actual.get(key) != value for key, value in expected.items()):
            print(f"FAIL #{number} {pair!r} expected {expected!r}, got {actual!r}")
            failures.append((number, actual))
    counts = dict(total=len(cases), passed=len(cases) - len(failures) - len(unsupported),
                  failed=len(failures), unrun=len(unsupported))
    if unsupported:
        print("Unsupported case numbers", unsupported)
        counts["unrun_sha256"] = sha256(json.dumps(unsupported).encode()).hexdigest()
    if failures:
        counts["failures"] = [number for number, _ in failures]
        counts["observed_sha256"] = sha256(json.dumps(failures, sort_keys=True).encode()).hexdigest()
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True, choices=("node", "chromium", "native", "psi", "icu"))
    parser.add_argument("--check-baseline", action="store_true")
    args = parser.parse_args()
    cases = fixtures()
    runner = native if args.backend in ("native", "psi", "icu") else reference
    rows = runner(args.backend, [pair for pair, _ in cases])
    observed = compare(cases, rows)
    print(json.dumps(observed))
    if args.check_baseline:
        name = "url.absolute" if args.backend in ("native", "psi") else "compare.url"
        if args.backend == "icu":
            name = "url.international"
        unit = next(u for u in INVENTORY["units"] if u["id"] == name)
        if observed != unit["baseline"]["url" if args.backend == "icu" else args.backend]:
            print("URL results changed")
            return 1
        print("Results match the recorded baseline.")
        return 0
    return int(bool(observed["failed"] or observed["unrun"]))


if __name__ == "__main__":
    raise SystemExit(main())
