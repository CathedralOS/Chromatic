"""Compare native tokenizer events with pinned html5lib tokenizer suites.

Upstream MIT, copyright 2006–2013 James Graham, Geoffrey Sneddon and
other contributors. License at BASE + "LICENSE". No corpus is vendored.
Run "omega build build.omg" before this test.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import PIPE, TimeoutExpired, run
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "build/chromatic"
PIN = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["html5lib"]
REV = PIN["commit"]
BASE = f"https://raw.githubusercontent.com/html5lib/html5lib-tests/{REV}/"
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
    "Q": "noncharacter-in-input-stream",
    "R": "surrogate-character-reference",
    "S": "noncharacter-character-reference",
    "T": "control-character-reference",
    "U": "unknown-named-character-reference",
    "V": "unexpected-equals-sign-before-attribute-name",
    "W": "unexpected-character-in-attribute-name",
    "X": "missing-attribute-value",
    "Y": "unexpected-character-in-unquoted-attribute-value",
    "Z": "missing-whitespace-between-attributes",
    "s": "eof-in-script-html-comment-like-text",
    "c": "eof-in-cdata",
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
    "r": "duplicate-attribute",
    "x": "end-tag-with-trailing-solidus",
    "y": "end-tag-with-attributes",
    "z": "unexpected-solidus-in-tag",
}


def unescape(value):
    # html5lib doubleEscaped requests one extra pass over literal \uHHHH
    # sequences in the input and all output strings, including attribute keys.
    if isinstance(value, str):
        return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), value)
    if isinstance(value, list):
        return [unescape(item) for item in value]
    if isinstance(value, dict):
        return {unescape(key): unescape(item) for key, item in value.items()}
    return value


def corpus(pin):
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
    tests = json.loads(data)["tests"]
    for case in tests:
        if case.get("doubleEscaped"):
            case["input"] = unescape(case["input"])
            case["output"] = unescape(case["output"])
    return tests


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
                attributes = {}
                key = value = None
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
        elif pending in ("s", "e"):
            if op == "n" and key is None and not attributes:
                data.append(byte)
            elif op == "a" and key is None and byte == 0:
                key = bytearray()
                value = None
            elif op == "k" and key is not None:
                key.append(byte)
            elif op == "=" and key and byte in (0, 1):
                name = key.decode()
                if bool(byte) != (name in attributes):
                    raise ValueError(f"invalid duplicate flag for {name!r}")
                if not byte:
                    value = attributes[name] = bytearray()
                key = None
            elif op == "w" and value is not None:
                value.append(byte)
            elif op == ">" and key is None and byte in (0, 1):
                if pending == "s":
                    attrs = {k: v.decode() for k, v in attributes.items()}
                    tokens.append(["StartTag", data.decode(), attrs] + ([True] if byte else []))
                else:
                    tokens.append(["EndTag", data.decode()])
                data.clear()
                pending = None
            else:
                raise ValueError(f"invalid tag event {(op, byte)!r}")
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


COMMANDS = {
    "Data state": [],
    "CDATA section state": ["cdata"],
    "PLAINTEXT state": ["plaintext"],
    "RCDATA state": ["rcdata"],
    "RAWTEXT state": ["rawtext"],
    "Script data state": ["script"],
}


def report(suite, counts):
    print(f"html5lib {suite}: {counts['fixtures']} fixtures, {counts['states']} initial-state cases, "
          f"{counts['passed']} passed, {counts['failed']} failed, "
          f"{counts['unsupported']} unsupported (unpaired surrogates)")


def check(pin):
    suite = pin["path"]
    tests = corpus(pin)
    counts = Counter(fixtures=len(tests))
    for index, case in enumerate(tests, 1):
        states = case.get("initialStates", ["Data state"])
        counts["states"] += len(states)
        # UTF-8 cannot carry isolated surrogate code points. Never substitute
        # U+FFFD or classify a tokenizer failure as an unsupported input.
        try:
            source = case["input"].encode("utf-8")
        except UnicodeEncodeError:
            counts["unsupported"] += len(states)
            continue
        for state in states:
            try:
                command = [BINARY, "tokens", *COMMANDS[state]]
                if state in ("RCDATA state", "RAWTEXT state", "Script data state") and "lastStartTag" in case:
                    command.append(case["lastStartTag"])
                result = run(command, input=source, stdout=PIPE, timeout=5)
                if result.returncode:
                    raise ValueError(f"exit {result.returncode}")
                expected = case["output"], [e["code"] for e in case.get("errors", [])]
                actual = decode(result.stdout)
                if actual != expected:
                    raise ValueError(f"expected {expected!r}, got {actual!r}")
                counts["passed"] += 1
            except (TimeoutExpired, ValueError, KeyError) as error:
                counts["failed"] += 1
                print(f"FAIL {suite} #{index} {state} {case['description']}: {error}")
    report(suite, counts)
    if (counts["fixtures"] != pin["cases"]
            or counts["states"] != pin.get("initial_states", pin["cases"])
            or counts["unsupported"] != pin.get("unpaired_surrogates", 0)
            or counts["states"] == counts["unsupported"]
            or counts["passed"] + counts["failed"] + counts["unsupported"] != counts["states"]):
        raise ValueError(f"initial-state coverage changed for {suite}")
    return counts


def main():
    total = Counter()
    for pin in PIN["suites"]:
        total.update(check(pin))
    report("overall", total)
    return int(total["failed"] != 0 or total["passed"] == 0)


if __name__ == "__main__":
    raise SystemExit(main())
