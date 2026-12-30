"""Compare the isolated Omega run against the same HarfBuzz's C arrays."""
import ctypes as c
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import struct
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

from ...corpus import ROOT

FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
HB = Path("/lib/x86_64-linux-gnu/libharfbuzz.so.0")
CRYPTO = Path("/lib/x86_64-linux-gnu/libcrypto.so.3")
PINS = json.loads((ROOT / "docs/inventory.json").read_bytes())["upstream"]["latin_shaping"]["sha256"]

# Fixed sentinels also catch a changed shaper or configuration shared by
# both API paths. Order is glyph ID, byte cluster, offsets, advances.
EXPECTED = {
    "office": [(82, 0, 0, 0, 6265, 0), (5044, 1, 0, 0, 9900, 0),
               (70, 4, 0, 0, 5630, 0), (72, 5, 0, 0, 6300, 0)],
    "éffice": [(171, 0, 0, 0, 6300, 0), (5044, 2, 0, 0, 9900, 0),
               (70, 5, 0, 0, 5630, 0), (72, 6, 0, 0, 6300, 0)],
    "AV": [(36, 0, 0, 0, 6350, 0), (57, 1, 0, 0, 7005, 0)],
    "a\u0301": [(163, 0, 0, 0, 6275, 0)],
    "f\u0301": [(73, 0, 0, 0, 3605, 0), (5923, 0, 1355, 1865, 0, 0)],
    "q\u0301": [(84, 0, 0, 0, 6500, 0), (690, 0, -825, 0, 0, 0)],
}


def verified(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != PINS[path.name]:
        raise ValueError(f"Unexpected {path}, see docs/shaping.md")
    return data


class Info(c.Structure):
    _fields_ = [(key, c.c_uint32) for key in ("codepoint", "mask", "cluster", "var1", "var2")]


class Position(c.Structure):
    _fields_ = [(key, c.c_int32) for key in ("xa", "ya", "xo", "yo", "var")]


def oracle(font_bytes, words):
    """No JSON serialization here. Copy both borrowed arrays before release."""
    hb = c.CDLL(str(HB))
    ptr, u32, i32 = c.c_void_p, c.c_uint32, c.c_int32

    def function(symbol, result, *types):
        method = getattr(hb, "hb_" + symbol)
        method.restype, method.argtypes = result, types
        return method

    if function("version_string", c.c_char_p)() != b"10.2.0":
        raise ValueError("Unexpected HarfBuzz version")
    blob = function("blob_create", ptr, c.c_char_p, u32, i32, ptr, ptr)(font_bytes, len(font_bytes), 0, None, None)
    face = function("face_create", ptr, ptr, u32)(blob, 0)
    font = function("font_create", ptr, ptr)(face)
    try:
        function("ot_font_set_funcs", None, ptr)(font)
        function("font_set_scale", None, ptr, i32, i32)(font, 10240, 10240)
        language = function("language_from_string", ptr, c.c_char_p, i32)(b"en", 2)
        result = []
        for word in words:
            text = word.encode()
            buf = function("buffer_create", ptr)()
            try:
                function("buffer_add_utf8", None, ptr, c.c_char_p, i32, u32, i32)(buf, text, len(text), 0, len(text))
                function("buffer_set_direction", None, ptr, i32)(buf, 4)
                function("buffer_set_script", None, ptr, u32)(buf, 0x4c61746e)
                function("buffer_set_language", None, ptr, ptr)(buf, language)
                function("shape", None, ptr, ptr, ptr, u32)(font, buf, None, 0)
                n, m = u32(), u32()
                infos = function("buffer_get_glyph_infos", c.POINTER(Info), ptr, ptr)(buf, c.byref(n))
                pos = function("buffer_get_glyph_positions", c.POINTER(Position), ptr, ptr)(buf, c.byref(m))
                if not infos or not pos or not 0 < n.value == m.value <= 256:
                    raise ValueError(f"Invalid C array lengths for {word!a}")
                result.append([(infos[j].codepoint, infos[j].cluster, pos[j].xo, pos[j].yo, pos[j].xa, pos[j].ya)
                               for j in range(n.value)])
            finally:
                function("buffer_destroy", None, ptr)(buf)
        return result
    finally:
        function("font_destroy", None, ptr)(font)
        function("face_destroy", None, ptr)(face)
        function("blob_destroy", None, ptr)(blob)


def invoke(font, text, code, *args):
    with TemporaryDirectory() as cwd:
        process = run([ROOT / "build/targets/shaping/shape", *args], cwd=cwd, input=font + text,
                      env={}, stdout=PIPE, timeout=10)
    if process.returncode != code or (code and process.stdout):
        raise ValueError(f"Input {text!r}, expected status {code}, got {process.returncode}, "
                         f"{len(process.stdout)} output bytes")
    return process.stdout


def native(font, text, code=0):
    return list(struct.iter_unpack(">IIiiii", invoke(font, text, code)))


def measure(font, text):
    data = invoke(font, text, 0, "measure")
    count, advance, layout = struct.unpack_from(">III", data)
    if not 0 < count <= 256 or len(data) != 12 + 8 * count:
        raise ValueError("Invalid native measurement")
    return advance, layout, list(struct.iter_unpack(">ii", data[12:]))


def corpus():
    words = [*EXPECTED, "A V", "a\u0323\u0301", "cafÉ", "fi", "Hello, 123!", "Áw",
             "p\u0303", "ß", "A'B", "a" * 256, "é" * 128, "".join(map(chr, range(32, 127))),
             "".join(chr(k) for k in range(192, 256) if k not in (215, 247))]
    rng = Random(17)
    alphabet = " abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZÄéüß"
    words.extend("".join(rng.choice(alphabet) for _ in range(rng.randint(1, 120))) for _ in range(50))
    return words


def check():
    verified(HB)
    verified(CRYPTO)
    font = verified(FONT)
    words = corpus()
    for word, expected in zip(words, oracle(font, words), strict=True):
        observed = native(font, word.encode())
        if observed != expected or (word in EXPECTED and observed != EXPECTED[word]):
            raise ValueError((word, observed, expected, EXPECTED.get(word)))
        pen = 0
        origins = []
        for _, _, x, y, advance, _ in expected:
            origins.append((pen + x, y))
            pen += advance
        if measure(font, word.encode()) != (pen, (pen + 7) // 8, origins):
            raise ValueError(f"Run placement drift for {word!a}")
    invoke(font, b"a", 64, "unknown")
    invoke(font, b"a", 64, "measure", "extra")
    errors = {
        64: [b"", b"\x80", b"\xe3\x80", b"\xc0\x81", b"\xed\xa0\x80"],
        65: [b"\x00", b"A\nB", "سلام".encode(), "👩".encode(), "漢".encode()],
        67: [b"a" * 257, b"a" * 258],
    }
    for code, cases in errors.items():
        for text in cases:
            native(font, text, code)
            invoke(font, text, code, "measure")
    native(font[:-1] + bytes([font[-1] ^ 1]), b"office", 66)
    native(font[:-1], b"", 64)
    invoke(font[:-1] + bytes([font[-1] ^ 1]), b"office", 66, "measure")
    invoke(font[:-1], b"", 64, "measure")
    invoke(b"", b"\0\0", 64, "wrap")
    invoke(struct.pack(">I", 1048577) + font, b"a", 64, "wrap")
    for text in (" a", "a ", "a  b", "a-b", "\u0301a", "a \u0301b"):
        invoke(struct.pack(">I", 1000) + font, text.encode(), 65, "wrap")
    rejected = 2 * (sum(map(len, errors.values())) + 2) + 2 + 8
    print(f"Native HarfBuzz 10.2.0, {len(words)} matching runs, {rejected} expected rejections, "
          "0 failed, 0 unrun")


if __name__ == "__main__":
    check()
