"""Compare labelled byte fixtures with a pinned, offline Chromium TextDecoder."""
from base64 import b64encode
import json
from random import Random
from subprocess import run

from encoding import CASES, decoded, gb_cases, label_probes, single_byte_tables, web_labels
from corpus import ROOT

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
raw_inputs = [(label, data) for label, data, _ in gb_cases()]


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
    for index, ((label, data), text) in enumerate(zip(fixtures, expected, strict=True)):
        actual = decoded(label, data, raw=raw)
        if actual != text:
            pos = next((i for i, (a, b) in enumerate(zip(actual, text)) if a != b),
                       min(len(actual), len(text)))
            raise AssertionError(f"Fixture {index} ({label}) differs at scalar {pos} "
                                 f"{actual[pos:pos+8]!r} vs Chromium {text[pos:pos+8]!r}")


compare(inputs, raw=False)
compare(raw_inputs, raw=True)
print(f"{len(inputs)} document and {len(raw_inputs)} raw byte fixtures match Chromium TextDecoder")
