"""Cross-check Omega A8 masks against independent fontTools pen commands."""
from hashlib import sha256
from io import BytesIO
import json
import struct
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

import fontTools
from fontTools.pens.basePen import BasePen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
import numpy as np

from .shaping import CRYPTO, FONT, verified
from ...corpus import ROOT

BUILD = ROOT / "build/targets/coverage"
WIDTH, HEIGHT, RATE = 40, 32, 8


class Pen(BasePen):
    """Decompose components and implied on-curve points using the fontTools API."""

    def __init__(self, table, x, y):
        super().__init__(None)
        self.table = table
        self.origin = np.array([2 * x, 2 * y])
        self.lines = []
        self.curves = []

    def addComponent(self, name, transform):
        self.table[name].draw(TransformPen(self, transform), self.table)

    def _moveTo(self, point):
        self.start = self.previous = point

    def _lineTo(self, point):
        self.lines.append((self.previous, point))
        self.previous = point

    def _qCurveToOne(self, control, end):
        self.curves.append((self.previous, control, end))
        self.previous = end

    def _closePath(self):
        self._lineTo(self.start)

    def device(self, paths, count):
        points = np.asarray(paths, dtype=np.float64).reshape(-1, count, 2)
        translated = points * [10, -10] + self.origin
        if np.any(translated != np.rint(translated)):
            raise ValueError("Unexpected fractional contour point")
        return translated


def polygons(curves):
    """Bernstein evaluation at dyadic times is exact here in binary64."""
    if not len(curves):
        return np.empty((0, 2, 2))
    a, b, c = curves.transpose(1, 0, 2)
    error = np.max(abs(a - 2 * b + c), axis=1)
    exponent = np.ceil(np.log2(2 * np.maximum(error, 1)) / 2).astype(int)
    steps = np.clip(2 ** exponent, 2, 256)
    index = np.repeat(np.arange(len(steps)), steps)
    time = np.arange(len(index)) - np.repeat(np.cumsum(steps) - steps, steps)

    def vertices(t):
        u = t[:, None]
        points = a[index] * (1 - u)**2 + 2 * b[index] * (1 - u) * u + c[index] * u**2
        return np.trunc(points * 256) / 256

    return np.stack([vertices(time / steps[index]), vertices((time + 1) / steps[index])], axis=1)


def sample_rows(start, end):
    """Return every segment and sample row pair with ymin <= center < ymax."""
    low = np.clip(np.ceil((np.minimum(start, end) - 64) / 128).astype(int), 0, HEIGHT * RATE)
    high = np.clip(np.ceil((np.maximum(start, end) - 64) / 128).astype(int), 0, HEIGHT * RATE)
    active = np.flatnonzero(high > low)
    sizes = high[active] - low[active]
    index = np.repeat(active, sizes)
    rows = np.arange(len(index)) - np.repeat(np.cumsum(sizes) - sizes - low[active], sizes)
    return index, rows, np.sign(end[index] - start[index]).astype(int)


def deposit(events, rows, x, sign):
    # Resolve binary64 roundoff at exact contacts in the reference.
    # All final alpha comparisons are exact.
    position = (x - 64) / 128
    nearest = np.rint(position)
    cutoff = np.where(abs(position - nearest) <= 1e-9, nearest, position)
    columns = np.clip(np.ceil(cutoff), 0, WIDTH * RATE).astype(int)
    np.add.at(events, (rows, columns), sign)


def straight(events, lines):
    (ax, ay), (bx, by) = lines.transpose(1, 2, 0)
    k, rows, sign = sample_rows(ay, by)
    t = (rows * 128 + 64 - ay[k]) / (by[k] - ay[k])
    deposit(events, rows, ax[k] + t * (bx[k] - ax[k]), sign)


def quadratic(events, curves):
    """Solve y(t) separately on each monotone branch without subdivision."""
    (ax, ay), (bx, by), (cx, cy) = curves.transpose(1, 2, 0)
    b = 2 * (by - ay)
    a = ay - 2 * by + cy
    split = np.clip(np.divide(-b, 2 * a, out=np.zeros_like(b), where=a != 0), 0, 1)
    middle = np.where(split == 0, ay, np.where(split == 1, cy, ay + split * (b + split * a)))
    for start, end in ((ay, middle), (middle, cy)):
        k, rows, sign = sample_rows(start, end)
        aa, bb, cc = a[k], b[k], ay[k] - rows * 128 - 64
        discriminant = bb * bb - 4 * aa * cc
        if (discriminant < 0).any():
            raise ValueError("No real intersection")
        # The sign of y'(t) selects the root for this branch.
        t = np.divide(-cc, bb, out=np.zeros_like(cc), where=aa == 0)
        np.divide(sign * np.sqrt(discriminant) - bb, 2 * aa, out=t, where=aa != 0)
        if not np.isfinite(t).all() or np.any((t < -1e-8) | (t > 1 + 1e-8)):
            raise ValueError("Root outside curve")
        x = ax[k] * (1 - t)**2 + 2 * bx[k] * t * (1 - t) + cx[k] * t * t
        deposit(events, rows, x, sign)


def mask(events):
    # Closed contours allow evaluating winding from the right.
    covered = np.cumsum(events[:, 1:][:, ::-1], axis=1)[:, ::-1] != 0
    count = covered.reshape(HEIGHT, RATE, WIDTH, RATE).sum((1, 3))
    return (count * 255 + 32) // 64


def reference(face, gid, x, y):
    table = face["glyf"]
    pen = Pen(table, x, y)
    table[face.getGlyphName(gid)].draw(pen, table)
    curves = pen.device(pen.curves, 3)
    direct = np.zeros((HEIGHT * RATE, WIDTH * RATE + 1), int)
    straight(direct, pen.device(pen.lines, 2))
    polygon = direct.copy()
    straight(polygon, polygons(curves))
    quadratic(direct, curves)
    return mask(polygon), mask(direct)


# Each baseline pins all masks, followed by every analytical divergence.
# A different location or alpha value fails even if all totals agree.
BASELINES = {
    "face": {
        "masks": 6253, "pixels": 8003840, "ink_pixels": 604311,
        "a8_sha256": "4021ccdfa737930623826852ddba66ed91bd14e01852e343c86d6e7db3099cfc",
        "different_masks": 421, "different_pixels": 482, "max_delta": 8, "sum_delta": 1925,
        "differences_sha256": "db696e929365fc00a490cb25b93bab7e4995d2c78d0bda25fbc4edb51054ab69",
    },
    "clip": {
        "masks": 55, "pixels": 70400, "ink_pixels": 1974,
        "a8_sha256": "3364f9735ac58818b9621841d118a472d9d94bbe8597e6c1aec598b44494d9d4",
        "different_masks": 1, "different_pixels": 1, "max_delta": 4, "sum_delta": 4,
        "differences_sha256": "f21240ab9158b49d0aee2250a4d158702a11dfda71d7890ece09f2df6944323d",
    },
}


def fitted(face, gid):
    glyph = face["glyf"][face.getGlyphName(gid)]
    if not glyph.numberOfContours:
        return gid, 0, 0
    x, y = 512 - glyph.xMin * 5, 256 + glyph.yMax * 5
    if x + glyph.xMax * 5 > WIDTH * 512 or y - glyph.yMin * 5 > HEIGHT * 512:
        raise ValueError(f"Clipped face case {gid}")
    return gid, x, y


def clipped():
    return [(gid, x, y) for gid in (0, 3, 36, 50, 74, 163, 171, 690, 5044, 5923, 6252)
            for x, y in ((2048, 12288), (-510, 7161), (18463, 16967), (32767, 32767), (-32768, -32768))]


def native(payload, records, code=0):
    with TemporaryDirectory() as cwd:
        process = run([BUILD / "coverage_probe"], cwd=cwd, input=payload + records,
                      env={}, stdout=PIPE, timeout=120)
    if process.returncode != code or (code and process.stdout):
        raise ValueError(f"Expected exit {code}, got {process.returncode}, {len(process.stdout)} bytes")
    return process.stdout


def compare(label, cases, face, payload):
    records = b"".join(struct.pack(">Hhh", *case) for case in cases)
    raw = native(payload, records)
    masks = np.frombuffer(raw, dtype=np.uint8).reshape(len(cases), HEIGHT, WIDTH)
    changes = []
    for case, actual in zip(cases, masks, strict=True):
        polygon, direct = reference(face, *case)
        if not np.array_equal(polygon, actual):
            row, col = np.argwhere(polygon != actual)[0]
            raise ValueError(f"{label} {case} pixel ({row}, {col}) expected polygon alpha "
                             f"{polygon[row, col]}, got {actual[row, col]}")
        for row, col in np.argwhere(direct != actual):
            changes.append([*case, int(row), int(col), int(actual[row, col]), int(direct[row, col])])
    deltas = [abs(row[-1] - row[-2]) for row in changes]
    summary = {
        "masks": len(cases), "pixels": int(masks.size), "ink_pixels": int(np.count_nonzero(masks)),
        "a8_sha256": sha256(raw).hexdigest(),
        "different_masks": len({tuple(row[:3]) for row in changes}), "different_pixels": len(changes),
        "max_delta": max(deltas, default=0), "sum_delta": sum(deltas),
        "differences_sha256": sha256(json.dumps(changes, separators=(",", ":")).encode()).hexdigest(),
    }
    details = {"summary": summary, "columns": ["gid", "x512", "y512", "row", "column", "omega", "direct"],
               "differences": changes}
    (BUILD / f"{label}.json").write_text(json.dumps(details, indent=2) + "\n")
    if summary != BASELINES[label]:
        raise ValueError(f"Changed {label} baseline {summary}, see build/targets/coverage/{label}.json")
    print(f"{label} {len(cases)}/{len(cases)} polygon masks exact, "
          f"analytical curves differ on {summary['different_masks']} masks, "
          f"{len(changes)}/{masks.size} pixels, max delta {summary['max_delta']}/255")


def check():
    upstream = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]
    for key, observed in (("fonttools", fontTools.__version__), ("numpy", np.__version__)):
        if observed != upstream[key]["version"]:
            raise ValueError(f"Unexpected {key} {observed}, see docs/coverage.md")
    verified(CRYPTO)
    payload = verified(FONT)
    with TTFont(BytesIO(payload)) as face:
        if face["maxp"].numGlyphs != 6253 or face["head"].unitsPerEm != 2048:
            raise ValueError("Unexpected face")
        compare("face", [fitted(face, gid) for gid in range(6253)], face, payload)
        compare("clip", clipped(), face, payload)
    for invalid in (b"", bytes(5), bytes(37519), struct.pack(">Hhh", 6253, 0, 0), bytes(6) + b"\xff" * 6):
        native(payload, invalid, 64)
    native(payload[:-1], b"", 64)
    changed = bytearray(payload)
    changed[len(changed) // 2] ^= 1
    native(changed, bytes(6), 66)
    print("7 expected rejections, 0 failed, 0 unrun")


if __name__ == "__main__":
    check()
