"""Construct decoder rows from pinned WPT data without evaluating script."""
import json
import re

from ..corpus import UPSTREAM, wpt_file

BAD = "\ufffd"


def gb_cases():
    # Extract only data from the pinned scripts. Each direct case is a
    # separate stream because EOF is part of the decoder contract.
    pins = UPSTREAM["wpt"]
    direct = wpt_file(pins["gb_decodes"]).decode()
    ranges = wpt_file(pins["gb_ranges"]).decode()
    gbk = wpt_file(pins["gb_pointers"]).decode()

    def scalar_string(text):
        # JSON supports four-digit escapes. Replace braced supplementary
        # scalars before parsing the quoted literal.
        return json.loads(re.sub(r"\\u\{([0-9a-fA-F]{5,6})\}",
                                 lambda m: chr(int(m[1], 16)), text))

    calls = re.findall(r'^decode\(\s*\[([0-9a-fA-FxX,\s]+)\],\s*("[^"]*")', direct, re.M)
    vectors = [(bytes(int(token, 0) for token in row.split(',')), scalar_string(text))
               for row, text in calls]
    endpoints = []
    for pointer, text in re.findall(r'^\s*\[(\d+), ("[^"]*")\],?$', ranges, re.M):
        n = int(pointer)
        data = bytes([n // 12600 + 129, n // 1260 % 10 + 48, n // 10 % 126 + 129, n % 10 + 48])
        endpoints.append((data, scalar_string(text)))

    def numbers(name):
        row, = re.findall(rf"^const {name} = \[([0-9a-fA-FxX,\s]+)\];", gbk, re.M)
        return [int(token, 0) for token in row.split(',')]

    pairs = []
    for pointer, point in zip(numbers("gbkPointers"), numbers("codePoints"), strict=True):
        lead, trail = divmod(pointer, 190)
        pairs.append((bytes([lead + 129, trail + (64 if trail < 63 else 65)]), chr(point)))
    for name, cases in (("gb_decodes", vectors), ("gb_ranges", endpoints), ("gb_pointers", pairs)):
        if len(cases) != pins[name]["cases"]:
            raise ValueError(f"Unexpected WPT case count for {name}")
    for label in ("gb18030", "gbk"):
        for data, text in vectors + endpoints:
            yield label, data, text
    for data, text in pairs:
        yield "gbk", data, text


def index(name):
    pin = UPSTREAM["wpt"]["cjk_indexes"][name]
    source = wpt_file(pin).decode()
    literal, = re.findall(rf"^var {name}\s*=\s*(\[.*\])\s*\Z", source, re.M | re.S)
    points = json.loads(literal)
    if (len(points) != pin["entries"] or sum(cp is not None for cp in points) != pin["mapped"]
            or not all(cp is None or type(cp) is int and 0 < cp <= 0x10ffff for cp in points)):
        raise ValueError(f"Invalid index for {name}")
    return points


# Encoding Standard §11.1.1. These four pointers expand to two scalars.
BIG5_PAIRS = {1133: "Ê\u0304", 1135: "Ê\u030c", 1164: "ê\u0304", 1166: "ê\u030c"}


def rows(label, points, leads, trails, prefix=b""):
    # One row per lead includes all 256 possible trails. If the pointer
    # is absent, an ASCII trail is reprocessed and a non-ASCII one is lost.
    columns = {trail: i for i, trail in enumerate(trails)}
    for row, lead in enumerate(leads):
        data = bytearray()
        expected = []
        for trail in range(256):
            text = BAD + (chr(trail) if trail < 128 else "")
            if trail in columns:
                pointer = row * len(columns) + columns[trail]
                if label == "big5" and pointer in BIG5_PAIRS:
                    # Exercise the four double mappings as independent
                    # byte streams so each reference divergence is isolated.
                    continue
                elif label == "shift_jis" and 8836 <= pointer <= 10715:
                    text = chr(0xe000 + pointer - 8836)
                elif points[pointer] is not None:
                    text = chr(points[pointer])
            data.extend(prefix)
            data.extend((lead, trail))
            expected.append(text)
        yield label, bytes(data), "".join(expected)


def cjk_cases():
    jis = index("jis0208")
    grid = range(0xa1, 0xff)
    yield from rows("euc-jp", jis, grid, grid)
    yield from rows("euc-jp", index("jis0212"), grid, grid, b"\x8f")
    yield from rows("euc-kr", index("euckr"), range(0x81, 0xff), range(0x41, 0xff))
    yield from rows("big5", index("big5"), range(0x81, 0xff),
                    [*range(0x40, 0x7f), *grid])
    yield from rows("shift_jis", jis, [*range(0x81, 0xa0), *range(0xe0, 0xfd)],
                    [*range(0x40, 0x7f), *range(0x80, 0xfd)])
    for pointer, text in BIG5_PAIRS.items():
        lead, column = divmod(pointer, 157)
        yield "big5", bytes((lead + 129, column + (64 if column < 63 else 98))), text
    kana = "".join(chr(cp) for cp in range(0xff61, 0xffa0))
    yield "shift_jis", bytes(range(0xa1, 0xe0)), kana
    yield "euc-jp", b"".join(bytes((0x8e, byte)) for byte in range(0xa1, 0xe0)), kana
    for label in ("euc-kr", "big5", "shift_jis", "euc-jp"):
        yield label, bytes(range(128)), "".join(map(chr, range(128)))
        yield label, b"\x80", "\x80" if label == "shift_jis" else BAD
        yield label, b"\xff", BAD
        yield label, b"\xa1" if label == "euc-jp" else b"\x81", BAD
    for prefix in (b"\x8e", b"\x8f", b"\x8f\xa1"):
        yield "euc-jp", prefix, BAD
        yield "euc-jp", prefix + b"A", BAD + "A"
        yield "euc-jp", prefix + b"\xff", BAD
    for lead in (0x8e, 0x8f):
        data = b"".join(bytes((lead, byte, 65)) for byte in range(256))
        expected = []
        for byte in range(256):
            if lead == 0x8e and 0xa1 <= byte <= 0xdf:
                expected.append(kana[byte - 0xa1] + "A")
            else:
                expected.append(BAD + (chr(byte) if byte < 128 else "") + "A")
        yield "euc-jp", data, "".join(expected)
    yield "euc-jp", b"\x8f\x8e\xa4\xa2", BAD + "あ"


def iso2022_cases():
    label = "iso-2022-jp"
    jis = index("jis0208")
    # A trail ESC starts a fresh escape after the error. Switch to ASCII,
    # emit a marker and return to the JIS plane before the following pair.
    for row in range(94):
        data = bytearray(b"\x1b$B")
        expected = []
        for trail in range(256):
            data.extend((row + 0x21, trail))
            if trail == 0x1b:
                data.extend(b"(BA\x1b$B")
                expected.append(BAD + "A")
            elif 0x21 <= trail <= 0x7e:
                point = jis[row * 94 + trail - 0x21]
                expected.append(BAD if point is None else chr(point))
            else:
                expected.append(BAD)
        yield label, bytes(data), "".join(expected)

    # All other bytes in each single-byte state, including SO and SI.
    plain = bytes(byte for byte in range(256) if byte != 0x1b)
    ascii_text = "".join(chr(b) if b < 128 and b not in (14, 15) else BAD for b in plain)
    yield label, plain, ascii_text
    yield label, b"\x1b(J" + plain, ascii_text.replace("\\", "¥").replace("~", "‾")
    yield label, b"\x1b(I" + plain, "".join(chr(b + 0xff40) if 0x21 <= b <= 0x5f else BAD for b in plain)

    # A successful switch immediately following another is an error that
    # still changes the output state. Sample a distinguishing character.
    switches = {
        b"\x1b(B": (b"\\", "\\"),
        b"\x1b(J": (b"\\", "¥"),
        b"\x1b(I": (b"!", "｡"),
        b"\x1b$@": (b'$"', "あ"),
        b"\x1b$B": (b'$"', "あ"),
    }
    for first in switches:
        for second, (sample, text) in switches.items():
            yield label, first + second + sample, BAD + text

    for data, text in (
        (b"\x1b", BAD),
        (b"\x1b$", BAD + "$"),
        (b"\x1b(", BAD + "("),
        (b"\x1b(\x1b(B", BAD + "("),
        (b"\x1b(J\x1b($~", BAD + "($‾"),
        (b"\x1b(I\x1bZ!", BAD + "ﾚ｡"),
        (b"\x1b$B!", BAD),
        (b"\x1b$B!\x1b", BAD * 2),
        (b"\x1b$B\x1b$", BAD * 2),
        (b"\x1b$B\x1b(", BAD * 2),
        (b"\x1b(I\x1b$", BAD + "､"),
        (b"\x1b(I\x1b(", BAD + "ｨ"),
        (b"\x1b(J\x1b$", BAD + "$"),
        (b"\x1b(J\x1b(", BAD + "("),
        (b"\x1b$B\x1b$#", BAD + "ぃ"),
        (b"\x1b$B\x1b(#", BAD + "┌"),
        (b"\x1b(I\x1b$#", BAD + "､｣"),
        (b"\x1b(B\x1b(J\x1b(I!", BAD * 2 + "｡"),
    ):
        yield label, data, text
