"""Compare whole numeric literals. No generated expression runs in a browser."""
from hashlib import sha256
from itertools import product
import json
from subprocess import PIPE, run

from ..corpus import INVENTORY, ROOT
from .reference import capture, compile_bodies


def spellings():
    # All candidates start as numbers. Avoid +/- after a hex digit e
    # and property names after a dot, which would form other expressions.
    heads = ("0", "00", "01", "08", "09", "009", "10", "1_0", "1_", ".1", ".0", "0.",
             "1.5", "1.1_0", "0x1", "0o7", "0b1", "0x", "0o", "0b", "0Xf", "0B1", "0O2")
    tails = ("", "0", "1", "7", "8", "9", "_", "_0", "__1", "n", "_n", "n0", "n_", "e",
             "e0", "e1_1", "e_0", "N", "f", "A", "a", "g", "_f", ".", ".1", ".2_4")
    exponents = ("e+0", "e-2", "E+", "E-", "e+_1", "E-1_2")
    values = {head + tail for head, tail in product(heads, tails)}
    values.update(head + tail for head, tail in product(heads, exponents)
                  if not head.lower().startswith("0x"))
    return sorted(values)


def frame(values):
    data = bytearray()
    for value in values:
        encoded = value.encode("ascii")
        if not 1 <= len(encoded) <= 255:
            raise ValueError("Invalid numeric probe length")
        data.append(len(encoded))
        data.extend(encoded)
    if not 1 <= len(data) <= 8192:
        raise ValueError("Invalid numeric probe batch")
    return data


def scan(command, data, count):
    result = run(command, cwd=ROOT, input=data, stdout=PIPE, timeout=240, check=True)
    if len(result.stdout) != count or any(code > 2 for code in result.stdout):
        raise ValueError("Invalid numeric probe response")
    return [("reject", "accept", "unsupported")[code] for code in result.stdout]


def parse(probe, scripts):
    results = probe(scripts)
    if len(results) != len(scripts) or any(error not in (None, "SyntaxError") for error in results):
        raise ValueError("Unexpected browser compile result")
    return ["accept" if error is None else "reject" for error in results]


def main():
    values = spellings()
    data = frame(values)
    cases = list(product(values, ("sloppy", "strict")))
    scripts = [('' if mode == 'sloppy' else '"use strict";') + f'({value})' for value, mode in cases]
    native = ["build/tests/numeric/numeric_probe"]
    for broken in [b"", b"\0", b"\x02a", b"\x01a" * 4097]:
        result = run(native, cwd=ROOT, input=broken, stdout=PIPE, timeout=5)
        if result.returncode != 65 or result.stdout:
            raise ValueError("Expected malformed batch rejection")
    results = {
        "native": scan(native, data, len(cases)),
        "psi": scan(["omega", "run", "--profile", "numeric_probe", "tests/omega/build.omg"], data, len(cases)),
        "chromium_script": parse(capture, scripts),
        "firefox_function": parse(compile_bodies, scripts),
    }
    differences = []
    for index, (value, mode) in enumerate(cases):
        observed = {name: rows[index] for name, rows in results.items()}
        if len(set(observed.values())) != 1:
            differences.append({"value": value, "mode": mode, **observed})
    summary = {"spellings": len(values), "total": len(cases), "agreed": len(cases) - len(differences),
               "failed": len(differences), "unrun": 0, "unsupported": results["native"].count("unsupported"),
               "accepted": {name: rows.count("accept") for name, rows in results.items()},
               "inputs_sha256": sha256(data).hexdigest(), "differences": differences}
    summary["native_sha256"] = sha256(bytes({"accept": 1, "reject": 0, "unsupported": 2}[value]
                                            for value in results["native"])).hexdigest()
    print(json.dumps(summary))
    unit = next(item for item in INVENTORY["units"] if item["id"] == "javascript.numeric_comparison")
    if summary != unit["baseline"]:
        raise ValueError("Numeric literal comparison changed")


if __name__ == "__main__":
    main()
