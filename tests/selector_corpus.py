"""Static HTML Document.querySelectorAll cases from WPT dom/nodes/selectors.js.

WPT contributors, BSD-3-Clause. See LICENSE.md in the pinned revision.
Read data fields only. Never evaluate upstream JavaScript.
"""
import argparse
import json
import re
from subprocess import PIPE, run

from corpus import INVENTORY, ROOT, UPSTREAM, wpt_file


SUITE = UPSTREAM["wpt"]["document_selectors"]
BASELINE = next(unit["baseline"] for unit in INVENTORY["units"] if unit["id"] == "compare.selector_corpus")


def cases():
    """Use one-based validSelectors row numbers, before filtering by API or context."""
    source = wpt_file(SUITE["data"]).decode()
    body = source.split("var validSelectors = [\n", 1)[1].split("\n];", 1)[0]
    rows = re.findall(r"^  \{name: .*?\},?\s*$", body, re.M | re.S)
    if len(rows) != SUITE["rows"]:
        raise ValueError("unexpected validSelectors framing")

    selected = {}
    for case, row in enumerate(rows, 1):
        flags = re.search(r"testType:\s*([A-Z_ |]+)\}", row)[1].split("|")
        if "TEST_QSA" not in map(str.strip, flags):
            continue
        exclude = re.search(r"exclude:\s*(\[.*?\])", row)
        if exclude and {"html", "document"}.intersection(json.loads(exclude[1])):
            continue
        token = re.search(r'selector:\s*(".*?")\s*,\s*expect:', row)[1]
        # Two JS string literals use the non-JSON identity escape for underscore.
        selector = json.loads(token.replace("\\_", "_"))
        expected, _ = json.JSONDecoder().raw_decode(row.split("expect:", 1)[1].lstrip())
        if not isinstance(expected, list) or not all(isinstance(item, str) for item in expected):
            raise ValueError(f"invalid expected IDs at row {case}")
        selected[case] = (selector, expected)
    if len(selected) != SUITE["document_cases"]:
        raise ValueError("unexpected HTML document denominator")
    for group in SUITE["setup_required"].values():
        for case in group:
            del selected[case]
    return selected


def observe(backend, selected):
    request = {"backend": backend, "html": wpt_file(SUITE["document"]).decode(),
               "selectors": [selector for selector, _ in selected.values()]}
    result = run(["node", "tests/selector_corpus.mjs"], cwd=ROOT, timeout=90,
                 input=json.dumps(request).encode(), stdout=PIPE, check=True)
    data = json.loads(result.stdout)
    if data["backend"] != backend:
        raise ValueError("unexpected backend")
    if backend == "chromium":
        pin = UPSTREAM["chromium"]
        if data["revision"] != "@" + pin["commit"] or data["version"].split("/")[1] != pin["version"]:
            raise ValueError("unexpected Chromium build")
    return data["rows"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("native", "chromium"), required=True)
    parser.add_argument("--check-baseline", action="store_true")
    args = parser.parse_args()
    selected = cases()
    passed, unsupported, failures = [], [], []
    for (case, (selector, expected)), ids in zip(selected.items(), observe(args.backend, selected), strict=True):
        if ids is None:
            unsupported.append(case)
        elif ids == expected:
            passed.append(case)
        else:
            failures.append({"case": case, "selector": selector, "expected": expected, "actual": ids})
    counts = {"total": len(selected), "passed": len(passed), "unsupported": len(unsupported),
              "failed": len(failures)}
    print(json.dumps({"backend": args.backend, "document_cases": SUITE["document_cases"],
                      "unrun_setup": SUITE["setup_required"], **counts,
                      "unsupported_rows": unsupported, "failures": failures}))
    if failures:
        return 1
    if not args.check_baseline:
        return int(bool(unsupported))
    if args.backend == "native":
        counts["passed_rows"] = passed
    return int(counts != BASELINE[args.backend])


if __name__ == "__main__":
    raise SystemExit(main())
