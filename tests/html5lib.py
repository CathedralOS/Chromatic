"""Compare native tokenizer events with pinned html5lib tokenizer suites.

Upstream MIT, copyright 2006–2013 James Graham, Geoffrey Sneddon and
other contributors. License at BASE + "LICENSE". No corpus is vendored.
Run "omega build build.omg" before this test.
"""
from hashlib import sha256
import json
from pathlib import Path
from subprocess import PIPE, TimeoutExpired, run
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "build/chromatic"
PIN = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["html5lib"]
REV = PIN["commit"]
BASE = f"https://raw.githubusercontent.com/html5lib/html5lib-tests/{REV}/"
# A new pass must never compensate for silently dropping a previous case.
REQUIRED = {"Single Start Tag", "Empty end tag", "Empty start tag",
            "Start/End Tag", "Two unclosed start tags", "plaintext element",
            "Ampersand EOF", "Ampersand ampersand EOF", "Ampersand space EOF",
            "Ampersand, number sign", "Unfinished numeric entity",
            "Non-ASCII character reference name", "ASCII decimal entity",
            "ASCII hexadecimal entity", "Unfinished entity", "Partial entity match at end of file",
            "Entity with trailing semicolon (1)", "Entity with trailing semicolon (2)",
            "Entity without trailing semicolon (1)", "Entity without trailing semicolon (2)"}
ERRORS = {
    "0": "eof-in-doctype",
    "1": "missing-whitespace-before-doctype-name",
    "2": "missing-doctype-name",
    "3": "invalid-character-sequence-after-doctype-name",
    "4": "missing-whitespace-after-doctype-public-keyword",
    "5": "missing-doctype-public-identifier",
    "6": "missing-quote-before-doctype-public-identifier",
    "7": "abrupt-doctype-public-identifier",
    "8": "missing-whitespace-between-doctype-public-and-system-identifiers",
    "9": "missing-whitespace-after-doctype-system-keyword",
    "A": "missing-doctype-system-identifier",
    "B": "missing-quote-before-doctype-system-identifier",
    "C": "cdata-in-html-content",
    "D": "disallowed-processing-instruction-target",
    "E": "abrupt-doctype-system-identifier",
    "F": "invalid-first-character-of-processing-instruction-target",
    "G": "unexpected-character-after-doctype-system-identifier",
    "I": "invalid-processing-instruction-target",
    "J": "absence-of-digits-in-numeric-character-reference",
    "L": "control-character-in-input-stream",
    "M": "missing-semicolon-after-character-reference",
    "N": "null-character-reference",
    "O": "character-reference-outside-unicode-range",
    "P": "eof-in-processing-instruction",
    "R": "surrogate-character-reference",
    "S": "noncharacter-character-reference",
    "T": "control-character-reference",
    "U": "unknown-named-character-reference",
    "a": "abrupt-closing-of-empty-comment",
    "f": "eof-in-comment",
    "h": "incorrectly-closed-comment",
    "i": "invalid-first-character-of-tag-name",
    "m": "missing-end-tag-name",
    "n": "nested-comment",
    "o": "incorrectly-opened-comment",
    "t": "eof-in-tag",
    "b": "eof-before-tag-name",
    "u": "unexpected-null-character",
    "x": "end-tag-with-trailing-solidus",
}


def corpus(pin=PIN):
    cache = ROOT / "build" / f"html5lib-{REV}-{Path(pin['path']).name}"
    if cache.exists():
        data = cache.read_bytes()
    else:
        with urlopen(BASE + pin["path"], timeout=30) as response:
            data = response.read()
    if sha256(data).hexdigest() != pin["sha256"]:
        raise ValueError(f"html5lib checksum mismatch, inspect {cache}")
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    return json.loads(data)["tests"]


def decode(events):
    tokens, errors = [], []
    data = bytearray()
    target = bytearray()
    pending = None
    for op, byte in zip(events[::2], events[1::2], strict=True):
        op = chr(op)
        if op == "!":
            errors.append(ERRORS[chr(byte)])
        elif op == "c" and pending is None:
            data.append(byte)
        elif pending is None and (op in ("s", "e") or (op in ("[", "?", "T") and byte == 0)):
            if data:
                tokens.append(["Character", data.decode()])
                data.clear()
            pending = op
            if op in ("s", "e"):
                data.append(byte)
            elif op == "T":
                public_id = system_id = None
        elif op == "N" and pending == "T":
            data.append(byte)
        elif op == "U" and pending == "T" and data and byte == 0:
            public_id = bytearray()
            pending = "U"
        elif op == "S" and pending in ("T", "U") and data and byte == 0:
            system_id = bytearray()
            pending = "S"
        elif op == "j" and pending in ("U", "S"):
            (public_id if pending == "U" else system_id).append(byte)
        elif op == "K" and pending in ("T", "U", "S") and byte in (0, 1):
            # html5lib's final field is the inverse of WHATWG's force-quirks flag.
            tokens.append(["DOCTYPE", data.decode() or None,
                           public_id.decode() if public_id is not None else None,
                           system_id.decode() if system_id is not None else None, not byte])
            data.clear()
            pending = None
        elif op == "p" and pending == "?" and not data:
            target.append(byte)
        elif op == "v" and pending == "?" and target:
            data.append(byte)
        elif op == ";" and pending == "?" and target and byte == 0:
            tokens.append(["ProcessingInstruction", target.decode(), data.decode()])
            target.clear()
            data.clear()
            pending = None
        elif op == "~" and pending == "?" and not data and byte == 0:
            data.extend(b"?")
            data.extend(target)
            target.clear()
            pending = "["
        elif op == "d" and pending == "[":
            data.append(byte)
        elif op == "]" and pending == "[" and byte == 0:
            tokens.append(["Comment", data.decode()])
            data.clear()
            pending = None
        elif op == "n" and pending in ("s", "e"):
            data.append(byte)
        elif op == ">" and pending in ("s", "e") and byte in (0, 1):
            if pending == "s":
                tokens.append(["StartTag", data.decode(), {}] + ([True] if byte else []))
            else:
                tokens.append(["EndTag", data.decode()])
            data.clear()
            pending = None
        else:
            raise ValueError(f"invalid tokenizer event {(op, byte)!r}")
    if pending == "[":
        raise ValueError("missing comment commit at EOF")
    if pending in ("T", "U", "S"):
        raise ValueError("missing DOCTYPE commit at EOF")
    if pending == "?" and not events.endswith(b"!P"):
        raise ValueError("missing processing instruction commit or EOF error")
    if pending is None and data:
        tokens.append(["Character", data.decode()])
    return tokens, errors  # Any uncommitted tag is discarded at EOF.


def check(suite, tests, required):
    passed = set()
    pass_count = 0
    failed = unsupported = other_state = 0
    for index, case in enumerate(tests, 1):
        label = case["description"]
        if "Data state" not in case.get("initialStates", ["Data state"]):
            other_state += 1
            continue
        try:
            result = run([BINARY, "tokens"], input=case["input"].encode(), stdout=PIPE, timeout=5)
            if result.returncode == 65 and label not in required:
                unsupported += 1
                continue
            if result.returncode:
                raise ValueError(f"exit {result.returncode}")
            expected = case["output"], [e["code"] for e in case.get("errors", [])]
            actual = decode(result.stdout)
            if actual != expected:
                raise ValueError(f"expected {expected!r}, got {actual!r}")
            passed.add(label)
            pass_count += 1
        except (TimeoutExpired, ValueError, KeyError) as error:
            failed += 1
            print(f"FAIL {suite} #{index} {label}: {error}")
    print(f"html5lib {suite}: {len(tests)} total, {pass_count} passed, "
          f"{failed} failed, {unsupported + other_state} unsupported "
          f"({other_state} other initial state, {unsupported} exit 65)")
    return int(bool(failed or required - passed))


def main():
    tests = corpus()
    # The pinned file contains 17 comments and 5 DOCTYPEs in the Data state.
    required = REQUIRED | {case["description"] for case in tests
                           if any(token[0] in ("Comment", "DOCTYPE") for token in case["output"])}
    failed = check("test1.test", tests, required)
    for pin in PIN["entity_suites"]:
        cases = corpus(pin)
        # Exercise the complete suite, allowing exit 65 only for attribute fixtures.
        text = [t for t in cases if not t["input"].startswith("<h a=")]
        if (len(cases) != pin["cases"] or len(cases) - len(text) != pin["attributes"]
                or any(t.get("initialStates") or t.get("doubleEscaped") for t in cases)):
            raise ValueError(f"unexpected character reference corpus for {pin['path']}")
        failed |= check(pin["path"], cases, {t["description"] for t in text})
    for pin in PIN["doctype_suites"]:
        # Scope by input and initial state only. No expected-output filtering.
        cases = [t for t in corpus(pin)
                 if t["input"][:9].lower() == "<!doctype"
                 and "Data state" in t.get("initialStates", ["Data state"])]
        if len(cases) != pin["cases"] or any(t.get("doubleEscaped") for t in cases):
            raise ValueError(f"unexpected DOCTYPE selection for {pin['path']}")
        failed |= check(pin["path"] + " DOCTYPE", cases, {t["description"] for t in cases})
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
