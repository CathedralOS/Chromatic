"""Compare Omega color values to data rows in five pinned WPT scripts.

WPT contributors, BSD-3-Clause. See LICENSE.md in the pinned revision.
The harness reads only JSON array literals. It never executes upstream scripts.
"""
import json
from pathlib import Path
import re
from subprocess import PIPE, run

from ..corpus import ROOT, UPSTREAM, wpt_file


def rows(suite):
    name = Path(suite["path"]).name
    data = wpt_file(suite)
    blocks = re.findall(r"^tests = \[\n(.*?)^\];$", data.decode(), re.M | re.S)
    if len(blocks) != 1:
        raise ValueError(f"unexpected WPT script framing in {name}")
    values = [json.loads(line.strip().removesuffix(",")) for line in blocks[0].splitlines() if line.strip()]
    if not values or len(values) != suite["cases"]:
        raise ValueError(f"WPT color case count changed in {name}")
    for index, row in enumerate(values, 1):
        if name.startswith("color-invalid-"):
            source, _ = row
            expected = None
        else:
            source, result, _ = row
            match = re.fullmatch(r"rgb\((\d+), (\d+), (\d+)\)", result)
            if match:
                expected = bytes(map(int, match.groups())) + b"\xff"
            elif result == "rgba(0, 0, 0, 0)":
                expected = bytes(4)
            else:
                raise ValueError(f"unsupported reference value {result}")
        yield name, index, source, expected


def check(backend, command, cases, payload):
    result = run(command, cwd=ROOT, input=payload, stdout=PIPE, timeout=120, check=True)
    if len(result.stdout) != 5 * len(cases):
        raise ValueError(f"{backend} returned incomplete or extra color records")
    failed = 0
    for i, (name, index, source, expected) in enumerate(cases):
        record = result.stdout[i * 5:i * 5 + 5]
        if record[0] not in (0, 1):
            raise ValueError(f"malformed {backend} validity flag")
        actual = record[1:] if record[0] else None
        if actual != expected:
            print(f"FAIL {backend} {name} #{index} {source!r} expected {expected!r}, got {actual!r}")
            failed += 1
    print(f"WPT color values ({backend}): {len(cases)} total, {len(cases)-failed} passed, {failed} failed, 0 unrun")
    return failed


def main():
    cases = [case for suite in UPSTREAM["wpt"]["colors"] for case in rows(suite)]
    if not cases:
        raise ValueError("empty WPT color inventory")
    payload = bytearray()
    for _, _, source, _ in cases:
        data = source.encode()
        payload.append(len(data))
        payload.extend(data)
    if len(payload) >= 8192:
        raise ValueError("WPT color batch exceeds the harness limit")
    failed = check("native", [ROOT / "build/tests/colors/color_tests"], cases, payload)
    failed += check("Psi", ["omega", "run", "--profile", "color", "tests/omega/build.omg"], cases, payload)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
