"""Compare numeric, string and template literals. No generated expression runs in a browser."""
from hashlib import sha256
from itertools import product
import json
from subprocess import PIPE, run

from ..corpus import INVENTORY, ROOT
from .reference import capture, compile_bodies


def numbers():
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


def strings():
    # Neither quote occurs inside a generated body except as a single
    # escaped character. Never accidentally compare a multi-token expression.
    bodies = {"", "x", "π", "a\x00b", "\x85", "use strict", r"use\x20strict"}
    for line in ("\r", "\n", "\r\n", "\u2028", "\u2029"):
        bodies.update((line, "a" + line + "b", "\\" + line, "a\\" + line + "b"))
    for escaped in ("\\", "'", '"', "v", "z", "b", "n", "t", "π", "U0010", "X41",
                    "x", "x0", "x00", "xFF", "xa", "xz0", "x0_0", "xABC"):
        bodies.add("\\" + escaped)
    for digit, suffix in product("0123456789", ("", "0", "7", "8", "9", "00", "77", "a")):
        bodies.add("\\" + digit + suffix)
    for value in ("", "0", "00", "000", "0000", "0041", "00000000000000", "d800", "dfff", "10ffff",
                  "110000", "1f600", "1_2", "z", "+1", "f ", "0000000d800", "10FFFFF"):
        bodies.update(("\\u" + value, "\\u{" + value + "}", "\\u{" + value))
    bodies.add(r"\uD800\uDC00")
    return sorted({quote + body + quote for quote, body in product(("'", '"'), bodies)})


def templates():
    # Vary the same body in a whole template, a head and a tail.
    # Keep the only substitution fixed so no expression parser is needed.
    bodies = ["", "a", "\r\n", "\u2028", "\\\r\n", r"\`", r"\${a}", r"\\", r"\0",
              r"\z", r"\xFF", r"\u0041", r"\uD800", r"\u{10ffff}", r"\u{0000}",
              r"\00", r"\08", r"\09", r"\1", r"\7", r"\8", r"\9", r"\x", r"\x0",
              r"\xG0", r"\u", r"\u000", r"\u{}", r"\u{0", r"\u{z}", r"\u{110000}",
              r"\u{1_2}", r"\x\`", r"\u\`", r"\8\x"]
    values = {"`", "`\\", "`\\`", "`${0}", "`${0}\\"}
    for body in bodies:
        values.update(("`" + body + "`", "`" + body + "${0}`", "`${0}" + body + "`"))
    return sorted(values)


def frame(values):
    data = bytearray()
    for value in values:
        encoded = value.encode("utf-8")
        if not 1 <= len(encoded) <= 255:
            raise ValueError("Invalid literal probe length")
        data.append(len(encoded))
        data.extend(encoded)
    if not 1 <= len(data) <= 8192:
        raise ValueError("Invalid literal probe batch")
    return data


def scan(command, data, count):
    result = run(command, cwd=ROOT, input=data, stdout=PIPE, timeout=240, check=True)
    if len(result.stdout) != count or any(code > 2 for code in result.stdout):
        raise ValueError("Invalid literal probe response")
    return [("reject", "accept", "unsupported")[code] for code in result.stdout]


def parse(probe, scripts):
    results = probe(scripts)
    if len(results) != len(scripts) or any(error not in (None, "SyntaxError") for error in results):
        raise ValueError("Unexpected browser compile result")
    return ["accept" if error is None else "reject" for error in results]


def main():
    corpora = [("numeric", numbers()), ("string", strings()), ("template", templates())]
    data = frame([value for _, group in corpora for value in group])
    cases = []
    for name, values in corpora:
        modes = ("untagged", "tagged") if name == "template" else ("sloppy", "strict")
        cases.extend(product(values, modes))
    scripts = [('"use strict";' if mode == "strict" else "") +
               "(" + ("tag" if mode == "tagged" else "") + value + ")" for value, mode in cases]
    native = ["build/tests/literals/literal_probe"]
    for broken in [b"", b"\0", b"\x02a", b"\x01\xff", b"\x01a" * 4097]:
        result = run(native, cwd=ROOT, input=broken, stdout=PIPE, timeout=5)
        if result.returncode != 65 or result.stdout:
            raise ValueError("Expected malformed batch rejection")
    results = {
        "native": scan(native, data, len(cases)),
        "psi": scan(["omega", "run", "--profile", "literal_probe", "tests/omega/javascript/build.omg"], data, len(cases)),
        "chromium_script": parse(capture, scripts),
        "firefox_function": parse(compile_bodies, scripts),
    }
    start = 0
    for name, values in corpora:
        end = start + 2 * len(values)
        report(name, values, cases[start:end], {key: rows[start:end] for key, rows in results.items()})
        start = end


def report(corpus, values, cases, results):
    data = frame(values)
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
    print(json.dumps({"corpus": corpus, **summary}))
    unit = next(item for item in INVENTORY["units"] if item["id"] == f"javascript.{corpus}_comparison")
    if summary != unit["baseline"]:
        raise ValueError(f"{corpus} literal comparison changed")


if __name__ == "__main__":
    main()
