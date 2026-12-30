"""Check every RGB byte of the offline Latin documents against a Python renderer."""
from io import BytesIO
import json

import fontTools
from fontTools.ttLib import TTFont
import numpy as np

from . import coverage
from ..png import decode
from . import latin
from . import shaping
from ...corpus import UPSTREAM

WIDTH, HEIGHT = 800, 600
INK = np.array([0x23, 0x50, 0x9A], dtype=np.int32)

# One tuple of normalized lines per div. Keep the line breaks explicit
# and independent of Omega's parser, line breaker and box diagnostics.
LINES = {
    "basic": [("Hello world",)],
    "wrap": [("Hello", "world")],
    "kern": [("AV AV",)],
    "ligature": [("office",)],
    "ligature split": [("office",)],
    "accent split": [("q\u0301 f\u0301", "café")],
    "entity": [("café", "au", "lait")],
    "spaces": [("café", "au")],
    "blank": [()],
    "zero": [("A", "I", "am")],
    "overflow": [("Hello", "world")],
    "digits": [("12", "34", "56")],
    "descenders": [("jggygy q\u0301",)],
    "right clip": [("W" * 50,)],
    "bottom clip": [("p",) * 31],
    "max length": [("a" * 256,)],
    "multiple": [("office AV",), ("g", "A", "B"), ("WAVY",)],
    "max runs": [("A",)] * 16,
    "sheet": [("AV", "café")],
}


def checked_font():
    for key, version in (("fonttools", fontTools.__version__), ("numpy", np.__version__)):
        if version != UPSTREAM[key]["version"]:
            raise ValueError(f"Unexpected {key} {version}, see docs/coverage.md")
    shaping.verified(shaping.CRYPTO)
    shaping.verified(shaping.HB)
    return shaping.verified(shaping.FONT)


def stamp(canvas, face, gid, x, y):
    """Place the pen origin at (x, y) in 1/512 px. Preserve the entire glyph."""
    glyph = face["glyf"][face.getGlyphName(gid)]
    if not glyph.numberOfContours:
        return
    # Fit the independent reference tile around the control hull. At
    # 20px, one design unit is exactly five 1/512-pixel placement units.
    left = (x + glyph.xMin * 5) // 512
    top = (y - glyph.yMax * 5) // 512
    right = left + coverage.WIDTH
    bottom = top + coverage.HEIGHT
    if x + glyph.xMax * 5 > right * 512 or y - glyph.yMin * 5 > bottom * 512:
        raise ValueError(f"Glyph {gid} exceeds reference tile")
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(WIDTH, right), min(HEIGHT, bottom)
    if x0 >= x1 or y0 >= y1:
        return
    polygon, _ = coverage.reference(face, gid, x - left * 512, y - top * 512)
    alpha = polygon[y0 - top:y1 - top, x0 - left:x1 - left, None].astype(np.int32)
    target = canvas[y0:y1, x0:x1]
    target[:] = (target * (255 - alpha) + INK * alpha + 127) // 255


def render(name, font, face):
    canvas = np.full((HEIGHT, WIDTH, 3), 255, dtype=np.uint8)
    y = 8
    lines = []
    for (width, _, count), block in zip(latin.CASES[name], LINES[name], strict=True):
        if len(block) != count:
            raise ValueError(f"Unexpected line count for {name}")
        canvas[y:y + 20 * count, 8:8 + width] = (0xFF, 0xF2, 0xC9)
        for line in block:
            lines.append((y + 17, line))
            y += 20
    canvas[y:y + 4, 8:23] = (255, 0, 0)

    # Text paints over all block backgrounds and clips only at the
    # viewport. HarfBuzz offsets are positive upward on the y axis.
    runs = shaping.oracle(font, [line for _, line in lines])
    for (baseline, _), run in zip(lines, runs, strict=True):
        pen = 8 * 512
        for gid, _, dx, dy, advance, vertical in run:
            if not gid or vertical:
                raise ValueError(f"Unexpected horizontal glyph for {name}")
            stamp(canvas, face, gid, pen + dx, baseline * 512 - dy)
            pen += advance
    return canvas.tobytes()


def expected(name):
    """Return packed 800×600 RGB8 for one named latin.CASES document."""
    font = checked_font()
    with TTFont(BytesIO(font)) as face:
        return render(name, font, face)


def check():
    if LINES.keys() != latin.CASES.keys():
        raise ValueError("Latin pixel fixtures and normalized lines differ")
    font = checked_font()
    negatives = latin.rejected(font, "png")
    failures = []
    with TTFont(BytesIO(font)) as face:
        for index, name in enumerate(latin.CASES):
            target = render(name, font, face)
            png = latin.invoke(font + latin.fixture(name).encode(), args=("png",))
            actual = decode(png, WIDTH, HEIGHT)
            if actual != target:
                lhs = np.frombuffer(actual, dtype=np.uint8).reshape(-1, 3)
                rhs = np.frombuffer(target, dtype=np.uint8).reshape(-1, 3)
                pixels = np.flatnonzero((lhs != rhs).any(axis=1))
                first = int(pixels[0])
                failures.append(dict(index=index, name=name, differing=len(pixels),
                                     x=first % WIDTH, y=first // WIDTH,
                                     expected=rhs[first].tolist(), actual=lhs[first].tolist()))
    total = len(latin.CASES)
    print(json.dumps(dict(backend="native", total=total, passed=total - len(failures),
                          failed=len(failures), unrun=0, pixels=total * WIDTH * HEIGHT,
                          expected_rejections=negatives, failures=failures)))
    baseline = next(row["baseline"] for row in latin.INVENTORY["units"] if row["id"] == "render.latin")
    if baseline != dict(expected_rejections=negatives, passed=total - len(failures), failed=len(failures), unrun=0, pixels=total * WIDTH * HEIGHT):
        raise ValueError("Unexpected native pixel baseline")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(check())
