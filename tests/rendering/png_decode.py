"""Check pure-Omega DEFLATE/zlib and PNG decoding against Python stdlib reference images."""
import struct
from subprocess import PIPE, run
import unittest
import zlib

from ..corpus import ROOT

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
STATUS_READY = 0
STATUS_INVALID = 1
STATUS_UNSUPPORTED = 2
STATUS_LIMIT = 3


def chunk(kind: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)


def paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def filter_rows(raw_rows: list[bytes], bpp: int, filters: list[int]) -> bytes:
    out = bytearray()
    prev = bytes(len(raw_rows[0])) if raw_rows else b""
    for row_index, row in enumerate(raw_rows):
        flt = filters[row_index % len(filters)]
        out.append(flt)
        for col, byte in enumerate(row):
            a = row[col - bpp] if col >= bpp else 0
            b = prev[col] if row_index > 0 else 0
            c = prev[col - bpp] if (row_index > 0 and col >= bpp) else 0
            if flt == 0:
                val = byte
            elif flt == 1:
                val = (byte - a) & 0xFF
            elif flt == 2:
                val = (byte - b) & 0xFF
            elif flt == 3:
                val = (byte - ((a + b) >> 1)) & 0xFF
            elif flt == 4:
                val = (byte - paeth(a, b, c)) & 0xFF
            else:
                val = byte
            out.append(val)
        prev = row
    return bytes(out)


def compress_zlib(data: bytes, mode: str) -> bytes:
    if mode == "stored":
        return zlib.compress(data, level=0)
    if mode == "fixed":
        comp = zlib.compressobj(level=6, strategy=zlib.Z_FIXED)
        return comp.compress(data) + comp.flush()
    if mode == "dynamic":
        return zlib.compress(data, level=6)
    if mode == "dynamic9":
        return zlib.compress(data, level=9)
    if mode == "multiblock":
        # Produce multiple DEFLATE blocks inside a single zlib stream.
        comp = zlib.compressobj(level=6)
        third = max(1, len(data) // 3)
        parts = [
            comp.compress(data[:third]),
            comp.flush(zlib.Z_SYNC_FLUSH),
            comp.compress(data[third:third * 2]),
            comp.flush(zlib.Z_FULL_FLUSH),
            comp.compress(data[third * 2:]),
            comp.flush(zlib.Z_FINISH),
        ]
        return b"".join(parts)
    raise ValueError(f"unknown compression mode: {mode}")


def build_png(
    width: int,
    height: int,
    bit_depth: int,
    color_type: int,
    raw_rows: list[bytes],
    *,
    filters: list[int] | None = None,
    mode: str = "dynamic",
    plte: bytes | None = None,
    trns: bytes | None = None,
    idat_chunk_size: int | None = None,
    empty_middle_idat: bool = False,
    ancillary: bool = False,
    interlace: int = 0,
    compression_method: int = 0,
    filter_method: int = 0,
    zdata_override: bytes | None = None,
) -> bytes:
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type, 1)
    bpp = max(1, (bit_depth * channels + 7) // 8)
    filtered = filter_rows(raw_rows, bpp, filters or [0])
    zdata = zdata_override if zdata_override is not None else compress_zlib(filtered, mode)

    parts = [PNG_SIGNATURE]
    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, compression_method, filter_method, interlace)
    parts.append(chunk(b"IHDR", ihdr))
    if ancillary:
        parts.append(chunk(b"gAMA", struct.pack(">I", 45455)))
        parts.append(chunk(b"sRGB", b"\x00"))
        parts.append(chunk(b"tEXt", b"Software\x00ChromaticTest"))
    if plte is not None:
        parts.append(chunk(b"PLTE", plte))
    if trns is not None:
        parts.append(chunk(b"tRNS", trns))
    if ancillary:
        parts.append(chunk(b"pHYs", struct.pack(">IIB", 2835, 2835, 1)))
    if idat_chunk_size is None:
        parts.append(chunk(b"IDAT", zdata))
    else:
        pieces = [zdata[i:i + idat_chunk_size] for i in range(0, len(zdata), idat_chunk_size)]
        if empty_middle_idat and len(pieces) >= 2:
            pieces.insert(1, b"")
        for piece in pieces:
            parts.append(chunk(b"IDAT", piece))
    if ancillary:
        parts.append(chunk(b"tESt", b"ignored-ancillary"))
    parts.append(chunk(b"IEND", b""))
    return b"".join(parts)


def probe(png_bytes: bytes, *, psi: bool = False) -> tuple[int, int, int, bytes]:
    command = (
        ["omega", "run", "--profile", "png_decode", "tests/omega/build.omg", "--"]
        if psi
        else [ROOT / "build/tests/png_decode/png_decode_tests"]
    )
    proc = run(command, cwd=ROOT, input=png_bytes, stdout=PIPE, stderr=PIPE, timeout=90, check=True)
    self_out = proc.stdout
    assert len(self_out) >= 9, f"short output: {len(self_out)} bytes (stderr={proc.stderr!r})"
    status = self_out[0]
    width, height = struct.unpack(">II", self_out[1:9])
    return status, width, height, self_out[9:]


def pack_subbyte_row(samples: list[int], bit_depth: int) -> bytes:
    out = bytearray()
    acc = 0
    bits = 0
    mask = (1 << bit_depth) - 1
    for sample in samples:
        acc = (acc << bit_depth) | (sample & mask)
        bits += bit_depth
        if bits == 8:
            out.append(acc)
            acc = 0
            bits = 0
    if bits > 0:
        out.append(acc << (8 - bits))
    return bytes(out)


def scale_gray(sample: int, bit_depth: int) -> int:
    if bit_depth == 1:
        return 255 if sample else 0
    if bit_depth == 2:
        return sample * 85
    if bit_depth == 4:
        return sample * 17
    return sample


class PngDecodeTests(unittest.TestCase):
    def assertDecoded(self, png_bytes: bytes, width: int, height: int, expected_rgba: bytes, *, check_psi: bool = False):
        status, got_w, got_h, got_rgba = probe(png_bytes, psi=False)
        self.assertEqual((status, got_w, got_h), (STATUS_READY, width, height))
        self.assertEqual(got_rgba, expected_rgba)
        if check_psi:
            psi_res = probe(png_bytes, psi=True)
            self.assertEqual(psi_res, (STATUS_READY, width, height, expected_rgba))

    def assertStatus(self, png_bytes: bytes, expected_status: int, *, check_psi: bool = False):
        status, _, _, payload = probe(png_bytes, psi=False)
        self.assertEqual((status, payload), (expected_status, b""))
        if check_psi:
            psi_status, _, _, psi_payload = probe(png_bytes, psi=True)
            self.assertEqual((psi_status, psi_payload), (expected_status, b""))

    def test_builtin_unit_tests_native_and_psi(self):
        for psi in (False, True):
            with self.subTest(psi=psi):
                command = (
                    ["omega", "run", "--profile", "png_decode", "tests/omega/build.omg", "--"]
                    if psi
                    else [ROOT / "build/tests/png_decode/png_decode_tests"]
                )
                proc = run(command, cwd=ROOT, input=b"", stdout=PIPE, stderr=PIPE, timeout=90, check=True)
                self.assertEqual(proc.stdout, b"")

    def test_deflate_modes_and_rle_lz77(self):
        # 29x17 RGBA image with both noisy gradients and long repetitive spans (RLE dist < len).
        width, height = 29, 17
        rows = []
        expected = bytearray()
        for y in range(height):
            row = bytearray()
            for x in range(width):
                if y % 3 == 0:
                    px = (0xAA, 0xBB, 0xCC, 0xDD)
                elif y % 3 == 1:
                    px = ((x % 3) * 80, (x % 2) * 120, 40, 255)
                else:
                    px = ((x * 37 + y * 13) & 0xFF, (x * 19 + y * 7) & 0xFF, (x * 3 + y * 29) & 0xFF, (x * 11 + y * 23) & 0xFF)
                row.extend(px)
                expected.extend(px)
            rows.append(bytes(row))
        expected_bytes = bytes(expected)

        for mode in ("stored", "fixed", "dynamic", "dynamic9", "multiblock"):
            with self.subTest(mode=mode):
                png = build_png(width, height, 8, 6, rows, filters=[0, 1, 2, 3, 4], mode=mode)
                self.assertDecoded(png, width, height, expected_bytes, check_psi=(mode == "multiblock"))

    def test_all_five_filters_individually_and_mixed(self):
        width, height = 19, 13
        rows = []
        expected = bytearray()
        for y in range(height):
            row = bytearray()
            for x in range(width):
                r = (x * 53 + y * 17 + 7) & 0xFF
                g = (x * 29 + y * 41 + 3) & 0xFF
                b = (x * 11 + y * 71 + 19) & 0xFF
                a = (x * 7 + y * 31 + 128) & 0xFF
                row.extend((r, g, b, a))
                expected.extend((r, g, b, a))
            rows.append(bytes(row))
        expected_bytes = bytes(expected)

        for flt_set in ([0], [1], [2], [3], [4], [4, 3, 2, 1, 0]):
            with self.subTest(filters=flt_set):
                png = build_png(width, height, 8, 6, rows, filters=flt_set, mode="dynamic")
                self.assertDecoded(png, width, height, expected_bytes)

    def test_rgb8_and_trns(self):
        width, height = 11, 7
        key = (12, 34, 56)
        rows = []
        expected_opaque = bytearray()
        expected_trns = bytearray()
        for y in range(height):
            row = bytearray()
            for x in range(width):
                if (x + y) % 4 == 0:
                    r, g, b = key
                else:
                    r, g, b = (x * 23) & 0xFF, (y * 37) & 0xFF, ((x + y) * 19) & 0xFF
                row.extend((r, g, b))
                expected_opaque.extend((r, g, b, 255))
                expected_trns.extend((r, g, b, 0 if (r, g, b) == key else 255))
            rows.append(bytes(row))

        png_opaque = build_png(width, height, 8, 2, rows, filters=[1, 4], mode="dynamic")
        self.assertDecoded(png_opaque, width, height, bytes(expected_opaque))

        trns = struct.pack(">HHH", key[0], key[1], key[2])
        png_trns = build_png(width, height, 8, 2, rows, filters=[3, 2], mode="fixed", trns=trns)
        self.assertDecoded(png_trns, width, height, bytes(expected_trns))

    def test_grayscale_all_bit_depths_and_trns(self):
        # Non-byte-aligned width (13) exercises scanline padding bits across depths 1, 2, 4, 8.
        width, height = 13, 5
        for depth in (1, 2, 4, 8):
            max_val = (1 << depth) - 1
            trns_sample = min(1, max_val)
            rows = []
            expected_opaque = bytearray()
            expected_trns = bytearray()
            for y in range(height):
                samples = [((x * 3 + y * 5) % (max_val + 1)) for x in range(width)]
                rows.append(pack_subbyte_row(samples, depth))
                for s in samples:
                    v = scale_gray(s, depth)
                    expected_opaque.extend((v, v, v, 255))
                    expected_trns.extend((v, v, v, 0 if s == trns_sample else 255))
            with self.subTest(depth=depth, trns=False):
                png = build_png(width, height, depth, 0, rows, filters=[0, 1, 2, 3, 4], mode="dynamic")
                self.assertDecoded(png, width, height, bytes(expected_opaque))
            with self.subTest(depth=depth, trns=True):
                png = build_png(width, height, depth, 0, rows, filters=[4, 2], mode="dynamic", trns=struct.pack(">H", trns_sample))
                self.assertDecoded(png, width, height, bytes(expected_trns), check_psi=(depth == 1))

    def test_gray_alpha8(self):
        width, height = 9, 6
        rows = []
        expected = bytearray()
        for y in range(height):
            row = bytearray()
            for x in range(width):
                g = (x * 27 + y * 13) & 0xFF
                a = (x * 19 + y * 43) & 0xFF
                row.extend((g, a))
                expected.extend((g, g, g, a))
            rows.append(bytes(row))
        png = build_png(width, height, 8, 4, rows, filters=[1, 2, 3, 4], mode="dynamic")
        self.assertDecoded(png, width, height, bytes(expected))

    def test_indexed_all_bit_depths_and_partial_trns(self):
        palette_entries = [
            (255, 0, 0),
            (0, 255, 0),
            (0, 0, 255),
            (255, 255, 0),
            (0, 255, 255),
            (255, 0, 255),
            (128, 64, 32),
            (20, 40, 60),
            (200, 180, 160),
            (10, 200, 100),
            (90, 10, 220),
            (240, 120, 10),
            (15, 15, 15),
            (245, 245, 245),
            (77, 144, 211),
            (199, 88, 44),
        ]
        width, height = 11, 5
        for depth in (1, 2, 4, 8):
            num_colors = min(len(palette_entries), 1 << depth)
            plte = b"".join(bytes(c) for c in palette_entries[:num_colors])
            # Partial tRNS: only set alpha on first half of palette; rest must default to 255.
            trns_alphas = [0, 128, 64, 200][: max(1, num_colors // 2)]
            trns = bytes(trns_alphas)
            rows = []
            expected_opaque = bytearray()
            expected_trns = bytearray()
            for y in range(height):
                idxs = [((x * 5 + y * 3) % num_colors) for x in range(width)]
                rows.append(pack_subbyte_row(idxs, depth))
                for idx in idxs:
                    r, g, b = palette_entries[idx]
                    a = trns_alphas[idx] if idx < len(trns_alphas) else 255
                    expected_opaque.extend((r, g, b, 255))
                    expected_trns.extend((r, g, b, a))
            with self.subTest(depth=depth, trns=False):
                png = build_png(width, height, depth, 3, rows, filters=[0, 2, 4], plte=plte)
                self.assertDecoded(png, width, height, bytes(expected_opaque))
            with self.subTest(depth=depth, trns=True):
                png = build_png(width, height, depth, 3, rows, filters=[1, 3, 4], plte=plte, trns=trns)
                self.assertDecoded(png, width, height, bytes(expected_trns), check_psi=(depth == 2))

    def test_multi_idat_and_ancillary_chunks(self):
        width, height = 15, 9
        rows = [bytes(((x * 17 + y * 9) & 0xFF for x in range(width * 3))) for y in range(height)]
        expected = bytearray()
        for row in rows:
            for i in range(0, len(row), 3):
                expected.extend((row[i], row[i + 1], row[i + 2], 255))
        expected_bytes = bytes(expected)

        for chunk_size, empty_mid in ((1, False), (7, True), (19, False)):
            with self.subTest(chunk_size=chunk_size, empty_mid=empty_mid):
                png = build_png(
                    width, height, 8, 2, rows,
                    filters=[4],
                    mode="dynamic",
                    idat_chunk_size=chunk_size,
                    empty_middle_idat=empty_mid,
                    ancillary=True,
                )
                self.assertDecoded(png, width, height, expected_bytes)

    def test_single_symbol_dynamic_distance_tree(self):
        # Solid 64x4 RGBA image compresses in dynamic Huffman with a single distance symbol (dist=1 or 4).
        width, height = 64, 4
        rows = [bytes([10, 20, 30, 255] * width) for _ in range(height)]
        expected = bytes([10, 20, 30, 255] * (width * height))
        png = build_png(width, height, 8, 6, rows, filters=[0], mode="dynamic9")
        self.assertDecoded(png, width, height, expected)

    def test_invalid_unsupported_and_limit_cases(self):
        # Valid tiny 2x2 RGBA baseline for corruption tests.
        valid_rows = [bytes([1, 2, 3, 255, 4, 5, 6, 255]), bytes([7, 8, 9, 255, 10, 11, 12, 255])]
        valid_png = build_png(2, 2, 8, 6, valid_rows)

        # 1. Bad signature
        self.assertStatus(b"\x89PNG\r\n\x1a\x00" + valid_png[8:], STATUS_INVALID)
        # 2. Truncated header
        self.assertStatus(valid_png[:15], STATUS_INVALID)
        # 3. Missing IEND
        self.assertStatus(valid_png[:-12], STATUS_INVALID)
        # 4. Corrupt IHDR CRC
        bad_ihdr_crc = bytearray(valid_png)
        bad_ihdr_crc[29] ^= 0x01
        self.assertStatus(bytes(bad_ihdr_crc), STATUS_INVALID, check_psi=True)
        # 5. Corrupt IDAT CRC
        bad_idat_crc = bytearray(valid_png)
        bad_idat_crc[-13] ^= 0x80
        self.assertStatus(bytes(bad_idat_crc), STATUS_INVALID)
        # 6. Zero width / zero height
        self.assertStatus(build_png(0, 2, 8, 6, []), STATUS_INVALID)
        self.assertStatus(build_png(2, 0, 8, 6, []), STATUS_INVALID)
        # 7. Invalid color type (1) & invalid bit depth for RGB (4)
        self.assertStatus(build_png(2, 2, 8, 1, [b"\x00\x00", b"\x00\x00"]), STATUS_INVALID)
        self.assertStatus(build_png(2, 2, 4, 2, [b"\x00\x00", b"\x00\x00"]), STATUS_INVALID)
        # 8. Non-zero compression/filter method
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, compression_method=1), STATUS_INVALID)
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, filter_method=1), STATUS_INVALID)
        # 9. Adam7 interlaced -> Unsupported
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, interlace=1), STATUS_UNSUPPORTED, check_psi=True)
        # 10. Invalid interlace method (2) -> Invalid
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, interlace=2), STATUS_INVALID)
        # 11. 16-bit depth -> Unsupported
        self.assertStatus(build_png(1, 1, 16, 6, [b"\x00" * 8]), STATUS_UNSUPPORTED)
        self.assertStatus(build_png(1, 1, 16, 0, [b"\x00\x00"]), STATUS_UNSUPPORTED)
        # 12. Unknown critical chunk (uppercase first byte) -> Unsupported
        unknown_crit = valid_png[:-12] + chunk(b"XyzZ", b"\x01\x02") + valid_png[-12:]
        self.assertStatus(unknown_crit, STATUS_UNSUPPORTED)
        # 13. Non-contiguous IDAT (ancillary between two IDATs) -> Invalid
        z = zlib.compress(filter_rows(valid_rows, 4, [0]))
        non_contig = (
            PNG_SIGNATURE
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", z[:4])
            + chunk(b"tEXt", b"k\x00v")
            + chunk(b"IDAT", z[4:])
            + chunk(b"IEND", b"")
        )
        self.assertStatus(non_contig, STATUS_INVALID)
        # 14. Missing PLTE on indexed -> Invalid
        self.assertStatus(build_png(2, 2, 8, 3, [b"\x00\x00", b"\x00\x00"]), STATUS_INVALID)
        # 15. PLTE on grayscale -> Invalid
        self.assertStatus(build_png(2, 2, 8, 0, [b"\x00\x00", b"\x00\x00"], plte=b"\x01\x02\x03"), STATUS_INVALID)
        # 16. Duplicate PLTE -> Invalid
        dup_plte = (
            PNG_SIGNATURE
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 3, 0, 0, 0))
            + chunk(b"PLTE", b"\x01\x02\x03")
            + chunk(b"PLTE", b"\x04\x05\x06")
            + chunk(b"IDAT", zlib.compress(b"\x00\x00"))
            + chunk(b"IEND", b"")
        )
        self.assertStatus(dup_plte, STATUS_INVALID)
        # 17. Out-of-range palette index -> Invalid
        self.assertStatus(build_png(1, 1, 8, 3, [b"\x02"], plte=b"\x01\x02\x03\x04\x05\x06"), STATUS_INVALID)
        # 18. tRNS on RGBA -> Invalid
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, trns=b"\x00"), STATUS_INVALID)
        # 19. tRNS longer than PLTE -> Invalid
        self.assertStatus(build_png(1, 1, 8, 3, [b"\x00"], plte=b"\x01\x02\x03", trns=b"\x80\x40"), STATUS_INVALID)
        # 20. Zlib preset dictionary (FDICT=1) -> Unsupported
        fdict_z = bytes([0x78, 0xBB, 0x00, 0x00, 0x00, 0x01, 0x01, 0x00, 0x00, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x01])
        self.assertStatus(build_png(1, 1, 8, 0, [b"\x00"], zdata_override=fdict_z), STATUS_UNSUPPORTED)
        # 21. Bad zlib header checksum -> Invalid
        bad_z_hdr = bytes([0x78, 0x00]) + z[2:]
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, zdata_override=bad_z_hdr), STATUS_INVALID)
        # 22. Bad Adler-32 checksum -> Invalid
        bad_adler = z[:-1] + bytes([z[-1] ^ 0x01])
        self.assertStatus(build_png(2, 2, 8, 6, valid_rows, zdata_override=bad_adler), STATUS_INVALID)
        # 23. DEFLATE reserved BTYPE=3 -> Invalid
        btype3_z = bytes([0x78, 0x01, 0x07, 0x00, 0x00, 0x00, 0x01])
        self.assertStatus(build_png(1, 1, 8, 0, [b"\x00"], zdata_override=btype3_z), STATUS_INVALID)
        # 24. Invalid scanline filter type 5 -> Invalid
        bad_flt_z = zlib.compress(b"\x05\x00")
        self.assertStatus(build_png(1, 1, 8, 0, [b"\x00"], zdata_override=bad_flt_z), STATUS_INVALID)
        # 25. Output RGBA buffer Limit (129x129 * 4 = 66564 > 65536 harness buffer) -> Limit
        big_rows = [b"\x00" * 129 for _ in range(129)]
        self.assertStatus(build_png(129, 129, 8, 0, big_rows, mode="dynamic9"), STATUS_LIMIT, check_psi=True)


if __name__ == "__main__":
    unittest.main()
