"""HTML queries, matches and closest cases from WPT dom/nodes.

WPT contributors, BSD-3-Clause. See LICENSE.md in the pinned revision.
Read data fields only. Never evaluate upstream JavaScript.
"""
import argparse
import json
import re
from subprocess import PIPE, run

from . import relational
from ..corpus import INVENTORY, ROOT, UPSTREAM, wpt_file


SVG = UPSTREAM["wpt"]["svg_selectors"]
SUITE = UPSTREAM["wpt"]["document_selectors"]
BASELINE = next(unit["baseline"] for unit in INVENTORY["units"] if unit["id"] == "compare.selector_corpus")


def valid_rows(source, api, context="document"):
    """Use one-based validSelectors row numbers, before filtering by API or context."""
    body = source.split("var validSelectors = [\n", 1)[1].split("\n];", 1)[0]
    rows = re.findall(r"^  \{name: .*?\},?\s*$", body, re.M | re.S)
    if len(rows) != SUITE["rows"]:
        raise ValueError("unexpected validSelectors framing")

    for case, row in enumerate(rows, 1):
        flags = re.search(r"testType:\s*([A-Z_ |]+)\}", row)[1].split("|")
        if api not in map(str.strip, flags):
            continue
        exclude = re.search(r"exclude:\s*(\[.*?\])", row)
        if exclude and {"html", context}.intersection(json.loads(exclude[1])):
            continue
        token = re.search(r'selector:\s*(".*?")\s*,\s*expect:', row)[1]
        # Two JS string literals use the non-JSON identity escape for underscore.
        selector = json.loads(token.replace("\\_", "_"))
        expected, _ = json.JSONDecoder().raw_decode(row.split("expect:", 1)[1].lstrip())
        if not isinstance(expected, list) or not all(isinstance(item, str) for item in expected):
            raise ValueError(f"invalid expected IDs at row {case}")
        yield case, row, selector, expected


def cases(source, context="document"):
    selected = {case: (selector, expected)
                for case, _, selector, expected in valid_rows(source, "TEST_QSA", context)}
    if len(selected) != SUITE[context + "_cases"]:
        raise ValueError(f"unexpected HTML {context} denominator")
    setup = SUITE["setup_required"]
    targets = {case: selected.pop(case) for case in setup["target_fragment"]}
    for case in setup["namespace_mutations"]:
        del selected[case]
    return selected, targets


def invalid_cases(source):
    body = source.split("var invalidSelectors = [\n", 1)[1].split("\n];", 1)[0]
    rows = body.splitlines()
    if len(rows) != SUITE["invalid_rows"]:
        raise ValueError("unexpected invalidSelectors framing")
    return [json.loads(row.split("selector:", 1)[1].strip().removesuffix("},")) for row in rows]


def observe(backend, selected, targets, invalid, *, within=False):
    request = {"backend": backend, "html": wpt_file(SUITE["document"]).decode(),
               "svg": {key: wpt_file(entry).decode() for key, entry in SVG.items()},
               "targets": [selector for selector, _ in targets.values()],
               "selectors": [selector for selector, _ in selected.values()], "invalid": invalid}
    if within:
        # Reparse the pinned subtree twice to model the out-of-scope copy
        # without running cloneNode or any script in the fixture.
        html = request["html"]
        start = html.index('<div id="root">')
        end = html.rindex("</div>") + len("</div>")
        if end <= start or html[end:].split() != ["</body>", "</html>"]:
            raise ValueError("unexpected WPT root boundary")
        request["html"] = html[:end] + html[start:end] + html[end:]
        request["within"] = True
    data = run_backend(backend, "selectors", request)
    return data["rows"], data["targetRows"], data["refusals"], data["svgRows"]


def run_backend(backend, script, request):
    result = run(["node", f"tests/css/{script}.mjs"], cwd=ROOT, timeout=90,
                 input=json.dumps(request).encode(), stdout=PIPE, check=True)
    data = json.loads(result.stdout)
    if data["backend"] != backend:
        raise ValueError("unexpected backend")
    if backend == "chromium":
        pin = UPSTREAM["chromium"]
        if data["revision"] != "@" + pin["commit"] or data["version"].split("/")[1] != pin["version"]:
            raise ValueError("unexpected Chromium build")
    return data


def element_cases(source):
    """Use the explicit expect and unexpected IDs in WPT Element-matches.js."""
    rows = list(valid_rows(source, "TEST_MATCH"))
    checks, mutations, empty = [], [], []
    for case, raw, selector, expected in rows:
        if case in SUITE["setup_required"]["namespace_mutations"]:
            mutations.append(case)
            continue
        if re.search(r"\b(ctx|ref):", raw):
            raise ValueError("unexpected reference nodes in validSelectors")
        field = re.search(r"\bunexpected:\s*(\[.*?\])", raw)
        unexpected = json.loads(field[1]) if field else []
        if not expected and not unexpected:
            empty.append(case)
        for value, ids in ((True, expected), (False, unexpected)):
            for key in ids:
                if not isinstance(key, str) or not key:
                    raise ValueError(f"invalid element ID at row {case}")
                checks.append({"row": case, "selector": selector, "id": key, "expected": value})
    return checks, {"html_rows": len(rows), "unrun_mutations": mutations, "no_assertions": empty}


def compare_elements(backend, source, invalid):
    checks, counts = element_cases(source)
    data = run_backend(backend, "matches", {
        "backend": backend, "html": wpt_file(SUITE["document"]).decode(), "invalid": invalid,
        "cases": [{"id": c["id"], "selector": c["selector"]} for c in checks],
    })
    failures = [{**c, "actual": actual} for c, actual in zip(checks, data["observations"], strict=True)
                if actual is not c["expected"]]
    accepted = [i for i, (_, refused) in enumerate(zip(invalid, data["refusals"], strict=True), 1)
                if refused is not True]
    counts.update(tested_rows=len({c["row"] for c in checks}), positive=sum(c["expected"] for c in checks),
                  negative=sum(not c["expected"] for c in checks), passed=len(checks) - len(failures),
                  failed=len(failures), invalid=len(invalid), rejected=len(invalid) - len(accepted))
    return {**counts, "failures": failures, "accepted_rows": accepted}, (
        counts == BASELINE["matches"] and not failures and not accepted)


def compare_closest(backend):
    pin = UPSTREAM["wpt"]["closest"]
    html = wpt_file(pin).decode()
    # Only plain string literals from the pinned do_test calls are supported.
    pattern = re.compile(r"""  do_test\((?:"([^"\\]+)"|'([^'\\]+)') *, "(\w+)" *, +"(\w*)"\);""")
    checks = []
    for line in html.splitlines():
        if line.lstrip().startswith("do_test("):
            match = pattern.fullmatch(line)
            if not match:
                raise ValueError("unexpected closest literal")
            checks.append({"selector": match[1] or match[2], "id": match[3], "expected": match[4]})
    if len(checks) != pin["rows"]:
        raise ValueError("unexpected Element.closest denominator")
    data = run_backend(backend, "matches", {"backend": backend, "html": html, "closest": checks})
    failures, unsupported = [], []
    for i, (case, value) in enumerate(zip(checks, data["observations"], strict=True), 1):
        if value is None:
            unsupported.append(i)
        elif value is not True:
            failures.append({"row": i, **case, "actual": value})
    counts = {"total": len(checks), "passed": len(checks) - len(unsupported) - len(failures),
              "failed": len(failures), "unsupported_rows": unsupported}
    return {**counts, "failures": failures}, counts == BASELINE["closest"][backend] and not failures


def svg_results(rows):
    if rows.keys() != SVG.keys():
        raise ValueError("unexpected SVG selector cases")
    passed = sum(value is True for value in rows.values())
    unsupported = sum(value is None for value in rows.values())
    counts = {"total": len(rows), "passed": passed, "unsupported": unsupported,
              "failed": len(rows) - passed - unsupported}
    return {**counts, "results": rows}, counts == BASELINE["svg"] and passed == len(rows)


def compare(selected, rows, method, baseline):
    passed, unsupported, failures = [], [], []
    for (case, (selector, expected)), row in zip(selected.items(), rows, strict=True):
        ids = row[method]
        if method == "first":
            expected = expected[:1]
        if ids is None:
            unsupported.append(case)
        elif ids == expected:
            passed.append(case)
        else:
            failures.append({"case": case, "selector": selector, "expected": expected, "actual": ids})
    counts = {"total": len(selected), "passed": len(passed), "unsupported": len(unsupported),
              "failed": len(failures)}
    report = {**counts, "unsupported_rows": unsupported, "failures": failures}
    if "passed_rows" in baseline:
        counts["passed_rows"] = passed
    return report, counts == baseline


def check_queries(backend, source, invalid, check_baseline, *, within=False):
    context = "element" if within else "document"
    selected, targets = cases(source, context)
    rows, target_rows, refusals, svg_rows = observe(backend, selected, targets, invalid, within=within)
    report = {context + "_cases": SUITE[context + "_cases"], "target_fragment": {},
              "unrun_setup": {"namespace_mutations": SUITE["setup_required"]["namespace_mutations"]}}
    baseline = BASELINE["within"] if within else BASELINE[backend]
    failed = False
    if not within:
        report["svg"], svg_ok = svg_results(svg_rows)
        failed = not svg_ok
    for method in ("first", "all"):
        result, matches = compare(selected, rows, method, baseline)
        target, target_matches = compare(targets, target_rows, method, BASELINE["target_fragment"])
        report["target_fragment"][method] = target
        if target["failed"] or target["unsupported"] or not target_matches:
            failed = True
        accepted = [i for i, (_, row) in enumerate(zip(invalid, refusals, strict=True), 1)
                    if row[method] is not True]
        result["invalid"] = {"total": len(invalid), "rejected": len(invalid) - len(accepted),
                             "accepted_rows": accepted}
        report[method] = result
        coverage_ok = matches if check_baseline else not result["unsupported"]
        if accepted or result["failed"] or not coverage_ok:
            failed = True
    return report, failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("native", "chromium"), required=True)
    parser.add_argument("--check-baseline", action="store_true")
    args = parser.parse_args()
    source = wpt_file(SUITE["data"]).decode()
    invalid = invalid_cases(source)
    report, failed = check_queries(args.backend, source, invalid, args.check_baseline)
    report["backend"] = args.backend
    report["matches"], elements_ok = compare_elements(args.backend, source, invalid)
    report["closest"], closest_ok = compare_closest(args.backend)
    report["within"], within_failed = check_queries(args.backend, source, invalid, args.check_baseline, within=True)
    report["relational"], relative_ok = relational.compare(args.backend, run_backend, BASELINE["relational"])
    print(json.dumps(report))
    return int(failed or not elements_ok or not closest_ok or within_failed or not relative_ok)


if __name__ == "__main__":
    raise SystemExit(main())
