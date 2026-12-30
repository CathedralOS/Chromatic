"""Native constructor transport, capacity and field boundary regressions."""
from struct import pack
from subprocess import PIPE, run
import unittest

from ..corpus import ROOT
from .transport import decode, frame, native


class URLBatch(unittest.TestCase):
    def test_truncated_records(self):
        for payload in (b"x", b"xxx", pack(">HH", 65535, 65535),
                        pack(">HH", 2, 65535) + b"a", pack(">HH", 2, 5) + b"abc"):
            with self.subTest(payload=payload):
                result = run([ROOT / "build/targets/url/url_tests"], input=payload, stdout=PIPE, timeout=5)
                self.assertEqual((result.returncode, result.stdout), (65, b""))

    def test_bad_response(self):
        for payload in (b"", b"!", b"UI", b"R" + bytes(16),
                        b"R" + pack(">8H", 7, 7, 7, 8, 8, 9, 9, 9) + b"http://a"):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                list(decode(payload, 1))

    def test_parameter_frames(self):
        row = b"R" + pack(">8H", 7, 7, 7, 8, 8, 9, 9, 9) + b"http://a/"
        for tail in (b"", b"\0", b"\0\x02a", b"\0\0x"):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                list(decode(row + tail, 1))

    def test_credential_frames(self):
        href = b"http://u:p@a/"
        header = b"R" + pack(">8H", 7, 8, 11, 12, 12, 13, 13, 13)
        form = b"\0\0"
        origin = b"\0\x08http://a"
        row, = decode(header + href + form + origin, 1)
        self.assertEqual((row["username"], row["password"], row["origin"]), ("u", "p", "http://a"))
        leaked = b"\0\x0chttp://u:p@a"
        for body in (href + form + leaked, href.replace(b"@", b".") + form + origin,
                     href.replace(b"u:", b"u.") + form + origin):
            with self.subTest(body=body), self.assertRaises(ValueError):
                list(decode(header + body, 1))

    def test_query_parameters(self):
        rows = native("native", [
            ("https://a/?x=+&x=%20&lone&&a=%26+%2B#b", None),
            ("#f", "http://a/?x=~%ff"),
            ("??=x%3dy", "http://a/?x=1"),
            ("?", "http://a/?x=1"),
        ])
        self.assertEqual(rows[0]["search"], "?x=+&x=%20&lone&&a=%26+%2B")
        self.assertEqual([row["searchParams"] for row in rows], [
            "x=+&x=+&lone=&a=%26+%2B", "x=%7E%EF%BF%BD", "%3F=x%3Dy", ""])

    def test_capacity_is_not_invalid_syntax(self):
        with self.assertRaisesRegex(ValueError, "capacity"):
            native("native", [("https://a/" + "x" * 4096, None)])
        with self.assertRaisesRegex(ValueError, "batch"):
            frame([("x" * 32768, None)])

    def test_base_presence(self):
        source = "https://a"
        valid, empty, base, invalid = native("native", [
            (source, None), (source, ""), ("/x", source), ("https://a b", None)])
        self.assertEqual(valid["href"], source + "/")
        self.assertEqual(empty, {"failure": True})
        self.assertEqual(base["href"], "https://a/x")
        self.assertEqual(invalid, {"failure": True})

    def test_special_host_decoding(self):
        rows = native("native", [
            ("https://%45X%41mple%2eORG:080/%41", None),
            ("//%30X7f.1:90/x", "http://base/path"),
            ("https://xn%2D%2Dtest.org", None),
        ])
        self.assertEqual(rows[0]["href"], "https://example.org:80/%41")
        self.assertEqual(rows[1]["href"], "http://127.0.0.1:90/x")
        self.assertEqual(rows[2]["hostname"], "xn--test.org")

    def test_ascii_domain_without_strict_idna(self):
        rows = native("native", [
            ("https://XN--/", None), ("http://xn--8i7caa.Example", None),
            ("ws://xn--.123", None), ("//XN--%2f", "https://a"),
            ("https://XN--.é", None), ("https://XN--.%c3%a9", None),
        ])
        self.assertEqual(rows[0]["origin"], "https://xn--")
        self.assertEqual(rows[1]["hostname"], "xn--8i7caa.example")
        self.assertEqual(rows[2:], [{"failure": True}, {"failure": True}, None, None])

    def test_mapping_precedes_forbidden_domain_check(self):
        rows = native("native", [
            ("https://<\u0338/x", None), ("https://%3e%cc%b8/x", None),
            ("https://</x", None), ("https://%3e/x", None),
        ])
        self.assertEqual(rows, [None, None, {"failure": True}, {"failure": True}])

    def test_fatal_utf8_in_host(self):
        cases = ["%80", "%C0%80", "%E2%82", "%ED%A0%80", "%F4%90%80%80",
                 "%EF%BF%BD", "\ufffd", "é%ff", "é.\ufffd"]
        rows = native("native", [(f"http://a{label}.test/", None) for label in cases])
        for label, row in zip(cases, rows, strict=True):
            with self.subTest(label=label):
                self.assertEqual(row, {"failure": True})

    def test_decoded_delimiters_stay_in_host(self):
        forbidden = [*range(33), *b"#%/:<>?@[\\]^|", 127]
        allowed = sorted(set(range(128)) - set(forbidden))
        pairs = [(f"http://a%{byte:02X}b:88/x", None) for byte in allowed]
        for byte, row in zip(allowed, native("native", pairs), strict=True):
            with self.subTest(byte=byte):
                self.assertEqual(row["href"], f"http://a{chr(byte).lower()}b:88/x")
        cases = [f"http://a%{byte:02x}b" for byte in forbidden]
        cases += ["http://a%", "http://a%1", "http://a%GG", "http://a%252e",
                  "https://a%3A80/", "https://a%40b/"]
        results = native("native", [(case, None) for case in cases])
        for case, result in zip(cases, results, strict=True):
            with self.subTest(url=case):
                self.assertEqual(result, {"failure": True})

    def test_ipv6(self):
        rows = native("native", [
            ("https://[0:0:0:0:0:0:0:1]:0443/x", None),
            ("../b", "http://[::FFFF:192.0.2.128]:08080/a"),
            ("//[2001:0DB8::1]:?q", "http://base"),
            ("http://[1:2:3:4:5:6::8]:9#f", None),
        ])
        self.assertEqual(rows[0]["href"], "https://[::1]/x")
        self.assertEqual(rows[0]["origin"], "https://[::1]")
        self.assertEqual(rows[1]["href"], "http://[::ffff:c000:280]:8080/b")
        self.assertEqual(rows[1]["hostname"], "[::ffff:c000:280]")
        self.assertEqual(rows[1]["origin"], "http://[::ffff:c000:280]:8080")
        self.assertEqual(rows[2]["href"], "http://[2001:db8::1]/?q")
        self.assertEqual(rows[3]["href"], "http://[1:2:3:4:5:6:0:8]:9/#f")

    def test_invalid_brackets(self):
        cases = ["[]", "[", "[::1", "[::1]x", "[::1]1", "x[::]", "a]",
                 "[::1]:65536", "[::1]::", "[::1]]", "[::%31]", "[fe80::1%25eth0]"]
        rows = native("native", [(f"http://{host}/", None) for host in cases])
        for host, row in zip(cases, rows, strict=True):
            with self.subTest(host=host):
                self.assertEqual(row, {"failure": True})

    def test_ipv4(self):
        rows = native("native", [
            ("https://0x7f.01:0443/x", None),
            ("../b", "http://0177.1:8080/a"),
            ("//4294967295", "http://base"),
            ("https://example.09", None), ("http://4294967296", None),
            ("http://abc.123site", None),
        ])
        self.assertEqual(rows[0]["href"], "https://127.0.0.1/x")
        self.assertEqual(rows[0]["origin"], "https://127.0.0.1")
        self.assertEqual(rows[1]["href"], "http://127.0.0.1:8080/b")
        self.assertEqual(rows[2]["hostname"], "255.255.255.255")
        self.assertEqual(rows[3:5], [{"failure": True}, {"failure": True}])
        self.assertEqual(rows[5]["hostname"], "abc.123site")

    def test_credentials(self):
        source = "https://name:secret@[::1]:8080/x/y"
        cases = [
            ("../z", source, "https://name:secret@[::1]:8080/z", "name", "secret", "https://[::1]:8080"),
            ("//other", source, "https://other/", "", "", "https://other"),
            ("http://@a", None, "http://a/", "", "", "http://a"),
            ("http://:@a", None, "http://a/", "", "", "http://a"),
            ("http://x:@a", None, "http://x@a/", "x", "", "http://a"),
            ("http://:p@a", None, "http://:p@a/", "", "p", "http://a"),
            ("ws://a@b:c:d@0x7f.1:80", None, "ws://a%40b:c%3Ad@127.0.0.1/",
             "a%40b", "c%3Ad", "ws://127.0.0.1"),
            ("ftp://a%40b:[x]=;|@A", None, "ftp://a%40b:%5Bx%5D%3D%3B%7C@a/",
             "a%40b", "%5Bx%5D%3D%3B%7C", "ftp://a"),
        ]
        rows = native("native", [(url, base) for url, base, *_ in cases])
        for case, row in zip(cases, rows, strict=True):
            with self.subTest(url=case[0]):
                self.assertEqual(tuple(row[k] for k in ("href", "username", "password", "origin")), case[2:])
        self.assertEqual(native("native", [("https://user@/", None)]), [{"failure": True}])

    def test_network_schemes(self):
        cases = [
            ("Ws://EXAMPLE.org:080", None, "ws://example.org/"),
            ("WSS://[::1]:0443?q", None, "wss://[::1]/?q"),
            ("WsS://A:80/x", None, "wss://a:80/x"),
            ("FTP:0x7f.1:0021/x", None, "ftp://127.0.0.1/x"),
            ("//EXAMPLE:443", "ws://base/", "ws://example:443/"),
            ("wSS:next", "wss://base/x/y", "wss://base/x/next"),
            ("ftp:other", "wss://base/x/y", "ftp://other/"),
            ("WSS:other", "ftp://base/x/y", "wss://other/"),
            ("WS:next", "http://example.org/", "ws://next/"),
            ("//B:80", "ftp://a", "ftp://b:80/"),
        ]
        rows = native("native", [(url, base) for url, base, _ in cases])
        for (_, _, href), row in zip(cases, rows, strict=True):
            with self.subTest(href=href):
                self.assertEqual(row["href"], href)
                self.assertEqual(row["origin"], "/".join(href.split("/")[:3]))
                self.assertEqual(row["protocol"], href.split("//")[0])

    def test_relative(self):
        base = "HTTPS://EXAMPLE.org:0443/x/y?q#f"
        cases = [
            ("", "https://example.org/x/y?q"),
            (" # ", "https://example.org/x/y?q#"),
            ("#g", "https://example.org/x/y?q#g"),
            ("?", "https://example.org/x/y?"),
            ("?next#new", "https://example.org/x/y?next#new"),
            ("../a", "https://example.org/a"),
            ("/a/%2e./b", "https://example.org/b"),
            ("//A:80/b", "https://a:80/b"),
            (r"/\A:443", "https://a/"),
            ("HtTpS:z", "https://example.org/x/z"),
            ("http:z", "http://z/"),
            ("http://other", "http://other/"),
            ("a/b:c", "https://example.org/x/a/b:c"),
            ("./a:b", "https://example.org/x/a:b"),
        ]
        rows = native("native", [(v, base) for v, _ in cases])
        for (value, href), row in zip(cases, rows, strict=True):
            with self.subTest(value=value):
                self.assertEqual(row["href"], href)

    def test_opaque_frames(self):
        def frame_for(scheme, path, origin):
            size = len(scheme)
            end = size + len(path)
            return (b"O" + pack(">8H", *([size] * 5 + [end] * 3)) + scheme + path
                    + pack(">HH", 0, len(origin)) + origin)
        for payload in (frame_for(b"file:", b"x", b"null"), frame_for(b"http:", b"x", b"null"),
                        frame_for(b"x:", b"/y", b"null"), frame_for(b"x:", b"y", b"x:")):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                list(decode(payload, 1))

    def test_opaque(self):
        pairs = [
            ("a:b", "http://a"), ("F+1.a-B:x", "http://a"),
            ("data:", None), ("MailTo:Jane Doe  ?x='z'#a b", None),
            ("#next", "data:text/plain,雪?q#old"),
            ("data:a/b/../c", "data:old"),
        ]
        rows = native("native", pairs)
        self.assertEqual([row["href"] for row in rows], [
            "a:b", "f+1.a-b:x", "data:", "mailto:Jane Doe %20?x='z'#a%20b",
            "data:text/plain,%E9%9B%AA?q#next", "data:a/b/../c"])
        for row in rows:
            self.assertEqual(row["origin"], "null")
            for key in ("username", "password", "hostname", "port", "host"):
                self.assertEqual(row[key], "")
        self.assertEqual(rows[2]["pathname"], "")
        self.assertEqual(rows[3]["searchParams"], "x=%27z%27")

    def test_opaque_relative_failures(self):
        pairs = [(v, "mailto:x") for v in ("", "a", "/a", "//a", "?q")]
        pairs += [(v, None) for v in ("", "relative", "42:x", "a_:b")]
        self.assertEqual(native("native", pairs), [{"failure": True}] * len(pairs))

    def test_blob_origin_frames(self):
        href = b"blob:https://user:pw@a/x"
        size = len(href)
        header = b"O" + pack(">8H", 5, 5, 5, 5, 5, size, size, size) + href + bytes(2)
        for origin in (b"https://user:pw@a", b"https://a/x", b"ftp://a", b"https://"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                list(decode(header + pack(">H", len(origin)) + origin, 1))

    def test_blob_origins_without_registry(self):
        cases = [
            ("blob:https://name:pw@A:443/id?outside", "https://a"),
            ("blob: HTTP://[::1]:0088/id", "http://[::1]:88"),
            ("BLOB:HTTPS://0x7f.1:0443/id", "https://127.0.0.1"),
            ("blob:http://bad host/x", "null"),
            ("blob:https://a:65536/p", "null"),
            ("blob:blob:https://a/b", "null"),
            ("blob:file://a/b", "null"),
            ("blob:ftp://host/", "null"),
            ("blob:https%3a//a/", "null"),
            ("blob://host/path", "null"),
        ]
        rows = native("native", [(url, None) for url, _ in cases])
        for (url, expected), row in zip(cases, rows, strict=True):
            with self.subTest(url=url):
                self.assertEqual(row["origin"], expected)
                self.assertEqual(row["username"], "")
                self.assertEqual(row["password"], "")
        self.assertEqual(rows[0]["href"], cases[0][0])
        self.assertIsNone(native("native", [("blob:https://é/a", None)])[0])

    def test_non_special_authorities(self):
        cases = [
            ("Sc://ExAmPle:0080", None, "sc://ExAmPle:80"),
            ("sc://%61%2f%zz", None, "sc://%61%2f%zz"),
            ("sc://ñ", None, "sc://%C3%B1"),
            ("sc://0X7f.1", None, "sc://0X7f.1"),
            ("sc://Test:p@[0::1]:0021", None, "sc://Test:p@[::1]:21"),
            ("sc://?q", None, "sc://?q"),
            ("x", "sc://", "sc:///x"),
            ("q", "sc://HOST", "sc://HOST/q"),
            ("?q", "sc://HOST", "sc://HOST?q"),
            ("//New", "sc://user@Old/q", "sc://New"),
            ("//NEW", "sc:/path", "sc://NEW"),
            ("///x", "sc://Old/a", "sc:///x"),
            (r"\b", "sc://A/x", r"sc://A/\b"),
            ("sc:x", "sc://A/x", "sc:x"),
        ]
        rows = native("native", [(url, base) for url, base, _ in cases])
        for (url, base, href), row in zip(cases, rows, strict=True):
            with self.subTest(url=url, base=base):
                self.assertEqual((row["href"], row["origin"]), (href, "null"))
        self.assertEqual(rows[0]["pathname"], "")
        self.assertEqual(rows[4]["host"], "[::1]:21")
        self.assertEqual(rows[5]["hostname"], "")

    def test_invalid_non_special_authorities(self):
        invalid = ["@", "x@", ":12", ":", "a:65536", "a b", "a|b", r"a\b", "a[", "[x]"]
        self.assertEqual(native("native", [(f"sc://{host}/", None) for host in invalid]),
                         [{"failure": True}] * len(invalid))

    def test_absolute_file(self):
        cases = [
            ("file:", None, "file:///"),
            ("file:x", "http://a", "file:///x"),
            ("file://b", "http://a", "file://b/"),
            ("FILE://LOCAL%68ost/dir", None, "file:///dir"),
            ("file://[::1]/x", None, "file://[::1]/x"),
            ("file://0x7f.1", None, "file://127.0.0.1/"),
            ("file://C|/../x", None, "file:///C:/x"),
            (r"file:c:\a\..\..\b", None, "file:///c:/b"),
            ("file:/old/../D|/./../x", None, "file:///D:/x"),
            ("file:////server/a b", None, "file:////server/a%20b"),
            ("file://HOST/x?x='a'#hash", None, "file://host/x?x=%27a%27#hash"),
        ]
        rows = native("native", [(url, base) for url, base, _ in cases])
        for (url, _, expected), row in zip(cases, rows, strict=True):
            with self.subTest(url=url):
                self.assertEqual((row["href"], row["origin"]), (expected, "null"))
                self.assertEqual((row["port"], row["username"], row["password"]), ("", "", ""))

    def test_invalid_file_authorities(self):
        cases = ["user@x", "x:1", "host:", ":", "@", "[::1]:0", "bad host", "a%2fb"]
        rows = native("native", [(f"file://{host}/x", None) for host in cases])
        self.assertEqual(rows, [{"failure": True}] * len(cases))

    def test_relative_file(self):
        base = "file://Host/C:/dir/f?q#frag"
        cases = [
            ("", base, "file://host/C:/dir/f?q"),
            ("file:#x", base, "file://host/C:/dir/f?q#x"),
            ("?x", base, "file://host/C:/dir/f?x"),
            ("../..", base, "file://host/C:/"),
            ("/x", base, "file://host/C:/x"),
            ("D|", base, "file://host/D:"),
            ("D|tail", base, "file://host/C:/dir/D|tail"),
            ("file:d:/x", base, "file://host/d:/x"),
            ("D:/x", base, "d:/x"),
            ("//D:/x", base, "file:///D:/x"),
            (r"\\server\x", base, "file://server/x"),
            ("x", "file://Host/C:", "file://host/C:/x"),
            ("x", "file://Host/C:q", "file://host/x"),
            ("x", "file:///old", "file:///x"),
        ]
        rows = native("native", [(url, base) for url, base, _ in cases])
        for (url, base, expected), row in zip(cases, rows, strict=True):
            with self.subTest(url=url, base=base):
                self.assertEqual(row["href"], expected)

    def test_hostless_paths(self):
        rows = native("native", [
            ("Sc:/a/..//x?q#f", None), ("#z", "sc:/.//x?q#f"),
            ("../a", "sc:/p/t"), (r"\b", "sc:/a/x"),
            ("/b", "sc:/.//a"), ("q", "sc:/.//p"),
            ("sc:/a/%2E%2E/b?x='y'", None),
        ])
        self.assertEqual([r["href"] for r in rows], [
            "sc:/.//x?q#f", "sc:/.//x?q#z", "sc:/a", r"sc:/a/\b",
            "sc:/b", "sc:/.//q", "sc:/b?x='y'"])
        self.assertEqual(rows[0]["pathname"], "//x")
        for row in rows:
            self.assertEqual((row["host"], row["port"], row["origin"]), ("", "", "null"))

    def test_relative_refusals(self):
        rows = native("native", [
            ("https://valid", "http://bad host"), ("//", "http://a"),
            ("new", "http://a b"),
        ])
        self.assertEqual(rows, [{"failure": True}] * 3)

    def test_field_spans(self):
        source = " \0hTt\nps://ExAmple.org:00080/a/b/%2e%2E/雪?x='a'#b c"
        row, empty, absent = native("native", [(source, None), ("http:a?#", None), ("http:a", None)])
        self.assertEqual(row, dict(
            href="https://example.org:80/a/%E9%9B%AA?x=%27a%27#b%20c",
            protocol="https:", host="example.org:80", port="80", hostname="example.org",
            username="", password="", origin="https://example.org:80",
            pathname="/a/%E9%9B%AA", searchParams="x=%27a%27", search="?x=%27a%27", hash="#b%20c"))
        self.assertEqual(empty.pop("href"), "http://a/?#")
        self.assertEqual(absent.pop("href"), "http://a/")
        self.assertEqual(empty, absent)


if __name__ == "__main__":
    unittest.main()
