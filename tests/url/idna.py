"""Offline URL constructor projection of WPT url/{IdnaTestV2*,toascii}.

Use JSON as data only. No navigation, DOM elements or setters. Case numbers
are one-based object positions within each file, including any upstream skip.
"""
import argparse
from hashlib import sha256
import json

from ..corpus import INVENTORY, UPSTREAM, wpt_file
from .transport import native, reference


def usv_string(text):
    # Web IDL USVString preserves pairs and replaces each lone surrogate
    # with U+FFFD before the same UTF-8 input is sent to every backend.
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def fixtures(suite):
    path = suite["path"]
    data = json.loads(wpt_file(suite).decode("utf-8"))
    cases = []
    skipped = []
    replaced = []
    objects = failures = 0
    for item in data:
        if isinstance(item, str):
            continue
        objects += 1
        source, expected = item["input"], item["output"]
        if not isinstance(source, str) or not (expected is None or isinstance(expected, str)):
            raise ValueError(f"Malformed IDNA case {path} #{objects}")
        if path == "url/resources/IdnaTestV2.json" and source == "":
            skipped.append(objects)  # IdnaTestV2.any.js omits the empty host.
            continue
        host = usv_string(source)
        if host != source:
            replaced.append(objects)
        if expected is None:
            target = {"failure": True}
            failures += 1
        else:
            target = dict(host=expected, hostname=expected, pathname="/x", href=f"https://{expected}/x")
        cases.append((objects, (f"https://{host}/x", None), target))
    counts = dict(comments=len(data) - objects, objects=objects, cases=len(cases),
                  successes=len(cases) - failures, failures=failures,
                  skipped=skipped, usv_replacements=replaced)
    if not cases or any(suite[k] != v for k, v in counts.items()):
        raise ValueError(f"IDNA fixture inventory changed for {path}")
    return cases


def batches(pairs):
    # targets/url/url.omg requires the entire framed input to be below 32 KiB.
    batch = []
    size = 0
    for pair in pairs:
        length = 4 + len(pair[0].encode())  # absent base, two u16 lengths
        if length >= 32768:
            raise ValueError("IDNA fixture exceeds the URL batch limit")
        if size + length >= 32768:
            yield batch
            batch, size = [], 0
        batch.append(pair)
        size += length
    if batch:
        yield batch


def compare(path, cases, rows):
    failures = []
    unrun = []
    for (number, (url, _), expected), actual in zip(cases, rows, strict=True):
        if actual is None:
            unrun.append(number)
        elif any(actual.get(k) != v for k, v in expected.items()):
            print(f"FAIL {path} #{number} {url!a} expected {expected!a}, got {actual!a}")
            failures.append((number, actual))
    result = dict(total=len(cases), passed=len(cases) - len(unrun) - len(failures),
                  failed=len(failures), unrun=len(unrun))
    if unrun:
        result["unrun_sha256"] = sha256(json.dumps(unrun).encode()).hexdigest()
    if failures:
        result["failures"] = [number for number, _ in failures]
        result["observed_sha256"] = sha256(json.dumps(failures, sort_keys=True).encode()).hexdigest()
    return result


def measure(backend):
    suites = UPSTREAM["wpt"]["idna"]
    groups = {suite["path"]: fixtures(suite) for suite in suites}
    if len(groups) != 3 or len(groups) != len(suites):
        raise ValueError("Expected three distinct WPT IDNA resources")
    pairs = [pair for cases in groups.values() for _, pair, _ in cases]
    if backend in ("native", "psi", "icu"):
        rows = [row for batch in batches(pairs) for row in native(backend, batch)]
    else:
        rows = reference(backend, pairs)
    if len(rows) != len(pairs):
        raise ValueError("IDNA result count changed")
    offset = 0
    results = {}
    for path, cases in groups.items():
        stop = offset + len(cases)
        results[path] = compare(path, cases, rows[offset:stop])
        offset = stop
    totals = {key: sum(result[key] for result in results.values())
              for key in ("total", "passed", "failed", "unrun")}
    return dict(**totals, suites=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True, choices=("native", "psi", "icu", "node", "chromium"))
    parser.add_argument("--check-baseline", action="store_true")
    args = parser.parse_args()
    observed = measure(args.backend)
    for suite in UPSTREAM["wpt"]["idna"]:
        print(json.dumps(suite))
    print(json.dumps(observed))
    if args.check_baseline:
        name = "url.international" if args.backend == "icu" else "compare.idna"
        unit = next(u for u in INVENTORY["units"] if u["id"] == name)
        if observed != unit["baseline"]["idna" if args.backend == "icu" else args.backend]:
            print("IDNA results changed")
            return 1
        print("Results match the recorded baseline.")
        return 0
    return int(bool(observed["failed"] or observed["unrun"]))


if __name__ == "__main__":
    raise SystemExit(main())
