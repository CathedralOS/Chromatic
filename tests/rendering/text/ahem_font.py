"""Verify WPT Ahem 1.50 and extract the 20px ink top for each printable glyph.

The embedded notice declares public domain with CC0 fallback. This verifier
only accepts the pinned file. It is not a parser for arbitrary fonts.
"""
from struct import unpack_from

from ...corpus import UPSTREAM, wpt_file


def require(condition, field):
    if not condition:
        raise ValueError(f"Unexpected Ahem {field}")


def verified_font():
    pin = UPSTREAM["wpt"]["ahem"]
    require(pin["path"] == "fonts/Ahem.ttf" and pin["bytes"] == 21768, "inventory")
    font = wpt_file(pin)  # checks SHA-256 before reading any font tables
    require(len(font) == pin["bytes"], "byte count")
    count, = unpack_from(">H", font, 4)
    tables = {}
    for i in range(count):
        name, offset, size = unpack_from(">4s4xII", font, 12 + i * 16)
        tables[name] = font[offset:offset + size]
    require(unpack_from(">H", tables[b"head"], 18) == (1000,), "units per em")
    require(unpack_from(">h", tables[b"head"], 50) == (0,), "short loca format")
    require(unpack_from(">hhh", tables[b"hhea"], 4) == (800, -200, 0), "line metrics")
    require(unpack_from(">H", tables[b"hhea"], 34) == (278,), "horizontal metrics count")

    # Both Unicode and Windows BMP point to one format-4 subtable. Its
    # first two contiguous delta segments cover printable ASCII except '.
    cmap = tables[b"cmap"]
    require(unpack_from(">HHHHIHHI", cmap) == (0, 2, 0, 3, 20, 3, 1, 20), "cmap records")
    sub = cmap[20:]
    fmt, twice = unpack_from(">H4xH", sub)
    require(fmt == 4 and twice == 314, "cmap format")
    ends = unpack_from(">HH", sub, 14)
    starts = unpack_from(">HH", sub, 16 + twice)
    deltas = unpack_from(">hh", sub, 16 + 2 * twice)
    offsets = unpack_from(">HH", sub, 16 + 3 * twice)
    require((starts, ends, offsets) == ((32, 40), (38, 126), (0, 0)), "cmap ranges")

    # Exact simple contours, four on-curve corners, no instructions.
    # Full rectangle runs from (0,800) to (1000,-200). Lowercase p starts
    # at y=0 instead. The blank glyph has no contour data at all.
    full = bytes.fromhex("00010000ff3803e80320000300001121112103e8fc180320fc18")
    tail = bytes.fromhex("00010000ff3803e80000000300003121152103e8fc18c800")
    tops = {}
    for start, end, delta in zip(starts, ends, deltas, strict=True):
        for code in range(start, end + 1):
            gid = code + delta
            require(0 < gid < 278, "glyph id")
            require(unpack_from(">Hh", tables[b"hmtx"], 4 * gid) == (1000, 0), "advance or bearing")
            lo, hi = unpack_from(">HH", tables[b"loca"], 2 * gid)
            glyph = tables[b"glyf"][2 * lo:2 * hi]
            require(glyph == {" ": b"", "p": tail}.get(chr(code), full), f"glyph U+{code:04X}")
            tops[chr(code)] = 20 if not glyph else (800 - unpack_from(">h", glyph, 8)[0]) // 50
    return font, tops


if __name__ == "__main__":
    payload, coverage = verified_font()
    print(f"Ahem, {len(payload)} bytes, {len(coverage)}/95 printable ASCII glyphs, 20px per em")
