"""Check script-disabled document trees against a pinned WPT data file.

WPT contributors, BSD-3-Clause. See LICENSE.md in the pinned revision.
No upstream test data or test harness code is vendored.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import run, PIPE
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]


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


def main():
    parser = ArgumentParser(description=__doc__)
    runners = {"chromium": chromium}
    parser.add_argument("--backend", required=True, choices=runners)
    args = parser.parse_args()
    cases = fixtures()
    actual = runners[args.backend]([source for source, _ in cases])
    failed = 0
    for index, ((source, expected), tree) in enumerate(zip(cases, actual, strict=True), 1):
        if tree != expected:
            print(f"FAIL #{index} {source!r}\nExpected\n{expected}\nActual\n{tree}")
            failed += 1
    print(f"WPT {UPSTREAM['wpt']['tree']['path']} ({args.backend}, scripting disabled): "
          f"{len(cases)} total, {len(cases) - failed} passed, {failed} failed")
    return int(failed != 0)


if __name__ == "__main__":
    raise SystemExit(main())
