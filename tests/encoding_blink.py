"""Compare labelled byte fixtures with a pinned, offline Chromium TextDecoder."""
import argparse
from base64 import b64encode
import json
from random import Random
from subprocess import run

from encoding import CASES, decoded, label_probes, single_byte_tables, web_labels
from encoding_multibyte import cjk_cases, gb_cases, iso2022_cases
from corpus import ROOT

parser = argparse.ArgumentParser()
parser.add_argument("--check-baseline", action="store_true")
args = parser.parse_args()

# Pinned Blink returns a control or Latin-1 character and an unpaired
# low surrogate for each of the four Big5 double mappings. Keep the
# exact native scalars and Chromium UTF-16 units separate.
DIFFERENCES = {
    ("big5", "8862"): ("Ê\u0304", "\x93\udf04"),
    ("big5", "8864"): ("Ê\u030c", "\x93\udf0c"),
    ("big5", "88a3"): ("ê\u0304", "\xb3\udf04"),
    ("big5", "88a5"): ("ê\u030c", "\xb3\udf0c"),
    # At EOF Chromium emits the last byte of a truncated escape as
    # ASCII. The Encoding Standard uses the active output state on recovery.
    ("iso-2022-jp", "1b24421b24"): ("��", "�$"),
    ("iso-2022-jp", "1b24421b28"): ("��", "�("),
    ("iso-2022-jp", "1b28491b24"): ("�､", "�$"),
    ("iso-2022-jp", "1b28491b28"): ("�ｨ", "�("),
}

rng = Random(0x1252)
inputs = [(label, data) for label, data, _ in CASES]
for label in ("utf-8", "utf-16le", "utf-16be", "windows-1252"):
    for prefix in (b"", b"\xef\xbb\xbf", b"\xfe\xff", b"\xff\xfe"):
        for length in (0, 1, 256, 4095):
            inputs.append((label, prefix + rng.randbytes(length)))
probes = label_probes()
tables = single_byte_tables()
for label, codec in web_labels():
    if codec in probes:
        data = bytes(range(256)) if codec in tables and codec != "windows-1252" else b"\x80A"
        if codec in ("gbk", "gb18030"):
            data = bytes.fromhex("d6 d0 ce c4 80 94 39 fc 36 81 30")
        inputs.append(("\t" + label.upper() + "\r ", data))
inputs.extend((codec, bytes(range(256))) for codec in tables)
raw_inputs = [(label, data) for group in (gb_cases(), cjk_cases(), iso2022_cases()) for label, data, _ in group]


def compare(fixtures, *, raw):
    flags = ["--raw"] if raw else []
    request = [[name, b64encode(data).decode("ascii")] for name, data in fixtures]
    expected = []
    for start in range(0, len(request), 128):
        batch = request[start:start + 128]
        reply = run(["node", "tools/reference/encoding.mjs", *flags], cwd=ROOT, check=True,
                    input=json.dumps(batch).encode(), stdout=-1, timeout=60)
        results = json.loads(reply.stdout)
        if len(results) != len(batch):
            raise ValueError("Incomplete Chromium encoding batch")
        expected.extend(results)
    differences = {}
    for index, ((label, data), text) in enumerate(zip(fixtures, expected, strict=True)):
        actual = decoded(label, data, raw=raw)
        if actual != text:
            key = (label, data.hex())
            if raw and key in DIFFERENCES and key not in differences:
                differences[key] = (actual, text)
                continue
            pos = next((i for i, (a, b) in enumerate(zip(actual, text)) if a != b),
                       min(len(actual), len(text)))
            raise AssertionError(f"Fixture {index} ({label}) differs at scalar {pos} "
                                 f"{actual[pos:pos+8]!r} vs Chromium {text[pos:pos+8]!r}")

    return differences


compare(inputs, raw=False)
observed = compare(raw_inputs, raw=True)
total = len(inputs) + len(raw_inputs)
print(f"{len(inputs)} document and {len(raw_inputs)} raw byte fixtures, "
      f"{total - len(observed)}/{total} match Chromium TextDecoder")
if observed != (DIFFERENCES if args.check_baseline else {}):
    raise AssertionError(f"Decoder differences (native, Chromium): {observed!a}")
