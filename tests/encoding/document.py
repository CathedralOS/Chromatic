"""Check the optional labelled document adapter against fixed bytes and WPT data."""
import json
import re
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

from .multibyte import cjk_cases, gb_cases, iso2022_cases
from ..rendering.paint import invoke as paint
from ..corpus import ROOT, UPSTREAM, pinned_file, wpt_file

EXE = ROOT / "build/targets/encoding/encoded_document"
BAD = "\ufffd"
CASES = (
    ("windows-1252", bytes(range(256)), None),
    ("windows-1252", b"\x80\x81\x8d\x8f\x90\x9d\x9f", "€\x81\x8d\x8f\x90\x9dŸ"),
    ("utf-8", b"", ""),
    ("utf-8", b"\xef\xbb", BAD),
    ("utf-8", b"\xf0\x9f\x92" + b"A\xe2\x82B", BAD + "A" + BAD + "B"),
    ("utf-8", b"\xc0\x80\xed\xa0\x80\xf4\x90\x80\x80", BAD * 9),
    ("utf-8", b"\xf4\x8f\xbf\xbf", "\U0010ffff"),
    ("utf-8", b"\x00\x00\xfe\xff", "\0\0" + BAD * 2),
    ("windows-1252", b"\xef\xbb\xbf\xef\xbb\xbf!", "\ufeff!"),
    ("windows-1252", b"\xff\xfe\0\0", "\0"),
    ("utf-16le", b"\xfe\xff\x00\x41", "A"),
    ("utf-16be", b"\xef\xbb\xbf!", "!"),
    ("utf-16le", b"\x00\xd8\x00\xdc", "\U00010000"),
    ("utf-16be", b"\xd8\x3d\xde\x80", "🚀"),
    ("utf-16le", b"\x00\xd8A\0\0\xdc", BAD + "A" + BAD),
    ("utf-16be", b"\xdc\x00\xd8\x00\x00\x41", BAD * 2 + "A"),
    ("utf-16be", b"\xd8\x00\x00", BAD),
    ("utf-16le", b"\x00\xd8A", BAD),
    ("utf-16le", b"\x00\xdcA", BAD * 2),
    ("utf-16be", b"\x00\x41\x00", "A" + BAD),
    ("utf-16be", b"\xfe", BAD),
)


def invoke(data, *args):
    with TemporaryDirectory() as cwd:
        return run([EXE, *args], input=data, cwd=cwd, env={"PATH": ""},
                   capture_output=True, timeout=15)


def decoded(label, data, *, raw=False):
    reply = invoke(data, "decode-raw" if raw else "decode", label)
    reply.check_returncode()
    return reply.stdout.decode("utf-8")


def single_byte_tables():
    # Read the 27 indexes as JSON data. Undefined slots signal one
    # decoding error per byte. Logical Hebrew shares the visual index.
    source = wpt_file(UPSTREAM["wpt"]["single_byte"]).decode()
    rows = re.findall(r'^  "([^"]+)":(\[.*\]),?$', source, re.M)
    tables = {}
    for name, row in rows:
        points = json.loads(row)
        if len(points) != 128 or not all(p is None or type(p) is int for p in points):
            raise ValueError(f"Invalid single-byte index for {name}")
        tables[name.lower()] = "".join(map(chr, range(128))) + "".join(
            BAD if p is None else chr(p) for p in points)
    if len(rows) != 27 or len(tables) != 27:
        raise ValueError("Single-byte index inventory changed")
    tables["iso-8859-8-i"] = tables["iso-8859-8"]
    tables["x-user-defined"] = "".join(chr(b if b < 128 else 0xf780 + b - 128)
                                        for b in range(256))
    return tables


def label_probes():
    return {
        "gb18030": "€A",
        "gbk": "€A",
        "big5": BAD + "A",
        "euc-kr": BAD + "A",
        "euc-jp": BAD + "A",
        "iso-2022-jp": BAD + "A",
        "shift_jis": "\x80A",
        "utf-8": BAD + "A",
        "utf-16be": chr(0x8041),
        "utf-16le": chr(0x4180),
        **{codec: text[128] + "A" for codec, text in single_byte_tables().items()},
    }


def web_labels():
    # Parse only the table literal in the pinned WPT resource.
    pin = UPSTREAM["wpt"]["encoding_labels"]
    source = wpt_file(pin).decode()
    table, = re.findall(r"^const encodings_table =\s*(\[.*\])\s*;\s*\Z", source, re.S | re.M)
    codecs = [e for section in json.loads(table) for e in section["encodings"]]
    rows = [(label, e["name"].lower()) for e in codecs for label in e["labels"]]
    probes = label_probes()
    if (len(codecs) != pin["encodings"] or len(rows) != pin["labels"]
            or len(dict(rows)) != len(rows)
            or sum(codec in probes for _, codec in rows) != pin["supported_labels"]):
        raise ValueError("Encoding label inventory changed")
    return rows


class EncodingTests(unittest.TestCase):
    def test_web_labels(self):
        probes = label_probes()
        for label, codec in web_labels():
            if codec not in probes:
                with self.subTest(unsupported=label):
                    result = invoke(b"\x80A", "decode", label)
                    self.assertEqual((result.returncode, result.stdout), (64, b""))
                continue
            if codec in ("gbk", "gb18030"):
                with self.subTest(label=label, sequence="four bytes"):
                    self.assertEqual(decoded(label, bytes.fromhex("94 39 fc 36")), "😀")
            variants = [label, label.upper()]
            for ws in " \t\n\f\r":
                variants.extend([ws + label, label + ws, ws + label + ws])
            for value in variants:
                with self.subTest(label=value):
                    self.assertEqual(decoded(value, b"\x80A"), probes[codec])

    def test_codec_and_document_signatures(self):
        for label in ("gbk", "gb18030"):
            self.assertEqual(decoded(label, b"\xfe\xff"), "")
            self.assertEqual(decoded(label, b"\xfe\xff", raw=True), BAD)
        self.assertEqual(decoded("utf-8", b"\xef\xbb\xbf", raw=True), "\ufeff")
        self.assertEqual(decoded("utf-16le", b"\xff\xfe", raw=True), "\ufeff")
        self.assertEqual(decoded("windows-1252", b"\xef\xbb\xbf", raw=True), "ï»¿")
        self.assertEqual(invoke(b"abc", "decode-raw", "utf-32").returncode, 64)

    def test_gb_decoders(self):
        for label, data, text in gb_cases():
            with self.subTest(label=label, data=data.hex()):
                self.assertEqual(decoded(label, data, raw=True), text)

    def test_iso2022(self):
        count = 0
        for label, data, expected in iso2022_cases():
            with self.subTest(prefix=data[:8].hex()):
                self.assertEqual(decoded(label, data, raw=True), expected)
            count += 1
        self.assertEqual(count, 140)

    def test_big5_double_mappings(self):
        for key in ("8862", "8864", "88a3", "88a5"):
            data = bytes.fromhex(key)
            with self.subTest(pair=key):
                self.assertEqual(decoded("big5", data, raw=True), data.decode("big5hkscs"))

    def test_cjk_rows(self):
        count = 0
        for label, data, expected in cjk_cases():
            with self.subTest(label=label, prefix=data[:4].hex()):
                self.assertEqual(decoded(label, data, raw=True), expected)
            count += 1
        self.assertEqual(count, 534)

    def test_single_byte_indexes(self):
        for codec, text in single_byte_tables().items():
            with self.subTest(codec=codec):
                self.assertEqual(decoded(codec, bytes(range(256))), text)

    def test_non_web_labels(self):
        for label in ("437", "cp437", "ibm437", "utf-32", "utf32be", "utf32le",
                      "utf-32be", "utf-32le", "latin1-strict", "iso-8859-1-strict",
                      " \vISO-8859-2", "KOI8-R\v ", "x-user-defined\v"):
            with self.subTest(label=label):
                result = invoke(b"\xef\xbb\xbfOK", "decode", label)
                self.assertEqual((result.returncode, result.stdout), (64, b""))

    def test_label_boundaries(self):
        for value in (" \n\t", "utf 8", "utf-8\v", "\u00a0latin1", "utf-8\uFEFF",
                      "uＴf-8", "charset=utf-8", " " * 1021 + "utf8"):
            with self.subTest(label=value):
                result = invoke(b"\xef\xbb\xbfOK", "decode", value)
                self.assertEqual((result.returncode, result.stdout), (64, b""))
        self.assertEqual(decoded(" " * 1020 + "utf8", b"OK"), "OK")
        self.assertEqual(decoded(" \nUs-AsCii\r\t", b"\xef\xbb\xbfOK"), "OK")

    def test_decoders(self):
        for label, data, expected in CASES:
            with self.subTest(label=label, size=len(data), prefix=data[:8]):
                self.assertEqual(decoded(label, data), single_byte_tables()["windows-1252"] if expected is None else expected)

    def sniff(self, data, fallback="windows-1252"):
        result = invoke(data, "sniff", fallback)
        result.check_returncode()
        return result.stdout.decode("ascii").lower()

    def test_meta_labels(self):
        remap = {"utf-16le": "utf-8", "utf-16be": "utf-8", "x-user-defined": "windows-1252"}
        for label, codec in web_labels():
            with self.subTest(label=label):
                data = f'<meta charset="{label}"><meta charset=gbk>'.encode()
                self.assertEqual(self.sniff(data), remap.get(codec, codec))
                if codec not in label_probes():
                    # An unavailable codec still wins over later declarations.
                    for mode in ("html", "html-png"):
                        result = invoke(data, mode, "utf8")
                        self.assertEqual((result.returncode, result.stdout), (65, b""))
        for unknown in ("cp437", "utf-32", "iso-8859-1-strict", "utf8\v", "", "unknown"):
            with self.subTest(unknown=unknown):
                data = f'<meta charset="{unknown}"><meta charset=gbk>'.encode()
                self.assertEqual(self.sniff(data), "gbk")

    def test_html_precedence(self):
        html = b"<meta charset=windows-1252>\x80"
        self.assertEqual(self.sniff(b"\xef\xbb\xbf" + html), "utf-8")
        self.assertEqual(self.sniff(html, "utf8"), "windows-1252")
        self.assertEqual(self.sniff(b"plain", "gbk"), "gbk")
        self.assertEqual(self.sniff(b"<?xml encoding='utf-16'?>"), "utf-8")
        self.assertEqual(self.sniff(b"<?xml encoding='x-user-defined'?>"), "x-user-defined")
        self.assertEqual(self.sniff(b"<?xml encoding='gbk'?><meta charset=bogus>"), "gbk")
        self.assertEqual(self.sniff(b"<?xml encoding='gbk'?><meta charset=utf8>"), "utf-8")
        self.assertEqual(decoded("utf8", html), "<meta charset=windows-1252>" + BAD)
        for prefix in (b"", b"\xef\xbb\xbf", b"\xef\xbb\xbf" * 2):
            with self.subTest(prefix=prefix):
                result = invoke(prefix + html, "html", "utf8")
                result.check_returncode()
                self.assertEqual(result.stdout.decode(), decoded("windows-1252", prefix + html))
        for codec in ("utf-16le", "utf-16be"):
            text = "<?xml encoding='utf8'?>é"
            data = text.encode(codec)
            self.assertEqual(self.sniff(data), codec)
            result = invoke(data, "html", "windows-1252")
            result.check_returncode()
            self.assertEqual(result.stdout.decode(), text)
        data = b"<meta charset=gbk>" + bytes.fromhex("94 39 fc 36")
        self.assertEqual(invoke(data, "html", "utf8").stdout.decode(), "<meta charset=gbk>😀")

    def charset(self, data, fallback="windows-1252"):
        result = invoke(data, "charset", fallback)
        result.check_returncode()
        return result.stdout.decode("ascii").lower()

    def test_restart(self):
        # A late switch reinterprets the entire input, including earlier
        # text. The UTF-8 output preserves CRLF before HTML preprocessing.
        for offset in (1024, 4091, 4096, 8191):
            before = b"\xa1\r\n" + b" " * (offset - 3)
            data = before + b"<meta charset=iso-8859-2>\xa1\r\n"
            with self.subTest(offset=offset):
                self.assertEqual(self.sniff(data), "windows-1252")
                self.assertEqual(self.charset(data), "iso-8859-2")
                result = invoke(data, "html", "windows-1252")
                result.check_returncode()
                self.assertEqual(result.stdout.decode(), data.decode("iso8859-2"))
                self.assertEqual(decoded("windows-1252", data), data.decode("cp1252"))

        # The parser sees character references and can fall through an
        # unknown direct charset to the same element's pragma.
        for tag, expected in (
            (b"<meta charset='u&#116;f8'>", "utf-8"),
            (b"<meta charset=bogus http-equiv=CONTENT-TYPE content='charset=gbk'>", "gbk"),
            (b"<meta charset=utf-16>", "utf-8"),
            (b"<meta charset=x-user-defined>", "windows-1252"),
            (b"<meta charset=unknown><meta charset=big5>", "big5"),
            (b"<meta charset=latin1><meta charset=utf8>", "windows-1252"),
            (b"<meta charset=gbk><meta charset=utf8>", "gbk"),
        ):
            with self.subTest(tag=tag):
                self.assertEqual(self.charset(b" " * 1100 + tag), expected)

    def test_restart_limits(self):
        tail = b"<meta charset=iso-8859-2>\xa1"
        data = b"\xa1" * (65536 - len(tail)) + tail
        result = invoke(data, "html", "windows-1252")
        result.check_returncode()
        self.assertEqual(result.stdout.decode(), data.decode("iso8859-2"))
        self.assertEqual(self.charset(b'<meta charset="' + b' ' * 64000 + b'utf8">'), "utf-8")
        self.assertEqual(self.charset(b'\x80' * 65536), "windows-1252")

    def test_provisional_parser(self):
        late = b" " * 1024
        for fake in (b"<!-- <meta charset=gbk> -->",
                     b"<script><meta charset=gbk></script>",
                     b"<textarea><meta charset=gbk></textarea>",
                     b"<div title='<meta charset=gbk>'></div>"):
            with self.subTest(fake=fake):
                self.assertEqual(self.charset(late + fake), "windows-1252")
                self.assertEqual(self.charset(late + fake + b"<meta charset=utf8>"), "utf-8")
        # Confirm even when an early prescan found markup inside a script.
        data = b"<script><meta charset=gbk></script><meta charset=utf8>"
        self.assertEqual(self.sniff(data), "gbk")
        self.assertEqual(self.charset(data), "utf-8")
        self.assertEqual(self.charset(b"\xef\xbb\xbf" + late + b"<meta charset=gbk>"), "utf-8")
        self.assertEqual(self.charset("<meta charset=gbk>".encode("utf-16be"), "utf-16be"), "utf-16be")
        for mode in ("charset", "html", "html-png"):
            result = invoke(late + b"<meta charset=replacement>", mode, "utf8")
            self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_html5lib_prescan(self):
        # html5lib expects the final encoding after possible parser restarts.
        # Compare the complete mismatch set, including both encoding names.
        differences = []
        for entry in UPSTREAM["html5lib"]["encoding"]:
            header, *records = pinned_file("html5lib", entry).split(b"#data\n")
            self.assertEqual(header, b"")
            self.assertEqual(len(records), entry["cases"])
            for number, record in enumerate(records, 1):
                data, label = record.split(b"\n#encoding\n")
                expected = label.strip().decode("ascii").lower()
                with self.subTest(path=entry["path"], case=number):
                    self.assertEqual(self.charset(data), expected)
                actual = self.sniff(data)
                if actual != expected:
                    differences.append((entry["path"], number, expected, actual))
        self.assertEqual(differences, [
            ("encoding/tests1.dat", n, "iso-8859-2", "windows-1252")
            for n in range(48, 55)
        ])

    def test_size(self):
        self.assertEqual(decoded("UtF-8", b"\x80" * 65536), BAD * 65536)
        self.assertEqual(decoded("windows-1252", b"\x80" * 65536), "€" * 65536)
        self.assertEqual(decoded("x-user-defined", b"\xff" * 65536), "\uf7ff" * 65536)
        self.assertEqual(decoded("iso-8859-3", b"\xa5" * 65536), BAD * 65536)
        for mode in ("decode", "decode-raw", "png", "html", "html-png", "sniff", "charset"):
            result = invoke(b"x" * 65537, mode, "utf-8")
            self.assertEqual((result.returncode, result.stdout), (64, b""))

    def test_arguments(self):
        for args in ((), ("decode",), ("decode", "utf-32"), ("other", "utf-8"),
                     ("decode", "utf-8", "extra"), ("png", ""), ("png", "x" * 64)):
            with self.subTest(args=args):
                result = invoke(b"\xef\xbb\xbfOK", *args)
                self.assertEqual((result.returncode, result.stdout), (64, b""))

    def test_render(self):
        html = "<!doctype html><body title='€' style='height:10px;background-color:blue'>"
        reference = paint(html)
        reference.check_returncode()
        self.assertTrue(reference.stdout.startswith(b"\x89PNG"))
        for label, data in (("windows-1252", html.encode("cp1252")),
                            (" ISO-8859-1 ", html.encode("cp1252")),
                            ("ISO-8859-15", html.encode("iso8859-15")),
                            ("utf-16be", html.encode("utf-16-be")),
                            ("utf-8", b"\xff\xfe" + html.encode("utf-16-le"))):
            with self.subTest(label=label):
                reply = invoke(data, "png", label)
                reply.check_returncode()
                self.assertTrue(reply.stdout == reference.stdout)
        declared = html.replace("<body", "<meta charset=windows-1252><body")
        result = invoke(declared.encode("cp1252"), "html-png", "utf8")
        result.check_returncode()
        self.assertTrue(result.stdout == reference.stdout)
        late = html.replace("<body", " " * 4100 + "<meta charset=windows-1252><body")
        result = invoke(late.encode("cp1252"), "html-png", "utf8")
        result.check_returncode()
        self.assertEqual(result.stdout, reference.stdout)
        result = invoke(b"<div>", "png", "utf-8")
        self.assertEqual((result.returncode, result.stdout), (65, b""))


if __name__ == "__main__":
    unittest.main()
