"""Check both caret neighbors and every interior byte against Unicode data."""
from hashlib import sha256
from pathlib import Path
import json
from subprocess import PIPE, run
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from ..corpus import INVENTORY, ROOT, UPSTREAM

URL = "https://www.unicode.org/Public/18.0.0/ucd/auxiliary/GraphemeBreakTest.txt"
NATIVE = ["build/targets/input/graphemes"]
PSI = ["omega", "run", "targets/input/build.omg"]


def corpus():
    pin = UPSTREAM["grapheme_break"]
    cache = ROOT / "build/corpus/unicode/GraphemeBreakTest.txt"
    if pin["url"] != URL:
        raise ValueError("Unexpected Unicode corpus URL")
    if cache.exists():
        data = cache.read_bytes()
    else:
        with urlopen(URL, timeout=30) as response:
            data = response.read(512 * 1024)
    if sha256(data).hexdigest() != pin["sha256"]:
        raise ValueError("Unicode grapheme test checksum mismatch")
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=cache.parent) as directory:
            tmp = Path(directory) / "download"
            tmp.write_bytes(data)
            tmp.replace(cache)
    return data.decode("utf-8").splitlines()


def cases(lines):
    for number, line in enumerate(lines, 1):
        parts = line.partition("#")[0].split()
        if not parts:
            continue
        if len(parts) % 2 == 0 or parts[0] != "÷" or parts[-1] != "÷":
            raise ValueError(f"Invalid Unicode case at line {number}")
        text = bytearray()
        offsets = [0]
        for scalar, marker in zip(parts[1::2], parts[2::2], strict=True):
            text.extend(chr(int(scalar, 16)).encode("utf-8"))
            if marker == "÷":
                offsets.append(len(text))
            elif marker != "×":
                raise ValueError(f"Unknown marker on line {number}")
        if len(text) >= 255:
            raise ValueError(f"Input too long at line {number}")
        yield number, bytes(text), offsets


def expected(text, offsets):
    pairs = bytearray([255, 255]) * (1 + len(text))
    for i, offset in enumerate(offsets):
        pairs[2 * offset] = offsets[i - 1] if i else 0
        pairs[2 * offset + 1] = offsets[i + 1] if i + 1 < len(offsets) else len(text)
    return bytes(pairs)


def compare(command, rows):
    data = b"".join(bytes([len(text)]) + text for _, text, _ in rows)
    if not 0 < len(data) <= 8192:
        raise ValueError("Invalid Unicode batch length")
    actual = run(command, cwd=ROOT, input=data, stdout=PIPE, check=True, timeout=300).stdout
    cursor = boundaries = 0
    failures = []
    for line, text, offsets in rows:
        wanted = expected(text, offsets)
        received = actual[cursor:cursor + len(wanted)]
        if wanted != received:
            failures.append([line, wanted.hex(), received.hex()])
        cursor += len(wanted)
        boundaries += len(offsets)
    if cursor != len(actual):
        raise ValueError("Unexpected Unicode probe output length")
    return {"total": len(rows), "passed": len(rows) - len(failures), "failed": len(failures),
            "boundaries": boundaries, "interior": cursor // 2 - boundaries, "unrun": 0, "failures": failures}


def main():
    for bad in (b"", b"\x01", b"\x02a", b"\x01\xff", b"\xff" + b"a" * 255, bytes(8193)):
        if run(NATIVE, cwd=ROOT, input=bad, stdout=PIPE, timeout=10).returncode != 65:
            raise ValueError("Probe accepted invalid framing or text")
    if run(NATIVE, cwd=ROOT, input=b"\0", stdout=PIPE, check=True, timeout=10).stdout != b"\0\0":
        raise ValueError("Missing boundary in empty input")
    rows = list(cases(corpus()))
    results = {name: compare(command, rows) for name, command in (("native", NATIVE), ("psi", PSI))}
    print(json.dumps(results))
    unit = next(unit for unit in INVENTORY["units"] if unit["id"] == "input.graphemes")
    if results != unit["baseline"]:
        raise ValueError("Grapheme neighbors changed")


if __name__ == "__main__":
    main()
