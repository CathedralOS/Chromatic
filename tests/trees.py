"""Check script-disabled document trees against a pinned WPT data file.

WPT contributors, BSD-3-Clause. See LICENSE.md in the pinned revision.
No upstream test data or test harness code is vendored.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import PIPE, run, SubprocessError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = json.loads((ROOT / "docs/inventory.json").read_bytes())
UPSTREAM = INVENTORY["upstream"]


def fixtures():
    pin = UPSTREAM["wpt"]
    suite = pin["tree"]
    path = suite["path"]
    cache = ROOT / "build" / f"wpt-{pin['commit']}-{Path(path).name}"
    if cache.exists():
        data = cache.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/web-platform-tests/wpt/{pin['commit']}/{path}"
        with urlopen(url, timeout=30) as response:
            data = response.read()
    if sha256(data).hexdigest() != suite["sha256"]:
        raise ValueError(f"WPT checksum mismatch, inspect {cache}")
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)

    # Read bytes before decoding to preserve CR and remove only the framing LF.
    # This selected file has complete documents with no scripting directives.
    cases = []
    for block in re.split(r"\n\n(?=#data\n)", data.decode().removesuffix("\n")):
        match = re.fullmatch(r"#data\n(.*?)\n#errors\n(.*?)^#document\n(.*)", block, re.S | re.M)
        if not match or re.search(r"^#(script-|document-fragment)", match[2], re.M):
            raise ValueError(f"unsupported WPT document format in case {len(cases) + 1}")
        cases.append((match[1], match[3]))
    if not cases or len(cases) != suite["cases"]:
        raise ValueError(f"unexpected WPT case count for {path}")
    return cases


def tree(source, *, psi=False):
    command = ["omega", "run", "build.omg", "--"] if psi else [ROOT / "build/chromatic"]
    result = run([*command, "tree"], cwd=ROOT, input=source.encode("utf-8"),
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
    for start in range(0, len(inputs), 28):
        batch = inputs[start:start + 28]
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


def main():
    parser = ArgumentParser(description=__doc__)
    runners = {"chromium": chromium, "native": native}
    parser.add_argument("--backend", required=True, choices=runners)
    parser.add_argument("--check-baseline", action="store_true",
                        help="require exact recorded native results, including the known mismatches")
    args = parser.parse_args()
    if args.check_baseline and args.backend != "native":
        parser.error("--check-baseline requires --backend native")
    cases = fixtures()
    actual = runners[args.backend]([source for source, _ in cases])
    failures = []
    mismatches = []
    for index, ((source, expected), tree) in enumerate(zip(cases, actual, strict=True), 1):
        if tree != expected:
            if isinstance(tree, str):
                mismatches.append([index, tree])
            failures.append((len(source), index, source, difference(expected, tree)))
    # Show the smallest reproductions first, preserving WPT's input and oracle.
    for _, index, source, diff in sorted(failures):
        print(f"FAIL #{index} {source!r} {diff}")
    print(f"WPT {UPSTREAM['wpt']['tree']['path']} ({args.backend}, scripting disabled): "
          f"{len(cases)} total, {len(cases) - len(failures)} passed, {len(failures)} failed")
    if args.check_baseline:
        unit = next(t for t in INVENTORY["units"] if t["id"] == "compare.trees")
        baseline = next(b for b in unit["baseline"] if b["backend"] == "native")
        observed = sha256(json.dumps(mismatches).encode()).hexdigest()
        if (len(cases) != baseline["total"] or len(failures) != baseline["failed"]
                or len(cases) - len(failures) != baseline["passed"]
                or [index for index, _ in mismatches] != baseline["failures"]
                or observed != baseline["observed_sha256"]):
            print("Native tree results changed. Inspect all differences against the pinned WPT data.")
            return 1
        print("Native results match the recorded baseline.")
        return 0
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
