"""Compare labelled byte fixtures with a pinned, offline Chromium TextDecoder."""
from base64 import b64encode
import json
from random import Random
from subprocess import run

from encoding import CASES, LABEL_PROBES, decoded, web_labels
from corpus import ROOT

rng = Random(0x1252)
inputs = [(label, data) for label, data, _ in CASES]
for label in ("utf-8", "utf-16le", "utf-16be", "windows-1252"):
    for prefix in (b"", b"\xef\xbb\xbf", b"\xfe\xff", b"\xff\xfe"):
        for length in (0, 1, 256, 4095):
            inputs.append((label, prefix + rng.randbytes(length)))
for label, codec in web_labels():
    if codec in LABEL_PROBES:
        inputs.append(("\t" + label.upper() + "\r ", b"\x80A"))
request = [[name, b64encode(data).decode("ascii")] for name, data in inputs]
reply = run(["node", "tools/reference/encoding.mjs"], cwd=ROOT, check=True,
            input=json.dumps(request).encode(), stdout=-1, timeout=60)
expected = json.loads(reply.stdout)
for index, ((label, data), text) in enumerate(zip(inputs, expected, strict=True)):
    actual = decoded(label, data)
    if actual != text:
        pos = next((i for i, (a, b) in enumerate(zip(actual, text)) if a != b),
                   min(len(actual), len(text)))
        raise AssertionError(f"Fixture {index} ({label}) differs at scalar {pos} "
                             f"{actual[pos:pos+8]!r} vs Chromium {text[pos:pos+8]!r}")
print(f"{len(inputs)} byte fixtures match Chromium TextDecoder")
