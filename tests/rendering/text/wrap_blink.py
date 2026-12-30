"""Compare constrained Latin lines with pinned Blink Range geometry."""
import json
from random import Random
import struct
from subprocess import check_output

from .shaping import CRYPTO, FONT, HB, ROOT, invoke, native, verified


def corpus():
    words = ["AV office", "a b", "a ff fi AV", "W W", "ffi x", "f́ f́", "éffice hello",
             "a" * 253 + " é", "a" * 256, "0 1 2 345", "á q́ ffi AV", "A A A A"]
    rng = Random(17)
    tokens = ["a", "abc", "ffi", "A", "é", "q́", "Á", "Hello", "AV", "w", "Z", "4"]
    for _ in range(18):
        words.append(" ".join(rng.choice(tokens) for _ in range(rng.randrange(2, 12))))
    return words


def check():
    verified(HB)
    verified(CRYPTO)
    font = verified(FONT)
    words = corpus()
    result = json.loads(check_output(["node", "tools/reference/shaping.mjs"], cwd=ROOT,
                                     input=json.dumps(dict(words=words, wrap=True)).encode(), timeout=90))
    print(result["backend"], result["version"], result["revision"])
    if result["backend"] != "chromium" or len(result["rows"]) != len(words):
        raise ValueError("Unexpected wrapping reference")
    failed = total = count = 0
    for text, row in zip(words, result["rows"], strict=True):
        glyphs = native(font, text.encode())
        for case in row["cases"]:
            total += 1
            width = case["width"]
            data = invoke(struct.pack(">I", width) + font, text.encode(), 0, "wrap")
            lines = []
            cursor = 0
            for i, (first, stop, advance, layout) in enumerate(struct.iter_unpack(">IIII", data)):
                if (first != cursor or not first < stop <= len(glyphs) or
                        (stop < len(glyphs) and glyphs[stop][0] != 3) or
                        advance != sum(glyph[4] for glyph in glyphs[first:stop]) or
                        layout != (advance + 7) // 8):
                    raise ValueError((text, width, i, first, stop, advance, layout))
                lines.append([0, i * 20 * 64, layout])
                cursor = stop + 1
            if cursor != len(glyphs) + 1:
                raise ValueError("Incomplete lines")
            count += len(lines)
            if case["lines"] != lines or case["height"] != len(lines) * 20:
                failed += 1
                print(text, width, "native", lines, "chromium", case["lines"], case["height"])
    print(json.dumps(dict(cases=total, lines=count, passed=total - failed, failed=failed, unrun=0)))
    if failed or total != 180 or count != 466:
        raise ValueError("Wrapping baseline drift")


if __name__ == "__main__":
    check()
