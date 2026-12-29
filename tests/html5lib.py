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
    "i": "invalid-first-character-of-tag-name",
    "m": "missing-end-tag-name",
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
    text, name = bytearray(), bytearray()
    tag = None
    for op, byte in zip(events[::2], events[1::2], strict=True):
        op = chr(op)
        if op == "!":
            errors.append(ERRORS[chr(byte)])
        elif op == "c" and not tag:
            text.append(byte)
        elif op in ("s", "e") and not tag:
            if text:
                tokens.append(["Character", text.decode()])
                text.clear()
            tag = op
            name = bytearray([byte])
        elif op == "n" and tag:
            name.append(byte)
        elif op == ">" and tag and byte in (0, 1):
            if tag == "s":
                tokens.append(["StartTag", name.decode(), {}] + ([True] if byte else []))
            else:
                tokens.append(["EndTag", name.decode()])
            tag = None
        else:
            raise ValueError(f"invalid tokenizer event {(op, byte)!r}")
    if text:
        tokens.append(["Character", text.decode()])
    return tokens, errors  # Any uncommitted tag is discarded at EOF.


def main():
    tests = corpus()
    passed = set()
    failed = unsupported = other_state = 0
    for case in tests:
        label = case["description"]
        if "Data state" not in case.get("initialStates", ["Data state"]):
            other_state += 1
            continue
        try:
            result = run([BINARY, "tokens"], input=case["input"].encode(), stdout=PIPE, timeout=5)
            if result.returncode == 65 and label not in REQUIRED:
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
    return int(bool(failed or REQUIRED - passed))


if __name__ == "__main__":
    raise SystemExit(main())
