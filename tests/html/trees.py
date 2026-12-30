"""Check script-disabled documents and fragments against a pinned WPT data file.

WPT contributors, BSD-3-Clause. See LICENSE.md in the pinned revision.
No upstream test data or test harness code is vendored.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import PIPE, run, SubprocessError

from ..corpus import ROOT, INVENTORY, UPSTREAM, wpt_file

CONTEXTS = UPSTREAM["wpt"]["tree"]["fragment_contexts"]


def fixtures(suite):
    return documents(wpt_file(suite), suite)


def documents(data, suite):
    # Preserve CR, embedded blank lines and the source numbers of skipped cases.
    cases = []
    fragments = []
    script_off = []
    # The pinned processing-instructions file has a final empty
    # separator after its last node. Keep the exception file-specific
    # and verify the original bytes before removing that one LF.
    if suite.get("trailing_blank_line", False):
        if not data.endswith(b"\n\n") or data.endswith(b"\n\n\n"):
            raise ValueError(f"unexpected WPT file ending in {suite['path']}")
        data = data[:-1]
    blocks = re.split(r"\n\n(?=#(?:description|data)\n)", data.decode().removesuffix("\n"))
    for index, block in enumerate(blocks, 1):
        if block.startswith("#description\n"):
            _, marker, body = block.partition("\n#data\n")
            if not marker:
                raise ValueError(f"missing WPT data in {suite['path']} #{index}")
            block = "#data\n" + body
        match = re.fullmatch(r"#data\n(.*?)^#errors\n(.*?)^#document\n(.*)", block, re.S | re.M)
        if not match:
            raise ValueError(f"unsupported WPT format in {suite['path']} #{index}")
        # A genuinely empty input can have #errors immediately after #data.
        source = match[1].removesuffix("\n")
        directives = match[2]
        # A terminal script-off directive selects the existing disabled
        # mode. Reject unknown modes, duplicates and misplaced directives.
        if re.search(r"^#script-off\n\Z", directives, re.M):
            script_off.append(index)
            directives = directives.removesuffix("#script-off\n")
        fragment = re.search(r"^#document-fragment\n([^\n]+)\n\Z", directives, re.M)
        errors = directives[:fragment.start()] if fragment else directives
        if re.search(r"^#(?!new-errors$)", errors, re.M):
            raise ValueError(f"unknown directive in {suite['path']} #{index}")
        if fragment:
            fragments.append(index)
            if fragment[1] in CONTEXTS:
                cases.append((index, {"html": source, "context": fragment[1]}, match[3]))
        else:
            cases.append((index, source, match[3]))
    if (not data or len(blocks) != suite["cases"] or fragments != suite["fragments"]
            or script_off != suite.get("script_off", [])):
        raise ValueError(f"unexpected WPT case inventory for {suite['path']}")
    return cases


def tree(source, *, psi=False):
    command = ["omega", "run", "build.omg", "--"] if psi else [ROOT / "build/chromatic"]
    args = [*command, "tree"]
    if isinstance(source, dict):
        if (set(source) != {"html", "context"} or source["context"] not in CONTEXTS
                or not isinstance(source["html"], str)):
            raise ValueError("unsupported fragment record")
        args.append(source["context"])
        source = source["html"]
    result = run(args, cwd=ROOT, input=source.encode("utf-8"),
                 stdout=PIPE, check=True, timeout=60 if psi else 5)
    if not result.stdout.endswith(b"\n"):
        raise ValueError("missing LF after document tree")
    return result.stdout[:-1].decode("utf-8")


def native(inputs):
    for source in inputs:
        try:
            yield tree(source)
        except (SubprocessError, ValueError) as error:
            # Report every failing fixture, including timeouts and invalid output.
            yield error


def chromium(inputs):
    pin = UPSTREAM["chromium"]
    # Keep sessions bounded on slower machines. Page contexts never cross cases.
    batch_size = 12
    for start in range(0, len(inputs), batch_size):
        batch = inputs[start:start + batch_size]
        result = run(["node", "tools/reference/trees.mjs"], cwd=ROOT, check=True,
                     input=json.dumps(batch).encode(), stdout=PIPE, timeout=75)
        output = json.loads(result.stdout)
        if (output["backend"] != "chromium" or output["revision"] != "@" + pin["commit"]
                or output["version"].split("/")[1] != pin["version"]):
            raise ValueError("Chromium reference revision drift")
        if len(output["trees"]) != len(batch):
            raise ValueError("Incomplete Chromium tree capture")
        yield from output["trees"]


def difference(expected, actual):
    if isinstance(actual, Exception):
        return str(actual)
    wanted, got = expected.split("\n"), actual.split("\n")
    for i in range(max(len(wanted), len(got))):
        left = repr(wanted[i]) if i < len(wanted) else "EOF"
        right = repr(got[i]) if i < len(got) else "EOF"
        if left != right:
            return f"line {i + 1}: expected {left}, got {right}"


def compare(suite, runner):
    cases = fixtures(suite)
    actual = runner([source for _, source, _ in cases])
    failures = []
    mismatches = []
    for (index, source, expected), result in zip(cases, actual, strict=True):
        if result != expected:
            if isinstance(result, str):
                mismatches.append([index, result])
            size = len(source["html"]) if isinstance(source, dict) else len(source)
            failures.append((size, index, source, difference(expected, result)))

    name = Path(suite["path"]).name
    for _, index, source, diff in sorted(failures):
        print(f"FAIL {name} #{index} {source!r} {diff}")
    ran = {index for index, _, _ in cases}
    skipped = [index for index in suite["fragments"] if index not in ran]
    for index in skipped:
        print(f"SKIP {name} #{index} unsupported fragment context")
    observed = {
        "total": suite["cases"],
        "passed": len(cases) - len(failures),
        "failed": len(failures),
        "unrun": len(skipped),
    }
    print(f"{name}: {summary(observed)}")
    if mismatches:
        observed["failures"] = [index for index, _ in mismatches]
        observed["observed_sha256"] = sha256(json.dumps(mismatches).encode()).hexdigest()
    return observed


def agrees(observed, expected):
    # A failure without an actual tree is an execution error. It can never
    # qualify as a known mismatch, even if the recorded counts are identical.
    return observed == expected and len(observed.get("failures", [])) == observed["failed"]


def summary(counts):
    return ", ".join(f"{counts[key]} {key}" for key in ("total", "passed", "failed", "unrun"))


def main():
    parser = ArgumentParser(description=__doc__)
    runners = {"chromium": chromium, "native": native}
    suites = {Path(s["path"]).name: s for s in UPSTREAM["wpt"]["tree"]["suites"]}
    if not suites or len(suites) != len(UPSTREAM["wpt"]["tree"]["suites"]):
        raise ValueError("missing or duplicate WPT suite names")
    parser.add_argument("--backend", required=True, choices=runners)
    parser.add_argument("--suite", choices=suites, help="run just one pinned WPT file")
    parser.add_argument("--check-baseline", action="store_true",
                        help="require exact recorded results, including known mismatches")
    args = parser.parse_args()
    unit = next(t for t in INVENTORY["units"] if t["id"] == "compare.trees")
    baseline = next(b for b in unit["baseline"] if b["backend"] == args.backend)
    if args.check_baseline and suites.keys() != baseline["suites"].keys():
        raise ValueError("WPT suite baseline inventory changed")
    totals = dict(total=0, passed=0, failed=0, unrun=0)
    changed = False
    for name in ([args.suite] if args.suite else suites):
        observed = compare(suites[name], runners[args.backend])
        for key in totals:
            totals[key] += observed[key]
        if args.check_baseline:
            if not agrees(observed, baseline["suites"][name]):
                print(f"Tree results changed or execution failed in {name}.")
                changed = True
    print(f"WPT ({args.backend}, scripting disabled): {summary(totals)}")
    if args.check_baseline:
        if not args.suite and any(totals[key] != baseline[key] for key in totals):
            print("Aggregate tree results changed.")
            return 1
        if not changed:
            print("Results match the recorded baseline.")
        return int(changed)
    return int(bool(totals["failed"] or totals["unrun"]))


if __name__ == "__main__":
    raise SystemExit(main())
