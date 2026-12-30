"""Compile pinned Test262 Script inputs in offline Chromium without evaluating them."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from subprocess import PIPE, run
import tarfile

from ..corpus import INVENTORY, ROOT, UPSTREAM
from .test262 import archive

CONTROLS = ("test/language/comments/", "test/annexB/language/comments/",
            "test/language/white-space/", "test/language/line-terminators/")


def select(rows):
    for row in rows:
        negative = row.get("negative", {})
        parse = negative.get("phase") == "parse"
        if not parse and not row["path"].startswith(CONTROLS):
            continue
        for mode in row["modes"]:
            if mode != "module":
                yield row, mode, negative["type"] if parse else None


def script_source(source, mode):
    if mode == "strict":
        return '"use strict";\n' + source
    if mode not in ("sloppy", "raw"):
        raise ValueError("Expected Script mode")
    return source


def sources(pin, directory):
    index = (directory / "index.jsonl").read_bytes()
    if sha256(index).hexdigest() != pin["inventory"]["index_sha256"]:
        raise ValueError("Test262 index drift")
    chosen = list(select(map(json.loads, index.splitlines())))
    wanted = {row["path"]: row["sha256"] for row, _, _ in chosen}
    files = {}
    prefix = f"test262-{pin['commit']}/"
    with tarfile.open(fileobj=BytesIO(archive(pin, directory)), mode="r|gz") as source:
        for entry in source:
            path = entry.name.removeprefix(prefix)
            if path not in wanted:
                continue
            data = source.extractfile(entry).read()
            if sha256(data).hexdigest() != wanted.pop(path):
                raise ValueError(f"Test262 input drift: {path}")
            files[path] = data.decode("utf-8")
    if wanted or not chosen:
        raise ValueError("Missing Test262 sources")
    for row, mode, expected in chosen:
        path = row["path"]
        yield path, mode, expected, script_source(files[path], mode)


def capture(scripts):
    result = run(["node", "tools/reference/scripts.mjs"], cwd=ROOT, input=json.dumps(scripts).encode(),
                 stdout=PIPE, check=True, timeout=75)
    reply = json.loads(result.stdout)
    pin = UPSTREAM["chromium"]
    if (reply["backend"] != "chromium" or reply["revision"] != "@" + pin["commit"]
            or reply["version"].split("/")[-1] != pin["version"]):
        raise ValueError("Chromium reference drift")
    outcomes = reply["outcomes"]
    if (not isinstance(outcomes, list) or len(outcomes) != len(scripts)
            or any(value is not None and not isinstance(value, str) for value in outcomes)):
        raise ValueError("Invalid compile results")
    return outcomes


def summarize(cases, outcomes, negatives):
    counts = Counter()
    failed = Counter()
    failures = []
    for (path, mode, expected, _), actual in zip(cases, outcomes, strict=True):
        kind = "controls" if expected is None else "negatives"
        counts[kind] += 1
        if actual != expected:
            failed[kind] += 1
            failures.append([path, mode, expected, actual])
    if not counts["controls"] or not 0 < counts["negatives"] <= negatives:
        raise ValueError("Invalid Script denominators")
    report = {}
    for kind, total in (("negatives", negatives), ("controls", counts["controls"])):
        report[kind] = {"total": total, "passed": counts[kind] - failed[kind],
                        "failed": failed[kind], "skipped": 0, "unrun": total - counts[kind]}
    return {**report, "failures": failures}


def main():
    pin = UPSTREAM["test262"]
    cases = list(sources(pin, ROOT / "build/corpus/test262"))
    results = capture([script for _, _, _, script in cases])
    summary = summarize(cases, results, pin["inventory"]["variants_by_phase"]["parse"])
    print(json.dumps({"backend": "chromium", "phase": "parse", "revision": pin["commit"], **summary}))
    unit = next(item for item in INVENTORY["units"] if item["id"] == "javascript.script_parse")
    if summary != unit["baseline"]["chromium"]:
        raise ValueError("Test262 Script parse baseline changed")


if __name__ == "__main__":
    main()
