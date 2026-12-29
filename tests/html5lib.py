"""Compare native tokenizer events with html5lib-tests tokenizer/test1.test.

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
            "Start/End Tag", "Two unclosed start tags", "plaintext element"}
ERRORS = {
    "C": "cdata-in-html-content",
    "D": "disallowed-processing-instruction-target",
    "F": "invalid-first-character-of-processing-instruction-target",
    "I": "invalid-processing-instruction-target",
    "P": "eof-in-processing-instruction",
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


def corpus():
    cache = ROOT / "build" / f"html5lib-{REV}.test"
    if cache.exists():
        data = cache.read_bytes()
    else:
        with urlopen(BASE + PIN["path"], timeout=30) as response:
            data = response.read()
    if sha256(data).hexdigest() != PIN["sha256"]:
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
        elif pending is None and (op in ("s", "e") or (op in ("[", "?") and byte == 0)):
            if data:
                tokens.append(["Character", data.decode()])
                data.clear()
            pending = op
            if op in ("s", "e"):
                data.append(byte)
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
    if pending == "?" and not events.endswith(b"!P"):
        raise ValueError("missing processing instruction commit or EOF error")
    if pending is None and data:
        tokens.append(["Character", data.decode()])
    return tokens, errors  # Any uncommitted tag is discarded at EOF.


def main():
    tests = corpus()
    # The pinned file contains 17 normal and bogus comments in the Data state.
    required = REQUIRED | {case["description"] for case in tests
                           if any(token[0] == "Comment" for token in case["output"])}
    passed = set()
    failed = unsupported = other_state = 0
    for case in tests:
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
        except (TimeoutExpired, ValueError, KeyError) as error:
            failed += 1
            print(f"FAIL {label}: {error}")
    print(f"html5lib test1.test: {len(tests)} total, {len(passed)} passed, "
          f"{failed} failed, {unsupported + other_state} unsupported "
          f"({other_state} other initial state, {unsupported} exit 65)")
    return int(bool(failed or required - passed))


if __name__ == "__main__":
    raise SystemExit(main())
