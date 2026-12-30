"""Compare every pinned glyph to fontTools' independent glyf decoder."""
from collections import Counter
from io import BytesIO
import json
import struct
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

import fontTools
from fontTools.ttLib import TTFont

from .shaping import CRYPTO, EXPECTED, FONT, verified
from ...corpus import ROOT


def native(font, indices, code=0):
    with TemporaryDirectory() as cwd:
        process = run([ROOT / "build/targets/outlines/outline_probe"], cwd=cwd, input=font + indices,
                      env={}, stdout=PIPE, timeout=20)
    if process.returncode != code or (code and process.stdout):
        raise ValueError(f"Expected status {code}, got {process.returncode}, {len(process.stdout)} output bytes")
    return process.stdout


def encode(indices):
    return b"".join(struct.pack(">H", gid) for gid in indices)


def compare(payload):
    counts = Counter()
    records = []
    errors = []
    with TTFont(BytesIO(payload)) as face:
        if face["maxp"].numGlyphs != 6253 or face["head"].unitsPerEm != 2048:
            raise ValueError("Unexpected face")
        glyf = face["glyf"]
        data = BytesIO(native(payload, encode(range(6253))))
        for gid in range(6253):
            start = data.tell()
            contours, points = struct.unpack(">HH", data.read(4))
            if contours > 64 or points > 1024:
                raise ValueError(f"Glyph {gid} exceeds bounds")
            ends = struct.unpack(f">{contours}H", data.read(2 * contours))
            received = list(struct.iter_unpack(">hhB", data.read(5 * points)))
            records.append(data.getvalue()[start:data.tell()])
            glyph = glyf[face.getGlyphName(gid)]
            coordinates, expected_ends, flags = glyph.getCoordinates(glyf)
            expected = [(x, y, flag & 1) for (x, y), flag in zip(coordinates, flags, strict=True)]
            if ends != tuple(expected_ends) or received != expected:
                errors.append(gid)
            counts["composite" if glyph.isComposite() else "simple" if points else "empty"] += 1
            counts["contours"] += contours
            counts["points"] += points
        if data.read():
            raise ValueError("Unexpected trailing glyph data")
    if errors:
        raise ValueError(f"{len(errors)}/6253 glyphs differ, first glyph IDs {errors[:10]}")
    # Reuse the output buffer across ligatures, bases, combining marks,
    # repeated and out-of-order glyphs. Include both valid index bounds.
    selected = [row[0] for run in EXPECTED.values() for row in run]
    indices = [6252, *selected, *reversed(selected), 0]
    if native(payload, encode(indices)) != b"".join(records[gid] for gid in indices):
        raise ValueError("Glyph output depends on request order")
    return counts


def rejections(payload):
    bad_requests = [b"", b"\x00", encode([6253]), encode([0, 65535]), bytes(12508)]
    for data in bad_requests:
        native(payload, data, 64)
    native(payload[:-1], b"", 64)
    for pos in (0, len(payload) // 2, len(payload) - 1):
        changed = bytearray(payload)
        changed[pos] ^= 1
        native(changed, encode([0]), 66)
    return len(bad_requests) + 4


def check():
    version = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["fonttools"]["version"]
    if fontTools.__version__ != version:
        raise ValueError(f"Expected fontTools {version}, see docs/outlines.md")
    verified(CRYPTO)
    font = verified(FONT)
    counts = compare(font)
    rejected = rejections(font)
    if counts != dict(simple=3583, composite=2607, empty=63, contours=16080, points=205976) or rejected != 9:
        raise ValueError(f"Unexpected coverage {counts}, {rejected} rejected")
    print(f"Native outlines vs fontTools {fontTools.__version__}, 6253/6253 matched "
          f"({counts['simple']} simple, {counts['composite']} composite, {counts['empty']} empty), "
          f"{counts['contours']} contours, {counts['points']} points, "
          f"{rejected} expected rejections, 0 failed, 0 unrun")


if __name__ == "__main__":
    check()
