"""Compare native glyph advances with real pinned Chromium text metrics."""
from subprocess import check_output
import json

from shaping import CRYPTO, FONT, HB, ROOT, corpus, native, verified


def check():
    verified(HB)
    verified(CRYPTO)
    font = verified(FONT)
    words = corpus()
    result = json.loads(check_output(["node", "tools/reference/shaping.mjs"], cwd=ROOT,
                                     input=json.dumps(words).encode(), timeout=90))
    print(result["backend"], result["version"], result["revision"])
    if result["backend"] != "chromium" or len(result["rows"]) != len(words):
        raise ValueError("Unexpected shaping reference")
    failed = 0
    total = 0
    for i, (text, observed) in enumerate(zip(words, result["rows"], strict=True)):
        glyphs = native(font, text.encode())
        total += len(glyphs)
        width = sum(g[4] for g in glyphs)
        # Compare at full precision on canvas. Blink lays out each
        # unbroken run at the next representable 1/64px boundary.
        units = (width + 7) // 8
        expected = dict(canvas512=width, range64=units, block64=units, glyphs=len(glyphs))
        if observed != expected:
            failed += 1
            print(i, repr(text), "native", expected, "chromium", observed)
    print(json.dumps(dict(runs=len(words), glyphs=total, passed=len(words) - failed,
                          failed=failed, unrun=0)))
    if failed or (len(words), total) != (69, 3579):
        raise ValueError("Latin shaping baseline drift")


if __name__ == "__main__":
    check()
