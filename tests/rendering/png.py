"""Read the native encoder format for pixel comparisons."""
import struct
import zlib


def decode(png, width, height):
    """Validate every block, checksum and filter, then return packed RGB8."""
    if len(png) != 63 + height * (6 + 3 * width) or png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG size or signature")
    offset = 8
    chunks = {}
    for expected in (b"IHDR", b"IDAT", b"IEND"):
        size, tag = struct.unpack_from(">I4s", png, offset)
        if tag != expected:
            raise ValueError(f"expected {expected}, got {tag}")
        offset += 8
        data = png[offset:offset + size]
        crc, = struct.unpack_from(">I", png, offset + size)
        if zlib.crc32(tag + data) != crc:
            raise ValueError(f"bad CRC for {tag}")
        chunks[tag] = data
        offset += size + 4
    if len(png) != offset or chunks[b"IEND"]:
        raise ValueError("unexpected trailing data")
    if chunks[b"IHDR"] != struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0):
        raise ValueError("unexpected image format")
    stream = chunks[b"IDAT"]
    raw = zlib.decompress(stream)
    if stream[:2] != b"\x78\x01" or len(raw) != (1 + width * 3) * height:
        raise ValueError("unexpected stream header or decoded size")
    if zlib.adler32(raw) != int.from_bytes(stream[-4:], "big"):
        raise ValueError("bad Adler checksum")
    offset = 2
    pixels = bytearray()
    for y in range(height):
        flag, size, inverse = struct.unpack_from("<BHH", stream, offset)
        if flag != int(y == height - 1) or size != width * 3 + 1 or size + inverse != 65535:
            raise ValueError(f"invalid stored block for row {y}")
        offset += 5
        row = stream[offset:offset + size]
        if row[0] != 0 or row != raw[size * y:size * (y + 1)]:
            raise ValueError(f"invalid scanline {y}")
        pixels.extend(row[1:])
        offset += size
    if offset + 4 != len(stream):
        raise ValueError("trailing compressed bytes")
    return bytes(pixels)
