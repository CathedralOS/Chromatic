"""Literal test calls from WPT css/selectors, BSD-3-Clause. No script execution."""
import re

from ..corpus import UPSTREAM, wpt_file


CALL = re.compile(r"  test_(selector_all|selector|matches|closest)\((?:(\w+), )?'([^'\\]+)', "
                  r"(\w+|\[(?:\w+(?:, \w+)*)?\])\);?")


def cases(html, count):
    rows = []
    for line in html.splitlines():
        if not line.lstrip().startswith("test_"):
            continue
        match = CALL.fullmatch(line)
        if not match:
            raise ValueError("unexpected WPT relational call")
        method, subject, selector, value = match.groups()
        if (method in ("closest", "matches")) != bool(subject):
            raise ValueError("unexpected WPT subject")
        if method == "matches":
            expected = {"true": True, "false": False}[value]
        elif method == "selector_all":
            if not value.startswith("["):
                raise ValueError("expected ID list")
            expected = re.findall(r"\w+", value)
        else:
            expected = [value]
        rows.append({"method": method, "id": subject or "main", "selector": selector, "expected": expected})
    if len(rows) != count:
        raise ValueError("unexpected WPT relational denominator")
    return rows


def compare(backend, run_backend, baseline):
    fixtures = {}
    for name, pin in UPSTREAM["wpt"]["relational"].items():
        html = wpt_file(pin).decode()
        fixtures[name] = {"html": html, "cases": cases(html, pin["rows"])}
    data = run_backend(backend, "relational", {"backend": backend, "fixtures": fixtures})
    report, ok = {}, True
    for name, fixture in fixtures.items():
        checks = fixture["cases"]
        failures, unsupported = [], []
        for i, (case, value) in enumerate(zip(checks, data["observations"][name], strict=True), 1):
            if value is None:
                unsupported.append(i)
            elif value != case["expected"]:
                failures.append({"row": i, **case, "actual": value})
        counts = {"total": len(checks), "passed": len(checks) - len(unsupported) - len(failures),
                  "failed": len(failures), "unsupported_rows": unsupported}
        report[name] = {**counts, "failures": failures}
        ok = ok and counts == baseline[name][backend] and not failures
    return report, ok
