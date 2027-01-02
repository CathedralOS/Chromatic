"""Run positive raw Script variants directly in the isolated Omega evaluator."""
from concurrent.futures import ThreadPoolExecutor
import json
from struct import pack

from ..corpus import INVENTORY, ROOT, UPSTREAM
from .compile import sources
from .native import BATCH
from .values import evaluate

NATIVE = ["build/tests/script_value/script_value"]
PSI = ["omega", "run", "--profile", "script_value", "tests/omega/javascript/build.omg"]


def select(rows):
    for row in rows:
        if row["modes"] != ["raw"] or "negative" in row:
            continue
        if row["flags"] != ["raw"] or row["includes"]:
            raise ValueError(f"Unexpected raw Script requirements: {row['path']}")
        yield row, "raw", None


def controls():
    # Synthetic checks never contribute to the conformance denominator.
    for source in ("", ";", ";;;", "{}", "{;{}}", "// empty", "#! script\n{}"):
        yield source, "undefined"
    for source, number in [
        ("1\n2\n3", 3), ("1\r\n{2\n3}", 3), ("1/*\n*/2", 2),
        ("1\u20282\u20293", 3), ("'use strict'\n3", 3), ("{8}\n1\n+2", 3),
        ("6\n/ 2", 3), ("8\n- 4", 4), ("1\n~1", -2), ("1\n, 2", 2),
        ("true\n? 3\n: 5", 3), ("(1\n+ 2)\n4", 4),
        ("1;2;3", 3), ("1;{};;", 1), ("1;{2;{3;}}", 3), ("{1} {2}", 2),
        ("1; 2 / 4;", 0.5), ("/* ; */ 8; // ;\n -0", -0.0),
        ("'use strict'; true ? 4 : missing;", 4), ("'a'; Infinity", float("inf")),
        ("1; undefined ?? 5", 5), (";".join(["0"] * 300 + ["2"]), 2),
    ]:
        yield source, pack(">d", number).hex()
    for source, text in [
        ("'one'; {'two'}; {}", "two"), ("'a;{b}';;;", "a;{b}"),
        ("1; 'x' + ('lost', 'y'); /* } */", "xy"), ("'use strict';", "use strict"),
        ("'abc'; {'z'}", "z"), ("'first'; typeof NaN", "number"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "true; void 0; {}", "undefined"
    yield "true; false;", "false"
    yield "1; null; ;", "null"
    yield "1\n'first'\n'last'", "s:" + "last".encode("utf-16be").hex()
    yield "1\n!0", "true"
    yield "1\nmissing", ["unsupported", 2]
    yield "1\nif (true) { 2 }", pack(">d", 2).hex()
    yield "1; if (true) {}", "undefined"
    yield "1; if (true) ;", "undefined"
    yield "1; if (false) { 2 }", "undefined"
    yield "1; if (false) { 2 } else { 3 }", pack(">d", 3).hex()
    yield "1; if (true) { 2; {} } else { 3 }", pack(">d", 2).hex()
    yield "1; if (false) { 2 } else {}", "undefined"
    yield "1; if (false) { 2 } else ;", "undefined"
    yield "1; if (true) { 2; if (false) { 3 } }", "undefined"
    yield "1; if (true) { if (false) { 2 } else { 3 } } else { 4 }", pack(">d", 3).hex()
    yield "if (false) { 1 } else if (true) { 2 } else { 3 }", pack(">d", 2).hex()
    yield "if (false) { 1 } else if (false) { 2 } else { 3 }", pack(">d", 3).hex()
    yield "5; if (false) { 1 } else if (false) { 2 }", "undefined"
    yield "5; if (false) { 1 } else if (true) ;", "undefined"
    yield "if (1, 0) { 'no' } else { 'yes' }", "s:" + "yes".encode("utf-16be").hex()
    yield "if ('a' + 'b') { 'kept' } else { 'other' }", "s:" + "kept".encode("utf-16be").hex()
    yield "1; if (false) { missing }", "undefined"
    yield "1; if (true) { 2 } else { missing }", pack(">d", 2).hex()
    yield "if (false) { throw 1 } else { 4 }", pack(">d", 4).hex()
    yield "if (true) { throw 'stop' } else { 4 }", ["throw", "s:" + "stop".encode("utf-16be").hex()]
    yield "if (missing) { 2 }", ["unsupported", 4]
    yield "if (false) { var x = 1 }", "undefined"
    yield "1\nvar x; -2 ** 3", ["invalid", 12]
    yield "1; missing; 3", ["unsupported", 3]
    yield "1; var x = 2;", pack(">d", 1).hex()
    yield "var x = 2;", "undefined"
    yield "var x; x", "undefined"
    yield "var x = 42; x", pack(">d", 42).hex()
    yield "var x = 1, y = x + 2; y", pack(">d", 3).hex()
    yield "'keep'; var x = 'overwrite';", "s:" + "keep".encode("utf-16be").hex()
    yield "'keep'; var x = 'a' + 'b', y = 1 + 2;", "s:" + "keep".encode("utf-16be").hex()
    yield "1; if (true) { var x = 2; }", "undefined"
    yield "var x = 1; var x; x", pack(">d", 1).hex()
    yield "var x = 1; var x = x + 5; x", pack(">d", 6).hex()
    yield "x; var x = 1;", "undefined"
    yield "typeof x; var x = 1;", "s:" + "undefined".encode("utf-16be").hex()
    yield "x = 7; var x; x", pack(">d", 7).hex()
    yield "if (false) { var x = 10; } x", "undefined"
    yield "var x = 1; if (false) { var x = 2; } x", pack(">d", 1).hex()
    yield "if (true) { var x = 1; } else { var x = 2; } x", pack(">d", 1).hex()
    yield "if (false) { var x = 1; } else { var x = 2; } x", pack(">d", 2).hex()
    yield "var a, b; a = b = 9; a + b", pack(">d", 18).hex()
    yield "var a = 1; (a) = 5; a", pack(">d", 5).hex()
    yield "var a = 1, b = 2; (a = 10, b = 20); a + b", pack(">d", 30).hex()
    yield "var a = 0, b = 0; true ? a = 3 : b = 4; a * 10 + b", pack(">d", 30).hex()
    yield "var a = 0, b = 0; false ? a = 3 : b = 4; a * 10 + b", pack(">d", 4).hex()
    yield "var x = 10; x += 5; x -= 3; x *= 2; x /= 4; x %= 4; x", pack(">d", 2).hex()
    yield "var x = 1; x <<= 4; x >>= 1; x |= 3; x &= 10; x ^= 6; x", pack(">d", 12).hex()
    yield "var x = -1; x >>>= 0; x", pack(">d", 4294967295).hex()
    yield "var s = 'hi'; s += '!'; s += 2; s", "s:" + "hi!2".encode("utf-16be").hex()
    yield "var x = 1; x += 'a'; x", "s:" + "1a".encode("utf-16be").hex()
    yield "var x = 'a'; x += (x = 'z', 1); x", "s:" + "a1".encode("utf-16be").hex()
    yield "var x = 0; x &&= missing; x", pack(">d", 0).hex()
    yield "var x = 1; x &&= 5; x", pack(">d", 5).hex()
    yield "var x = 7; x ||= missing; x", pack(">d", 7).hex()
    yield "var x = 0; x ||= 9; x", pack(">d", 9).hex()
    yield "var x = 0; x ??= missing; x", pack(">d", 0).hex()
    yield "var x = null; x ??= 4; x", pack(">d", 4).hex()
    yield "var x; x ??= 'ok'; x", "s:" + "ok".encode("utf-16be").hex()
    yield "var s = 'keep'; s ||= missing; s", "s:" + "keep".encode("utf-16be").hex()
    yield "var \\u0078 = 3; x + \\u0078", pack(">d", 6).hex()
    yield "'use strict'; var x = 4; x += 1; x", pack(">d", 5).hex()
    yield "var x = 1; if (x === 1) { throw x + 2; }", ["throw", pack(">d", 3).hex()]
    yield "x = 1", ["unsupported", 0]
    yield "var x = 1; y = 2", ["unsupported", 11]
    yield "var undefined = 1", ["unsupported", 4]
    yield "var NaN = 1", ["unsupported", 4]
    yield "var Infinity = 1", ["unsupported", 4]
    yield "undefined = 1", ["unsupported", 0]
    yield "var x = 2; x **= 3", pack(">d", 8).hex()
    yield "var x = 1; 1 = 2", ["invalid", 13]
    yield "'use strict'; var eval = 1", ["invalid", 18]
    yield "'use strict'; var x = 1; arguments = 2", ["invalid", 35]
    yield "var " + ", ".join(f"v{i}" for i in range(257)), ["limit", 0]
    yield "1; while (false) { 2 }", "undefined"
    yield "1; while (false) ;", "undefined"
    yield "var i = 0; while (i < 5) { i += 1; }", pack(">d", 5).hex()
    yield "var i = 0, s = 0; while (i < 10) { i += 1; s += i; } s", pack(">d", 55).hex()
    yield "var i = 0; while ((i += 1) < 4) ; i", pack(">d", 4).hex()
    yield "1; while (true) { break; }", "undefined"
    yield "1; while (true) { 5; break; }", pack(">d", 5).hex()
    yield "var i = 0; while (i < 10) { i += 1; if (i === 4) { break; } } i", pack(">d", 4).hex()
    yield "var i = 0, s = 0; while (i < 6) { i += 1; if (i % 2 === 0) { continue; } s += i; } s", pack(">d", 9).hex()
    yield "var i = 0; while (i < 2) { 99; i += 1; if (i === 2) { break; } }", "undefined"
    yield "var i = 0; while (i < 2) { if (i === 0) { i = 1; 99; continue; } break; }", "undefined"
    yield "var i = 0; while (i < 2) { if (i === 0) { i = 1; 99; } else { 77; break; } }", pack(">d", 77).hex()
    yield "var i = 0; while (i < 2) { if (i === 0) { i = 1; 99; } break; }", pack(">d", 99).hex()
    yield "var i = 0; while ((i += 1) < 3) { if (i === 1) { 99; } }", "undefined"
    yield "var s = ''; while (s !== 'aaaa') { s += 'a'; }", "s:" + "aaaa".encode("utf-16be").hex()
    yield "var i = 0; while (i < 3) { if (i === 2) { throw 'boom'; } i += 1; }", ["throw", "s:" + "boom".encode("utf-16be").hex()]
    yield "var i = 0; do { i += 1; } while (i < 3)", pack(">d", 3).hex()
    yield "var i = 0; do { i += 1; } while (false) i", pack(">d", 1).hex()
    yield "1; do {} while (false)", "undefined"
    yield "1; do ; while (false)", "undefined"
    yield "1; do { var x = 2; } while (false)", "undefined"
    yield "1; do { break; } while (true)", "undefined"
    yield "1; do { 5; break; } while (true)", pack(">d", 5).hex()
    yield "var i = 0, s = 0; do { i += 1; if (i === 2) { continue; } s += i; } while (i < 4) s", pack(">d", 8).hex()
    yield "var s = ''; do { s += 'x'; } while (s !== 'xxx')", "s:" + "xxx".encode("utf-16be").hex()
    yield "var i = 0, j = 0, sum = 0; while (i < 4) { j = 0; while (j < 4) { j += 1; if (j === 2) { continue; } if (j === 4) { break; } sum += j; } i += 1; } sum", pack(">d", 16).hex()
    yield "var i = 0, sum = 0; do { var j = 0; do { j += 1; if (j === 2) { break; } sum += 10; } while (j < 5); i += 1; if (i === 2) { continue; } sum += 1; } while (i < 3); sum", pack(">d", 32).hex()
    yield "x; while (false) { var x = 1; }", "undefined"
    yield "if (true) { do { 7 } while (false) } else { 8 }", pack(">d", 7).hex()
    yield "do { 1 } while (false) + 2", pack(">d", 2).hex()
    yield "var i = 0; while (i < 2) { i += 1; break\n99; } i", pack(">d", 1).hex()
    yield "while (true) {}", ["limit", 0]
    yield "do {} while (true)", ["limit", 0]
    yield "break;", ["invalid", 5]
    yield "continue;", ["invalid", 8]
    yield "while () {}", ["invalid", 7]
    yield "do {}", ["invalid", 5]
    yield "var s = 0; for (var i = 1; i <= 5; i += 1) { s += i; } s", pack(">d", 15).hex()
    yield "var s = 0; for (var i = 0; i < 6; i += 1) { if (i % 2 === 0) { continue; } s += i; } s", pack(">d", 9).hex()
    yield "var s = 0; for (var i = 0; i < 10; i += 1) { if (i === 4) { break; } s += i; } s", pack(">d", 6).hex()
    yield "var s = 0; for (var i = 1, j = 10; i <= 3; i += 1, j -= 2) { s += i * j; } s", pack(">d", 44).hex()
    yield "var i = 0; for (; i < 4; ) { i += 1; if (i === 2) { continue; } i * 10; }", pack(">d", 40).hex()
    yield "for (var i = 0; ; i += 1) { if (i === 3) { break; } } i", pack(">d", 3).hex()
    yield "var x = 1; for (x = 5; x < 3; x += 1) { x = 99; } x", pack(">d", 5).hex()
    yield "for (var i = 0; i < 3; i += 1) ; i", pack(">d", 3).hex()
    yield "1; for (; false; ) {}", "undefined"
    yield "1; for (var i = 0; false; ) {}", "undefined"
    yield "1; for (2; false; ) {}", "undefined"
    yield "1; for (var i = 0; i < 2; i += 1) { i + 10; }", pack(">d", 11).hex()
    yield "1; for (var i = 0; i < 1; i += 1) { 42; continue; }", pack(">d", 42).hex()
    yield "for (var i = 0; i < 3; i += 1) { 'x' + i; }", "s:" + "x2".encode("utf-16be").hex()
    yield "var r = typeof k; for (var k = 0; k < 2; k += 1) {} r + ':' + k", "s:" + "undefined:2".encode("utf-16be").hex()
    yield "var sum = 0; for (var i = 1; i <= 3; i += 1) { for (var j = 1; j <= 3; j += 1) { if (j === 2) { continue; } if (i === 3 && j === 3) { break; } sum += i * 10 + j; } } sum", pack(">d", 99).hex()
    yield "for (var i = 0; i < 3; i += 1) { if (i === 2) { throw 'boom'; } }", ["throw", "s:" + "boom".encode("utf-16be").hex()]
    yield "for (;;) {}", ["limit", 0]
    yield "for () {}", ["invalid", 5]
    yield "for (a; b; c; d) {}", ["invalid", 12]
    yield "for (var x in y) {}", ["unsupported", 14]
    yield "for (let i = 0; i < 3; i += 1) {}", "undefined"
    yield "try { 1; } catch (e) { 2; }", pack(">d", 1).hex()
    yield "try { throw 7; } catch (e) { e + 1; }", pack(">d", 8).hex()
    yield "try { throw 'boom'; } catch (e) { e + '!'; }", "s:" + "boom!".encode("utf-16be").hex()
    yield "try { throw 7; } catch { 99; }", pack(">d", 99).hex()
    yield "1; try {} catch {}", "undefined"
    yield "1; try {} finally {}", "undefined"
    yield "1; try {} finally { 3; }", "undefined"
    yield "1; try { 2; } finally { 3; }", pack(">d", 2).hex()
    yield "1; try { throw 2; } catch (e) {}", "undefined"
    yield "try { 1; throw 2; } catch (e) {}", "undefined"
    yield "var x = 0; try { throw 3; } catch (e) { x = e * 2; } finally { x += 1; } x;", pack(">d", 7).hex()
    yield "try { throw 5; } finally { 99; }", ["throw", pack(">d", 5).hex()]
    yield "try { throw 5; } finally { throw 6; }", ["throw", pack(">d", 6).hex()]
    yield "try { try { throw 1; } finally { throw 2; } } catch (e) { e; }", pack(">d", 2).hex()
    yield "try { try { throw 1; } finally { 99; } } catch (e) { e; }", pack(">d", 1).hex()
    yield "var s = ''; try { try { s += 'a'; throw 1; } catch (e) { s += 'b'; throw e + 1; } finally { s += 'c'; } } catch (e) { s += e; } s;", "s:" + "abc2".encode("utf-16be").hex()
    yield "var e = 1; try { throw 2; } catch (e) { e = 99; } e;", pack(">d", 1).hex()
    yield "try { throw 2; } catch (e) { var e = 5; } e;", "undefined"
    yield "try { throw 2; } catch (e) { var y = e + 10; } y;", pack(">d", 12).hex()
    yield "try { 'keep' + '!'; } finally { 'drop' + '?'; }", "s:" + "keep!".encode("utf-16be").hex()
    yield "try { throw 'err' + '!'; } finally { 'cleanup' + '?'; }", ["throw", "s:" + "err!".encode("utf-16be").hex()]
    yield "try { try { throw 'msg' + '1'; } finally { 'mid' + '2'; } } catch (e) { e + '3'; }", "s:" + "msg13".encode("utf-16be").hex()
    yield "var x = 0; while (true) { try { 5; break; } finally { x = 1; 99; } }", pack(">d", 5).hex()
    yield "while (true) { 5; try { break; } finally { 99; } }", "undefined"
    yield "while (true) { try { throw 1; } finally { break; } }", "undefined"
    yield "while (true) { try { 7; } finally { 42; break; } }", pack(">d", 42).hex()
    yield "var x = 0; for (var i = 0; i < 4; i += 1) { try { if (i == 2) { continue; } x += 1; } finally { x += 10; } } x;", pack(">d", 43).hex()
    yield "var s = ''; while (true) { try { try { break; } finally { s += 'a'; throw 'err'; } } catch (e) { s += e; break; } finally { s += 'b'; } } s;", "s:" + "aerrb".encode("utf-16be").hex()
    yield "var r = 0; try { throw 1; } catch (e) { try { throw 2; } catch (e) { r += e; } r += e * 10; } r;", pack(">d", 12).hex()
    yield "var e = 5; var r = 0; while (true) { try { throw 1; } catch (e) { break; } finally { r = e; } } r;", pack(">d", 5).hex()
    yield "try { while (true) {} } finally {}", ["limit", 0]
    yield "try {}", ["invalid", 6]
    yield "try {} catch ({a}) {}", "undefined"
    yield "try { missing; } catch (e) { 1; }", ["unsupported", 6]
    yield "1; switch (2) {}", "undefined"
    yield "1; switch (2) { case 3: 4; }", "undefined"
    yield "1; switch (2) { case 2: ; }", "undefined"
    yield "1; switch (2) { case 2: 5; break; }", pack(">d", 5).hex()
    yield "1; switch (2) { case 2: 5; case 3: ; }", pack(">d", 5).hex()
    yield "switch (2) { case 1: 10; break; case 2: 20; break; case 3: 30; }", pack(">d", 20).hex()
    yield "var r = 0; switch (1) { case 1: r += 1; case 2: r += 10; case 3: r += 100; break; case 4: r += 1000; } r;", pack(">d", 111).hex()
    yield "var r = ''; switch (2) { default: r += 'd'; case 1: r += '1'; case 2: r += '2'; case 3: r += '3'; } r;", "s:" + "23".encode("utf-16be").hex()
    yield "var r = ''; switch (9) { default: r += 'd'; case 1: r += '1'; case 2: r += '2'; } r;", "s:" + "d12".encode("utf-16be").hex()
    yield "var r = ''; switch (9) { case 1: r += '1'; default: r += 'd'; case 2: r += '2'; break; case 3: r += '3'; } r;", "s:" + "d2".encode("utf-16be").hex()
    yield "var log = ''; switch (2) { case (log += '1', 1): log += 'A'; case (log += '2', 2): log += 'B'; case (log += '3', 3): log += 'C'; } log;", "s:" + "12BC".encode("utf-16be").hex()
    yield "var log = ''; switch (9) { default: log += 'D'; case (log += '1', 1): log += 'A'; case (log += '2', 2): log += 'B'; } log;", "s:" + "12DAB".encode("utf-16be").hex()
    yield "switch (NaN) { case NaN: 1; break; default: 2; }", pack(">d", 2).hex()
    yield "switch (-0) { case +0: 'zero'; break; default: 'no'; }", "s:" + "zero".encode("utf-16be").hex()
    yield "switch (1) { case '1': 'str'; break; case true: 'bool'; break; case 1: 'num'; break; }", "s:" + "num".encode("utf-16be").hex()
    yield "var s = 'he' + 'llo'; switch (s) { case 'world': 1; break; case 'hel' + 'lo': 2; break; default: 3; }", pack(">d", 2).hex()
    yield "var f = true; switch (20) { case f ? 10 : 20: 'a'; break; case !f ? 10 : 20: 'b'; break; }", "s:" + "b".encode("utf-16be").hex()
    yield "var r = ''; switch (1) { case 1: r += 'a'; switch (2) { case 2: r += 'b'; break; case 3: r += 'X'; } r += 'c'; case 2: r += 'd'; } r;", "s:" + "abcd".encode("utf-16be").hex()
    yield "var sum = 0; for (var i = 0; i < 5; i += 1) { switch (i) { case 1: continue; case 3: break; default: sum += i; } sum += 10; } sum;", pack(">d", 46).hex()
    yield "var log = ''; switch (1) { case 1: try { log += 't'; break; } finally { log += 'f'; } log += 'X'; case 2: log += '2'; } log;", "s:" + "tf".encode("utf-16be").hex()
    yield "switch (1) { case 1: try { 'saved' + '!'; break; } finally { 'drop' + '?'; } }", "s:" + "saved!".encode("utf-16be").hex()
    yield "var log = ''; switch (1) { case 1: try { switch (2) { case 2: throw 'boom'; } } catch (e) { log += e; } case 2: log += '+fall'; } log;", "s:" + "boom+fall".encode("utf-16be").hex()
    yield "var log = ''; for (var i = 0; i < 3; i += 1) { switch (i) { case 1: try { log += 'c'; continue; } finally { log += 'f'; } default: log += 'd'; } log += '.'; } log;", "s:" + "d.cfd.".encode("utf-16be").hex()
    yield "var before = typeof v; switch (0) { case 1: var v = 42; } before + ':' + v;", "s:" + "undefined:undefined".encode("utf-16be").hex()
    yield "switch (x) { default: default: }", ["invalid", 22]
    yield "switch (x) { case 1: continue; }", ["invalid", 29]
    yield "switch (1) { case 1: let a = 1; }", "undefined"
    yield "switch (missing) { case 1: 2; }", ["unsupported", 8]
    # Lexical declarations (let / const), block scoping, TDZ, and early errors.
    yield "let a = 1; a", pack(">d", 1).hex()
    yield "let a; a", "undefined"
    yield "let a = 1, b, c = a + 2; b === undefined && c === 3", "true"
    yield "const x = 42; x", pack(">d", 42).hex()
    yield "const a = 1, b = a + 2; a + b", pack(">d", 4).hex()
    yield "1; let a = 2;", pack(">d", 1).hex()
    yield "1; const a = 2;", pack(">d", 1).hex()
    yield "1; { let a = 2; }", pack(">d", 1).hex()
    yield "let x = 1; { let x = 2; x = 3; } x", pack(">d", 1).hex()
    yield "var x = 1; let y = 0; { let x = 2; y = x; } x * 10 + y", pack(">d", 12).hex()
    yield "const x = 1; let r = 0; { const x = 2; { const x = 3; r += x; } r += x; } r + x", pack(">d", 6).hex()
    yield "let x = 5; let seen = 1; { let x; seen = x === undefined ? 2 : 3; x = 9; } x * 10 + seen", pack(">d", 52).hex()
    yield "let r = 0; { let x = 10; r += x; } { let x = 20; r += x; } r", pack(">d", 30).hex()
    yield "let s = 0; for (let i = 0; i < 5; i += 1) { s += i; } s", pack(">d", 10).hex()
    yield "let i = 99; let s = 0; for (let i = 0; i < 4; i += 1) { s += i; } i * 100 + s", pack(">d", 9906).hex()
    yield "let s = 0; for (let i = 0; i < 5; i += 1) { if (i === 2) { continue; } if (i === 4) { break; } let k = i + 10; s += k; } s", pack(">d", 34).hex()
    yield "let x = 7; for (const c = 1; x < 10; x += c) { let d = c + 1; } x", pack(">d", 10).hex()
    yield "let x = 1; let r = 0; switch (x) { case 1: let x = 2; r = x; break; default: r = 9; } x * 10 + r", pack(">d", 12).hex()
    yield "let r = 0; switch (1) { case 1: const a = 5; r += a; case 2: r += a; break; } r", pack(">d", 10).hex()
    yield "let x = 1; let r = 0; try { let x = 2; { let x = 3; throw x; } } catch (e) { r = e * 10 + x; } r", pack(">d", 31).hex()
    yield "let x = 1; let r = 0; for (let i = 0; i < 3; i += 1) { try { let k = i + 1; if (i === 1) { break; } r += k; } finally { r += 10; } } r", pack(">d", 21).hex()
    yield "let s = 'he' + 'llo'; { let t = s + '!'; } s", "s:" + "hello".encode("utf-16be").hex()
    yield "var let = 5; let = 7; let", pack(">d", 7).hex()
    yield "let\nx = 12; x", pack(">d", 12).hex()
    yield "let a\na = 4; a", pack(">d", 4).hex()
    yield "'use strict'; let a = 1; const b = 2; { let a = 3; a + b }", pack(">d", 5).hex()
    yield "x; let x = 1;", ["unsupported", 0]
    yield "let x = x;", ["unsupported", 8]
    yield "let a = 1; { a; let a = 2; }", ["unsupported", 13]
    yield "const c = 1; c = 2;", ["unsupported", 13]
    yield "const c = 1; c += 2;", ["unsupported", 13]
    yield "switch (1) { case x: break; case 1: let x = 2; }", ["unsupported", 18]
    yield "const x;", ["invalid", 7]
    yield "const x\n1", ["invalid", 8]
    yield "let let = 1;", ["invalid", 4]
    yield "let x = 1; let x = 2;", ["invalid", 15]
    yield "let x = 1; { var x = 2; }", ["invalid", 17]
    yield "try {} catch (e) { let e = 1; }", ["invalid", 23]
    # Function declarations, parameters, return, calls, recursion, lexical scope, unwinding.
    yield "function f() { return 42; } f()", pack(">d", 42).hex()
    yield "function f() {} f()", "undefined"
    yield "function f() { return; } f()", "undefined"
    yield "function f() { return\n42; } f()", "undefined"
    yield "function add(a, b) { return a + b; } add(19, 23)", pack(">d", 42).hex()
    yield "function add(a, b) { return a + b; } add(5)", "NaN"
    yield "function add(a, b) { return a + b; } add(1, 2, 3)", pack(">d", 3).hex()
    yield "function add(a, b,) { return a + b; } add(3, 4,)", pack(">d", 7).hex()
    yield "f(); function f() { return 7; }", pack(">d", 7).hex()
    yield "function f() { return 1; } function f() { return 2; } f()", pack(">d", 2).hex()
    yield "var f = 1; function f() { return 2; } typeof f", "s:" + "number".encode("utf-16be").hex()
    yield "function f() { return 2; } var f = 1; f", pack(">d", 1).hex()
    yield "function fact(n) { if (n <= 1) { return 1; } return n * fact(n - 1); } fact(7)", pack(">d", 5040).hex()
    yield "function fib(n) { if (n <= 1) { return n; } return fib(n - 1) + fib(n - 2); } fib(10)", pack(">d", 55).hex()
    yield "function even(n) { if (n === 0) { return true; } return odd(n - 1); } function odd(n) { if (n === 0) { return false; } return even(n - 1); } even(10)", "true"
    yield "let x = 1; function f() { return x; } function g() { let x = 2; return f(); } g()", pack(">d", 1).hex()
    yield "let x = 10; function outer(a) { let y = 20; function inner(b) { return x + y + a + b; } return inner(5); } outer(3)", pack(">d", 38).hex()
    yield "function outer() { let c = 0; function inc(n) { c += n; return c; } inc(3); inc(4); return c; } outer()", pack(">d", 7).hex()
    yield "function f(a, a) { return a; } f(1, 2)", pack(">d", 2).hex()
    yield "function f(a, a) { return a; } f(1)", "undefined"
    yield "function f(a) { var a = 9; return a; } f(1)", pack(">d", 9).hex()
    yield "function f(a) { var a; return a; } f(5)", pack(">d", 5).hex()
    yield "function f() { var x = 10; return x; } var x = 1; f() + x", pack(">d", 11).hex()
    yield "function f() { return 'hel' + 'lo'; } f() + '!'", "s:" + "hello!".encode("utf-16be").hex()
    yield "function wrap(s) { return '[' + s + ']'; } wrap(wrap('ok'))", "s:" + "[[ok]]".encode("utf-16be").hex()
    yield "function f() {} typeof f", "s:" + "function".encode("utf-16be").hex()
    yield "function f() {} !f", "false"
    yield "function f() {} function g() {} (f === f) && (f !== g)", "true"
    yield "function f() {} (f == null) || (f == undefined) || (f != f)", "false"
    yield "function f(x) { return x * 2; } let h = f; h(21)", pack(">d", 42).hex()
    yield "function apply(fn, v) { return fn(v) + 1; } function sq(n) { return n * n; } apply(sq, 6)", pack(">d", 37).hex()
    yield "function f(x) { return x + 1; } f(f(f(1)))", pack(">d", 4).hex()
    yield "function f() { try { return 1; } finally { 99; } } f()", pack(">d", 1).hex()
    yield "function f() { try { return 1; } finally { return 2; } } f()", pack(">d", 2).hex()
    yield "function f() { try { throw 1; } finally { return 7; } } f()", pack(">d", 7).hex()
    yield "function f() { try { return 1; } finally { throw 'err'; } } try { f(); } catch (e) { e; }", "s:" + "err".encode("utf-16be").hex()
    yield "function boom(x) { if (x > 0) { return boom(x - 1); } throw 'deep'; } try { boom(4); } catch (e) { e; }", "s:" + "deep".encode("utf-16be").hex()
    yield "var log = ''; function inner() { try { throw 'X'; } finally { log += 'i'; } } function outer() { try { inner(); } finally { log += 'o'; } } try { outer(); } catch (e) { log += e; } log;", "s:" + "ioX".encode("utf-16be").hex()
    yield "function f() { for (let i = 0; i < 10; i += 1) { if (i === 5) { return i * 2; } } return -1; } f()", pack(">d", 10).hex()
    yield "function f(x) { switch (x) { case 1: return 'one'; case 2: return 'two'; default: return 'other'; } } f(2)", "s:" + "two".encode("utf-16be").hex()
    yield "function f() { 'use strict'; let x = 3; return x + 4; } f()", pack(">d", 7).hex()
    yield "let x = 1; function f() { var x = 2; return x; } f() * 10 + x", pack(">d", 21).hex()
    yield "1; function f() {}", pack(">d", 1).hex()
    yield "function id(x) { return x; } var log = ''; id(log += 'a') + id(log += 'b') + ':' + log", "s:" + "aab:ab".encode("utf-16be").hex()
    yield "function outer() { let x = 1; function inner() { return x; } return inner; } let g = outer(); g()", pack(">d", 1).hex()
    yield "let f = function(x) { return x + 1; }; f(41)", pack(">d", 42).hex()
    yield "var f = function(a, b) { return a * b; }; f(6, 7)", pack(">d", 42).hex()
    yield "const f = function() { return 'ok'; }; f()", "s:" + "ok".encode("utf-16be").hex()
    yield "(function(x) { return x * 2; })(21)", pack(">d", 42).hex()
    yield "(function(a, b) { return a + b; })(10, 32)", pack(">d", 42).hex()
    yield "1 + (function() { return 2 + 3; })() * 4", pack(">d", 21).hex()
    yield "!function() { return 0; }()", "true"
    yield "void function() { return 42; }()", "undefined"
    yield "typeof (function() {})", "s:" + "function".encode("utf-16be").hex()
    yield "typeof function() {}", "s:" + "function".encode("utf-16be").hex()
    yield "let f = function() { return 1; }, g = function() { return 2; }; f() + g()", pack(">d", 3).hex()
    yield "let f = function() { return 42 }\nf()", pack(">d", 42).hex()
    yield "let f = function() { }\nf()", "undefined"
    yield "let f = function() { let x }\nf()", "undefined"
    yield "let f = function() { return }\nf()", "undefined"
    yield "let f = function() { if (true) { return 9; } }; f()", pack(">d", 9).hex()
    yield "let f = function() { do { break; } while (true) }; f()", "undefined"
    yield "let a = function() {}; let b = function() {}; (a === a) && (a !== b)", "true"
    yield "let a, b; for (let i = 0; i < 2; i += 1) { let f = function() { return i; }; if (i === 0) { a = f; } else { b = f; } } a === b", "false"
    yield "let fact = function f(n) { return n <= 1 ? 1 : n * f(n - 1); }; fact(6)", pack(">d", 720).hex()
    yield "let fact = function f(n) { return n <= 1 ? 1 : n * f(n - 1); }; let g = fact; fact = 0; g(5)", pack(">d", 120).hex()
    yield "let f = 99; let g = function f() { return f === g; }; g() ? f : -1", pack(">d", 99).hex()
    yield "let g = function f(f) { return f + 1; }; g(41)", pack(">d", 42).hex()
    yield "let g = function f() { var f = 7; return f; }; g()", pack(">d", 7).hex()
    yield "let g = function f() { let f = 9; return f; }; g()", pack(">d", 9).hex()
    yield "let x = 'outer'; let g = function f() { return typeof f + ':' + x; }; g()", "s:" + "function:outer".encode("utf-16be").hex()
    yield "function makeCounter() { let n = 0; return function() { n += 1; return n; }; } let c = makeCounter(); c() * 100 + c() * 10 + c()", pack(">d", 123).hex()
    yield "function makeCounter() { let n = 0; function inc() { n += 1; return n; } return inc; } let a = makeCounter(); let b = makeCounter(); a() + a() * 10 + b() * 100", pack(">d", 121).hex()
    yield "function makeAdder(x) { return function(y) { return x + y; }; } let add5 = makeAdder(5); let add10 = makeAdder(10); add5(3) + add10(3)", pack(">d", 21).hex()
    yield "let curry = function(a) { return function(b) { return function(c) { return a * 100 + b * 10 + c; }; }; }; curry(1)(2)(3)", pack(">d", 123).hex()
    yield "let inc, dec, get; (function() { let v = 10; inc = function(d) { v += d; }; dec = function(d) { v -= d; }; get = function() { return v; }; })(); inc(5); dec(3); inc(30); get()", pack(">d", 42).hex()
    yield "let f; { let x = 10; f = function() { return x; }; } let x = 99; f() * 100 + x", pack(">d", 1099).hex()
    yield "let f0, f1, f2; for (let i = 0; i < 3; i += 1) { let y = i + 10; if (i === 0) { f0 = function() { return y; }; } else if (i === 1) { f1 = function() { return y; }; } else { f2 = function() { return y; }; } } f0() + f1() + f2()", pack(">d", 33).hex()
    yield "let f; try { throw 'caught!'; } catch (e) { f = function() { return e; }; } f()", "s:" + "caught!".encode("utf-16be").hex()
    yield "let f; try { throw 123; } catch (e) { f = function() { e += 1; return e; }; } f() + f()", pack(">d", 249).hex()
    yield "function mk(x) { try { return function() { return x; }; } finally { x += 10; } } mk(5)()", pack(">d", 15).hex()
    yield "function mk() { let s = ''; return function(v) { try { s += v; return s; } finally { s += '!'; } }; } let g = mk(); g('a') + '|' + g('b')", "s:" + "a|a!b".encode("utf-16be").hex()
    yield "function compose(f, g) { return function(x) { return f(g(x)); }; } let h = compose(function(x) { return x * 2; }, function(x) { return x + 3; }); h(10)", pack(">d", 26).hex()
    yield "function twice(f) { return function(x) { return f(f(x)); }; } twice(function(n) { return n * n; })(3)", pack(">d", 81).hex()
    yield "function greet(prefix) { return function(name) { return prefix + ', ' + name + '!'; }; } let hi = greet('Hello'); hi('World') + ' / ' + hi('Omega')", "s:" + "Hello, World! / Hello, Omega!".encode("utf-16be").hex()
    yield "let pick = function(flag) { return (flag ? function(x) { return x + 1; } : function(x) { return x - 1; })(10); }; pick(true) * 100 + pick(false)", pack(">d", 1109).hex()
    yield "function apply2(f, a, b) { return f(a, b); } apply2(function(x, y) { return x - y; }, 50, 8)", pack(">d", 42).hex()
    yield "(0, function(x) { return x + 7; })(35)", pack(">d", 42).hex()
    yield "function fib(n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); } function box(v) { return function() { return v; }; } let b = box(77); fib(10) + b()", pack(">d", 132).hex()
    yield "function wrap(x) { let f = (function(y) { return function(z) { return y + z; }; })(x * 2); return f; } wrap(10)(5)", pack(">d", 25).hex()
    yield "let fn = function(k) { switch (k) { case 1: return function() { return 'one'; }; default: return function() { return 'other'; }; } }; fn(1)() + ':' + fn(9)()", "s:" + "one:other".encode("utf-16be").hex()
    yield "let f; for (f = function(x) { return x * 3; }; false; ) {} f(14)", pack(">d", 42).hex()
    yield "let s = 0; let i = 0; while (i < 4) { let g = function(a) { return a + i; }; s += g(1); i += 1; } s", pack(">d", 10).hex()
    yield "let f = function(a, b) { 'use strict'; return a + b; }; f(20, 22)", pack(">d", 42).hex()
    yield "let f = function inner(a) { 'use strict'; return a > 0 ? inner(a - 1) + a : 0; }; f(5)", pack(">d", 15).hex()
    yield "let g = function f() { f = 1; }; g()", ["unsupported", 23]
    yield "let g = function f() { return 1; }; f()", ["unsupported", 36]
    yield "let f = function() {}; f", ["unsupported", 0]
    yield "let f = function* () {};", "undefined"
    yield "new function() {}", ["unsupported", 4]
    yield "let f = function eval() { 'use strict'; };", ["invalid", 38]
    yield "let f = function(a, a) { 'use strict'; };", ["invalid", 37]
    yield "let x = 1; x()", ["unsupported", 12]
    yield "{ function f() {} }", ["unsupported", 11]
    yield "function f() {} f", ["unsupported", 0]
    yield "function f() { return f(); } f()", ["limit", 0]
    yield "return 1;", ["invalid", 0]
    yield "function f(a, a) { 'use strict'; }", ["invalid", 31]
    yield "function f(a) { let a = 1; }", ["invalid", 20]
    yield "{ function f() {} var f; }", ["invalid", 22]
    for source, value in [
        ("throw undefined", "undefined"), ("throw null", "null"),
        ("throw false", "false"), ("throw /**/ true", "true"),
        ("1; throw 2;", pack(">d", 2).hex()), ("throw -0", pack(">d", -0.0).hex()),
        ("throw NaN", "NaN"), ("throw ''", "s:"),
        ("'old'; {throw 'a' + '\\ud800';} 'new'", "s:0061d800"),
        ("throw (0, 'x'); missing", "s:0078"), ("throw 1, false", "false"),
        ("1\nthrow true ? 3 : missing\n4", pack(">d", 3).hex()),
        ("throw 6\n/ 2", pack(">d", 3).hex()), ("throw 1; throw 2;", pack(">d", 1).hex()),
    ]:
        yield source, ["throw", value]
    yield "throw\n2", ["invalid", 6]
    yield "throw /*\n*/ 3", ["invalid", 12]
    yield "throw 0; -2 ** 3", ["invalid", 12]
    yield "throw missing; 3", ["unsupported", 6]
    yield "throw 1; var x", ["throw", pack(">d", 1).hex()]
    yield "throw " + "!" * 129 + "0", ["limit", 0]
    yield "1; /x/;", ["unsupported", 0]
    yield "1; -2 ** 3", ["invalid", 6]
    yield "missing; -2 ** 3", ["invalid", 12]
    yield "1; " + "!" * 129 + "0", ["limit", 0]
    yield "1; 2;", pack(">d", 2).hex()
    # ES6 Arrow functions: concise & block bodies, currying, closures, IIFEs, ASI, early errors
    for source, number in [
        ("let f = x => x + 1; f(41)", 42),
        ("let f = () => 42; f()", 42),
        ("let f = (a, b,) => a * b; f(6, 7)", 42),
        ("let f = (a, b) => { let c = a + b; return c * 2; }; f(3, 4)", 14),
        ("let add = a => b => a + b; add(2)(3)", 5),
        ("let add3 = a => b => c => a + b + c; add3(10)(20)(12)", 42),
        ("(x => x * 2)(21)", 42),
        ("((a, b) => a - b)(50, 8)", 42),
        ("(() => 99)()", 99),
        ("(a => b => a + b)(10)(20)", 30),
        ("let make = n => () => (n = n + 1); let c = make(0); c() + c() * 10 + c() * 100", 321),
        ("let f; { let x = 7; f = () => x; } let x = 99; f()", 7),
        ("let f; try { throw 123; } catch (e) { f = () => e; } f()", 123),
        ("let compose = (f, g) => x => f(g(x)); compose(x => x + 1, x => x * 2)(5)", 11),
        ("let c = true; let f = c ? x => x + 1 : y => y - 1; f(10)", 11),
        ("let r = true ? x => x > 0 ? x : 0 : y => y; r(-5) + r(8)", 8),
        ("let f = x => x + 1, g = y => y * 2; f(3) + g(4)", 12),
        ("let f = x => (y => x + y)(10); f(5)", 15),
        ("let f = a => b => a + b\nlet g = f(10)\ng(5)", 15),
        ("let f = () => {}\n+ 1", 1),
        ("let f = x => x + 1\n+ 2; f(3)", 6),
        ("let f = x => { var x = 99; return x; }; f(1)", 99),
        ("let fact = n => n <= 1 ? 1 : n * fact(n - 1); fact(6)", 720),
    ]:
        yield source, pack(">d", number).hex()
    yield "let f = () => {}; f()", "undefined"
    yield "typeof (x => x)", "s:" + "function".encode("utf-16be").hex()
    yield "(x => x) === (x => x)", "false"
    yield "let f = x => x; f === f", "true"
    yield "(a, a) => a", ["invalid", 4]
    yield "x\n=> 1", ["invalid", 2]
    yield "() => {} + 1", ["invalid", 9]
    yield "1 + x => x", ["invalid", 4]
    yield "(...a) => a", ["unsupported", 0]
    yield "(a = 1) => a", ["unsupported", 0]
    # Arrays, computed indexing, .length, mutation, reference semantics, and bounded heap limits
    for source, number in [
        ("[].length", 0),
        ("[10, 20, 30].length", 3),
        ("[10, 20,].length", 2),
        ("[,].length", 1),
        ("[,,].length", 2),
        ("[1,,3].length", 3),
        ("[1, , 3,].length", 3),
        ("[[1, 2], [3, 4]][1][0]", 3),
        ("[[[42]]][0][0][0]", 42),
        ("let a = [10, 20, 30]; a[0] + a[1] + a[2]", 60),
        ("let a = [10, 20, 30]; a[-0]", 10),
        ("let a = [10, 20, 30]; a['0'] + a['2']", 40),
        ("let a = [10, 20, 30]; a['length']", 3),
        ("let a = [10, 20, 30]; a[1, 2]", 30),
        ("let a = [10, 20, 30]; a.\\u006cength", 3),
        ("let a = [1, 2, 3]; a[1] = 20; a[0] + a[1] + a[2]", 24),
        ("let a = []; a[0] = 5; a[3] = 9; a.length * 100 + a[0] * 10 + a[3]", 459),
        ("let a = [10, 20]; a[0] += 5; a[1] -= 3; a[0] + a[1]", 32),
        ("let a = [0, 5]; a[0] ||= 7; a[1] ||= 9; a[0] * 10 + a[1]", 75),
        ("let a = [0, 5]; a[0] &&= 7; a[1] &&= 9; a[0] * 10 + a[1]", 9),
        ("let a = [null, 0, undefined]; a[0] ??= 1; a[1] ??= 2; a[2] ??= 3; a[0] * 100 + a[1] * 10 + a[2]", 103),
        ("let a = [1, 2, 3]; let i = 0; a[i] = (i = 2, 99); a[0] * 10 + a[2]", 993),
        ("let a = [1, 2, 3]; let s = (a[0] = a[1] = 7); s + a[0] + a[1]", 21),
        ("let a = [1, 2, 3, 4]; a.length = 2; a.length", 2),
        ("let a = [1, 2]; a.length = '5'; a.length", 5),
        ("let a = [1, 2, 3]; a.length -= 1; a.length", 2),
        ("let a = [1, 2]; a['length'] = 0; a.length", 0),
        ("let a = [1, 2]; let b = a; b[0] = 99; a[0]", 99),
        ("if ([]) { 1 } else { 2 }", 1),
        ("let a = [1, 2]; switch (a) { case [1, 2]: 1; break; case a: 2; break; default: 3; }", 2),
        ("function push(arr, v) { arr[arr.length] = v; } let a = []; push(a, 10); push(a, 20); push(a, 30); a.length * 100 + a[0] + a[1] + a[2]", 360),
        ("let fns = [x => x + 1, x => x * 2, x => x - 3]; fns[2](fns[1](fns[0](5)))", 9),
        ("function fib(n) { let a = [0, 1]; for (let i = 2; i <= n; i = i + 1) { a[i] = a[i - 1] + a[i - 2]; } return a[n]; } fib(10)", 55),
        ("let a = [1, 2]; function f(x) { return x * 10; } let b = [f(a[0]), f(a[1])]; b[0] + b[1]", 30),
        ("try { throw [42]; } catch (e) { e[0] }", 42),
        ("let s = 'abcdef'; s.length", 6),
    ]:
        yield source, pack(">d", number).hex()
    for source in [
        "[1,,3][1]",
        "let a = [10, 20, 30]; a[3]",
        "let a = [10, 20, 30]; a[1000]",
        "let a = []; a[3] = 9; a[1]",
        "let a = [1, 2, 3, 4]; a.length = 2; a[2]",
        "let a = [1, 2, 3, 4]; a.length = 2; a.length = 4; a[2]",
        "let s = 'abc'; s[9]",
    ]:
        yield source, "undefined"
    for source, flag in [
        ("let a = [1, 2]; let b = [1, 2]; a === a && a !== b", "true"),
        ("[] == null || [] == undefined", "false"),
        ("[] != null && [] != undefined", "true"),
        ("let a = [1, 2]; (a.length = '5') === '5'", "true"),
    ]:
        yield source, flag
    for source, text in [
        ("typeof []", "object"),
        ("let a = ['hello', 'world']; a[0] += '!'; a[0] + ' ' + a[1]", "hello! world"),
        ("let s = 'abcdef'; s[0] + s[3] + s[5]", "adf"),
        ("let s = 'abc'; s['1']", "b"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("let a = [1]; a.push", 15),
        ("let a = [1]; a[-1]", 14),
        ("let a = [1]; a['01']", 14),
        ("let a = [1]; a.length = -1", 22),
        ("let a = [1]; a.length = 1.5", 22),
        ("[...a]", 4),
        ("[a] = [1]", 1),
        ("[]", 0),
        ("throw []", 6),
    ]:
        yield source, ["unsupported", offset]
    yield "[a] += 1", ["invalid", 4]
    yield "let a = []; a[256] = 1; 0", ["limit", 0]
    yield "for (let i = 0; i < 65; i = i + 1) { []; } 0", ["limit", 0]
    # Plain object literals, own properties, shorthand/computed keys, in, delete, and limits
    for source, number in [
        ("let o = { a: 1, b: 2 }; o.a + o.b", 3),
        ("let o = { a: 1, b: 2, }; o.a + o.b", 3),
        ("let o = { 'x': 10, \"y\": 20, 0: 30, 0xff: 40 }; o.x + o['y'] + o[0] + o['255']", 100),
        ("let o = { if: 5, true: 6, null: 7 }; o.if + o.true + o.null", 18),
        ("let a = 10, b = 20; let o = { a, b }; o.a + o.b", 30),
        ("let k = 'dyn'; let o = { [k]: 42, [1 + 1]: 8 }; o.dyn + o[2]", 50),
        ("let o = { a: 1, a: 99 }; o.a", 99),
        ("let o = { a: { b: { c: 7 } } }; o.a.b.c", 7),
        ("({ a: 11 }).a", 11),
        ("let o = { a: 1 }; o.\\u0061", 1),
        ("function make(x, y) { return { x, y }; } let p = make(3, 4); p.x * p.x + p.y * p.y", 25),
        ("let o = { f: x => x + 1, g: (a, b) => { return a * b; } }; o.f(o.g(3, 4))", 13),
        ("let f = x => ({ val: x * 2 }); f(21).val", 42),
        ("let n = 0; function bump(k) { n += 1; return k; } let o = { [bump('a')]: n, [bump('b')]: n }; o.a * 10 + o.b", 12),
        ("let o = { a: 1 }; o.a = 5; o.b = 6; o.a + o.b", 11),
        ("let o = { a: 10 }; o.a += 5; o['a'] -= 3; o.a", 12),
        ("let o = { a: 0, b: 5 }; o.a ||= 7; o.b ||= 9; o.a * 10 + o.b", 75),
        ("let o = { a: 0, b: 5 }; o.a &&= 7; o.b &&= 9; o.a * 10 + o.b", 9),
        ("let o = { a: null, b: 0 }; o.a ??= 1; o.b ??= 2; o.c ??= 3; o.a * 100 + o.b * 10 + o.c", 103),
        ("let o = { a: 1 }; let p = o; p.a = 88; o.a", 88),
        ("if ({}) { 1 } else { 2 }", 1),
        ("let o = {}; switch (o) { case {}: 1; break; case o: 2; break; default: 3; }", 2),
        ("try { throw { code: 404 }; } catch (e) { e.code }", 404),
        ("let o = { a: 1 }; let k = 'a'; o[k] = (k = 'b', 99); o.a * 10 + (o.b ?? 0)", 990),
        ("let o = { toString: 42 }; o.toString", 42),
    ]:
        yield source, pack(">d", number).hex()
    yield "let o = {}; o.missing", "undefined"
    for source, flag in [
        ("let o = {}; let p = {}; o === o && o !== p", "true"),
        ("({}) == null || ({}) == undefined", "false"),
        ("let o = { a: undefined }; 'a' in o", "true"),
        ("let o = { a: 1 }; 'b' in o", "false"),
        ("let o = { a: 1 }; delete o.a && !('a' in o) && o.a === undefined", "true"),
        ("let o = { a: 1 }; delete o.missing", "true"),
        ("let o = { a: 1 }; delete o['a']; o.a = 7; 'a' in o && o.a === 7", "true"),
        ("0 in [undefined]", "true"),
        ("0 in [,]", "false"),
        ("'length' in []", "true"),
        ("let a = [10, 20, 30]; delete a[1] && !(1 in a) && a[1] === undefined && a.length === 3", "true"),
        ("delete (1 + 2)", "true"),
        ("delete 42", "true"),
    ]:
        yield source, flag
    for source, text in [
        ("typeof ({})", "object"),
        ("let o = { s: 'hi' }; o.s += ' there'; o.s", "hi there"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("({ __proto__: null, __proto__: null })", 29),
        ("({ '__proto__': null, \"__proto__\": null })", 33),
        ("({ if })", 6),
        ("({ 'a' })", 7),
        ("({ a: })", 6),
        ("({ a }) = {}", 8),
        ("({ a } += 1)", 7),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("let o = {}; o.valueOf", 14),
        ("let o = {}; 'valueOf' in o", 22),
        ("let o = {}; o.__proto__", 14),
        ("let o = { __proto__: null }; 0", 10),
        ("let o = { ...a }; 0", 13),
        ("({ a } = {})", 3),
        ("let a = [1]; delete a.length", 13),
        ("let x = 1; delete x", 11),
        ("({})", 0),
    ]:
        yield source, ["unsupported", offset]
    yield "for (let i = 0; i < 129; i = i + 1) { ({}); } 0", ["limit", 0]
    # this binding, method calls, lexical arrow this, Array.prototype, and String.prototype built-ins.
    for source, number in [
        ("let o = { x: 10, get: function() { return this.x; } }; o.get()", 10),
        ("let o = { n: 1, inc: function(k) { this.n += k; return this.n; } }; o.inc(4) + o.inc(5)", 15),
        ("let o = { n: 0, inc: function() { this.n += 1; return this; } }; o.inc().inc().inc().n", 3),
        ("function f() { return this.v; } let a = { v: 1, f: f }; let b = { v: 2, f: f }; a.f() * 10 + b.f()", 12),
        ("let k = 'go'; let o = { x: 7, go: function(y) { return this.x + y; } }; o[k](5)", 12),
        ("let a = [function() { return this.length; }, 2, 3]; a[0]()", 3),
        ("let o = { x: 9, m: function() { return this.x; } }; (o.m)()", 9),
        ("let a = { x: 1, b: { x: 2, m: function() { return this.x; } } }; a.b.m()", 2),
        ("let o = { x: 42, f: function() { let g = () => this.x; return g(); } }; o.f()", 42),
        ("let o = { x: 5, f: function() { let g = (k) => { return this.x * k; }; return g(6); } }; o.f()", 30),
        ("let o1 = { x: 11, make: function() { return () => this.x; } }; let o2 = { x: 99, fn: o1.make() }; o2.fn()", 11),
        ("let o = { x: 3, f: function() { return () => () => this.x + 1; } }; o.f()()()", 4),
        ("'use strict'; let o = { n: 3, f: function self(k) { return k === 0 ? 0 : (this === undefined ? 10 : this.n) + self(k - 1); } }; o.f(2)", 13),
        ("let a = [1, 2]; a.push(3, 4) * 100 + a[3]", 404),
        ("let a = [1, 2]; a.push()", 2),
        ("let a = [10, 20, 30]; a.shift() * 100 + a[0] + a.length", 1022),
        ("let a = [1, 2]; a.unshift()", 2),
        ("[10, 20, 30].at(-1) + [10, 20, 30].at(1.9)", 50),
        ("[1, 2, 3, 2].indexOf(2) * 10 + [1, 2, 3, 2].indexOf(2, 2)", 13),
        ("[1, 2, 3, 2].indexOf(2, -2)", 3),
        ("[1, 2, 3].indexOf(9)", -1),
        ("[NaN, 1].indexOf(NaN)", -1),
        ("[ , 1].indexOf(undefined)", -1),
        ("[undefined, 1].indexOf(undefined)", 0),
        ("['a', 'b'].indexOf('b')", 1),
        ("[1, 2, 3].slice(2, 1).length", 0),
        ("[1, 2].concat([3, 4], 5, [[6]]).length", 6),
        ("'A'.charCodeAt(0)", 65),
        ("'ababa'.indexOf('ba') * 10 + 'ababa'.indexOf('ba', 2)", 13),
        ("'abc'.indexOf('a', -5)", 0),
        ("'12345'.indexOf(34)", 2),
        ("'undefined!'.indexOf()", 0),
        ("'abc'.indexOf('', 99)", 3),
        ("'ababa'.lastIndexOf('ba') * 10 + 'ababa'.lastIndexOf('ba', 2)", 31),
        ("'aba'.lastIndexOf('a', NaN)", 2),
        ("'aba'.lastIndexOf('a', -5)", 0),
        ("'a,b,c'.split(',', 0).length", 0),
        ("'a,b,c'.split(',', -1).length", 3),
        ("''.split('').length", 0),
        ("''.split(',').length", 1),
        ("'hello'.split().length", 1),
    ]:
        yield source, pack(">d", number).hex()
    for source, special in [
        ("[].pop()", "undefined"),
        ("[].shift()", "undefined"),
        ("[10, 20].at(-3)", "undefined"),
        ("[10, 20].at(2)", "undefined"),
        ("'hello'.at(5)", "undefined"),
        ("'hello'.at(-6)", "undefined"),
        ("'A'.charCodeAt(5)", "NaN"),
        ("'A'.charCodeAt(-1)", "NaN"),
    ]:
        yield source, special
    for source, flag in [
        ("'use strict'; function f() { return this === undefined; } f()", "true"),
        ("'use strict'; let o = { m: function() { return this === undefined; } }; let fn = o.m; fn()", "true"),
        ("'use strict'; let o = { m: function() { return this === undefined; } }; (0, o.m)()", "true"),
        ("'use strict'; let o = { m: function() { return this === undefined; } }; (true ? o.m : o.m)()", "true"),
        ("'use strict'; function f() { return (() => this === undefined)(); } f()", "true"),
        ("let o = { x: 1, rm: function() { delete this.x; return 'x' in this; } }; o.rm()", "false"),
        ("[NaN, 1].includes(NaN)", "true"),
        ("[ , 1].includes(undefined)", "true"),
        ("[1, 2, 3].includes(2, -1)", "false"),
        ("[1, 2, 3].includes(2, -2)", "true"),
        ("'hello world'.includes('world') && !'hello world'.includes('world', 7)", "true"),
        ("'hello'.startsWith('ell', 1) && !'hello'.startsWith('ell', 2)", "true"),
        ("'hello'.endsWith('ell', 4) && 'hello'.endsWith('lo')", "true"),
    ]:
        yield source, flag
    for source, text in [
        ("function f() { 'use strict'; return typeof this; } f()", "undefined"),
        ("let o = { s: 'hi', m: function() { return this.s + '!'; } }; o.m()", "hi!"),
        ("let a = ['x', 'y']; a.pop() + ':' + a.length", "y:1"),
        ("let a = [1, , 3]; a.shift(); (0 in a) + ':' + (1 in a) + ':' + a[1]", "false:true:3"),
        ("let a = [3, 4]; let n = a.unshift(1, 2); n + ':' + a.join(',')", "4:1,2,3,4"),
        ("['a', 'b', 'c'].at(-2)", "b"),
        ("[1, 2, 3, 4].slice(1, 3).join('-')", "2-3"),
        ("[1, 2, 3, 4].slice(-2).join('-')", "3-4"),
        ("let a = [1, , 3]; let b = a.slice(); (1 in b) + ':' + b.length + ':' + b[2]", "false:3:3"),
        ("let a = [1, 2, 3]; let r = a.reverse(); (r === a) + ':' + a.join(',')", "true:3,2,1"),
        ("let a = [1, , 3, 4]; a.reverse(); (2 in a) + ':' + a.join(',')", "false:4,3,,1"),
        ("[1].concat([2, 3], 4).join(':')", "1:2:3:4"),
        ("let a = [1, , 3].concat([4, , 6]); (1 in a) + ':' + (4 in a) + ':' + a.length", "false:false:6"),
        ("[1, undefined, null, , 'x', true].join('|')", "1||||x|true"),
        ("[1, 2, 3].join()", "1,2,3"),
        ("[1, 2, 3].join('')", "123"),
        ("[].join('-')", ""),
        ("[1, 2].concat([3, 4]).slice(1).reverse().join('-')", "4-3-2"),
        ("let a = [1]; a['push'](2, 3); a['join'](':')", "1:2:3"),
        ("'hello'.charAt(1) + 'hello'.charAt(9) + 'hello'.charAt(-1)", "e"),
        ("'hello'.at(-1) + 'hello'.at(0)", "oh"),
        ("'abcdef'.slice(1, 4) + ':' + 'abcdef'.slice(-3, -1)", "bcd:de"),
        ("'abcdef'.slice(4, 1)", ""),
        ("'abcdef'.substring(4, 1) + ':' + 'abcdef'.substring(-5, 2)", "bcd:ab"),
        ("'a'.concat(1, true, null, undefined)", "a1truenullundefined"),
        ("'ab'.repeat(3) + ':' + 'ab'.repeat(0) + ':' + 'x'.repeat(2.9)", "ababab::xx"),
        ("'  \\t\\n hi \\u00A0\\uFEFF '.trim()", "hi"),
        ("'  hi  '.trimStart() + '|' + '  hi  '.trimEnd()", "hi  |  hi"),
        ("'  hi  '.trimLeft() + '|' + '  hi  '.trimRight()", "hi  |  hi"),
        ("'   \\r\\n\\t  '.trim()", ""),
        ("'HeLLo 123!'.toLowerCase() + '|' + 'HeLLo 123!'.toUpperCase()", "hello 123!|HELLO 123!"),
        ("'7'.padStart(4, '0') + '|' + 'hi'.padEnd(5, 'ab') + '|' + 'x'.padStart(3)", "0007|hiaba|  x"),
        ("'hello'.padStart(2, '0') + '|' + 'hello'.padEnd(10, '')", "hello|hello"),
        ("'a,b,c'.split(',').join('-')", "a-b-c"),
        ("'a,b,c'.split(',', 2).join('-')", "a-b"),
        ("'abc'.split('').join(':')", "a:b:c"),
        ("',a,'.split(',').join('|')", "|a|"),
        ("'  Hello, World!  '.trim().toLowerCase().slice(0, 5).repeat(2)", "hellohello"),
        ("'a,b,c'.split(',').reverse().join('-')", "c-b-a"),
        ("'abc'['toUpperCase']()", "ABC"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "this = 1", ["invalid", 5]
    for source, offset in [
        ("this", 0),
        ("'use strict'; this", 14),
        ("function f() { return this; } f()", 22),
        ("let o = { m: function() { return this; } }; (0, o.m)()", 33),
        ("[1, 2].sort()", 7),
        ("let p = [1].push", 12),
        ("[{a:1}].join()", 8),
        ("'ab'.repeat(-1)", 11),
        ("'ab'.repeat(Infinity)", 11),
        ("'\\u00E9'.toUpperCase()", 9),
        ("'\\u00C9'.toLowerCase()", 9),
        ("'hi'.normalize()", 5),
        ("let s = 'hi'.slice", 13),
        ("'a'.concat({})", 10),
    ]:
        yield source, ["unsupported", offset]
    yield "'ab'.repeat(5000)", ["limit", 0]
    # Prefix/postfix ++ and --, ** / **=, and Math/Number/Array/Object/String/Boolean/global built-ins.
    for source, number in [
        ("var x = 5; x++", 5),
        ("var x = 5; x++; x", 6),
        ("var x = 5; ++x", 6),
        ("var x = 5; x--", 5),
        ("var x = 5; --x", 4),
        ("let x = 0; let a = x++; let b = ++x; a * 10 + b", 2),
        ("let x = 10; (x)++; ++(x); x", 12),
        ("var s = '5'; var r = s++; r * 10 + s", 56),
        ("var b = true; var r = b++; r * 10 + b", 12),
        ("var n = null; ++n", 1),
        ("var x = 2; ++x ** 2", 9),
        ("var x = 2; x++ ** 2", 4),
        ("var x = 3; -x++", -3),
        ("var x = 1, y = 2; x\n++y; x * 10 + y", 13),
        ("var x = 1, y = 2; x\n--y; x * 10 + y", 11),
        ("var y = 4; ++\ny", 5),
        ("let sum = 0; for (let i = 0; i < 10; i++) { sum += i; } sum", 45),
        ("let sum = 0; for (let i = 5; i > 0; --i) { sum += i; } sum", 15),
        ("let o = { n: 3 }; let r = o.n++; r * 10 + o.n", 34),
        ("let o = { n: 3 }; let r = ++o.n; r * 10 + o.n", 44),
        ("let o = { n: 3 }; let r = o['n']--; r * 10 + o.n", 32),
        ("let a = [10, 20, 30]; let i = 1; let r = a[i++]++; r * 100 + a[1] * 10 + i", 2212),
        ("let calls = 0; function idx() { calls++; return 1; } let a = [1, 5]; a[idx()]++; calls * 100 + a[1]", 106),
        ("let a = [1, 2, 3]; let old = a.length--; old * 10 + a.length", 32),
        ("let a = [1, 2]; let n = ++a.length; n * 10 + a.length", 33),
        ("2 ** 10", 1024),
        ("2 ** 3 ** 2", 512),
        ("(-2) ** 3", -8),
        ("(-2) ** 2", 4),
        ("2 ** -3", 0.125),
        ("2 ** -1074", 5e-324),
        ("NaN ** 0", 1),
        ("(-0) ** 3", -0.0),
        ("(-0) ** 2", 0.0),
        ("(-0) ** -3", float("-inf")),
        ("(-0) ** -2", float("inf")),
        ("(-Infinity) ** -3", -0.0),
        ("0.5 ** -Infinity", float("inf")),
        ("9 ** 0.5", 3),
        ("4 ** -0.5", 0.5),
        ("let a = [2, 3]; a[1] **= 2; a[1]", 9),
        ("let o = { p: 5 }; o.p **= 2; o.p", 25),
        ("Math.abs(-42.5)", 42.5),
        ("Math.abs(-0)", 0.0),
        ("Math.floor(3.9)", 3),
        ("Math.floor(-3.1)", -4),
        ("Math.floor(-0)", -0.0),
        ("Math.ceil(-0.1)", -0.0),
        ("Math.trunc(-3.9)", -3),
        ("Math.trunc(-0.5)", -0.0),
        ("Math.round(2.5)", 3),
        ("Math.round(-1.5)", -1),
        ("Math.round(-0.5)", -0.0),
        ("Math.round(0.49999999999999994)", 0.0),
        ("Math.sign(-5)", -1),
        ("Math.sign(-0)", -0.0),
        ("Math.sqrt(144)", 12),
        ("Math.sqrt(-0)", -0.0),
        ("Math.min()", float("inf")),
        ("Math.max()", float("-inf")),
        ("Math.min(3, -1, 7, 2)", -1),
        ("Math.max(3, -1, 7, 2)", 7),
        ("Math.min(0, -0)", -0.0),
        ("Math.max(-0, 0)", 0.0),
        ("Math.pow(2, 16)", 65536),
        ("Math.imul(0xffffffff, 5)", -5),
        ("Math.clz32(0)", 32),
        ("Math.clz32(1000)", 22),
        ("let f = Math.max; f(4, 9, 2)", 9),
        ("Math['floor'](7.8)", 7),
        ("Number()", 0.0),
        ("Number('42.5')", 42.5),
        ("Number.MAX_SAFE_INTEGER", 9007199254740991),
        ("Number.MIN_SAFE_INTEGER", -9007199254740991),
        ("Array.of(3).length", 1),
        ("Object.keys(42).length", 0),
        ("let Math = 99; Math", 99),
        ("function f(Number) { return Number + 1; } f(41)", 42),
        ("var o = { fn: Math.abs }; o.fn(-7)", 7),
    ]:
        yield source, pack(">d", number).hex()
    for source in (
        "var u; u++",
        "1 ** Infinity",
        "(-4) ** 0.5",
        "Math.min(1, NaN, 2)",
        "Number(undefined)",
    ):
        yield source, "NaN"
    for source, truth in [
        ("var z = -0; var r = z++; Object.is(r, -0)", "true"),
        ("let o = {}; let r = o.missing++; Number.isNaN(r) && Number.isNaN(o.missing)", "true"),
        ("'PI' in Math", "true"),
        ("Number.isNaN(NaN)", "true"),
        ("Number.isNaN('NaN')", "false"),
        ("Number.isFinite(42)", "true"),
        ("Number.isFinite('42')", "false"),
        ("Number.isInteger(5.0)", "true"),
        ("Number.isInteger(5.1)", "false"),
        ("Number.isSafeInteger(9007199254740991)", "true"),
        ("Number.isSafeInteger(9007199254740992)", "false"),
        ("isNaN('abc')", "true"),
        ("isNaN('42')", "false"),
        ("isFinite('42')", "true"),
        ("isFinite(undefined)", "false"),
        ("Boolean()", "false"),
        ("Boolean({})", "true"),
        ("Array.isArray([])", "true"),
        ("Array.isArray({})", "false"),
        ("Object.is(NaN, NaN)", "true"),
        ("Object.is(0, -0)", "false"),
        ("let o = { a: 1 }; Object.hasOwn(o, 'a')", "true"),
        ("let o = { a: 1 }; Object.hasOwn(o, 'toString')", "false"),
        ("Object.hasOwn([10, , 30], 1)", "false"),
        ("Object.hasOwn([10, , 30], 'length')", "true"),
        ("Math === Math && Math.max === Math.max && Math !== Object", "true"),
    ]:
        yield source, truth
    for source, text in [
        ("String()", ""),
        ("String(123)", "123"),
        ("String(null)", "null"),
        ("String.fromCharCode(65, 66, 67)", "ABC"),
        ("String.fromCharCode(0x10041)", "A"),
        ("Array.of(10, 20, 30).join('-')", "10-20-30"),
        ("Object.keys({ b: 1, a: 2, 2: 3, 0: 4, 10: 5 }).join(',')", "0,2,10,b,a"),
        ("Object.values({ b: 1, a: 2, 2: 3, 0: 4, 10: 5 }).join(',')", "4,3,5,1,2"),
        ("let e = Object.entries({ b: 1, 0: 9 }); e[0].join(':') + ';' + e[1].join(':')", "0:9;b:1"),
        ("Object.keys([10, , 30]).join(',')", "0,2"),
        ("Object.values([10, , 30]).join(',')", "10,30"),
        ("let t = { a: 1, b: 2 }; let r = Object.assign(t, { b: 20, c: 30 }, null, undefined, { d: 40 }); (r === t) + ':' + Object.keys(t).join(',') + ':' + Object.values(t).join(',')", "true:a,b,c,d:1,20,30,40"),
        ("typeof Math + ',' + typeof Number + ',' + typeof Math.max + ',' + typeof isNaN", "object,function,function,function"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("1++", 1),
        ("++1", 3),
        ("var x = 1; ++(x + 1)", 20),
        ("var x = 1; (x + 1)++", 18),
        ("var x = 1; ++++x", 13),
        ("var x = 1; ++x++", 14),
        ("var x = 1; x++ = 2", 15),
        ("var x = 1; ++x = 2", 15),
        ("var x = 1; - ++x ** 2", 17),
        ("'use strict'; ++eval", 20),
        ("'use strict'; eval++", 18),
        ("var x = 1; ++ -x", 14),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("const x = 1; x++", 13),
        ("2 ** 0.3", 2),
        ("Math.pow(2, 0.3)", 8),
        ("Object.keys(null)", 11),
        ("Object.hasOwn(null, 'a')", 13),
        ("Object.assign(null, {})", 13),
        ("Math.PI = 3", 8),
        ("Math()", 4),
        ("{ let x = Math; let Math = 1; }", 10),
    ]:
        yield source, ["unsupported", offset]
    # Higher-order Array callback methods, Array.from, and ES2019-ES2023 utilities
    for source, number in [
        ("const ctx = { mul: 3, out: 0 }; [2, 4, 6].forEach(function(v) { this.out += v * this.mul; }, ctx); ctx.out", 36),
        ("const o = { k: 5, run: function() { let s = 0; [1, 2, 3].forEach((v) => { s += v + this.k; }, { k: 99 }); return s; } }; o.run()", 21),
        ("[1, 2, 3, 4, 5].reduce((acc, v) => acc + v)", 15),
        ("[1, 2, 3, 4].reduce((acc, v) => acc + v, 100)", 110),
        ("[, 10, , 20, ].reduceRight((a, b) => a - b)", 10),
        ("[].reduceRight((a, b) => a + b, 77)", 77),
        ("[10, 20, 30].findIndex(x => x >= 20)", 1),
        ("[10, 20, 30].findIndex(x => x > 50)", -1),
        ("[1, 2, NaN, 4].findIndex(Number.isNaN)", 2),
        ("[1, , 3].findIndex(v => v === undefined)", 1),
        ("[1, , 3, , 5].findLastIndex(v => v === undefined)", 3),
        ("['a', 'b', 'a', 'c'].findLastIndex(s => s === 'a')", 2),
        ("['a', 'b'].findLastIndex(s => s === 'z')", -1),
        ("[1, 2, 3, 4, 5, 6].map(x => x * 3).filter(x => x > 6).reduce((a, b) => a + b, 0)", 54),
        ("Array.from(42).length", 0),
        ("Array.from({ length: -3 }).length", 0),
        ("[1, [2, 3]].flat(0).length", 2),
        ("[1, 2, 3, 2, 1].lastIndexOf(2)", 3),
        ("[1, 2, 3, 2, 1].lastIndexOf(2, 2)", 1),
        ("[1, 2, 3, 2, 1].lastIndexOf(2, -3)", 1),
        ("[10, 20, 30].lastIndexOf(10, -3)", 0),
        ("[10, 20, 30].lastIndexOf(10, -4)", -1),
        ("[NaN, 1].lastIndexOf(NaN)", -1),
        ("[1, , 3].lastIndexOf(undefined)", -1),
    ]:
        yield source, pack(">d", number).hex()
    for source, truth in [
        ("let s = 0; const r = [1, 2, 3, 4].forEach((v, i) => { s += v * (i + 1); }); r === undefined && s === 30", "true"),
        ("[1, 3, 5].some(x => x % 2 === 0)", "false"),
        ("[].some(x => true)", "false"),
        ("[2, 4, 6].every(x => x % 2 === 0)", "true"),
        ("[].every(x => false)", "true"),
        ("[1, 2, 3].find(x => x > 10) === undefined", "true"),
        ("[1, 2, 3].findLast(x => x > 9) === undefined", "true"),
    ]:
        yield source, truth
    for source, text in [
        ("let c = 0; let idxs = []; [10, , 30, , 50].forEach((v, i) => { c += v; idxs.push(i); }); c + ':' + idxs.join(',')", "90:0,2,4"),
        ("[1, 2, 3, 4].map(x => x * x).join(',')", "1,4,9,16"),
        ("[10, 20, 30].map((v, i, a) => v + i + a.length).join(',')", "13,24,35"),
        ("['a', 'b', 'c'].map((s, i) => s + i).join('-')", "a0-b1-c2"),
        ("const a = [1, , 3]; const b = a.map(x => x * 2); b.length + ':' + (1 in b) + ':' + b[0] + ':' + b[2]", "3:false:2:6"),
        ("[1, true, null, undefined].map(String).join('|')", "1|true|null|undefined"),
        ("[-3, 0, -7, 5].map(Math.abs).join(',')", "3,0,7,5"),
        ("const t = { add: 100 }; [1, 2, 3].map(function(v) { return v + this.add; }, t).join(',')", "101,102,103"),
        ("[1, 2, 3].flatMap(x => [x, x * 10]).join(',')", "1,10,2,20,3,30"),
        ("[1, 2, 3].flatMap(x => x === 2 ? [] : (x === 3 ? 99 : [x, x + 1])).join(',')", "1,2,99"),
        ("[1, , 3].flatMap(x => [x, x]).join(',')", "1,1,3,3"),
        ("[1, 2, 3, 4, 5, 6].filter(x => x % 2 === 0).join(',')", "2,4,6"),
        ("[0, 1, '', 'ok', null, undefined, false, true, NaN].filter(Boolean).join('|')", "1|ok|true"),
        ("let calls = 0; const out = [1, , 3, , 5].filter(x => { calls++; return x > 1; }); calls + ':' + out.join(',')", "3:3,5"),
        ("[1, 2].reduce((acc, v) => (acc === undefined ? 'U' : acc) + '-' + v, undefined)", "U-1-2"),
        ("let calls = 0; const r = [42].reduce((a, b) => { calls++; return a + b; }); r + ':' + calls", "42:0"),
        ("[].reduce((a, b) => a + b, 'empty')", "empty"),
        ("let calls = 0; const r = [, , 7, , 3].reduce((a, b) => { calls++; return a * b; }); r + ':' + calls", "21:1"),
        ("['a', 'b', 'c'].reduceRight((acc, s) => acc + s)", "cba"),
        ("[1, 2, 3].reduceRight((acc, v, i) => acc + ':' + i + '=' + v, 'start')", "start:2=3:1=2:0=1"),
        ("let n = 0; const ok = [1, 3, 4, 5].some(x => { n++; return x % 2 === 0; }); ok + ':' + n", "true:3"),
        ("let n = 0; const ok = [2, 4, 5, 6].every(x => { n++; return x % 2 === 0; }); ok + ':' + n", "false:3"),
        ("let n = 0; const r = [1, 4, 6, 8].find(x => { n++; return x > 3; }); r + ':' + n", "4:2"),
        ("['foo', 'bar', 'baz'].find(s => s.startsWith('b'))", "bar"),
        ("let seen = []; const r = [1, , 3].find((v, i) => { seen.push(i + ':' + (v === undefined)); return v === undefined; }); (r === undefined) + '|' + seen.join(',')", "true|0:false,1:true"),
        ("let idxs = []; const r = [1, 4, 6, 8, 3].findLast((x, i) => { idxs.push(i); return x > 5; }); r + ':' + idxs.join(',')", "8:4,3"),
        ("[[1, 2], [3, 4, 5], [6]].map(row => row.reduce((a, b) => a + b, 0)).join(',')", "3,12,6"),
        ("function makeAdder(k) { return [1, 2, 3].map(x => x + k); } makeAdder(10).join(',')", "11,12,13"),
        ("let calls = 0; let caught = ''; try { [1, 2, 3].map(x => { calls++; if (x === 2) { throw 'stop'; } return x; }); } catch (e) { caught = e; } calls + ':' + caught", "2:stop"),
        ("const a = [1, , 3]; const b = Array.from(a); b.length + ':' + (1 in b) + ':' + (b[1] === undefined) + ':' + b[2]", "3:true:true:3"),
        ("Array.from('hello').join('-')", "h-e-l-l-o"),
        ("const a = Array.from('A\\uD83D\\uDE00B'); a.length + ':' + a[0] + ':' + a[1].length + ':' + a[2]", "3:A:2:B"),
        ("Array.from({ length: 4, 0: 'x', 2: 'z' }).map(v => v === undefined ? '_' : v).join(',')", "x,_,z,_"),
        ("Array.from({ length: 5 }, (_, i) => i * i).join(',')", "0,1,4,9,16"),
        ("Array.from([1, 2, 3], function(v, i) { return v * this.k + i; }, { k: 10 }).join(',')", "10,21,32"),
        ("Array.from('abc', (ch, i) => ch.toUpperCase() + i).join(',')", "A0,B1,C2"),
        ("[1, [2, 3], [4, [5]]].flat().length + ':' + [1, [2, 3], [4]].flat().join(',')", "5:1,2,3,4"),
        ("[1, [2, [3, [4, [5]]]]].flat(Infinity).join(',')", "1,2,3,4,5"),
        ("[1, , [2, , 3]].flat().join(',')", "1,2,3"),
        ("[1, 2, 3, 4, 5].fill(0, 1, 4).join(',')", "1,0,0,0,5"),
        ("[1, 2, 3, 4, 5].fill(8, -3, -1).join(',')", "1,2,8,8,5"),
        ("[1, 2, 3, 4, 5].copyWithin(1, 0, 3).join(',')", "1,1,2,3,5"),
        ("[1, 2, 3, 4, 5].copyWithin(0, 1, 4).join(',')", "2,3,4,4,5"),
        ("const a = [1, , 3, 4]; a.copyWithin(2, 0, 2); (3 in a) + ':' + a[2]", "false:1"),
        ("[1, 2, 1].lastIndexOf(1, undefined) + ':' + [2, 1].lastIndexOf(1, undefined)", "0:-1"),
        ("const a = [1, 2, 3]; const b = a.toReversed(); a.join(',') + '|' + b.join(',')", "1,2,3|3,2,1"),
        ("const a = [1, , 3]; const b = a.toReversed(); (1 in b) + ':' + (b[1] === undefined) + ':' + b[0] + ':' + b[2]", "true:true:3:1"),
        ("const a = [1, 2, 3]; const b = a.with(1, 99); a.join(',') + '|' + b.join(',')", "1,2,3|1,99,3"),
        ("[10, 20, 30].with(-1, 77).join(',')", "10,20,77"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("[].reduce((a, b) => a + b)", 9),
        ("[].reduceRight((a, b) => a + b)", 14),
        ("[, , ].reduce((a, b) => a + b)", 13),
        ("[1, 2].map(123)", 10),
        ("[1, 2].filter()", 7),
        ("Array.from(null)", 10),
        ("Array.from(undefined)", 10),
        ("Array.from([1], 42)", 10),
        ("[1, 2].with(2, 9)", 11),
        ("[1, 2].with(-3, 9)", 11),
    ]:
        yield source, ["unsupported", offset]
    # for..of and for..in loops: arrays, sparse arrays, dynamic mutation, strings/surrogate pairs,
    # plain objects (OrdinaryOwnPropertyKeys + live delete), null/undefined/primitives,
    # per-iteration lexical closures, TDZ, break/continue/return/throw + try/finally.
    for source, number in [
        ("let s = 0; for (let x of [1, 2, 3, 4]) { s += x; } s;", 10),
        ("let s = 0; for (const x of [10, 20, 30]) { s += x; } s;", 60),
        ("let x = 99; for (x of [1, 2, 3]) { } x;", 3),
        ("let x = 99; for (x of []) { } x;", 99),
        ("let s = 0; for (let x of [1, 2, 3]); s;", 0),
        ("let out = []; for (const ch of '') { out.push(ch); } out.length;", 0),
        ("let n = 0; for (let k in null) { n += 1; } for (let k in undefined) { n += 1; } for (let k in 42) { n += 1; } for (let k in true) { n += 1; } n;", 0),
        ("let fin = 0; function f() { for (let x of [1, 2, 3]) { try { if (x === 2) { break; } } finally { fin += 1; } } return fin; } f();", 2),
        ("let fin = 0; function f() { for (let x of [1, 2, 3]) { try { if (x === 2) { continue; } } finally { fin += 1; } } return fin; } f();", 3),
        ("1; for (let x of [10, 20]) { x; }", 20),
        ("for (var v of [7, 8]) {} v;", 8),
        ("let s = 0; for (const x of (() => [4, 5, 6])()) { s += x; } s;", 15),
        ("let s = 0; for (let x /* c */ of [3, 4]) { s += x; } s;", 7),
        ("let x = 0; let s = 0; for (x /* c */ of [3, 4]) { s += x; } s;", 7),
    ]:
        yield source, pack(">d", number).hex()
    yield "1; for (let x of []) {}", "undefined"
    for source, text in [
        ("var last = 0; for (var x of [5, 6, 7]) { last = x; } last + ',' + x;", "7,7"),
        ("let out = []; for (let v of [10, , 30]) { out.push(String(v)); } out.join(',');", "10,undefined,30"),
        ("let a = [1, 2]; let out = []; for (let x of a) { if (x === 1) { a.push(3); } out.push(x); } out.join(',');", "1,2,3"),
        ("let a = [1, 2, 3, 4]; let out = []; for (let x of a) { if (x === 2) { a.length = 2; } out.push(x); } out.join(',');", "1,2"),
        ("let out = []; for (const ch of 'abc') { out.push(ch); } out.join('-');", "a-b-c"),
        ("let out = []; for (const ch of '\\uD83D\\uDE00a') { out.push(ch.length); } out.join(',');", "2,1"),
        ("let out = []; for (const ch of '\\uD83Da\\uDE00') { out.push(ch.length); } out.join(',');", "1,1,1"),
        ("let fns = []; for (const x of [1, 2, 3]) { fns.push(() => x); } fns.map(f => f()).join(',');", "1,2,3"),
        ("let fns = []; for (let x of [1, 2, 3]) { fns.push(() => x); x += 10; } fns.map(f => f()).join(',');", "11,12,13"),
        ("let fns = []; for (const k in {a: 1, b: 2, c: 3}) { fns.push(() => k); } fns.map(f => f()).join(',');", "a,b,c"),
        ("let fns = []; for (let k in {a: 1, b: 2}) { fns.push(() => k); k += '!'; } fns.map(f => f()).join(',');", "a!,b!"),
        ("let out = []; for (let k in {b: 1, 2: 2, a: 3, 0: 4, 10: 5}) { out.push(k); } out.join(',');", "0,2,10,b,a"),
        ("let o = {a: 1, b: 2, c: 3}; let out = []; for (let k in o) { if (k === 'a') { delete o.b; } out.push(k); } out.join(',');", "a,c"),
        ("let out = []; for (let k in [10, , 30]) { out.push(k); } out.join(',');", "0,2"),
        ("let a = [1, 2, 3]; let out = []; for (let k in a) { if (k === '0') { delete a[1]; } out.push(k); } out.join(',');", "0,2"),
        ("let out = []; for (let k in 'hi') { out.push(k); } out.join(',');", "0,1"),
        ("let out = []; for (let k in '\\uD83D\\uDE00') { out.push(k); } out.join(',');", "0,1"),
        ("let side = 0; let out = []; for (let k in (side = 1), {x: 1, y: 2}) { out.push(k); } side + ':' + out.join(',');", "1:x,y"),
        ("let side = 0; let out = []; for (let k in side = 2, {p: 1, q: 2}) { out.push(k); } side + ':' + out.join(',');", "2:p,q"),
        ("let out = []; for (let x of [1, 2, 3, 4, 5]) { if (x === 2) { continue; } if (x === 4) { break; } out.push(x); } out.join(',');", "1,3"),
        ("let out = []; for (let a of [[1, 2], [3, 4]]) { for (let b of a) { out.push(b); } } out.join(',');", "1,2,3,4"),
        ("let out = []; for (let k in {a: [1, 2], b: [3]}) { for (let v of ({a: [1, 2], b: [3]})[k]) { out.push(k + v); } } out.join(',');", "a1,a2,b3"),
        ("function f(arr) { let log = []; try { for (let x of arr) { if (x === 2) { return log.join(','); } log.push(x); } } finally { log.push('fin'); } return 'none'; } f([1, 2, 3]);", "1"),
        ("let caught = ''; try { for (const x of [1, 2, 3]) { if (x === 2) { throw 'boom:' + x; } } } catch (e) { caught = e; } caught;", "boom:2"),
        ("let x = 'outer'; let out = []; for (let x of ['a', 'b']) { out.push(x); } out.push(x); out.join(',');", "a,b,outer"),
        ("for (var v of []) {} String(v);", "undefined"),
        ("let out = []; for (let of of [1, 2]) { out.push(of); } out.join(',');", "1,2"),
        ("let async = ''; let out = []; for (async in {a: 1, b: 2}) { out.push(async); } out.join(',') + ':' + async;", "a,b:b"),
        ("for (undeclared of []) {} 'ok';", "ok"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("for (let of [1, 2]) {}", 12),
        ("for (async of [1, 2]) {}", 11),
        ("'use strict'; for (let in {a: 1}) {}", 23),
        ("for (var x = 1 of [1]) {}", 15),
        ("for (let x = 1 in {a: 1}) {}", 15),
        ("for (const x = 1 of [1]) {}", 17),
        ("for (var a, b of [1]) {}", 14),
        ("for (let x of 1, [2]) {}", 15),
        ("for (1 of [1]) {}", 7),
        ("for (a + b in {a: 1}) {}", 11),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("let x = [1, 2]; for (let x of x) {}", 30),
        ("for (const x of [1]) { x = 2; }", 23),
        ("for (let x of null) {}", 14),
        ("for (let x of undefined) {}", 14),
        ("for (let x of 123) {}", 14),
        ("for (let x of {a: 1}) {}", 14),
        ("let o = {}; for (o.x of [1]) {}", 21),
        ("let a = []; for (a[0] in {x: 1}) {}", 22),
        ("for (var x = 1 in {a: 1}) {}", 15),
    ]:
        yield source, ["unsupported", offset]
    # ES6 template literals (substitution-free, ${...} interpolation, nesting, escapes, fail-closed limits).
    for source, text in [
        ("``", ""),
        ("`hello`", "hello"),
        (r"`a\nb\tc\rd`", "a\nb\tc\rd"),
        ("`line1\nline2`", "line1\nline2"),
        ("`line1\r\nline2`", "line1\nline2"),
        ("`line1\rline2`", "line1\nline2"),
        (r"`\u0041\x42\u{1F600}`", "AB\U0001F600"),
        (r"`\$ {1} \${1} \` \\`", "$ {1} ${1} ` \\"),
        ("`a\\\r\nb`", "ab"),
        ("`${1}`", "1"),
        ("`a${1}b`", "a1b"),
        ("`${1}${2}${3}`", "123"),
        ("`sum=${1 + 2 * 3}`", "sum=7"),
        ("`${undefined}|${null}|${true}|${false}|${0}|${-0}|${NaN}|${Infinity}|${-Infinity}|${42}`",
         "undefined|null|true|false|0|0|NaN|Infinity|-Infinity|42"),
        ("let x = 'hi'; `${x} ${x}!`", "hi hi!"),
        ("let a = 'foo', b = 'bar'; `${a}-${b}-${a + b}`", "foo-bar-foobar"),
        ("`${1, 2, 3}`", "3"),
        ("`${true ? 'yes' : 'no'}`", "yes"),
        ("let k = 1; `${k = k + 4}:${k}`", "5:5"),
        ("`${null ?? 'fallback'}`", "fallback"),
        ("`a ${`b ${1 + 2} c`} d`", "a b 3 c d"),
        ("let n = 3; `outer:${`inner:${n * 2}`}:end`", "outer:inner:6:end"),
        ("`${({a: 7}).a}`", "7"),
        ("`${{a: 7}.a}`", "7"),
        ("`${[10, 20, 30][1]}`", "20"),
        ("`hello ${'world'}`.toUpperCase()", "HELLO WORLD"),
        ("`${(() => 99)()}`", "99"),
        ("`${((x) => { return x + 1; })(41)}`", "42"),
        ("let f = x => `v=${x}`; `${f(1)},${f(2)}`", "v=1,v=2"),
        ("let mk = x => `(${x})`; `${mk(1)}${mk(`a${2}`)}`", "(1)(a2)"),
        ("let fn = null; `${typeof (fn = x => x + 1)}:${fn(5)}`", "function:6"),
        ("let out = ''; for (let i = 0; i < 3; i++) { out += `[${i}]`; } out", "[0][1][2]"),
        ("let r = ''; try { throw `err:${1 + 1}`; } catch (e) { r = `caught:${e}`; } r", "caught:err:2"),
        ("let s = 'keep'; `pre:${('a' + 'b', s)}:post`", "pre:keep:post"),
        ("`${[1, 2, 3].map(x => `${x * 10}`).join('-')}`", "10-20-30"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "`${'abcdef'.slice(1, 4)}`.length", pack(">d", 3).hex()
    yield "`abc`.length / 3", pack(">d", 1).hex()
    for source, offset in [
        ("`unterminated", 13),
        ("`${}`", 3),
        ("`${1; 2}`", 4),
        ("`${,}`", 3),
        ("`${1)}`", 4),
        ("`${1]}`", 4),
        (r"`\unicode`", 1),
        (r"`a ${1} \unicode`", 8),
        (r"`\u{110000}`", 1),
        (r"`\01`", 1),
        ("`${1 + }`", 7),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("function tag() { return 1; } tag`hello`", 32),
        ("function tag() { return 1; } tag`a ${1} b`", 32),
        ("function tag() { return 1; } tag`\\unicode`", 32),
        ("`${{}}`", 0),
        ("`${[1, 2]}`", 0),
        ("`${x => x + 1}`", 0),
    ]:
        yield source, ["unsupported", offset]
    # ES6 spread syntax ([...a], {...o}, f(...args)) and rest parameters.
    for source, text in [
        ("const a = [1, 2]; [...a].join(',')", "1,2"),
        ("const a = [2, 3]; [1, ...a, 4].join(',')", "1,2,3,4"),
        ("const a = [1, 2], b = [3, 4]; [...a, ...b].join(',')", "1,2,3,4"),
        ("const a = [1, 2]; const b = [...a]; b[0] = 9; a[0] + ',' + b[0]", "1,9"),
        ("const a = [1, , 3]; const b = [...a]; b.length + ':' + (1 in b) + ':' + b[1]", "3:true:undefined"),
        ("const a = [1, 2]; const b = [, ...a, , 5]; b.length + ':' + (0 in b) + ':' + (3 in b) + ':' + b[1] + ':' + b[4]", "5:false:false:1:5"),
        ("const a = [1, 2]; [...a,].join(',')", "1,2"),
        ("[...'abc'].join('-')", "a-b-c"),
        ("const s = 'a\\u{1F600}b'; const arr = [...s]; arr.length + ':' + arr[0] + ':' + arr[1].length + ':' + arr[2]", "3:a:2:b"),
        ("[...[...[1, 2]], 3].join(',')", "1,2,3"),
        ("let x = [10, 20]; [...(x = [3, 4])].join(',') + ':' + x.join(',')", "3,4:3,4"),
        ("const c = true; [...(c ? [1, 2] : [3, 4])].join(',')", "1,2"),
        ("[...`${'hi'}`].join('-')", "h-i"),
        ("const o = { a: 1, b: 2 }; const c = { ...o }; c.a + ',' + c.b", "1,2"),
        ("const o = { a: 1, b: 2 }; const c = { ...o, b: 20, c: 3 }; Object.keys(c).join(',') + ':' + c.a + ',' + c.b + ',' + c.c", "a,b,c:1,20,3"),
        ("const o = { a: 1, b: 2 }; const c = { a: 99, ...o }; c.a + ',' + c.b", "1,2"),
        ("const o1 = { a: 1, b: 2 }, o2 = { b: 3, c: 4 }; const m = { ...o1, ...o2 }; Object.keys(m).join(',') + ':' + m.a + ',' + m.b + ',' + m.c", "a,b,c:1,3,4"),
        ("const c = { ...[10, , 30] }; Object.keys(c).join(',') + ':' + c[0] + ':' + (1 in c) + ':' + c[2]", "0,2:10:false:30"),
        ("const c = { ...'ab' }; Object.keys(c).join(',') + ':' + c[0] + c[1]", "0,1:ab"),
        ("const s = 'a\\u{1F600}b'; const c = { ...s }; Object.keys(c).join(',') + ':' + c[1].charCodeAt(0) + ':' + c[2].charCodeAt(0)", "0,1,2,3:55357:56832"),
        ("const o = { a: 1 }; const c = { ...o }; c.a = 9; o.a + ',' + c.a", "1,9"),
        ("const o = { ['k']: 7 }; const c = { x: 1, ...o, ['y']: 2 }; Object.keys(c).join(',') + ':' + c.k", "x,k,y:7"),
        ("function f(a, b) { return String(a) + ',' + String(b); } f(...[])", "undefined,undefined"),
        ("function f(a, b, c) { return String(a) + ',' + String(b) + ',' + String(c); } f(...[1, , 3])", "1,undefined,3"),
        ("function f(a, b, c) { return a + '-' + b + '-' + c; } f(...'xyz')", "x-y-z"),
        ("String.fromCharCode(...[65, 66, 67])", "ABC"),
        ("const a = [1, 2]; a.push(...[3, 4], 5); a.join(',')", "1,2,3,4,5"),
        ("[10, 20].map(...[(v, i) => v + i]).join(',')", "10,21"),
        ("function f(...r) { return r.join(','); } f(1, 2, 3)", "1,2,3"),
        ("function f(a, b, ...r) { return a + ':' + b + ':' + r.join(','); } f(1, 2, 3, 4, 5)", "1:2:3,4,5"),
        ("function f(a, b, ...r) { return a + ':' + String(b) + ':' + r.length; } f(1)", "1:undefined:0"),
        ("const f = (...r) => r.join('-'); f('a', 'b', 'c')", "a-b-c"),
        ("const f = (first, ...rest) => first + ':' + rest.length + ':' + rest.join(','); f(10, 20, 30)", "10:2:20,30"),
        ("function rec(n, ...acc) { if (n <= 0) { return acc.join(','); } return rec(n - 1, ...acc, n); } rec(4)", "4,3,2,1"),
        ("function outer(...a) { return (...b) => [...a, ...b].join(','); } outer(1, 2)(3, 4)", "1,2,3,4"),
        ("const a = [1, 2, 3]; const f = (...r) => r.join(','); f(...a, ...[4, 5])", "1,2,3,4,5"),
        ("const f = (...r) => { return r.map(x => x * 2).join(','); }; f(1, 2, 3)", "2,4,6"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, value in [
        ("[...[]].length", 0),
        ("[...''].length", 0),
        ("const c = { ...null, ...undefined, ...123, ...true, ...(() => {}) }; Object.keys(c).length", 0),
        ("const o = { a: 1 }; const c = { ...o, }; c.a", 1),
        ("function add(a, b, c) { return a + b + c; } add(...[10, 20, 30])", 60),
        ("function add(a, b, c, d) { return a + b + c + d; } add(1, ...[2, 3], 4)", 10),
        ("function add(a, b, c) { return a + b + c; } add(...[1, 2], ...[3])", 6),
        ("Math.max(...[3, 9, 2, 7])", 9),
        ("Math.min(10, ...[4, 1, 8], 5)", 1),
        ("const a = [1, 2]; const fn = (x, y) => x * 10 + y; fn(...a)", 12),
        ("function g(x) { return [x, x + 1]; } function sum(a, b, c, d) { return a + b + c + d; } sum(...g(1), ...g(10))", 24),
        ("const obj = { k: 5, m: function(a, b) { return this.k + a + b; } }; obj.m(...[2, 3])", 10),
        ("function f(...r) { return r.length; } f()", 0),
        ("const f = function(...r) { return r.reduce((s, x) => s + x, 0); }; f(1, 2, 3, 4)", 10),
        ("const f = (...r) => { let s = 0; for (const x of r) { s += x; } return s; }; f(5, 6, 7)", 18),
        ("'use strict'; function f(...r) { return r.length; } f(1, 2)", 2),
    ]:
        yield source, pack(">d", value).hex()
    for source, offset in [
        ("[...]", 4),
        ("[...,]", 4),
        ("f(...)", 5),
        ("f(1, ...)", 8),
        ("...a", 0),
        ("let x = ...a", 8),
        ("[... ...a]", 5),
        ("(...a)", 1),
        ("function f(...) {}", 14),
        ("function f(...a,) {}", 15),
        ("function f(...a, b) {}", 15),
        ("function f(...a = 1) {}", 16),
        ("function f(a, ...a) {}", 17),
        ("function f(a, a, ...b) {}", 20),
        ("function f(...a) { 'use strict'; }", 31),
        ("'use strict'; function f(...a) { 'use strict'; }", 45),
        ("(...) => 1", 0),
        ("(...a,) => 1", 0),
        ("(...a, b) => 1", 0),
        ("(...a = 1) => 1", 0),
        ("(a, ...a) => 1", 7),
        ("(...a) => { 'use strict'; }", 24),
        ("'use strict'; (...a) => { 'use strict'; }", 38),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("[...123]", 0),
        ("[...null]", 0),
        ("[...undefined]", 0),
        ("[...{}]", 0),
        ("function f(a) { return a; } f(...123)", 29),
        ("function f(a) { return a; } f(...{})", 29),
        ("(...[a]) => a", 0),
        ("(...{a}) => a", 0),
    ]:
        yield source, ["unsupported", offset]
    # ES6 default function parameters (declarations, expressions, arrows, TDZ, varEnv separation)
    for source, value in [
        ("function f(a = 10) { return a; } f()", 10),
        ("function f(a = 10) { return a; } f(undefined)", 10),
        ("function f(a = 10) { return a; } f(0)", 0),
        ("function f(a = 10) { return a; } f(42)", 42),
        ("function f(a = 2, b = a * 3, c = a + b) { return c; } f()", 8),
        ("function f(a = 2, b = a * 3, c = a + b) { return c; } f(5)", 20),
        ("function f(a = 2, b = a * 3, c = a + b) { return c; } f(undefined, 10)", 12),
        ("function f(a = 7, b) { return a + (b === undefined ? 100 : b); } f()", 107),
        ("function f(a = 7, b) { return a + (b === undefined ? 100 : b); } f(undefined, 3)", 10),
        ("const f = (a = 3, b = a + 4) => a * b; f()", 21),
        ("const f = (a = 3, b = a + 4) => a * b; f(5)", 45),
        ("const f = (a = 3, b = a + 4) => { return a * b; }; f(undefined, 2)", 6),
        ("const f = (a = 1,) => a + 10; f()", 11),
        ("function f(a = 1,) { return a + 10; } f()", 11),
        ("const f = function(a = 4, b = a * 2) { return a + b; }; f()", 12),
        ("const f = function fact(n = 5) { return n <= 1 ? 1 : n * fact(n - 1); }; f()", 120),
        ("function f(a = (x = 5) => x + 1, b = a()) { return a(10) + b; } f()", 17),
        ("function f(a = function(y = 3) { return y * 2; }(), b = a + 1) { return b; } f()", 7),
        ("const f = (a = (x = 2) => x * 3, b = a()) => b + a(4); f()", 18),
        ("function f(a = [1, 2, 3], b = { x: 10, y: 20 }) { return a.length + b.x + b.y; } f()", 33),
        ("function f(a = true ? 11 : 22, b = (1, 2)) { return a + b; } f()", 13),
        ("function f(a = 1) { var a; return a; } f()", 1),
        ("function f(a = 1) { var a; return a; } f(42)", 42),
        ("function f(a = 1) { function a() { return 7; } return a(); } f()", 7),
        ("const o = { base: 100, add: function(x = this.base) { return x + 1; } }; o.add()", 101),
        ("const o = { base: 100, add: function(x = 5) { return this.base + x; } }; o.add()", 105),
        ("function f(a = 1, b = 2, c = 3) { return a + b + c; } f(...[10, undefined])", 15),
    ]:
        yield source, pack(">d", value).hex()
    for source, text in [
        ("function f(a = 1, b = a + 1, ...rest) { return a + ':' + b + ':' + rest.join(','); } f()", "1:2:"),
        ("function f(a = 1, b = a + 1, ...rest) { return a + ':' + b + ':' + rest.join(','); } f(undefined, 5, 6, 7)", "1:5:6,7"),
        ("let calls = 0; function bump() { calls++; return 99; } function f(a = bump()) { return a; } f(5) + ':' + calls", "5:0"),
        ("let calls = 0; function bump() { calls++; return 99; } function f(a = bump()) { return a; } f(undefined) + ':' + calls", "99:1"),
        ("let log = ''; function mark(s, v) { log += s; return v; } function f(a = mark('a', 1), b = mark('b', a + 2)) { return a + b; } f() + ':' + log", "4:ab"),
        ("const f = (a = `v=${1 + 2}`, b = a + '!') => b; f()", "v=3!"),
        ("function f(a = 1, g = () => a) { var a = 2; return a + ':' + g(); } f()", "2:1"),
        ("var x = 'outer'; function f(a = 1, g = () => x) { var x = 'inner'; return x + ':' + g(); } f()", "inner:outer"),
        ("function f(a = 1, g = () => a) { a = 9; return a + ':' + g(); } f()", "9:9"),
        ("function boom() { throw 'err'; } function f(a = boom()) { return a; } let out = ''; try { f(); } catch (e) { out = e; } out", "err"),
        ("[1, undefined, 3].map((x = 10) => x * 2).join(',')", "2,20,6"),
        ("function f(a = 'hello', b = a + ' world') { return b; } f()", "hello world"),
        ("function f(a = 'hello', b = a + ' world') { return b; } f('hi')", "hi world"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "function f(a = 10) { return a; } f(null)", "null"
    yield "function f(a = 10) { return a; } f(false)", "false"
    for source, offset in [
        ("function f(a = ) {}", 15),
        ("function f(a = , b) {}", 15),
        ("function f(a, a = 1) {}", 16),
        ("function f(a = 1, a) {}", 18),
        ("function f(a = 1) { 'use strict'; }", 32),
        ("function f(a = 1) { let a = 2; }", 24),
        ("(a = ) => 1", 0),
        ("(a = , b) => 1", 0),
        ("(a = 1, a) => 1", 8),
        ("(a = 1) => { 'use strict'; }", 25),
        ("(a = 1) => { let a = 2; }", 17),
        ("function f(a = 1;) {}", 16),
        ("function f(a = 1}) {}", 16),
        ("function f(a = 1]) {}", 16),
        ("(a = [1) => 1", 0),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("var a = 99; function f(a = a) { return a; } f()", 27),
        ("var b = 99; function f(a = b, b = 1) { return a; } f()", 27),
        ("var b = 99; const f = (a = b, b = 1) => a; f()", 27),
        ("var r = 99; function f(a = r, ...r) { return a; } f()", 27),
    ]:
        yield source, ["unsupported", offset]
    # ES6 array & object destructuring binding patterns (decl, defaults, rest, computed keys, loops, params, catch)
    for source, value in [
        ("const [a, b, c] = [1, 2, 3]; a + b * 10 + c * 100", 321),
        ("let [x, y] = [10, 20]; x = 5; x + y", 25),
        ("var [p, q] = [7, 8]; p * q", 56),
        ("const [, second, , fourth,] = [10, 20, 30, 40, 50]; second + fourth", 60),
        ("const [,,] = [1, 2, 3]; 42", 42),
        ("const [] = []; 99", 99),
        ("const { a, b } = { a: 1, b: 2 }; a + b", 3),
        ("const { a: x, b: y = 20 } = { a: 5 }; x + y", 25),
        ("const { 'a-b': x, '1': y, 2: z } = { 'a-b': 10, 1: 20, '2': 30 }; x + y + z", 60),
        ("const { if: a, return: b, let: c } = { if: 1, return: 2, let: 3 }; a + b + c", 6),
        ("let k = 'foo'; const { [k]: v, [1 + 1]: w } = { foo: 7, 2: 8 }; v * w", 56),
        ("const key = 'x'; const { [key]: { [key]: deep } } = { x: { x: 42 } }; deep", 42),
        ("const {} = 42; 7", 7),
        ("const { max, min } = Math; max(3, 9) - min(3, 9)", 6),
        ("const a = 1, [b, { c: [d = 4] }] = [2, { c: [] }], e = a + b + d; e", 7),
        ("var x = 1, [y, z] = [2, 3]; x + y + z", 6),
        ("var [v, v] = [1, 2]; v", 2),
        ("let[m]=[99]; m", 99),
        ("let\n{n}={n:77}; n", 77),
        ("const [a = 10, f = () => a + 1] = []; f()", 11),
        ("function add([a, b]) { return a + b; } add([3, 4])", 7),
        ("function shadow([a]) { var a = 99; return a; } shadow([1])", 99),
        ("const f = ([a, b]) => a * b; f([6, 7])", 42),
        ("[{ v: 2 }, { v: 5 }].reduce((acc, { v }) => acc + v, 0)", 7),
        ("let s = 0; for (const [a, b] of [[1, 2], [3, 4], [5, 6]]) { s += a * b; } s", 44),
        ("try { throw [10, 20]; } catch ([a, b]) { a + b }", 30),
        ("try { throw {}; } catch ({ x = 42 }) { x }", 42),
    ]:
        yield source, pack(">d", value).hex()
    for source, text in [
        ("const [a, b = 5, c = a + b] = [10]; `${a},${b},${c}`", "10,5,15"),
        ("const [a = 1, b = 2, c = 3] = [undefined, null, 0]; `${a},${b},${c}`", "1,null,0"),
        ("const [head, ...tail] = [1, 2, 3, 4]; `${head}|${tail.join(',')}`", "1|2,3,4"),
        ("const [a, b, ...empty] = [1, 2]; `${a},${b},${empty.length}`", "1,2,0"),
        ("const [a, [b, [c = 9]], ...[d, e = 5]] = [1, [2, []], 4]; `${a},${b},${c},${d},${e}`", "1,2,9,4,5"),
        ("const [[a = 1, b = 2] = [10]] = [[, 20]]; `${a},${b}`", "1,20"),
        ("const [c0, c1, ...rest] = 'hello'; `${c0}-${c1}-${rest.join('')}`", "h-e-llo"),
        ("const { a = 1, b = a + 10 } = {}; `${a},${b}`", "1,11"),
        ("const { user: { name, age = 30 } = {} } = { user: { name: 'Ada' } }; `${name}:${age}`", "Ada:30"),
        ("const { a, ...rest } = { a: 1, b: 2, c: 3 }; `${a}|${rest.b},${rest.c},${rest.a}`", "1|2,3,undefined"),
        ("const { 'a': x, 1: y, ...r } = { a: 1, 1: 2, 0: 3, z: 4 }; `${x},${y}|${r[0]},${r.z},${r[1]},${r.a}`", "1,2|3,4,undefined,undefined"),
        ("const k = 'b'; const { [k]: bval, ...rest } = { a: 1, b: 2, c: 3 }; `${bval}|${rest.a},${rest.b},${rest.c}`", "2|1,undefined,3"),
        ("const { ...r } = 'hi'; `${r[0]}${r[1]}${r.length}`", "hiundefined"),
        ("const { ...r } = [10, 20]; `${r[0]},${r[1]}`", "10,20"),
        ("const { length, 0: first, 2: third } = [10, 20, 30]; `${length}:${first}:${third}`", "3:10:30"),
        ("const { length, 1: ch } = 'abc'; `${length}:${ch}`", "3:b"),
        ("'prev'; const [a, b] = ['x', 'y'];", "prev"),
        ("let log = ''; const { [(log += 'k', 'a')]: x = (log += 'd', 5), b = (log += 'B', 9) } = { b: 2 }; `${log}|${x}|${b}`", "kd|5|2"),
        ("let calls = 0; function f() { calls++; return 10; } const [a = f(), b = f()] = [1]; `${a},${b},${calls}`", "1,10,1"),
        ("function greet({ name = 'world', hi = 'hi' } = {}) { return `${hi} ${name}`; } `${greet()}|${greet({ name: 'Ada' })}`", "hi world|hi Ada"),
        ("function sum(first, ...[a, b = 10]) { return first + a + b; } `${sum(1, 2, 3)}|${sum(1, 2)}`", "6|13"),
        ("function combo([a, b = a * 2] = [3], { c = b + 1 } = {}) { return a + b + c; } `${combo()}|${combo([5], { c: 1 })}`", "16|16"),
        ("const g = ({ x, y = 10 } = { x: 2 }) => x + y; `${g()}|${g({ x: 3, y: 4 })}`", "12|7"),
        ("const h = (...[a, ...rest]) => `${a}:${rest.join(',')}`; h(1, 2, 3, 4)", "1:2,3,4"),
        ("[[1, 2], [3, 4]].map(([a, b]) => a + b).join(',')", "3,7"),
        ("let out = ''; for (const { k, v = 0 } of [{ k: 'a', v: 1 }, { k: 'b' }]) { out += `${k}=${v};`; } out", "a=1;b=0;"),
        ("let fns = []; for (let [x] of [[10], [20], [30]]) { fns.push(() => x); } fns.map(f => f()).join(',')", "10,20,30"),
        ("var sum2 = 0; for (var [p, q] of [[2, 3], [4, 5]]) { sum2 += p + q; } `${sum2}:${p}:${q}`", "14:4:5"),
        ("let ks = ''; for (const [c] in { ab: 1, cd: 2 }) { ks += c; } ks", "ac"),
        ("try { throw { msg: 'boom', code: 500 }; } catch ({ msg, code = 0 }) { `${msg}:${code}` }", "boom:500"),
        ("function boom() { throw 'err'; } try { const [a = boom()] = []; } catch (e) { e }", "err"),
        ("function boom() { throw 'inner'; } try { try { throw []; } catch ([a = boom()]) { 'no' } } catch (e) { e }", "inner"),
        ("let ok = 'bad'; try { const { [(() => { throw 'key_err'; })()]: x } = {}; } catch (e) { ok = e; } ok", "key_err"),
        ("function f([a = (() => { throw 'param_err'; })()]) { return a; } try { f([]); } catch (e) { e }", "param_err"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "const { ...r } = 42; r.a", "undefined"
    yield "function f(...[a]) {}", "undefined"
    yield "function f(...{a}) {}", "undefined"
    for source, offset in [
        ("const [a];", 9),
        ("let {a};", 7),
        ("var [a];", 7),
        ("const [a, a] = [1, 2];", 10),
        ("let { x: a, y: a } = {};", 15),
        ("const [let] = [1];", 7),
        ("let { let } = {};", 10),
        ("const [...a,] = [1];", 11),
        ("const [...a = 1] = [1];", 12),
        ("const { ...a, } = {};", 12),
        ("const { ...{ a } } = {};", 11),
        ("const { if } = {};", 11),
        ("for (var [a] = [1] in {}) {}", 19),
        ("function f(a, [a]) {}", 15),
        ("function f([a]) { 'use strict'; }", 30),
        ("([a]) => { 'use strict'; }", 23),
        ("try {} catch ([a, a]) {}", 18),
        ("try {} catch ({ a }) { var a; }", 27),
        ("let\n[x]", 7),
        ("'use strict'; var [eval] = [1];", 19),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("const [a] = null;", 0),
        ("const [a] = undefined;", 0),
        ("const [a] = 123;", 0),
        ("const [a] = {};", 0),
        ("const { a } = null;", 0),
        ("const { a } = undefined;", 0),
        ("const [a = b, b = 1] = [];", 11),
        ("function f([a = b, b = 1]) { return a; } f([]);", 16),
        ("for (const [a] of a) {}", 18),
    ]:
        yield source, ["unsupported", offset]
    # Pure-Omega ECMA-262 section 25.5 / RFC 8259 JSON.parse and JSON.stringify.
    for source, text in [
        ("typeof JSON", "object"),
        ("typeof JSON.parse", "function"),
        ("typeof JSON.stringify", "function"),
        ("JSON.parse('\"hello world\"')", "hello world"),
        ('JSON.parse(\'"a\\\\"b\\\\\\\\c\\\\/d\\\\be\\\\ff\\\\ng\\\\rh\\\\ti"\')', 'a"b\\c/d\be\ff\ng\rh\ti'),
        ('JSON.parse(\'"\\\\u0041\\\\u00e9\\\\u2603"\')', "A\u00e9\u2603"),
        ('JSON.parse(" [ 1 , 2 , 3 ] ").join(",")', "1,2,3"),
        ('var o = JSON.parse(\'{"a":1,"b":"two","c":[true,false,null,{"d":4}]}\'); o.a + ":" + o.b + ":" + o.c[0] + ":" + o.c[2] + ":" + o.c[3].d', "1:two:true:null:4"),
        ("JSON.stringify(null)", "null"),
        ("JSON.stringify(true)", "true"),
        ("JSON.stringify(false)", "false"),
        ("JSON.stringify(-0)", "0"),
        ("JSON.stringify(42)", "42"),
        ("JSON.stringify(NaN)", "null"),
        ("JSON.stringify(Infinity)", "null"),
        ("JSON.stringify(-Infinity)", "null"),
        ('JSON.stringify("a\\"b\\\\c\\bd\\fe\\nf\\rg\\th")', '"a\\"b\\\\c\\bd\\fe\\nf\\rg\\th"'),
        ('JSON.stringify("\\u0000\\u0001\\u000b\\u001f")', '"\\u0000\\u0001\\u000b\\u001f"'),
        ('JSON.stringify("\\uD800a\\uDFFF")', '"\\ud800a\\udfff"'),
        ('JSON.stringify("\\uDC00\\uD800")', '"\\udc00\\ud800"'),
        ("JSON.stringify(Math)", "{}"),
        ("JSON.stringify(JSON)", "{}"),
        ("JSON.stringify([])", "[]"),
        ("JSON.stringify({})", "{}"),
        ("JSON.stringify([1, undefined, function(){}, NaN, Infinity, -0])", "[1,null,null,null,null,0]"),
        ("var sp = [1, , 3]; JSON.stringify(sp)", "[1,null,3]"),
        ('JSON.stringify({a: 1, b: undefined, c: function(){}, d: null, e: "ok"})', '{"a":1,"d":null,"e":"ok"}'),
        ('JSON.stringify({b: 1, 2: "two", a: 3, 0: "zero", 10: "ten"})', '{"0":"zero","2":"two","10":"ten","b":1,"a":3}'),
        ("var sh = {k: 1}; JSON.stringify([sh, sh])", '[{"k":1},{"k":1}]'),
        ('JSON.stringify({a: 1, b: 2, c: 3}, ["c", "a", "a"])', '{"c":3,"a":1}'),
        ('JSON.stringify({1: "one", 2: "two", a: "A"}, [2, "a", 2, true, null])', '{"2":"two","a":"A"}'),
        ('JSON.stringify({a: 1, b: [2, 3]}, null, 2)', '{\n  "a": 1,\n  "b": [\n    2,\n    3\n  ]\n}'),
        ('JSON.stringify({a: 1, b: [2, 3]}, null, 2.9)', '{\n  "a": 1,\n  "b": [\n    2,\n    3\n  ]\n}'),
        ('JSON.stringify({a: 1, b: [2, 3]}, null, 15)', '{\n          "a": 1,\n          "b": [\n                    2,\n                    3\n          ]\n}'),
        ('JSON.stringify({a: 1, b: [2, 3]}, null, "0123456789abcdef")', '{\n0123456789"a": 1,\n0123456789"b": [\n012345678901234567892,\n012345678901234567893\n0123456789]\n}'),
        ('JSON.stringify({a: undefined}, null, 2)', "{}"),
        ('JSON.stringify({a: 1}, ["missing"], 2)', "{}"),
        ('JSON.stringify({a: 1, b: 2}, ["b"], "->")', '{\n->"b": 2\n}'),
        ('JSON.stringify(JSON.parse(\'{"z":1,"a":[true,false,null,-0,1.5,"hi\\\\n\\\\u0001\\\\uD800"]}\'))', '{"z":1,"a":[true,false,null,0,1.5,"hi\\n\\u0001\\ud800"]}'),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    # Unpaired surrogates preserved by JSON.parse and valid surrogate pairs preserved by JSON.stringify.
    yield 'JSON.parse(\'"\\\\uD800"\')', "s:d800"
    yield 'JSON.parse(\'"\\\\uD83D\\\\uDE00"\')', "s:d83dde00"
    yield 'JSON.stringify("\\uD83D\\uDE00")', "s:0022d83dde000022"
    for source, number in [
        ('JSON.parse("0")', 0.0),
        ('JSON.parse("-0")', -0.0),
        ('JSON.parse("  \\t\\n\\r -123.456 \\r\\n\\t ")', -123.456),
        ('JSON.parse("1.5e-2")', 0.015),
        ("JSON.parse(123)", 123.0),
        ('var d = JSON.parse(\'{"a":1,"a":2}\'); d.a', 2.0),
        ('JSON.parse(\'{"a\\\\nb":7}\')["a\\nb"]', 7.0),
        ('JSON.parse(\'{"a":1,"b":2}\', null).b', 2.0),
    ]:
        yield source, pack(">d", number).hex()
    for source, expected in [
        ("JSON === JSON", "true"),
        ("JSON.parse === JSON.parse", "true"),
        ("JSON.stringify === JSON.stringify", "true"),
        ('JSON.parse("null")', "null"),
        ('JSON.parse("true")', "true"),
        ('JSON.parse("false")', "false"),
        ("JSON.parse(true)", "true"),
        ("JSON.parse(null)", "null"),
        ("JSON.stringify()", "undefined"),
        ("JSON.stringify(undefined)", "undefined"),
        ("JSON.stringify(function() {})", "undefined"),
        ("JSON.stringify(JSON.parse)", "undefined"),
    ]:
        yield source, expected
    for source, offset in [
        ("JSON.missing", 5),
        ("JSON.parse()", 5),
        ('JSON.parse("")', 10),
        ('JSON.parse("[1,]")', 10),
        ('JSON.parse(\'{"a":1,}\')', 10),
        ('JSON.parse("01")', 10),
        ('JSON.parse("-01")', 10),
        ('JSON.parse("+1")', 10),
        ('JSON.parse(".5")', 10),
        ('JSON.parse("1.")', 10),
        ('JSON.parse("1e")', 10),
        ('JSON.parse("{a:1}")', 10),
        ('JSON.parse(\'"a\\nb"\')', 10),
        (r'JSON.parse("\"\\a\"")', 10),
        (r'JSON.parse("\"\\u123\"")', 10),
        ('JSON.parse("\\u00A01")', 10),
        ('JSON.parse("1 2")', 10),
        ('JSON.parse("true", function(k, v) { return v; })', 10),
        ('JSON.parse(\'{"__proto__": {"x": 1}}\')', 10),
        ("var a = []; a[0] = a; JSON.stringify(a)", 36),
        ("var o = {}; o.self = o; JSON.stringify(o)", 38),
        ("JSON.stringify({a: 1}, function(k, v) { return v; })", 14),
        ("JSON.stringify({a: 1, toJSON: function() { return 9; }})", 14),
    ]:
        yield source, ["unsupported", offset]
    yield 'JSON.parse("[".repeat(40) + "]".repeat(40))', ["limit", 0]
    # RegExp literals, constructor, properties, matching, and String RegExp methods
    for source, text in [
        ("typeof /abc/", "object"),
        ("JSON.stringify(/abc/gi)", "{}"),
        ('JSON.stringify({ r: /abc/ })', '{"r":{}}'),
        ("/abc/.source", "abc"),
        ("/(?:)/.source", "(?:)"),
        ('RegExp("").source', "(?:)"),
        ("RegExp().source", "(?:)"),
        ('RegExp("a/b").source', r"a\/b"),
        (r"/a\/b/.source", r"a\/b"),
        ("/abc/yusmig.flags", "gimsuy"),
        ("/abc/.flags", ""),
        ('let r = /a/gims; [r.global, r.ignoreCase, r.multiline, r.dotAll, r.unicode, r.sticky].join(",")', "true,true,true,true,false,false"),
        ('let r = /a/uy; [r.global, r.ignoreCase, r.multiline, r.dotAll, r.unicode, r.sticky].join(",")', "false,false,false,false,true,true"),
        ("(/abc/gi).toString()", "/abc/gi"),
        ('RegExp("a/b", "myg").toString()', r"/a\/b/gmy"),
        ("RegExp().toString()", "/(?:)/"),
        ('let r1 = /abc/g; let r2 = RegExp(r1, "i"); [r1 === r2, r2.source, r2.flags].join("|")', "false|abc|i"),
        (r'/\b\w+\b/.exec("  hello_42! ")[0]', "hello_42"),
        ('/[a-f]+/i.exec("0xBEEF")[0]', "BEEF"),
        ('/([^a-z]+)/i.exec("abc123XYZ")[0]', "123"),
        ('/[a-z0-9_]+/.exec("$$abc_123!!")[0]', "abc_123"),
        ('/[^0-9]+/.exec("123abc456")[0]', "abc"),
        (r'/[\d_]+/.exec("aa12_34bb")[0]', "12_34"),
        (r'/\d+/.exec("x9876y")[0]', "9876"),
        (r'/\w+/.exec("--foo_99--")[0]', "foo_99"),
        ('/cat|dog|bird/.exec("my dog runs")[0]', "dog"),
        ('/a|ab/.exec("ab")[0]', "a"),
        ('/(a|ab)c/.exec("abc")[0]', "abc"),
        (r'let m = /(\d{4})-(\d{2})-(\d{2})/.exec("date: 2026-12-31!"); [m[0], m[1], m[2], m[3], m.index, m.input, m.length].join("|")',
         "2026-12-31|2026|12|31|6|date: 2026-12-31!|4"),
        ('let m = /(?:foo)(bar)/.exec("foobar"); [m[0], m[1], m.length].join("|")', "foobar|bar|2"),
        ('let m = /(a)(b)?(c)/.exec("ac"); [m[0], m[1], String(m[2]), m[3], m.length].join("|")', "ac|a|undefined|c|4"),
        (r'RegExp("(a+)\\1").exec("aaab")[0]', "aa"),
        (r'RegExp("([a-z])\\1+").exec("abcccd")[0]', "ccc"),
        (r'RegExp("(\\1a|b)+").exec("ba")[0]', "ba"),
        ('/a+?/.exec("aaaa")[0]', "a"),
        ('/a{2,4}/.exec("aaaaa")[0]', "aaaa"),
        ('/a{2,4}?/.exec("aaaaa")[0]', "aa"),
        ('/<.*>/.exec("<a><b>")[0]', "<a><b>"),
        ('/<.*?>/.exec("<a><b>")[0]', "<a>"),
        ('let m = /(a*)*/.exec("a"); [m[0], m[1]].join("|")', "a|a"),
        ('let m = /(?:(a)|(b))*/.exec("ab"); [m[0], String(m[1]), m[2]].join("|")', "ab|undefined|b"),
        ('/foo(?=bar)/.exec("foobar")[0]', "foo"),
        ('/foo(?!bar)/.exec("foobaz")[0]', "foo"),
        ('let m = /(?=(a+))a*b/.exec("aaab"); [m[0], m[1]].join("|")', "aaab|aaa"),
        (r'let r = /\d+/g; let out = []; let m; while ((m = r.exec("a1b22c333")) !== null) { out.push(m[0] + "@" + m.index + ":" + r.lastIndex); } out.push("end=" + r.lastIndex); out.join(",")',
         "1@1:2,22@3:5,333@6:9,end=0"),
        ('let r = /a/y; r.lastIndex = 1; let m1 = r.exec("ba"); let l1 = r.lastIndex; let m2 = r.exec("ba"); [m1[0], l1, String(m2), r.lastIndex].join("|")',
         "a|2|null|0"),
        ('let r = /a/g; r.lastIndex = 4; let idx = "abca".search(r); [idx, r.lastIndex].join(",")', "0,4"),
        (r'let m = "a1b2".match(/\d/); [m[0], m.index, m.input].join("|")', "1|1|a1b2"),
        (r'"a1b22c333".match(/\d+/g).join(",")', "1,22,333"),
        ('"ab".match(/a*/g).join("|")', "a||"),
        ('"foo bar foo".replace("foo", "baz")', "baz bar foo"),
        ('"foo bar foo".replaceAll("foo", "baz")', "baz bar baz"),
        ('"ab".replaceAll("", "-")', "-a-b-"),
        ('"foo bar foo".replace(/foo/g, "baz")', "baz bar baz"),
        ('"foo bar foo".replaceAll(/foo/g, "baz")', "baz bar baz"),
        (r'"a1b2".replace(/(\w)(\d)/g, "$2$1")', "1a2b"),
        (r'"hello world".replace(/world/, "[$&][$`][$\'][$$]")', "hello [world][hello ][][$]"),
        (r'"2026-12-31".replace(/(\d{4})-(\d{2})-(\d{2})/, "$3/$2/$1")', "31/12/2026"),
        ('"a\\nb\\n".replace(/^/gm, ">")', ">a\n>b\n>"),
        (r'"foo-bar".replace(/\b/g, "|")', "|foo|-|bar|"),
        ('let r = /a/y; r.lastIndex = 1; let s = "bab".replace(r, "X"); [s, r.lastIndex].join("|")', "bXb|2"),
        (r'"a1b22c333d".split(/\d+/).join("|")', "a|b|c|d"),
        (r'"a1b22c".split(/(\d+)/).join("|")', "a|1|b|22|c"),
        (r'"a, b; c".split(/\s*[,;]\s*/).join("|")', "a|b|c"),
        (r'"a, b, c".split(/,\s*/, 2).join("|")', "a|b"),
        ('"abc".split(/(?:)/).join("|")', "a|b|c"),
        ('"ab".split(/(x)?/).map(x => x === undefined ? "U" : x).join("|")', "a|U|b"),
        # ES2018 RegExp named capture groups: (?<name>...), \k<name>, match.groups, $<name>
        (r'let m = /(?<y>\d{4})-(?<m>\d{2})-(?<d>\d{2})/.exec("2027-01-02"); `${m[0]}|${m[1]}|${m.groups.y}|${m.groups.m}|${m.groups.d}`', "2027-01-02|2027|2027|01|02"),
        (r'let m = "2027-01-02".match(/(?<y>\d{4})-(?<m>\d{2})/); `${m.groups.y}/${m.groups.m}|${m.index}`', "2027/01|0"),
        (r'let m = /(?<a>x)?(?<b>y)/.exec("y"); `${m.groups.a}|${m.groups.b}`', "undefined|y"),
        (r'let m = /(?<$a_1>\w+)-\k<$a_1>/.exec("foo-foo"); `${m[0]}|${m.groups.$a_1}`', "foo-foo|foo"),
        (r'let m = /\k<a>(?<a>x)/.exec("x"); `${m[0]}|${m.groups.a}`', "x|x"),
        (r'let m = /(?<\u0061>x)\k<\u{61}>/.exec("xx"); `${m[0]}|${m.groups.a}`', "xx|x"),
        (r'let { first, second } = /(?<first>\w+) (?<second>\w+)/.exec("hello world").groups; `${second},${first}`', "world,hello"),
        (r'"2027-01-02".replace(/(?<y>\d{4})-(?<m>\d{2})-(?<d>\d{2})/, "$<m>/$<d>/$<y>")', "01/02/2027"),
        (r'"a1 b2".replaceAll(/(?<l>[a-z])(?<n>\d)/g, "$<n>$<l>")', "1a 2b"),
        (r'"a".replace(/(?<a>a)/, "[$<missing>]")', "[]"),
        (r'"b".replace(/(?<a>a)?(?<b>b)/, "[$<a>][$<b>]")', "[][b]"),
        (r'"a".replace(/(a)/, "$<a>")', "$<a>"),
        (r'"a".replace(/(?<a>a)/, "$<unterminated")', "$<unterminated"),
        (r'let r = new RegExp("(?<tag>[a-z]+)=\\k<tag>"); r.exec("ab=ab").groups.tag', "ab"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, expected in [
        ("/abc/ === /abc/", "false"),
        ("let r = /abc/; r === r", "true"),
        ("let r1 = /abc/g; let r2 = RegExp(r1); r1 === r2", "true"),
        ("Boolean(/a/)", "true"),
        ("!/a/", "false"),
        ('/a.c/.test("a\\nc")', "false"),
        ('/a.c/s.test("a\\nc")', "true"),
        ('/^abc$/m.test("x\\nabc\\ny")', "true"),
        (r'/\bcat\b/.test("the cat sat")', "true"),
        (r'/\bcat\b/.test("concat")', "false"),
        ('/hello/i.test("HeLLo")', "true"),
        (r'RegExp("(a)\\1", "i").test("aA")', "true"),
        ('/^(?=.*[a-z])(?=.*[0-9]).{4,}$/.test("ab12")', "true"),
        ('/^(?=.*[a-z])(?=.*[0-9]).{4,}$/.test("abcd")', "false"),
        ('/foo(?=bar)/.exec("foobaz")', "null"),
        (r'"abc".match(/\d+/g)', "null"),
        (r'Object.getPrototypeOf(/(?<a>x)/.exec("x").groups) === null', "true"),
        (r'/(a)/.exec("a").groups === undefined', "true"),
        (r'/(?<w>[a-z]+)-\k<w>/i.test("AbC-aBc")', "true"),
        (r'/(?<w>[a-z]+)-\k<w>/.test("abc-def")', "false"),
        (r'/\k<a>(?<a>x)/.test("x")', "true"),
        (r'/\k/.test("k") && /\k<a>/.test("k<a>")', "true"),
        (r'/[\k]/.test("k")', "true"),
    ]:
        yield source, expected
    for source, number in [
        ("/abc/.lastIndex", 0.0),
        ("let r = /a/g; r.lastIndex = 5; r.lastIndex", 5.0),
        ('"hello world".search(/wor/)', 6.0),
        ('"hello world".search(/XYZ/)', -1.0),
        ('"hello".search()', 0.0),
        ('"".split(/(?:)/).length', 0.0),
    ]:
        yield source, pack(">d", number).hex()
    for source, offset in [
        ('RegExp("a", "gg")', 6),
        ('RegExp("a", "dd")', 6),
        ('RegExp("a", "z")', 6),
        ('RegExp("a", "v")', 6),
        ('RegExp("[")', 6),
        ('RegExp("(a")', 6),
        ('RegExp("*a")', 6),
        ('RegExp("[z-a]")', 6),
        ('RegExp("a{3,2}")', 6),
        ('RegExp("(?<=a)+")', 6),
        ('RegExp("(?<!a)*")', 6),
        ('RegExp("(?<a>a)(?<a>b)")', 6),
        (r'RegExp("(?<a>a)\\k<b>")', 6),
        (r'RegExp("\\k<a>", "u")', 6),
        ('RegExp("(?<>a)")', 6),
        (r'RegExp("\\p{ASCII}", "u")', 6),
        ('"abc".replaceAll(/a/, "b")', 16),
        ('"abc".replace(/a/, x => x)', 13),
        ("let r = /a/g; r.lastIndex = -1", 26),
        ("let r = /a/g; r.lastIndex = 1.5", 26),
        (r'/(a)\1/.test("aa")', 0),
    ]:
        yield source, ["unsupported", offset]
    yield '/(a+)+b/.test("aaaaaaaaaaaaaaaaaaaaaaaaa")', ["limit", 0]
    # ES2018 RegExp lookbehind assertions ((?<=...), (?<!...)) and ES2022 /d match indices
    for source, text in [
        (r'/(?<=a)b/.exec("ab")[0]', "b"),
        (r'/(?<!a)b/.exec("cb")[0]', "b"),
        (r'/(?<=foo)bar/.exec("foobar")[0]', "bar"),
        (r'/(?<=\$)\d+/.exec("price: $42")[0]', "42"),
        (r'/(?<!\$)\d+/.exec("$10 and 25")[0]', "0"),
        (r'let m = /(?<=(\d+)(\d+))$/.exec("1234"); m[1] + ":" + m[2]', "1:234"),
        (r'let m = /(?<=(\d+?)(\d+))$/.exec("1234"); m[1] + ":" + m[2]', "1:234"),
        (r'let m = /(?<=(\d+))(\d+)/.exec("1234"); m[0] + ":" + m[1] + ":" + m[2]', "234:1:234"),
        (r'let m = new RegExp("(?<=\\1(\\w))").exec("aa"); m.index + ":" + m[1]', "2:a"),
        (r'let m = new RegExp("(?<=(\\w))\\1").exec("abba"); m[0] + ":" + m[1] + ":" + m.index', "b:b:2"),
        (r'let m = /(?<=\k<ch>(?<ch>\w))/.exec("aa"); m.index + ":" + m.groups.ch', "2:a"),
        (r'let m = /(?<=(a|ab))c/.exec("abc"); m[1]', "ab"),
        (r'let m = /(?<=(ab|b))c/.exec("abc"); m[1]', "ab"),
        (r'/(?<!foo|bar)baz/.exec("quxbaz")[0]', "baz"),
        (r'let m = /(?<=(?<prefix>[a-z]+)-)(?<num>\d+)/i.exec("ID-99"); m.groups.prefix + ":" + m.groups.num', "ID:99"),
        (r'/(?<=^a)b/.exec("ab")[0]', "b"),
        (r'/(?<=\bfoo )bar/.exec("foo bar")[0]', "bar"),
        (r'"a1 b2 a3".replace(/(?<=a)\d/g, "X")', "aX b2 aX"),
        (r'"foo1 bar2 foo3".match(/(?<=foo)\d/g).join(",")', "1,3"),
        (r'/a/ygusmid.flags', "dgimsuy"),
        (r'/a/ygusmid.toString()', "/a/dgimsuy"),
        (r'new RegExp("a", "ygd").flags', "dgy"),
        (r'let m = /(a)(b)?/d.exec("xxa"); m.indices[0][0] + "," + m.indices[0][1] + "|" + m.indices[1][0] + "," + m.indices[1][1] + "|" + (m.indices[2] === undefined) + "|" + (m.indices.groups === undefined)', "2,3|2,3|true|true"),
        (r'let m = /(?<first>a)(?<opt>b)?/d.exec("xxa"); m.indices.groups.first[0] + "," + m.indices.groups.first[1] + "|" + (m.indices.groups.opt === undefined) + "|" + (m.indices.groups.first === m.indices[1]) + "|" + (Object.getPrototypeOf(m.indices.groups) === null)', "2,3|true|true|true"),
        (r'let m = "hello 123 world".match(/(?<w>\w+)\s+(?<n>\d+)/d); m.indices[0][0] + "," + m.indices[0][1] + "|" + m.indices.groups.w[0] + "," + m.indices.groups.w[1] + "|" + m.indices.groups.n[0] + "," + m.indices.groups.n[1]', "0,9|0,5|6,9"),
        (r'let m = /(?<=(?<cur>[$#]))(?<amt>\d+)/d.exec("cost: $450!"); m.indices[0][0] + "," + m.indices[0][1] + "|" + m.indices.groups.cur[0] + "," + m.indices.groups.cur[1] + "|" + m.indices.groups.amt[0] + "," + m.indices.groups.amt[1]', "7,10|6,7|7,10"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, number in [
        (r'/(?<=foo)bar/.exec("foobar").index', 3.0),
        (r'/(?<!foo)bar/.exec("foobar bazbar").index', 10.0),
        (r'/(?<=a|ab)c/.exec("abc").index', 2.0),
    ]:
        yield source, pack(">d", number).hex()
    for source, expected in [
        (r'/(?<=a)b/.exec("cb") === null', "true"),
        (r'/(?<!a)b/.exec("ab") === null', "true"),
        (r'/(?<!foo|foobar)baz/.exec("foobarbaz") === null', "true"),
        (r'/(?<=^a)b/.exec("xab") === null', "true"),
        (r'/(?<=\bfoo )bar/.exec("xfoo bar") === null', "true"),
        (r'let m = /(?<!(a))b/.exec("cb"); m[1] === undefined', "true"),
        (r'/a/d.hasIndices', "true"),
        (r'/a/.hasIndices', "false"),
        (r'new RegExp("a", "dg").hasIndices', "true"),
        (r'let m = /(a)(b)?/.exec("a"); m.indices === undefined', "true"),
    ]:
        yield source, expected
    # Braceless single-statement control-flow bodies (if/else/while/do-while/for/for-in/for-of/for-await-of).
    for source, number in [
        ("let r = 0; if (true) r = 1; r", 1.0),
        ("let r = 0; if (false) r = 1; r", 0.0),
        ("let r = 0; if (true) r = 1; else r = 2; r", 1.0),
        ("let r = 0; if (false) r = 1; else r = 2; r", 2.0),
        ("let r = 0; if (false) r = 1; else if (true) r = 2; else r = 3; r", 2.0),
        ("let r = 0; if (false) r = 1; else if (false) r = 2; else r = 3; r", 3.0),
        ("let r = 0; if (false) r = 1; else if (false) r = 2; r", 0.0),
        ("let r = 0; if (true) if (false) r = 1; else r = 2; r", 2.0),
        ("let r = 0; if (false) if (true) r = 1; else r = 2; r", 0.0),
        ("let r = 0; if (false) if (true) r = 1; else r = 2; else r = 3; r", 3.0),
        ("let r = 0; if (true) if (true) r = 1; else r = 2; else r = 3; r", 1.0),
        ("let r = 0; if (true) { r = 1; } else r = 2; r", 1.0),
        ("let r = 0; if (false) { r = 1; } else r = 2; r", 2.0),
        ("let r = 0; if (true) r = 1; else { r = 2; } r", 1.0),
        ("let r = 0; if (false) r = 1; else { r = 2; } r", 2.0),
        ("let i = 0, s = 0; while (i < 5) s += ++i; s", 15.0),
        ("let i = 0, s = 0; do s += ++i; while (i < 5); s", 15.0),
        ("let i = 0; do i++; while (false) i += 10; i", 11.0),
        ("let i = 0, s = 0; do if (i % 2 === 0) s += i; while (++i < 6); s", 6.0),
        ("let i = 0, s = 0; do if (i % 2 === 0) s += i; else s += 100; while (++i < 4); s", 202.0),
        ("let s = 0; for (let i = 1; i <= 5; i++) s += i; s", 15.0),
        ("let s = 0; for (let i = 0; i < 6; i++) if (i === 3) continue; else if (i === 5) break; else s += i; s", 7.0),
        ("let s = 0; for (const v of [10, 20, 30]) s += v; s", 60.0),
        ("let s = 0; for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) if (i === j) s += 1; s", 3.0),
        ("function f(x) { if (x > 0) return x } f(7)", 7.0),
        ("let r = 0; if (true) r = 42", 42.0),
        ("let r = 0; if (true) r = 1\nelse r = 2\nr", 1.0),
        ("let s = 0, i = 0; while (i < 3) try { i++; if (i === 2) throw 10; s += i; } catch (e) { s += e; } s", 14.0),
        ("let s = 0, i = 0; while (i < 2) try { i++; } catch (e) {} finally { s += 5; } s", 10.0),
        ("let r = 0; if (true) switch (2) { case 1: r = 1; break; case 2: r = 20; break; } r", 20.0),
        ("if (true) var x = 9; x", 9.0),
        ("let f; if (true) f = x => x + 1; f(41)", 42.0),
        ("let f; if (true) f = x => x + 1\nf(41)", 42.0),
        ("var let = 5; if (true) let = 9; let", 9.0),
        ("var let = 7; if (true) let\nvar y = 3; let + y", 10.0),
        ("let n = 0; while (++n < 4) if (n === 2) ; n", 4.0),
        ("function g() { let i = 0; while (i < 10) { i++; if (i === 4) break } return i } g()", 4.0),
    ]:
        yield source, pack(">d", number).hex()
    for source, text in [
        ("let out = ''; for (let k in {a:1, b:2, c:3}) out += k; out", "abc"),
        ("function f(x) { if (x > 0) return x * 2; return -1; } f(5) + ',' + f(-3)", "10,-1"),
        ("function f(x) { if (x > 0) return x\nelse return 0 } f(4) + ',' + f(-1)", "4,0"),
        ("let r = 0; try { if (true) throw 'boom'; } catch (e) { r = e; } r", "boom"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("if (true) const x = 1;", 10),
        ("if (true) class C {}", 10),
        ("if (true) let x = 1;", 14),
        ("if (true) let[0] = 1;", 13),
        ("if (true) let\n[0] = 1;", 14),
        ("if (true) async function f() {}", 10),
        ("if (true) async function* f() {}", 10),
        ("if (true) function* f() {}", 10),
        ("'use strict'; if (true) function f() {}", 24),
        ("while (false) function f() {}", 14),
        ("for (;;) function f() {}", 9),
        ("do function f() {} while (false);", 3),
        ("if (true) x = 1 else y = 2;", 16),
        ("do x = 1 while (false);", 9),
        ("do x = 1", 8),
        ("if (true) }", 10),
    ]:
        yield source, ["invalid", offset]
    # ES6 destructuring assignment expressions & bare for-in / for-of patterns.
    for source, text in [
        ("let a = 1, b = 2; [a, b] = [b, a]; `${a},${b}`", "2,1"),
        ("let a, b; [, a, , b] = [1, 2, 3, 4]; `${a},${b}`", "2,4"),
        ("let a, b, c; [a = 1, b = a + 2, c = 9] = [undefined, 10]; `${a},${b},${c}`", "1,10,9"),
        ("let a = 1; [a = 5] = [null]; String(a)", "null"),
        ("let a, r; [a, ...r] = [1, 2, 3, 4]; `${a}:${r.join('-')}`", "1:2-3-4"),
        ("let a, r; [a, ...r] = [1]; `${a}:${r.length}`", "1:0"),
        ("let a, b; [...[a, b]] = [7, 8, 9]; `${a},${b}`", "7,8"),
        ('let a, b, r; [a, b, ...r] = "hello"; `${a}|${b}|${r.join("")}`', "h|e|llo"),
        ('let a, b, r; [a, b, ...r] = "A\\uD83D\\uDE00B"; `${a.length},${b.length},${r.join("")}`', "1,2,B"),
        ("let a, b; ({ a = 10, b = a + 5 } = {}); `${a},${b}`", "10,15"),
        ("let a, b; ({ a = 10, b = a + 5 } = { a: 3 }); `${a},${b}`", "3,8"),
        ('let x, y, z; ({ a: x, "b-c": y, 0: z } = { a: 1, "b-c": 2, 0: 3 }); `${x},${y},${z}`', "1,2,3"),
        ('let a, b, rest, k = "x"; ({ a, [k]: b, ...rest } = { a: 1, x: 2, y: 3, z: 4 }); `${a},${b},${Object.keys(rest).join(",")}:${rest.y},${rest.z}`', "1,2,y,z:3,4"),
        ("let a, rest; ({ 0: a, ...rest } = [10, 20, 30]); `${a}:${rest[1]},${rest[2]},${0 in rest}`", "10:20,30,false"),
        ('let a, rest; ({ 0: a, ...rest } = "abc"); `${a}:${rest[1]}${rest[2]},${0 in rest}`', "a:bc,false"),
        ("let x, y, r; ([{ a: [x, y = 9] }, ...r] = [{ a: [4] }, 5, 6]); `${x},${y},${r.join('-')}`", "4,9,5-6"),
        ("let a, b, c, d; let ret = ([a, b] = [c, d] = [3, 4]); `${a},${b},${c},${d},${ret[0] + ret[1]}`", "3,4,3,4,7"),
        ('let o = {}; [o.a, o["b"]] = [11, 22]; `${o.a},${o.b}`', "11,22"),
        ("let arr = [1, 2]; [arr[0], arr[1]] = [arr[1], arr[0]]; arr.join(',')", "2,1"),
        ("let log = []; let o = {}; function lhs(n) { log.push('L' + n); return o; } function key(n) { log.push('K' + n); return 'k' + n; } function def(n) { log.push('D' + n); return n * 10; } [lhs(1)[key(1)] = def(1), lhs(2)[key(2)] = def(2)] = [undefined, 5]; `${log.join(',')}|${o.k1},${o.k2}`", "L1,K1,D1,L2,K2|10,5"),
        ("let log = []; let o = {}; function pk(n) { log.push('P' + n); return 'p' + n; } function lhs(n) { log.push('L' + n); return o; } function lk(n) { log.push('K' + n); return 'k' + n; } function def(n) { log.push('D' + n); return n * 10; } ({ [pk(1)]: lhs(1)[lk(1)] = def(1), [pk(2)]: lhs(2)[lk(2)] = def(2) } = { p2: 99 }); `${log.join(',')}|${o.k1},${o.k2}`", "P1,L1,K1,D1,P2,L2,K2|10,99"),
        ("let length, first; ({ length, 0: first } = [10, 20, 30]); `${length},${first}`", "3,10"),
        ('let length, ch; ({ length, 1: ch } = "abc"); `${length},${ch}`', "3,b"),
        ("let source, flags; ({ source, flags } = /ab/gi); `${source},${flags}`", "ab,gi"),
        ("let a, o = {}; [(a), (o.x)] = [7, 8]; `${a},${o.x}`", "7,8"),
        ("function f(n) { return n * 2; } let a, b; ({ a = f(3), b = f(a) } = {}); `${a},${b}`", "6,12"),
        ('let a, b, out = ""; for ([a, b] of ["xy", "zw"]) { out += b + a; } out', "yxwz"),
        ('let c0, c1, out = ""; for ([c0, c1] in { ab: 1, cd: 2 }) { out += c1 + c0; } out', "badc"),
        ("let o = { x: 0, y: 0 }, s = 0; for ([o.x, o.y] of [[1, 2], [3, 4]]) { s += o.x + o.y; } `${s}:${o.x},${o.y}`", "10:3,4"),
        ("let o = {}; ({ a: o.a, ...o.rest } = { a: 1, b: 2, c: 3 }); `${o.a}:${o.rest.b},${o.rest.c}`", "1:2,3"),
        ("let o = {}; [o.head, ...o['tail']] = [1, 2, 3]; `${o.head}:${o.tail.join(',')}`", "1:2,3"),
        ("let a, b; ({ x: { a = 1, b = 2 } = {} } = {}); `${a},${b}`", "1,2"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, number in [
        ("let x = ([ ] = [1, 2]); x.length", 2.0),
        ("let a, b; ({ a, b } = { a: 10, b: 20 }); a + b", 30.0),
        ('let k = "foo", v; ({ [k]: v = 7 } = { foo: 42 }); v', 42.0),
        ('let k = "bar", v; ({ [k]: v = 7 } = { foo: 42 }); v', 7.0),
        ("let r = ({} = { a: 1 }); r.a", 1.0),
        ("let a, b; let r = ([a, b] = [10, 20]); r[0] + r[1] + a + b", 60.0),
        ("let re = /a/g; [re.lastIndex] = [5]; re.lastIndex", 5.0),
        ("let a, b, s = 0; for ([a, b] of [[1, 2], [3, 4]]) { s += a * 10 + b; } s", 46.0),
        ("let a, b, s = 0; for ({ a, b = 10 } of [{ a: 1 }, { a: 2, b: 3 }]) { s += a * 100 + b; } s", 313.0),
        ("function d(x) { return x + 100; } let a, b, s = 0; for ([a, b = d(a)] of [[1], [2, 3]]) { s += a + b; } s", 107.0),
    ]:
        yield source, pack(">d", number).hex()
    for source, offset in [
        ("({ a = 1 });", 10),
        ("[{ a = 1 }];", 11),
        ("({ a = 1 } + 1);", 11),
        ("[1] = [2];", 1),
        ("[a + b] = [1];", 3),
        ("[...a, b] = [1];", 5),
        ("[...a,] = [1];", 5),
        ("[...a = 1] = [1];", 6),
        ("({ a: 1 } = {});", 6),
        ("({ ...a, b } = {});", 7),
        ("({ ...a, } = {});", 7),
        ("({ ...[a] } = {});", 6),
        ("({ ...{ a } } = {});", 6),
        ("({ ...a = 1 } = {});", 8),
        ("([a]) = [1];", 6),
        ("({ a }) = {};", 8),
        ("[(a = 1)] = [1];", 4),
        ('"use strict"; [eval] = [1];', 15),
        ('"use strict"; ({ a: arguments } = {});', 20),
        ("[a, b] += [1, 2];", 7),
        ("for ([a] = [1] of []) {}", 15),
        ("for ([1] of []) {}", 6),
        ("for ({ a = 1 } = {} of []) {}", 20),
        ("let x = { a = 1 };", 17),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("let a; [a] = null;", 7),
        ("let a; [a] = undefined;", 7),
        ("let a; [a] = 42;", 7),
        ("let a; ({ a } = null);", 8),
        ("let a; ({ a } = undefined);", 8),
        ("const c = 1; [c] = [2];", 14),
        ("const c = 1; ({ c } = { c: 2 });", 16),
        ("let a; [a] = [1]; ({ x: undeclared } = { x: 2 });", 24),
    ]:
        yield source, ["unsupported", offset]
    # ES6 prototypes, new constructors, instanceof, Object.create/getPrototypeOf/setPrototypeOf,
    # Object.prototype.hasOwnProperty/isPrototypeOf, and Function.prototype.call/apply/bind.
    for source, number in [
        ("let p = { a: 1, b: 2 }; let c = Object.create(p); c.a + c.b", 3),
        ("let p = { a: 1 }; let c = Object.create(p); c.a = 9; p.a * 10 + c.a", 19),
        ("let p = { a: 1 }; let c = Object.create(p); p.a = 7; c.a", 7),
        ("let a = { x: 1 }; let b = Object.create(a); b.y = 2; let c = Object.create(b); c.z = 3; c.x * 100 + c.y * 10 + c.z", 123),
        ("let o = Object.create(null); o.x = 5; o.x", 5),
        ("let p = { a: 1 }; let c = Object.create(p); delete c.a; c.a", 1),
        ("let p = { a: 1 }; let c = Object.create(p); c.a = 2; delete c.a; c.a", 1),
        ("function Point(x, y) { this.x = x; this.y = y; } let p = new Point(3, 4); p.x * 10 + p.y", 34),
        ("function Box() { this.v = 7; } let b = new Box; b.v", 7),
        ("function Counter(n) { this.n = n; } Counter.prototype.inc = function(d) { this.n += d; return this.n; }; let c = new Counter(10); c.inc(5) + c.inc(2)", 32),
        ("function F(x) { this.x = x; return 42; } (new F(5)).x", 5),
        ("function F(x) { this.x = x; return 'ignored'; } (new F(5)).x", 5),
        ("function F(x) { this.x = x; return null; } (new F(5)).x", 5),
        ("function F(x) { this.x = x; return { y: 99 }; } let o = new F(5); o.y * 10 + (o.x ?? 0)", 990),
        ("function F() { return [1, 2, 3]; } (new F()).length", 3),
        ("function F() { return function() { return 8; }; } (new F())()", 8),
        ("let ns = { C: function(v) { this.v = v; } }; (new ns.C(12)).v", 12),
        ("function Pair(a, b) { this.sum = a + b; } let xs = [10, 20]; (new Pair(...xs)).sum", 30),
        ("function A() { return function(k) { return k * 2; }; } new A()(9)", 18),
        ("function Outer() { this.v = 3; } function Inner() { return Outer; } let C = new Inner(); (new C()).v", 3),
        ("let a = new Array(10, 20, 30); a.length * 100 + a[0] + a[2]", 340),
        ("function add(a, b) { return this.base + a + b; } add.call({ base: 100 }, 20, 3)", 123),
        ("function add(a, b) { return this.base + a + b; } add.apply({ base: 100 }, [20, 3])", 123),
        ("function add(a, b) { return this.base + a + b; } add.apply({ base: 100 }, { 0: 20, 1: 3, length: 2 })", 123),
        ("function f(a) { return a === undefined ? 1 : 2; } f.apply(null, null) * 10 + f.apply(null, undefined)", 11),
        ("Math.max.apply(null, [3, 9, 2, 7])", 9),
        ("Math.max.call(null, 3, 9, 2, 7)", 9),
        ("function f(a, b, c) { return this.x + a * 100 + b * 10 + c; } let g = f.bind({ x: 1000 }, 2); g(3, 4)", 1234),
        ("function f(a, b, c) { return this.x + a * 100 + b * 10 + c; } let g = f.bind({ x: 1000 }, 2).bind({ x: 9999 }, 3); g(4)", 1234),
        ("function f() { return this.v; } let g = f.bind({ v: 42 }); g.call({ v: 99 })", 42),
        ("let max10 = Math.max.bind(null, 10); max10(5) * 100 + max10(25)", 1025),
        ("function Pair(a, b) { this.a = a; this.b = b; } let P1 = Pair.bind({ a: 999 }, 7); let p = new P1(8); p.a * 10 + p.b", 78),
        ("'use strict'; function f() { return this; } f.call(42)", 42),
        ("let o = { x: 5, f: function() { return (() => this.x).call({ x: 99 }); } }; o.f()", 5),
        ("Function.prototype.call.call(function(a) { return this.v + a; }, { v: 30 }, 12)", 42),
    ]:
        yield source, pack(">d", number).hex()
    for source, text in [
        ("function F() {} let s = ''; for (let k in F.prototype) { s += k; } s", ""),
        ("function Animal(name) { this.name = name; } Animal.prototype.kind = 'animal'; function Dog(name) { Animal.call(this, name); } Dog.prototype = Object.create(Animal.prototype); Dog.prototype.constructor = Dog; Dog.prototype.bark = function() { return this.name + ':' + this.kind; }; let d = new Dog('rex'); d.bark()", "rex:animal"),
        ("let gp = { a: 1, b: 2 }; let p = Object.create(gp); p.b = 20; p.c = 3; let c = Object.create(p); c.d = 4; let keys = ''; for (let k in c) { keys += k; } keys", "dbca"),
        ("let p = { a: 1 }; let c = Object.create(p); c.b = 2; Object.keys(c).join(',')", "b"),
        ("function add(a, b) { return this.k + a + b; } [1, 2, 3].map(add.bind({ k: 100 }, 10)).join(',')", "111,112,113"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, flag in [
        ("let p = { a: 1 }; let c = Object.create(p); Object.getPrototypeOf(c) === p", "true"),
        ("let o = {}; Object.getPrototypeOf(o) === Object.prototype", "true"),
        ("Object.getPrototypeOf(Object.prototype) === null", "true"),
        ("Object.getPrototypeOf([]) === Array.prototype", "true"),
        ("Object.getPrototypeOf(Array.prototype) === Object.prototype", "true"),
        ("Object.getPrototypeOf(function(){}) === Function.prototype", "true"),
        ("Object.getPrototypeOf(Function.prototype) === Object.prototype", "true"),
        ("Object.getPrototypeOf(/a/) === RegExp.prototype", "true"),
        ("Object.getPrototypeOf(RegExp.prototype) === Object.prototype", "true"),
        ("let o = Object.create(null); Object.getPrototypeOf(o) === null", "true"),
        ("let o = Object.create(null); 'toString' in o", "false"),
        ("let o = Object.create(null); 'hasOwnProperty' in o", "false"),
        ("let o = Object.create(null); o.hasOwnProperty === undefined", "true"),
        ("let p1 = { x: 1 }; let p2 = { x: 2 }; let c = Object.create(p1); Object.setPrototypeOf(c, p2) === c && c.x === 2 && Object.getPrototypeOf(c) === p2", "true"),
        ("let c = { a: 1 }; Object.setPrototypeOf(c, null); Object.getPrototypeOf(c) === null && !('hasOwnProperty' in c)", "true"),
        ("let p = { a: 1 }; let c = Object.create(p); c.b = 2; c.hasOwnProperty('b') && !c.hasOwnProperty('a') && ('a' in c)", "true"),
        ("let o = Object.create(null); o.k = 1; Object.prototype.hasOwnProperty.call(o, 'k') && !Object.prototype.hasOwnProperty.call(o, 'missing')", "true"),
        ("let o = { hasOwnProperty: 99, x: 1 }; Object.prototype.hasOwnProperty.call(o, 'x') && !Object.prototype.hasOwnProperty.call(o, 'y')", "true"),
        ("let a = [10, , 30]; Object.prototype.hasOwnProperty.call(a, 0) && !Object.prototype.hasOwnProperty.call(a, 1) && Object.prototype.hasOwnProperty.call(a, 'length')", "true"),
        ("let a = { x: 1 }; let b = Object.create(a); let c = Object.create(b); a.isPrototypeOf(c) && b.isPrototypeOf(c) && !c.isPrototypeOf(a) && !a.isPrototypeOf(a)", "true"),
        ("Object.prototype.isPrototypeOf({}) && Object.prototype.isPrototypeOf([]) && Object.prototype.isPrototypeOf(function(){}) && !Object.prototype.isPrototypeOf(Object.create(null)) && !Object.prototype.isPrototypeOf(42)", "true"),
        ("Array.prototype.isPrototypeOf([]) && !Array.prototype.isPrototypeOf({})", "true"),
        ("Function.prototype.isPrototypeOf(function(){}) && !Function.prototype.isPrototypeOf({})", "true"),
        ("function F() {} let o = new F(); Object.getPrototypeOf(o) === F.prototype && F.prototype.constructor === F && o.constructor === F", "true"),
        ("function F() {} F.prototype.hasOwnProperty('constructor') && Object.keys(F.prototype).length === 0", "true"),
        ("function F() {} let custom = { tag: 77 }; F.prototype = custom; let o = new F(); Object.getPrototypeOf(o) === custom && o.tag === 77", "true"),
        ("function F() {} F.prototype = 42; let o = new F(); Object.getPrototypeOf(o) === Object.prototype", "true"),
        ("function F() {} F.prototype = null; let o = new F(); Object.getPrototypeOf(o) === Object.prototype", "true"),
        ("let o = new Object(); typeof o === 'object' && Object.getPrototypeOf(o) === Object.prototype", "true"),
        ("let x = { a: 1 }; new Object(x) === x && Object(x) === x", "true"),
        ("let a = new Array(3); a.length === 3 && !(0 in a) && !(2 in a)", "true"),
        ("let a = new Array('hi'); a.length === 1 && a[0] === 'hi'", "true"),
        ("let r = new RegExp('a+', 'g'); r.test('baaa') && r.lastIndex === 4", "true"),
        ("function A() {} function B() {} B.prototype = Object.create(A.prototype); let b = new B(); (b instanceof B) && (b instanceof A) && (b instanceof Object) && !(b instanceof Array)", "true"),
        ("([] instanceof Array) && ([] instanceof Object) && !([] instanceof Function)", "true"),
        ("(function(){} instanceof Function) && (function(){} instanceof Object) && !(function(){} instanceof Array)", "true"),
        ("(/abc/ instanceof RegExp) && (/abc/ instanceof Object)", "true"),
        ("!(Object.create(null) instanceof Object)", "true"),
        ("!(42 instanceof Object) && !('s' instanceof Object) && !(null instanceof Object) && !(undefined instanceof Object)", "true"),
        ("(Object instanceof Function) && (Function instanceof Object) && (Function instanceof Function) && !(Object.prototype instanceof Object)", "true"),
        ("(Math instanceof Object) && !(Math instanceof Function)", "true"),
        ("function F() {} let o = new F(); let B = F.bind(null); o instanceof B", "true"),
        ("function F() {} let o = new F(); F.prototype = {}; !(o instanceof F)", "true"),
        ("!(42 instanceof (() => {}))", "true"),
        ("function Pair(a, b) { this.a = a; this.b = b; } let P1 = Pair.bind(null, 7); let p = new P1(8); p instanceof Pair && p instanceof P1", "true"),
        ("Function.prototype() === undefined", "true"),
        ("typeof Function.prototype === 'function'", "true"),
        ("typeof Function === 'function'", "true"),
    ]:
        yield source, flag
    for source, offset in [
        ("let f = () => {}; new f()", 18),
        ("new Math.max()", 0),
        ("new (123)()", 4),
        ("let x = 1; new x()", 11),
        ("let a = {}; let b = Object.create(a); Object.setPrototypeOf(a, b)", 59),
        ("let a = {}; Object.setPrototypeOf(a, a)", 33),
        ("Object.create(42)", 13),
        ("Object.create()", 7),
        ("Object.getPrototypeOf(null)", 21),
        ("Object.getPrototypeOf(undefined)", 21),
        ("({}) instanceof 123", 5),
        ("({}) instanceof (() => {})", 5),
        ("function F() {} F.prototype = 42; ({}) instanceof F", 39),
        ("function F() {} F.prototype = null; ({}) instanceof F", 41),
        ("let f = () => {}; let b = f.bind(null); new b()", 40),
        ("new Array(-1)", 0),
        ("let f = function() {}; f.apply(null, 42)", 30),
    ]:
        yield source, ["unsupported", offset]
    # ES6 class declarations, expressions, extends, super, static and prototype methods
    for source, number in [
        ("class A { constructor(x) { this.x = x; } getX() { return this.x; } } new A(42).getX()", 42),
        ("class A { constructor(a, b = 10) { this.sum = a + b; } } new A(5).sum", 15),
        ("class A { static id(x) { return x + 1; } } A.id(9)", 10),
        ("class A { m() { return 1; } ; ; n() { return 2; } } let a = new A(); a.m() + a.n()", 3),
        ("class A { static() { return 1; } get() { return 2; } set() { return 3; } async() { return 4; } } let a = new A(); a.static() + a.get() + a.set() + a.async()", 10),
        ("class A { static static() { return 10; } static constructor() { return 20; } } A.static() + A.constructor()", 30),
        ("class A { m() { return 1; } m() { return 2; } } new A().m()", 2),
        ("class Base { constructor(x) { this.x = x; } val() { return this.x; } } class Sub extends Base { constructor(x, y) { super(x); this.y = y; } val() { return super.val() + this.y; } } new Sub(10, 5).val()", 15),
        ("class Base { constructor(a, b) { this.s = a + b; } } class Sub extends Base {} new Sub(3, 4).s", 7),
        ("class A { m() { return 1; } } class B extends A { m() { return super.m() + 2; } } class C extends B { m() { return super.m() + 3; } } new C().m()", 6),
        ("class A { static s() { return 7; } } class B extends A {} B.s()", 7),
        ("class A { m() { return this.k; } } class B extends A { constructor() { super(); this.k = 9; } callM(name) { return super[name](); } } new B().callM('m')", 9),
        ("class A { static f(x) { return x * 3; } } class B extends A { static g(k, x) { return super[k](x); } } B.g('f', 7)", 21),
        ("class Base { constructor(x) { this.x = x; } } class Sub extends Base { constructor(x) { let f = () => super(x); f(); } } new Sub(99).x", 99),
        ("class Base { m() { return this.x * 2; } } class Sub extends Base { constructor(x) { super(); this.x = x; } f() { let g = () => super.m(); return g(); } } new Sub(6).f()", 12),
        ("class Base { constructor(x) { this.x = x; } } class Sub extends Base { constructor(x) { if (x > 0) { super(x); } else { super(0); } } } new Sub(5).x + new Sub(-3).x", 5),
        ("class Base { constructor(x) { this.x = x; } } class Sub extends Base { constructor() { return { x: 77 }; } } new Sub().x", 77),
        ("class Base { constructor(x) { this.x = x; } } class Sub extends Base { constructor(x) { super(x); return undefined; } } new Sub(12).x", 12),
        ("class Base { constructor(x) { this.x = x; } } class Sub extends Base { constructor(x) { return super(x); } } new Sub(15).x", 15),
        ("class Base { constructor(...args) { this.n = args.length; } } class Sub extends Base { constructor(...args) { super(...args, 99); } } new Sub(1, 2).n", 3),
        ("class Base { m() { return 1; } } class Sub extends Base { m() { try { return super.m() + 10; } finally {} } } new Sub().m()", 11),
        ("class Base { constructor(x) { this.x = x; } } class Sub extends Base { constructor(x) { try { super(x); } catch (e) {} } } new Sub(21).x", 21),
        ("let C = class { constructor(a) { this.a = a; } }; new C(8).a", 8),
        ("class A {} A = 123; A", 123),
        ("function F(x) { this.x = x; } F.prototype.inc = function() { return this.x + 1; }; class S extends F { inc() { return super.inc() * 10; } } new S(4).inc()", 50),
        ("class A extends class B { m() { return 5; } } { m() { return super.m() + 1; } } new A().m()", 6),
        ("function makeBase(v) { return class { val() { return v; } }; } class D extends makeBase(33) { val() { return super.val() + 1; } } new D().val()", 34),
        ("let C = class { constructor(a, b) { this.s = a + b; } }; let B = C.bind(null, 10); new B(5).s", 15),
        ("class A { m(x) { return this.v + x; } } new A().m.call({ v: 10 }, 7)", 17),
        ("1; class A {}", 1),
        ("class Base { m() { return 1; } } class Sub extends Base { m() { return super.m(); } } Base.prototype.m = function() { return 9; }; new Sub().m()", 9),
    ]:
        yield source, pack(">d", number).hex()
    for source, text in [
        ("class A {} typeof A", "function"),
        ("class A { static tag() { return 'A'; } } class B extends A { static tag() { return super.tag() + 'B'; } } B.tag()", "AB"),
        ("let C = class Named { m() { return typeof Named; } }; new C().m()", "function"),
        ("let x = 'outer'; class A { m() { return x; } } { let x = 'inner'; new A().m() }", "outer"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, flag in [
        ("class A {} let a = new A(); (a instanceof A) && (a instanceof Object) && (A instanceof Function)", "true"),
        ("class A {} class B extends A {} let b = new B(); (b instanceof B) && (b instanceof A) && (Object.getPrototypeOf(B) === A) && (Object.getPrototypeOf(B.prototype) === A.prototype)", "true"),
        ("class A { m() {} } A.prototype.constructor === A && Object.keys(A.prototype).length === 0", "true"),
        ("class A { static s() {} } Object.keys(A).length === 0 && Object.hasOwn(A, 's') && Object.hasOwn(A, 'prototype') && !Object.hasOwn(A, 'missing')", "true"),
        ("class A {} A.x = 42; Object.keys(A).length === 1 && Object.keys(A)[0] === 'x' && Object.values(A)[0] === 42", "true"),
        ("class A { m() { return 1; } } A.prototype.m.prototype === undefined && !Object.hasOwn(A.prototype.m, 'prototype')", "true"),
        ("class A {} A.x = 42; ('x' in A) && (A.x === 42)", "true"),
        ("class A {} class B extends A {} A.k = 5; ('k' in B) && (B.k === 5)", "true"),
        ("let C = class Named { static who() { return Named === C; } }; C.who()", "true"),
        ("class NullBase extends null { constructor() { return { ok: 1 }; } } Object.getPrototypeOf(NullBase.prototype) === null && new NullBase().ok === 1", "true"),
        ("class ObjSub extends Object { tag() { return 42; } } let o = new ObjSub(); (o instanceof ObjSub) && (o instanceof Object) && (o.tag() === 42)", "true"),
    ]:
        yield source, flag
    for source, offset in [
        ("class A { constructor() {} constructor() {} }", 38),
        ("class A { static prototype() {} }", 17),
        ("class A { m() { super(); } }", 21),
        ("class A { constructor() { super(); } }", 31),
        ("class A { m() { return 010; } }", 24),
        ("class A { m() { let arguments = 1; } }", 20),
        ("class A {} class A {}", 17),
        ("class A extends B { m() { super(); } }", 31),
        ("function f() { super.x; }", 15),
        ("super.x;", 0),
        ("class A { constructor(a, a) {} }", 25),
        ("class A { m(a, a) {} }", 15),
        ("class A { static constructor() {} constructor() {} constructor() {} }", 62),
        ("class {}", 6),
        ("class A extends {}", 18),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("class A {} A()", 12),
        ("class A { m() {} } new A.prototype.m()", 19),
        ("class Base {} class Sub extends Base { constructor() { this.x = 1; super(); } } new Sub()", 55),
        ("class Base {} class Sub extends Base { constructor() { super(); super(); } } new Sub()", 64),
        ("class Base {} class Sub extends Base { constructor() {} } new Sub()", 58),
        ("class Base {} class Sub extends Base { constructor() { return 42; } } new Sub()", 70),
        ("class Base {} class Sub extends Base { constructor() { super.x; super(); } } new Sub()", 61),
        ("let x = A; class A {}", 8),
        ("class A {} A.prototype = {};", 23),
        ("let C = class Named { m() { Named = 1; } }; new C().m()", 28),
        ("class A extends 42 {}", 16),
        ("let C = class Named {}; Named", 24),
        ("class A { m() {} } ({}) instanceof A.prototype.m", 24),
    ]:
        yield source, ["unsupported", offset]
    # Error and NativeError constructors, prototypes, Error.prototype.toString, ES2022 cause, and subclassing
    for source, text in [
        ("new Error('boom').toString()", "Error: boom"),
        ("Error('boom').toString()", "Error: boom"),
        ("new Error().toString()", "Error"),
        ("new Error(undefined).toString()", "Error"),
        ("new Error('').toString()", "Error"),
        ("new Error(42).toString()", "Error: 42"),
        ("new Error(null).toString()", "Error: null"),
        ("new TypeError('bad type').toString()", "TypeError: bad type"),
        ("TypeError('no new').toString()", "TypeError: no new"),
        ("new TypeError().toString()", "TypeError"),
        ("new ReferenceError('missing').toString()", "ReferenceError: missing"),
        ("new RangeError('bounds').toString()", "RangeError: bounds"),
        ("new SyntaxError('parse').toString()", "SyntaxError: parse"),
        ("new URIError('uri').toString()", "URIError: uri"),
        ("new EvalError('eval').toString()", "EvalError: eval"),
        ("Error.prototype.name + ',' + TypeError.prototype.name + ',' + ReferenceError.prototype.name + ',' + RangeError.prototype.name + ',' + SyntaxError.prototype.name + ',' + URIError.prototype.name + ',' + EvalError.prototype.name", "Error,TypeError,ReferenceError,RangeError,SyntaxError,URIError,EvalError"),
        ("Error.prototype.toString.call({ name: 'Custom', message: 'hi' })", "Custom: hi"),
        ("Error.prototype.toString.call({ name: '', message: 'only msg' })", "only msg"),
        ("Error.prototype.toString.call({ name: 'OnlyName', message: '' })", "OnlyName"),
        ("Error.prototype.toString.call({ name: '', message: '' })", ""),
        ("Error.prototype.toString.call({})", "Error"),
        ("Error.prototype.toString.call({ name: undefined, message: 'm' })", "Error: m"),
        ("Error.prototype.toString.call({ name: 'N', message: undefined })", "N"),
        ("Error.prototype.toString.call(Error.prototype)", "Error"),
        ("Error.prototype.toString.call(TypeError.prototype)", "TypeError"),
        ("let out = ''; try { throw new TypeError('bad input'); } catch (e) { if (e instanceof TypeError && e instanceof Error) { out = e.toString(); } } out", "TypeError: bad input"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, flag in [
        ("typeof Error === 'function' && typeof Error.prototype === 'object' && typeof TypeError === 'function' && typeof TypeError.prototype === 'object'", "true"),
        ("let e = new Error(); !Object.hasOwn(e, 'message') && !Object.hasOwn(e, 'name') && e.name === 'Error' && e.message === '' && ('message' in e) && ('name' in e)", "true"),
        ("let e = new Error('hi'); Object.hasOwn(e, 'message') && !Object.hasOwn(e, 'name') && Object.keys(e).length === 0", "true"),
        ("let e = new Error(undefined); !Object.hasOwn(e, 'message') && e.message === ''", "true"),
        ("let e = new Error(''); Object.hasOwn(e, 'message') && e.message === ''", "true"),
        ("let e = new TypeError('x'); (e instanceof TypeError) && (e instanceof Error) && (e instanceof Object) && !(e instanceof RangeError)", "true"),
        ("let e = new RangeError('x'); (e instanceof RangeError) && (e instanceof Error) && !(e instanceof TypeError)", "true"),
        ("let e = new ReferenceError('x'); (e instanceof ReferenceError) && (e instanceof Error)", "true"),
        ("let e = new SyntaxError('x'); (e instanceof SyntaxError) && (e instanceof Error)", "true"),
        ("let e = new URIError('x'); (e instanceof URIError) && (e instanceof Error)", "true"),
        ("let e = new EvalError('x'); (e instanceof EvalError) && (e instanceof Error)", "true"),
        ("Object.getPrototypeOf(Error) === Function.prototype && Object.getPrototypeOf(TypeError) === Error && Object.getPrototypeOf(RangeError) === Error && Object.getPrototypeOf(SyntaxError) === Error", "true"),
        ("Object.getPrototypeOf(Error.prototype) === Object.prototype && Object.getPrototypeOf(TypeError.prototype) === Error.prototype && Object.getPrototypeOf(ReferenceError.prototype) === Error.prototype", "true"),
        ("Error.prototype.constructor === Error && TypeError.prototype.constructor === TypeError && RangeError.prototype.constructor === RangeError", "true"),
        ("Error.prototype.message === '' && TypeError.prototype.message === '' && Error.prototype.toString === TypeError.prototype.toString", "true"),
        ("Error.prototype.isPrototypeOf(new TypeError('x')) && TypeError.prototype.isPrototypeOf(new TypeError('x')) && !RangeError.prototype.isPrototypeOf(new TypeError('x'))", "true"),
        ("let root = new Error('root'); let e = new Error('outer', { cause: root }); Object.hasOwn(e, 'cause') && Object.keys(e).length === 0 && e.cause === root && e.cause.message === 'root'", "true"),
        ("let e = new Error('m', { cause: undefined }); Object.hasOwn(e, 'cause') && e.cause === undefined", "true"),
        ("let e = new Error('m', {}); !Object.hasOwn(e, 'cause')", "true"),
        ("let e = new Error('m', 42); !Object.hasOwn(e, 'cause')", "true"),
        ("class AppError extends Error {} let e = new AppError('failed'); (e instanceof AppError) && (e instanceof Error) && (Object.getPrototypeOf(AppError) === Error) && (e.toString() === 'Error: failed')", "true"),
        ("class CustomErr extends TypeError { constructor(m, code) { super(m); this.name = 'CustomErr'; this.code = code; } fmt() { return '[' + this.code + '] ' + super.toString(); } } let e = new CustomErr('oops', 404); (e instanceof CustomErr) && (e instanceof TypeError) && (e instanceof Error) && e.fmt() === '[404] CustomErr: oops'", "true"),
        ("class Sub1 extends Error {} class Sub2 extends Sub1 { tag() { return 'ok:' + this.message; } } let e = new Sub2('deep', { cause: 7 }); (e instanceof Sub2) && (e instanceof Sub1) && (e instanceof Error) && e.tag() === 'ok:deep' && e.cause === 7", "true"),
    ]:
        yield source, flag
    for source, offset in [
        ("Error.prototype.toString.call(null)", 29),
        ("Error.prototype.toString.call(undefined)", 29),
        ("Error.prototype.toString.call(42)", 29),
        ("Error.prototype.toString.call('str')", 29),
        ("Error.prototype.toString.call(true)", 29),
    ]:
        yield source, ["unsupported", offset]
    # ES6 Map and Set collections, SameValueZero, iterators, forEach, for..of, spread, Array.from, and subclassing
    for source, text in [
        ("let m = new Map([['a', 1], ['b', 2], ['c', 3]]); m.set('b', 20); [...m.keys()].join(',') + ':' + [...m.values()].join(',')", "a,b,c:1,20,3"),
        ("let m = new Map([['a', 1], ['b', 2], ['c', 3]]); m.delete('b'); m.set('b', 99); [...m.keys()].join(',') + ':' + [...m.values()].join(',')", "a,c,b:1,3,99"),
        ("let m = new Map([['a', 1], ['b', 2], ['c', 3]]); let out = ''; for (const [k, v] of m) { out += k + '=' + v + ';'; } out", "a=1;b=2;c=3;"),
        ("let m = new Map([['a', 1], ['b', 2], ['c', 3]]); let keys = ''; for (const k of m.keys()) { if (k === 'c') { break; } keys += k; } keys", "ab"),
        ("let m = new Map([['a', 1], ['b', 2]]); let out = ''; for (const [k, v] of m.entries()) { out += k + v; } out", "a1b2"),
        ("let m = new Map([['a', 1], ['b', 2]]); let ctx = { p: '>' }; let out = ''; m.forEach(function(v, k, self) { if (self !== m) { throw 'bad'; } out += this.p + k + ':' + v + ' '; }, ctx); out", ">a:1 >b:2 "),
        ("let m = new Map([['a', 1], ['b', 2]]); let out = ''; m.forEach((v, k) => { out += k; if (k === 'a') { m.delete('b'); m.set('c', 3); } }); out", "ac"),
        ("let m = new Map([['a', 10], ['b', 20]]); Array.from(m, ([k, v]) => k + v).join(',')", "a10,b20"),
        ("let m = new Map([['a', 1], ['b', 2]]); Array.from(m.keys()).join('-') + '/' + Array.from(m.values()).join('-')", "a-b/1-2"),
        ("function f(a, b) { return a + ':' + b; } f(...new Map([['x', 1], ['y', 2]]).keys())", "x:y"),
        ("let s = new Set('abca'); [...s].join(',') + ':' + s.size", "a,b,c:3"),
        ("let s = new Set(['a', 'b']); let out = ''; s.forEach((v, k, self) => { if (v !== k || self !== s) { throw 'bad'; } out += v; }); out", "ab"),
        ("let s = new Set([2, 4, 6]); Array.from(s, x => x * 10).join(',')", "20,40,60"),
        ("let m = new Map([['a', 1], ['b', 2]]); let s = new Set(m.keys()); [...s].join(',')", "a,b"),
        ("let m = new Map(); m.set('greeting', 'hello' + ' ' + 'world'); m.get('greeting') + '!'", "hello world!"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, number in [
        ("let m = new Map([['a', 1], ['b', 2], ['c', 3]]); let sum = 0; for (const v of m.values()) { if (v === 2) { continue; } sum += v; } sum", 4),
        ("let s = new Set([1, 2, 3]); let sum = 0; for (const x of s) { sum += x; } sum", 6),
        ("function add3(a, b, c) { return a + b + c; } add3(...new Set([10, 20, 10, 30]))", 60),
    ]:
        yield source, pack(">d", number).hex()
    for source, flag in [
        ("let m = new Map(); m.size === 0 && typeof m === 'object' && (m instanceof Map) && (m instanceof Object) && !(m instanceof Set)", "true"),
        ("new Map(null).size === 0 && new Map(undefined).size === 0", "true"),
        ("let m = new Map([['a', 1], ['b', 2], ['a', 3]]); m.size === 2 && m.get('a') === 3 && m.get('b') === 2 && m.get('c') === undefined", "true"),
        ("let m = new Map(); let r = m.set('k', 42); r === m && m.size === 1 && m.has('k') && !m.has('other') && m.get('k') === 42", "true"),
        ("let m = new Map([['x', 1], ['y', 2]]); let d1 = m.delete('x'); let d2 = m.delete('x'); d1 === true && d2 === false && m.size === 1 && !m.has('x') && m.has('y')", "true"),
        ("let m = new Map([['a', 1], ['b', 2]]); let c = m.clear(); c === undefined && m.size === 0 && !m.has('a') && !m.has('b')", "true"),
        ("let m = new Map(); m.set(NaN, 'nan'); m.has(NaN) && m.get(0/0) === 'nan' && m.size === 1", "true"),
        ("let m = new Map(); m.set(-0, 'zero'); m.has(+0) && m.get(0) === 'zero' && Object.is([...m.keys()][0], 0)", "true"),
        ("let m = new Map(); let o1 = {}; let o2 = {}; m.set(o1, 10); m.set(o2, 20); m.size === 2 && m.get(o1) === 10 && m.get(o2) === 20", "true"),
        ("let m = new Map(); m.set(null, 1).set(undefined, 2).set(true, 3).set(false, 4).set(0, 5).set('0', 6); m.size === 6 && m.get(null) === 1 && m.get(undefined) === 2 && m.get(true) === 3 && m.get(false) === 4 && m.get(0) === 5 && m.get('0') === 6", "true"),
        ("let m1 = new Map([['k1', 10], ['k2', 20]]); let m2 = new Map(m1); m1.set('k1', 99); m2.size === 2 && m2.get('k1') === 10 && m2.get('k2') === 20", "true"),
        ("let m1 = new Map([['x', 1], ['y', 2]]); let m2 = new Map(m1.entries()); m2.size === 2 && m2.get('x') === 1 && m2.get('y') === 2", "true"),
        ("let m = new Map([['a', 1], ['b', 2]]); let it = m.keys(); let r1 = it.next(); let r2 = it.next(); let r3 = it.next(); m.set('c', 3); let r4 = it.next(); r1.value === 'a' && !r1.done && r2.value === 'b' && !r2.done && r3.value === undefined && r3.done && r4.value === undefined && r4.done", "true"),
        ("let m = new Map([['a', 1]]); let it = m.entries(); let r1 = it.next(); m.set('b', 2); let r2 = it.next(); let r3 = it.next(); r1.value[0] === 'a' && r1.value[1] === 1 && r2.value[0] === 'b' && r2.value[1] === 2 && r3.done", "true"),
        ("let m = new Map([['a', 1], ['b', 2], ['c', 3]]); let it = m.values(); let r1 = it.next(); m.delete('b'); let r2 = it.next(); r1.value === 1 && r2.value === 3", "true"),
        ("let m = new Map([['a', 1], ['b', 2]]); let a = [...m]; a.length === 2 && a[0][0] === 'a' && a[0][1] === 1 && a[1][0] === 'b' && a[1][1] === 2", "true"),
        ("let s = new Set(); s.size === 0 && typeof s === 'object' && (s instanceof Set) && (s instanceof Object) && !(s instanceof Map)", "true"),
        ("new Set(null).size === 0 && new Set(undefined).size === 0", "true"),
        ("let s = new Set([1, 2, 1, 3, 2]); s.size === 3 && s.has(1) && s.has(2) && s.has(3) && !s.has(4)", "true"),
        ("let s = new Set('a\\u{1F600}b\\u{1F600}'); [...s].length === 3 && s.has('\\u{1F600}') && s.size === 3", "true"),
        ("let s = new Set(); let r = s.add(10); r === s && s.add(10).size === 1 && s.add(20).size === 2", "true"),
        ("let s = new Set([1, 2, 3]); let d1 = s.delete(2); let d2 = s.delete(2); d1 === true && d2 === false && s.size === 2 && [...s].join(',') === '1,3'", "true"),
        ("let s = new Set([1, 2]); let c = s.clear(); c === undefined && s.size === 0 && !s.has(1)", "true"),
        ("let s = new Set([NaN, NaN, -0, +0]); s.size === 2 && s.has(NaN) && s.has(0) && Object.is([...s][1], 0)", "true"),
        ("let s = new Set(); let o = {}; s.add(o).add(o).add({}); s.size === 2 && s.has(o)", "true"),
        ("Set.prototype.keys === Set.prototype.values", "true"),
        ("let s = new Set(['x', 'y']); let s2 = new Set(s); s.add('z'); s2.size === 2 && !s2.has('z')", "true"),
        ("let s = new Set([10, 20]); let e = [...s.entries()]; e.length === 2 && e[0][0] === 10 && e[0][1] === 10 && e[1][0] === 20 && e[1][1] === 20", "true"),
        ("let s = new Set([1, 2, 3]); let it = s.values(); let r1 = it.next(); s.add(4); let rest = [...it]; r1.value === 1 && rest.join(',') === '2,3,4'", "true"),
        ("Object.getPrototypeOf(new Map()) === Map.prototype && Object.getPrototypeOf(Map.prototype) === Object.prototype && Map.prototype.constructor === Map", "true"),
        ("Object.getPrototypeOf(new Set()) === Set.prototype && Object.getPrototypeOf(Set.prototype) === Object.prototype && Set.prototype.constructor === Set", "true"),
        ("Object.getPrototypeOf(Map) === Function.prototype && Object.getPrototypeOf(Set) === Function.prototype && typeof Map === 'function' && typeof Set === 'function'", "true"),
        ("JSON.stringify(new Map([['a', 1]])) === '{}' && JSON.stringify(new Set([1, 2])) === '{}'", "true"),
        ("Object.keys(new Map([['a', 1]])).length === 0 && Object.keys(new Set([1, 2])).length === 0", "true"),
        ("let m = new Map([['a', 1]]); m.extra = 99; m.extra === 99 && m.size === 1 && Object.keys(m).join(',') === 'extra'", "true"),
        ("let m = new Map(); let it = m.keys(); Object.getPrototypeOf(it) === Object.getPrototypeOf(m.values()) && Object.getPrototypeOf(it) === Object.getPrototypeOf(m.entries())", "true"),
        ("let s = new Set(); let it = s.values(); Object.getPrototypeOf(it) === Object.getPrototypeOf(s.keys()) && Object.getPrototypeOf(it) === Object.getPrototypeOf(s.entries())", "true"),
        ("class MyMap extends Map {} let m = new MyMap([['a', 1]]); (m instanceof MyMap) && (m instanceof Map) && (Object.getPrototypeOf(MyMap) === Map) && m.size === 1 && m.get('a') === 1", "true"),
        ("class TaggedMap extends Map { constructor(entries, tag) { super(entries); this.tag = tag; } sum() { let t = 0; for (const [, v] of this) { t += v; } return t; } } let m = new TaggedMap([['a', 3], ['b', 4]], 'ok'); (m instanceof TaggedMap) && (m instanceof Map) && m.tag === 'ok' && m.sum() === 7", "true"),
        ("class MySet extends Set { hasAny(xs) { for (const x of xs) { if (this.has(x)) { return true; } } return false; } } let s = new MySet([1, 2]); (s instanceof MySet) && (s instanceof Set) && s.hasAny([5, 2]) && !s.hasAny([5, 6])", "true"),
        ("[...new Map()].length === 0 && [...new Set()].length === 0 && Array.from(new Map()).length === 0 && Array.from(new Set()).length === 0", "true"),
    ]:
        yield source, flag
    for source, offset in [
        ("Map()", 3),
        ("Set()", 3),
        ("Map.prototype.size", 14),
        ("Set.prototype.size", 14),
        ("Object.create(Map.prototype).size", 29),
        ("let m = new Map(); m.size = 77", 26),
        ("let s = new Set(); s.size = 5", 26),
        ("Map.prototype.get.call({}, 'a')", 22),
        ("Map.prototype.set.call(new Set(), 'a', 1)", 22),
        ("Set.prototype.add.call(new Map(), 1)", 22),
        ("Set.prototype.has.call({}, 1)", 22),
        ("new Map([1])", 0),
        ("new Map(42)", 0),
        ("new Set(42)", 0),
        ("new Map().forEach(123)", 17),
        ("new Set().forEach(123)", 17),
        ("new Map().keys().next.call({})", 26),
    ]:
        yield source, ["unsupported", offset]
    # Property descriptors, Object.defineProperty/defineProperties/getOwnPropertyDescriptor/getOwnPropertyNames,
    # Object.fromEntries, Object.preventExtensions/seal/freeze, and Object.prototype.toString/propertyIsEnumerable
    for source, text in [
        ("let o = { b: 1, 2: 'two', 0: 'zero' }; Object.defineProperty(o, 'hidden', { value: 3 }); Object.defineProperty(o, '1', { value: 'one' }); Object.getOwnPropertyNames(o).join(',')", "0,1,2,b,hidden"),
        ("Object.getOwnPropertyNames([10, 20]).join(',')", "0,1,length"),
        ("Object.getOwnPropertyNames('ab').join(',')", "0,1,length"),
        ("Object.prototype.toString.call(undefined)", "[object Undefined]"),
        ("Object.prototype.toString.call(null)", "[object Null]"),
        ("Object.prototype.toString.call(true)", "[object Boolean]"),
        ("Object.prototype.toString.call(42)", "[object Number]"),
        ("Object.prototype.toString.call('hi')", "[object String]"),
        ("({}).toString()", "[object Object]"),
        ("Object.prototype.toString.call([])", "[object Array]"),
        ("Object.prototype.toString.call(function(){})", "[object Function]"),
        ("Object.prototype.toString.call(()=>{})", "[object Function]"),
        ("Object.prototype.toString.call(/a/)", "[object RegExp]"),
        ("Object.prototype.toString.call(new Error('x'))", "[object Error]"),
        ("Object.prototype.toString.call(new TypeError('x'))", "[object Error]"),
        ("class MyErr extends Error {} Object.prototype.toString.call(new MyErr())", "[object Error]"),
        ("Object.prototype.toString.call(Error.prototype)", "[object Object]"),
        ("Object.prototype.toString.call(Object.create(Error.prototype))", "[object Object]"),
        ("let e = new Error(); Object.setPrototypeOf(e, null); Object.prototype.toString.call(e)", "[object Error]"),
        ("Object.prototype.toString.call(new Map())", "[object Map]"),
        ("Object.prototype.toString.call(new Set())", "[object Set]"),
        ("Object.prototype.toString.call(new Map().keys())", "[object Map Iterator]"),
        ("Object.prototype.toString.call(new Set().values())", "[object Set Iterator]"),
        ("Object.prototype.toString.call(Object.create(Map.prototype))", "[object Map]"),
        ("let s = new Set(); Object.setPrototypeOf(s, null); Object.prototype.toString.call(s)", "[object Object]"),
        ("Object.prototype.toString.call(Math)", "[object Math]"),
        ("Object.prototype.toString.call(JSON)", "[object JSON]"),
        ("Object.prototype.toString.call(Object)", "[object Function]"),
        ("Object.prototype.toString.call(Array.prototype)", "[object Array]"),
        ("Object.prototype.toString.call(Function.prototype)", "[object Function]"),
        ("Object.prototype.toString.call(RegExp.prototype)", "[object Object]"),
        ("Object.prototype.toString.call(Object.create(null))", "[object Object]"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, flag in [
        ("let o = {}; let r = Object.defineProperty(o, 'a', { value: 42 }); let d = Object.getOwnPropertyDescriptor(o, 'a'); r === o && o.a === 42 && d.value === 42 && d.writable === false && d.enumerable === false && d.configurable === false && Object.keys(o).length === 0", "true"),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1, writable: true, enumerable: true, configurable: true }); o.a = 2; let d = Object.getOwnPropertyDescriptor(o, 'a'); o.a === 2 && d.value === 2 && d.writable && d.enumerable && d.configurable && Object.keys(o).join(',') === 'a'", "true"),
        ("let o = {}; Object.defineProperty(o, 'x', {}); let d = Object.getOwnPropertyDescriptor(o, 'x'); Object.hasOwn(o, 'x') && d.value === undefined && !d.writable && !d.enumerable && !d.configurable", "true"),
        ("let o = { a: 1 }; Object.defineProperty(o, 'a', { enumerable: false }); let d = Object.getOwnPropertyDescriptor(o, 'a'); d.value === 1 && d.writable === true && d.enumerable === false && d.configurable === true && Object.keys(o).length === 0", "true"),
        ("let o = {}; Object.defineProperty(o, 'x', { value: 10, writable: true, configurable: false }); Object.defineProperty(o, 'x', { value: 20, writable: false }); o.x === 20 && !Object.getOwnPropertyDescriptor(o, 'x').writable", "true"),
        ("let o = {}; Object.defineProperty(o, 'n', { value: NaN }); Object.defineProperty(o, 'n', { value: NaN }); Number.isNaN(o.n)", "true"),
        ("let o = { a: 1 }; Object.getOwnPropertyDescriptor(o, 'missing') === undefined && Object.getOwnPropertyDescriptor(Object.create(o), 'a') === undefined", "true"),
        ("let d1 = Object.getOwnPropertyDescriptor([10, 20], 1); let d2 = Object.getOwnPropertyDescriptor([10, 20], 'length'); d1.value === 20 && d1.writable && d1.enumerable && d1.configurable && d2.value === 2 && d2.writable && !d2.enumerable && !d2.configurable", "true"),
        ("let d1 = Object.getOwnPropertyDescriptor('hi', 0); let d2 = Object.getOwnPropertyDescriptor('hi', 'length'); d1.value === 'h' && !d1.writable && d1.enumerable && !d1.configurable && d2.value === 2 && !d2.writable && !d2.enumerable && !d2.configurable", "true"),
        ("Object.getOwnPropertyDescriptor(42, 'a') === undefined && Object.getOwnPropertyDescriptor(true, 'a') === undefined", "true"),
        ("let e = new Error('boom'); let d = Object.getOwnPropertyDescriptor(e, 'message'); d.value === 'boom' && d.writable && !d.enumerable && d.configurable", "true"),
        ("let dp = { value: 99, enumerable: true }; let desc = Object.create(dp); let o = {}; Object.defineProperty(o, 'k', desc); o.k === 99 && Object.keys(o).join(',') === 'k'", "true"),
        ("let o = {}; let r = Object.defineProperties(o, { a: { value: 1, enumerable: true }, b: { value: 2, writable: true } }); r === o && o.a === 1 && o.b === 2 && Object.keys(o).join(',') === 'a' && Object.getOwnPropertyNames(o).join(',') === 'a,b'", "true"),
        ("let p = { z: 9 }; let c = Object.create(p, { x: { value: 3, enumerable: true }, y: { value: 4 } }); Object.getPrototypeOf(c) === p && c.z === 9 && c.x === 3 && c.y === 4 && Object.keys(c).join(',') === 'x' && Object.getOwnPropertyNames(c).join(',') === 'x,y'", "true"),
        ("let o = Object.create(null, { a: { value: 7, enumerable: true } }); Object.getPrototypeOf(o) === null && o.a === 7", "true"),
        ("Object.getOwnPropertyNames(42).length === 0 && Object.getOwnPropertyNames(true).length === 0", "true"),
        ("let o = Object.fromEntries([['a', 1], ['b', 2], ['a', 3]]); o.a === 3 && o.b === 2 && Object.keys(o).join(',') === 'a,b'", "true"),
        ("let m = new Map([['x', 10], ['y', 20]]); let o = Object.fromEntries(m); o.x === 10 && o.y === 20 && Object.keys(o).join(',') === 'x,y'", "true"),
        ("let m = new Map([[1, 'one'], [2, 'two']]); let o = Object.fromEntries(m.entries()); o['1'] === 'one' && o['2'] === 'two'", "true"),
        ("let o = Object.fromEntries([{ 0: 'k', 1: 'v' }]); o.k === 'v'", "true"),
        ("Object.keys(Object.fromEntries([])).length === 0", "true"),
        ("let orig = { a: 1, b: 2 }; let copy = Object.fromEntries(Object.entries(orig)); copy.a === 1 && copy.b === 2 && copy !== orig", "true"),
        ("let o = { a: 1 }; let b0 = Object.isExtensible(o); let r = Object.preventExtensions(o); o.a = 2; delete o.a; b0 === true && r === o && !Object.isExtensible(o) && !Object.hasOwn(o, 'a')", "true"),
        ("let o = { a: 1 }; Object.preventExtensions(o); Object.setPrototypeOf(o, Object.prototype) === o", "true"),
        ("let o = { a: 1 }; let b0 = Object.isSealed(o); let r = Object.seal(o); o.a = 9; b0 === false && r === o && Object.isSealed(o) && !Object.isExtensible(o) && !Object.isFrozen(o) && o.a === 9 && !Object.getOwnPropertyDescriptor(o, 'a').configurable && Object.getOwnPropertyDescriptor(o, 'a').writable", "true"),
        ("let o = {}; Object.preventExtensions(o); Object.isSealed(o) && Object.isFrozen(o)", "true"),
        ("let o = { a: 1 }; let r = Object.freeze(o); r === o && Object.isFrozen(o) && Object.isSealed(o) && !Object.isExtensible(o) && !Object.getOwnPropertyDescriptor(o, 'a').writable && !Object.getOwnPropertyDescriptor(o, 'a').configurable", "true"),
        ("let o = { a: 1 }; Object.freeze(o); Object.defineProperty(o, 'a', { value: 1 }); o.a === 1", "true"),
        ("let o = { a: 1 }; Object.freeze(o); delete o.missing", "true"),
        ("Object.freeze(42) === 42 && Object.seal('hi') === 'hi' && Object.preventExtensions(null) === null && Object.freeze(undefined) === undefined", "true"),
        ("!Object.isExtensible(42) && !Object.isExtensible(null) && !Object.isExtensible(undefined) && Object.isSealed(42) && Object.isSealed(null) && Object.isFrozen('abc') && Object.isFrozen(undefined)", "true"),
        ("let o = { a: 1 }; Object.defineProperty(o, 'b', { value: 2, enumerable: false }); let c = Object.create(o); c.d = 3; o.propertyIsEnumerable('a') && !o.propertyIsEnumerable('b') && !o.propertyIsEnumerable('missing') && c.propertyIsEnumerable('d') && !c.propertyIsEnumerable('a')", "true"),
        ("[10, 20].propertyIsEnumerable(0) && ![10, 20].propertyIsEnumerable('length') && ![10, 20].propertyIsEnumerable(5)", "true"),
        ("Object.prototype.propertyIsEnumerable.call('ab', 0) && !Object.prototype.propertyIsEnumerable.call('ab', 2) && !Object.prototype.propertyIsEnumerable.call('ab', 'length')", "true"),
        ("let o = {}; ('toString' in o) && ('propertyIsEnumerable' in o) && o.toString === Object.prototype.toString", "true"),
        ("let v = 1; let o = {}; Object.defineProperty(o, 'x', { get: function() { return v * 2; }, set: function(n) { v = n + 10; }, enumerable: true, configurable: true }); let a = o.x; let r = (o.x = 5); a === 2 && r === 5 && v === 15 && o.x === 30", "true"),
        ("let log = ''; let o = {}; Object.defineProperty(o, 's', { set: function(v) { log = 'set:' + v; return 'ignored'; } }); let r = (o.s = 'hi'); r === 'hi' && log === 'set:hi' && o.s === undefined", "true"),
        ("let p = {}; Object.defineProperty(p, 'sum', { get: function() { return this.a + this.b; } }); let c = Object.create(p); c.a = 10; c.b = 32; c.sum === 42", "true"),
        ("let p = { _x: 0 }; Object.defineProperty(p, 'x', { get: function() { return this._x; }, set: function(v) { this._x = v * 3; } }); let c = Object.create(p); c._x = 1; Object.preventExtensions(c); c.x = 7; c.x === 21 && c._x === 21 && p._x === 0 && !Object.hasOwn(c, 'x')", "true"),
        ("let k = 'val'; let o = { _n: 5 }; Object.defineProperty(o, k, { get: function() { return this._n; }, set: function(v) { this._n = v; } }); let a = o[k]; let r = (o[k] = 99); a === 5 && r === 99 && o[k] === 99", "true"),
        ("let calls = 0; let o = { _n: 10 }; Object.defineProperty(o, 'n', { get: function() { calls++; return this._n; }, set: function(v) { calls += 10; this._n = v; } }); let r1 = (o.n += 5); let r2 = (o.n *= 2); r1 === 15 && r2 === 30 && o._n === 30 && calls === 22", "true"),
        ("let sets = 0; let o = { _a: 0, _b: 7, _c: null }; Object.defineProperty(o, 'a', { get: function() { return this._a; }, set: function(v) { sets++; this._a = v; } }); Object.defineProperty(o, 'b', { get: function() { return this._b; }, set: function(v) { sets++; this._b = v; } }); Object.defineProperty(o, 'c', { get: function() { return this._c; }, set: function(v) { sets++; this._c = v; } }); let r1 = (o.a ||= 4); let r2 = (o.b ||= 99); let r3 = (o.b &&= 8); let r4 = (o.c ??= 12); r1 === 4 && r2 === 7 && r3 === 8 && r4 === 12 && sets === 3 && o._a === 4 && o._b === 8 && o._c === 12", "true"),
        ("let o = { _x: 10 }; Object.defineProperty(o, 'x', { get: function() { return this._x; }, set: function(v) { this._x = v; } }); let a = o.x++; let b = ++o.x; let c = o['x']--; let d = --o['x']; a === 10 && b === 12 && c === 12 && d === 10 && o._x === 10", "true"),
        ("let got = 0; let o = {}; Object.defineProperty(o, 'x', { set: function(v) { got = v; } }); let r = o.x++; Number.isNaN(r) && Number.isNaN(got)", "true"),
        ("let o = { base: 100 }; Object.defineProperty(o, 'add', { get: function() { return function(a, b) { return this.base + a + b; }; } }); o.add(5, 7) === 112 && o['add'](1, 2) === 103", "true"),
        ("class Base { constructor(x) { this._x = x; } } Object.defineProperty(Base.prototype, 'val', { get: function() { return this._x * 2; } }); Object.defineProperty(Base.prototype, 'fn', { get: function() { return function(k) { return this._x + k; }; } }); class Sub extends Base { read() { return super.val + super['val'] + super.fn(3) + super['fn'](4); } } new Sub(10).read() === 67", "true"),
        ("let log = []; let src = { _a: 7 }; Object.defineProperty(src, 'a', { get: function() { log.push('ga'); return this._a; } }); Object.defineProperty(src, 'b', { get: function() { log.push('gb'); return undefined; } }); let dst = { _x: 0, _y: 0 }; Object.defineProperty(dst, 'x', { set: function(v) { log.push('sx:' + v); this._x = v; } }); Object.defineProperty(dst, 'y', { set: function(v) { log.push('sy:' + v); this._y = v; } }); ({ a: dst.x, b: dst.y = 99 } = src); dst._x === 7 && dst._y === 99 && log.join(',') === 'ga,sx:7,gb,sy:99'", "true"),
        ("let seen = []; let o = {}; Object.defineProperty(o, 'first', { set: function(v) { seen.push(v); } }); ([o.first] = [42]); seen.length === 1 && seen[0] === 42", "true"),
        ("let o = {}; Object.defineProperty(o, 'tag', { get: Object.prototype.toString }); let fn = function(m) { return this.n * m; }; let b = fn.bind({ n: 6 }, 7); Object.defineProperty(o, 'bound', { get: b }); o.tag === '[object Object]' && o.bound === 42", "true"),
        ("let o = {}; Object.defineProperty(o, 'boom', { get: function() { throw new RangeError('bad-get'); }, set: function(v) { throw new TypeError('bad-set:' + v); } }); let e1 = ''; let e2 = ''; try { o.boom; } catch (e) { e1 = e.name + ':' + e.message; } try { o.boom = 5; } catch (e) { e2 = e.name + ':' + e.message; } e1 === 'RangeError:bad-get' && e2 === 'TypeError:bad-set:5'", "true"),
        ("let g = function() { return 1; }; let s = function(v) {}; let o = {}; Object.defineProperty(o, 'a', { get: g, set: s, enumerable: true, configurable: true }); let d = Object.getOwnPropertyDescriptor(o, 'a'); d.get === g && d.set === s && d.enumerable === true && d.configurable === true && !Object.hasOwn(d, 'value') && !Object.hasOwn(d, 'writable')", "true"),
        ("let o = { _v: 3 }; Object.defineProperty(o, 'v', { get: function() { return this._v; }, set: function(n) { this._v = n; }, enumerable: false, configurable: true }); let ds = Object.getOwnPropertyDescriptors(o); let clone = Object.create(Object.getPrototypeOf(o), ds); clone.v = 9; ds._v.value === 3 && ds._v.writable && ds.v.enumerable === false && !Object.hasOwn(ds.v, 'value') && clone._v === 9 && o._v === 3", "true"),
        ("let da = Object.getOwnPropertyDescriptors([10, 20]); let ds = Object.getOwnPropertyDescriptors('hi'); da[0].value === 10 && da.length.value === 2 && !da.length.enumerable && ds[1].value === 'i' && !ds[1].writable && ds.length.value === 2 && Object.keys(Object.getOwnPropertyDescriptors(42)).length === 0", "true"),
        ("let o = { a: 5 }; Object.defineProperty(o, 'a', { get: function() { return 77; } }); let d1 = Object.getOwnPropertyDescriptor(o, 'a'); let v1 = o.a; Object.defineProperty(o, 'a', { value: 88, writable: true }); let d2 = Object.getOwnPropertyDescriptor(o, 'a'); v1 === 77 && d1.enumerable === true && d1.configurable === true && d1.set === undefined && o.a === 88 && d2.writable === true && d2.enumerable === true && !Object.hasOwn(d2, 'get')", "true"),
        ("let g = function() { return 3; }; let o = {}; Object.defineProperty(o, 'a', { get: g, enumerable: true, configurable: false }); Object.defineProperty(o, 'a', { get: g, set: undefined }); o.a === 3", "true"),
        ("let v = 1; let o = {}; Object.defineProperty(o, 'x', { get: function() { return v; }, set: function(n) { v = n; }, configurable: true }); Object.seal(o); let f1 = Object.isFrozen(o); o.x = 5; Object.freeze(o); o.x = 9; f1 === true && Object.isFrozen(o) && o.x === 9 && !Object.getOwnPropertyDescriptor(o, 'x').configurable", "true"),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true, configurable: true }); Object.defineProperty(o, 'b', { get: function() { return 2; }, enumerable: false, configurable: true }); let ok1 = ('a' in o) && Object.hasOwn(o, 'b') && Object.keys(o).join(',') === 'a' && o.propertyIsEnumerable('a') && !o.propertyIsEnumerable('b'); delete o.a; ok1 && !('a' in o)", "true"),
        ("let o = Object.create(null, { _n: { value: 4, writable: true }, dbl: { get: function() { return this._n * 2; }, set: function(v) { this._n = v / 2; }, enumerable: true } }); o.dbl = 18; o._n === 9 && o.dbl === 18 && Object.keys(o).join(',') === 'dbl'", "true"),
        ("const o = { base: 10, add(a, b) { return this.base + a + b; } }; o.add(3, 4) === 17", "true"),
        ('const k = "mul"; const o = { "a b"(x) { return x + 1; }, 0(x) { return x + 2; }, [k](a, b) { return a * b; } }; o["a b"](10) + o[0](20) + o.mul(3, 4) === 45', "true"),
        ("const o = { get() { return 11; }, set(v) { return v * 2; } }; o.get() + o.set(5) === 21", "true"),
        ("const o = { _v: 1, get v() { return this._v * 10; }, set v(x) { this._v = x + 1; } }; const a = o.v; o.v = 4; a === 10 && o.v === 50", "true"),
        ("const o = { _v: 2, set v(x) { this._v = x; }, get v() { return this._v + 5; } }; o.v = 8; o.v === 13", "true"),
        ('const o = { _x: 1, get "x y"() { return this._x; }, set "x y"(v) { this._x = v; }, get 0() { return this._x + 10; } }; o["x y"] = 7; o["x y"] === 7 && o[0] === 17', "true"),
        ('const k = "val"; const o = { _v: 3, get [k]() { return this._v * 2; }, set [k](n) { this._v = n; } }; const a = o.val; o.val = 9; a === 6 && o.val === 18', "true"),
        ("let calls = 0; const o = { get x() { return 1; }, set x(v) { calls++; }, x: 42 }; o.x === 42 && calls === 0", "true"),
        ("const o = { x: 1, get x() { return 99; } }; o.x === 99", "true"),
        ("const o = { m() { return 1; }, get a() { return 2; }, set a(v) {} }; const dm = Object.getOwnPropertyDescriptor(o, 'm'); const da = Object.getOwnPropertyDescriptor(o, 'a'); dm.writable && dm.enumerable && dm.configurable && typeof da.get === 'function' && typeof da.set === 'function' && da.enumerable && da.configurable", "true"),
        ("const p = { base: 100, get g() { return this.n + 1; }, f(x) { return x + this.base; } }; const o = { n: 5, base: 1, get val() { return super.g; }, callF(x) { return super.f(x); } }; Object.setPrototypeOf(o, p); o.val === 6 && o.callF(20) === 21", "true"),
        ("const o = { empty() {}, a: 1, get b() { return this.a; }, }; o.empty() === undefined && o.b === 1", "true"),
        ("const o = { _n: 5, get n() { return this._n; }, set n(v) { this._n = v; } }; o.n += 3; const post = o.n++; const pre = ++o.n; post === 8 && pre === 10 && o.n === 10", "true"),
        ("const o = { _x: 0, set a(v = 7) { this._x = v; }, set b({ k }) { this._x += k; } }; o.a = undefined; o.b = { k: 3 }; o._x === 10", "true"),
        ("const o = { make(x) { return { get v() { return x + 1; }, m(y) { return this.v + y; } }; } }; o.make(10).m(5) === 16", "true"),
        ("class Box { constructor(v) { this._v = v; } get v() { return this._v * 2; } set v(x) { this._v = x; } } const b = new Box(3); const a = b.v; b.v = 10; a === 6 && b.v === 20", "true"),
        ("class Counter { static get count() { return Counter._c; } static set count(v) { Counter._c = v; } } Counter._c = 4; Counter.count += 6; const p = Counter.count++; p === 10 && Counter.count === 11", "true"),
        ("class Base { constructor(v) { this._v = v; } get v() { return this._v; } set v(x) { this._v = x; } static get tag() { return this._t; } static set tag(x) { this._t = x; } } class Sub extends Base { get v() { return super.v + 100; } set v(x) { this._v = x * 2; } static full() { return super.tag + '!'; } } Base._t = 'ok'; const s = new Sub(5); s.v = 7; Sub.tag = 'hi'; s.v === 114 && Sub.tag === 'hi' && Sub.full() === 'hi!' && Base.tag === 'ok'", "true"),
        ("class C { get x() { return 1; } set x(v) {} static get y() { return 2; } } const dp = Object.getOwnPropertyDescriptor(C.prototype, 'x'); const ds = Object.getOwnPropertyDescriptor(C, 'y'); !dp.enumerable && dp.configurable && typeof dp.get === 'function' && typeof dp.set === 'function' && !ds.enumerable && ds.configurable && typeof ds.get === 'function' && ds.set === undefined", "true"),
        ("class C { get() { return 1; } set(v) { return v; } static get() { return 2; } static set(v) { return v + 1; } } const c = new C(); c.get() + c.set(3) + C.get() + C.set(4) === 11", "true"),
        ("class C { static get fn() { return function(x) { return x + this._k; }; } } C._k = 10; C.fn(5) === 15", "true"),
        ("class C { static set x(v) { C._x = v * 3; } } [C.x] = [9]; C._x === 27", "true"),
        ("typeof Symbol() === 'symbol' && typeof Symbol('a') === 'symbol' && Symbol('a') !== Symbol('a') && Boolean(Symbol()) && !Symbol() === false", "true"),
        ("const s = Symbol('x'); s === s && s == s && !(s !== s) && !(s != s) && Object.is(s, s) && !Object.is(s, Symbol('x')) && (s == 'x') === false && (s == undefined) === false && (s == null) === false", "true"),
        ("Symbol().description === undefined && Symbol(undefined).description === undefined && Symbol('').description === '' && Symbol('hi').description === 'hi' && Symbol(123).description === '123' && Symbol(null).description === 'null'", "true"),
        ("Symbol().toString() === 'Symbol()' && Symbol('hi').toString() === 'Symbol(hi)' && String(Symbol()) === 'Symbol()' && String(Symbol('w')) === 'Symbol(w)' && Symbol.prototype.toString.call(Symbol('c')) === 'Symbol(c)'", "true"),
        ("const s = Symbol('v'); s.valueOf() === s && Symbol.prototype.valueOf.call(s) === s && s[Symbol.toStringTag] === 'Symbol' && Symbol.prototype[Symbol.toStringTag] === 'Symbol' && Object.prototype.toString.call(s) === '[object Symbol]'", "true"),
        ("const a = Symbol.for('k'); const b = Symbol.for('k'); a === b && a !== Symbol('k') && a.description === 'k' && Symbol.keyFor(a) === 'k' && Symbol.keyFor(Symbol('k')) === undefined && Symbol.keyFor(Symbol.iterator) === undefined && Symbol.for() === Symbol.for('undefined') && Symbol.keyFor(Symbol.for('')) === ''", "true"),
        ("typeof Symbol.iterator === 'symbol' && Symbol.iterator.description === 'Symbol.iterator' && Symbol.toStringTag.description === 'Symbol.toStringTag' && Symbol.hasInstance.description === 'Symbol.hasInstance' && Symbol.isConcatSpreadable.description === 'Symbol.isConcatSpreadable' && Symbol.match.description === 'Symbol.match' && Symbol.matchAll.description === 'Symbol.matchAll' && Symbol.replace.description === 'Symbol.replace' && Symbol.search.description === 'Symbol.search' && Symbol.species.description === 'Symbol.species' && Symbol.split.description === 'Symbol.split' && Symbol.toPrimitive.description === 'Symbol.toPrimitive' && Symbol.unscopables.description === 'Symbol.unscopables' && Symbol.asyncIterator.description === 'Symbol.asyncIterator'", "true"),
        ("const s1 = Symbol('k'); const s2 = Symbol('k'); const o = { [s1]: 10, [s2]: 20, a: 1 }; o[s1] === 10 && o[s2] === 20 && (s1 in o) && !(Symbol('k') in o) && delete o[s2] && !(s2 in o) && o[s2] === undefined", "true"),
        ("const s = Symbol('n'); const o = {}; o[s] = 7; o[s] += 5; const post = o[s]++; const pre = ++o[s]; post === 12 && pre === 14 && o[s] === 14", "true"),
        ("const s = Symbol('m'); const a = Symbol('acc'); const o = { x: 5, _v: 3, [s](n) { return this.x + n; }, get [a]() { return this._v * 2; }, set [a](v) { this._v = v; } }; o[a] = 10; o[s](7) === 12 && o[a] === 20", "true"),
        ("const s = Symbol('p'); const p = { [s]: 55 }; const c = Object.create(p); (s in c) && !Object.hasOwn(c, s) && c[s] === 55", "true"),
        ("const s = Symbol('m'); class A {} A.prototype[s] = function() { return 10; }; class B extends A { f() { return super[s]() + 5; } } new B().f() === 15", "true"),
        ("const s = Symbol('fn'); function f() {} f[s] = 33; (s in f) && f[s] === 33 && Object.getOwnPropertySymbols(f).length === 1 && Object.getOwnPropertySymbols(f)[0] === s", "true"),
        ("const s1 = Symbol('a'); const s2 = Symbol('b'); const o = { x: 1, [s1]: 2, y: 3, [s2]: 4 }; let ks = ''; for (const k in o) { ks += k; } const syms = Object.getOwnPropertySymbols(o); Object.keys(o).join(',') === 'x,y' && Object.getOwnPropertyNames(o).join(',') === 'x,y' && ks === 'xy' && syms.length === 2 && syms[0] === s1 && syms[1] === s2", "true"),
        ("const s1 = Symbol('a'); const s2 = Symbol('b'); const o = { [s1]: 1 }; Object.defineProperty(o, s2, { value: 2, enumerable: false }); const c = Object.assign({}, o); const sp = { ...o }; c[s1] === 1 && !(s2 in c) && sp[s1] === 1 && !(s2 in sp)", "true"),
        ("const s = Symbol('k'); const o = {}; Object.defineProperty(o, s, { value: 9, writable: false, enumerable: true, configurable: true }); const d = Object.getOwnPropertyDescriptor(o, s); const ds = Object.getOwnPropertyDescriptors(o); d.value === 9 && !d.writable && d.enumerable && d.configurable && ds[s].value === 9 && o.hasOwnProperty(s) && o.propertyIsEnumerable(s) && Object.hasOwn(o, s)", "true"),
        ("const s = Symbol('k'); const o = Object.fromEntries([[s, 88], ['a', 1]]); Object.freeze(o); o[s] === 88 && o.a === 1 && Object.isFrozen(o) && !Object.getOwnPropertyDescriptor(o, s).writable && !Object.getOwnPropertyDescriptor(o, s).configurable", "true"),
        ("Object.prototype.toString.call({ [Symbol.toStringTag]: 'Custom' }) === '[object Custom]' && Object.prototype.toString.call(Object.create({ [Symbol.toStringTag]: 'Inherited' })) === '[object Inherited]' && Object.prototype.toString.call({ [Symbol.toStringTag]: 42 }) === '[object Object]' && Math[Symbol.toStringTag] === 'Math' && JSON[Symbol.toStringTag] === 'JSON' && new Map()[Symbol.toStringTag] === 'Map' && new Set()[Symbol.toStringTag] === 'Set' && (Symbol.toStringTag in Math) && (Symbol.toStringTag in new Map())", "true"),
        ("const s1 = Symbol('k'); const s2 = Symbol('k'); const m = new Map([[s1, 1], [s2, 2]]); const st = new Set([s1, s2, s1]); let sw = 0; switch (s2) { case s1: sw = 1; break; case s2: sw = 2; break; } m.get(s1) === 1 && m.get(s2) === 2 && m.size === 2 && st.size === 2 && st.has(s1) && sw === 2", "true"),
        ("const s = Symbol('k'); JSON.stringify(Symbol('x')) === undefined && JSON.stringify([1, Symbol('x'), 2]) === '[1,null,2]' && JSON.stringify({ a: 1, [s]: 2, b: Symbol('y') }) === '{\"a\":1}'", "true"),
        ("const s1 = Symbol('a'); const s2 = Symbol('b'); const o = { x: 1, [s1]: 10, [s2]: 20 }; const { [s1]: v, ...rest } = o; v === 10 && !(s1 in rest) && rest[s2] === 20 && rest.x === 1", "true"),
    ]:
        yield source, flag
    for source, offset in [
        ("({ get x(a) {} })", 9),
        ("({ get x(...a) {} })", 9),
        ("({ set x() {} })", 9),
        ("({ set x(...a) {} })", 9),
        ("({ set x(a, b) {} })", 10),
        ("({ set x(a,) {} })", 10),
        ("({ set x(a = 1, b) {} })", 14),
        ("({ get [k]: 1 })", 10),
        ("({ m() {} + 1 })", 10),
        ("({ m() {} } = {})", 4),
        ("({ get x() {} } = {})", 7),
        ("({ m(a, a) {} })", 8),
        ("({ m(x = 1) { 'use strict' } })", 27),
        ("class C { get x(a) {} }", 16),
        ("class C { set x() {} }", 16),
        ("class C { set x(a, b) {} }", 17),
        ("class C { get constructor() {} }", 14),
        ("class C { static get prototype() {} }", 21),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("Object.defineProperty(42, 'a', { value: 1 })", 21),
        ("Object.defineProperty({}, 'a', 42)", 21),
        ("Object.defineProperty({}, 'a', { get: 42 })", 21),
        ("Object.defineProperty({}, 'a', { set: null })", 21),
        ("Object.defineProperty({}, 'a', { get: Math })", 21),
        ("Object.defineProperty({}, 'a', { get: function(){}, value: 1 })", 21),
        ("Object.defineProperty({}, 'a', { set: function(){}, writable: true })", 21),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1 }); o.a = 2", 61),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1 }); delete o.a", 66),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1 }); Object.defineProperty(o, 'a', { value: 2 })", 78),
        ("let o = {}; Object.defineProperty(o, 'a', { value: -0 }); Object.defineProperty(o, 'a', { value: +0 })", 79),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1 }); Object.defineProperty(o, 'a', { configurable: true })", 78),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1 }); Object.defineProperty(o, 'a', { enumerable: true })", 78),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1 }); Object.defineProperty(o, 'a', { writable: true })", 78),
        ("let p = {}; Object.defineProperty(p, 'x', { value: 1 }); let c = Object.create(p); c.x = 2", 87),
        ("let o = { a: 1 }; Object.preventExtensions(o); o.b = 2", 51),
        ("let o = { a: 1 }; Object.preventExtensions(o); Object.defineProperty(o, 'b', { value: 2 })", 68),
        ("let o = { a: 1 }; Object.preventExtensions(o); Object.setPrototypeOf(o, null)", 68),
        ("let o = { a: 1 }; Object.seal(o); delete o.a", 43),
        ("let o = { a: 1 }; Object.freeze(o); o.a = 2", 40),
        ("Object.getOwnPropertyDescriptor(null, 'a')", 31),
        ("Object.getOwnPropertyDescriptors(null)", 32),
        ("Object.getOwnPropertyDescriptors(undefined)", 32),
        ("Object.getOwnPropertyNames(undefined)", 26),
        ("Object.fromEntries(null)", 18),
        ("Object.fromEntries([1])", 18),
        ("Object.prototype.propertyIsEnumerable.call(null, 'a')", 42),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; } }); o.a = 2", 82),
        ("let p = {}; Object.defineProperty(p, 'a', { get: function() { return 1; } }); let c = Object.create(p); c.a = 2", 108),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, configurable: false }); Object.defineProperty(o, 'a', { get: function() { return 2; } })", 120),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, configurable: false }); Object.defineProperty(o, 'a', { value: 1 })", 120),
        ("let o = {}; Object.defineProperty(o, 'a', { value: 1, configurable: false }); Object.defineProperty(o, 'a', { get: function() { return 1; } })", 99),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); Object.values(o)", 109),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); Object.entries(o)", 110),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); Object.assign({}, o)", 109),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); JSON.stringify(o)", 110),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); JSON.stringify(o, ['a'])", 110),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); ({ ...o })", 97),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); let { ...r } = o", 0),
        ("let o = {}; Object.defineProperty(o, 'a', { get: function() { return 1; }, enumerable: true }); let r = {}; ({ ...r } = o)", 111),
        ("const o = { m() {} }; new o.m()", 22),
        ("class C { static get x() { return 1; } } C.x = 2", 45),
        ("new Symbol()", 0),
        ("Symbol(Symbol('x'))", 6),
        ("Symbol.for(Symbol('x'))", 10),
        ("Symbol.keyFor(123)", 13),
        ("+Symbol()", 0),
        ("-Symbol()", 0),
        ("~Symbol()", 0),
        ("'' + Symbol()", 3),
        ("`${Symbol()}`", 0),
        ("Symbol() + 1", 9),
        ("Symbol() < 1", 9),
        ("Symbol.prototype.toString.call(123)", 30),
        ("Symbol.prototype.valueOf.call('x')", 29),
    ]:
        yield source, ["unsupported", offset]
    # ES6 Symbol.iterator protocol, Array/String iterators, and custom iterables
    for source, flag in [
        ("Array.prototype[Symbol.iterator] === Array.prototype.values", "true"),
        ("[][Symbol.iterator] === Array.prototype.values", "true"),
        ("Symbol.iterator in []", "true"),
        ("let it = [1][Symbol.iterator](); it[Symbol.iterator]() === it", "true"),
        ("let it = 'a'[Symbol.iterator](); it[Symbol.iterator]() === it", "true"),
        ("'abc'[Symbol.iterator] === String.prototype[Symbol.iterator]", "true"),
        ("let it = new Map()[Symbol.iterator](); it[Symbol.iterator]() === it", "true"),
        ("Map.prototype[Symbol.iterator] === Map.prototype.entries", "true"),
        ("let it = new Set()[Symbol.iterator](); it[Symbol.iterator]() === it", "true"),
        ("Set.prototype[Symbol.iterator] === Set.prototype.values", "true"),
    ]:
        yield source, flag
    for source, number in [
        ("let s = 0; for (let v of [3, 4, 5].values()) { s += v; } s", 12),
        ("let c = 0; for (let ch of 'x\\uD83D\\uDE00y') { c += ch.length * 10 + 1; } c", 43),
        ("[...''[Symbol.iterator]()].length", 0),
        ("[...'\\uD83D\\uDE00x'].length", 2),
        ("Array.from('a\\uD83D\\uDE00').length", 2),
        ("let range = { from: 2, to: 5, [Symbol.iterator]() { let cur = this.from; let end = this.to; return { next() { return cur <= end ? { value: cur++, done: false } : { done: true }; } }; } }; let sum = 0; for (let n of range) { sum += n; } sum", 14),
        ("let inf = { [Symbol.iterator]() { let n = 1; return { next() { return { value: n++, done: false }; } }; } }; let sum = 0; for (let x of inf) { if (x > 4) { break; } sum += x; } sum", 10),
        ("let it = { [Symbol.iterator]() { let vals = [10, 20, 30]; let i = 0; return { next() { return i < vals.length ? { value: vals[i++], done: false } : { done: true }; } }; } }; function add3(a, b, c) { return a + b + c; } add3(...it)", 60),
        ("let it = { [Symbol.iterator]() { let i = 2; return { next() { return i <= 4 ? { value: i++, done: false } : { done: true }; } }; } }; let obj = { k: 100, sum(a, b, c) { return this.k + a + b + c; } }; obj.sum(...it)", 109),
        ("let m = new Map([['k1', 1], ['k2', 2]]); let [[a, b], [c, d]] = m; a + b + c + d", "s:" + "k11k22".encode("utf-16be").hex()),
    ]:
        if isinstance(number, str):
            yield source, number
        else:
            yield source, pack(">d", number).hex()
    for source, text in [
        ("typeof String.prototype[Symbol.iterator]", "function"),
        ("Object.prototype.toString.call([1][Symbol.iterator]())", "[object Array Iterator]"),
        ("[1][Symbol.iterator]()[Symbol.toStringTag]", "Array Iterator"),
        ("Object.prototype.toString.call('a'[Symbol.iterator]())", "[object String Iterator]"),
        ("'a'[Symbol.iterator]()[Symbol.toStringTag]", "String Iterator"),
        ("let it = [10, 20].values(); let a = it.next(); let b = it.next(); let c = it.next(); '' + a.value + ':' + a.done + ',' + b.value + ':' + b.done + ',' + c.value + ':' + c.done", "10:false,20:false,undefined:true"),
        ("[...['a', 'b', 'c'].keys()].join(',')", "0,1,2"),
        ("[...['x', 'y'].entries()].map(e => e[0] + '=' + e[1]).join(';')", "0=x;1=y"),
        ("let it = [1].values(); it.next(); it.next(); let r = it.next(); '' + r.value + ':' + r.done", "undefined:true"),
        ("let s = ''; for (let k of ['a', 'b'].keys()) { s += k; } s", "01"),
        ("let s = ''; for (let [k, v] of ['p', 'q'].entries()) { s += k + v; } s", "0p1q"),
        ("let a = [1, 2]; let it = a.values(); let first = it.next().value; a.push(3); let rest = [...it]; first + ':' + rest.join(',')", "1:2,3"),
        ("let it = [10, 20, 30, 40].values(); it.next(); [...it].join(',')", "20,30,40"),
        ("[...'abc'[Symbol.iterator]()].join('-')", "a-b-c"),
        ("let parts = [...'a\\uD83D\\uDE00b']; parts.length + ':' + parts[0] + ':' + parts[1].length + ':' + parts[2]", "3:a:2:b"),
        ("let parts = [...'\\uD800a']; parts.length + ':' + parts[0].charCodeAt(0) + ':' + parts[1]", "2:55296:a"),
        ("let parts = [...'\\uDC00a']; parts.length + ':' + parts[0].charCodeAt(0) + ':' + parts[1]", "2:56320:a"),
        ("let it = 'a\\uD83D\\uDE00'[Symbol.iterator](); let r1 = it.next(); let r2 = it.next(); let r3 = it.next(); r1.value + ':' + r2.value.length + ':' + r3.done", "a:2:true"),
        ("let obj = { [Symbol.iterator]() { let i = 0; return { next() { if (i < 3) { return { value: (i++) * 10, done: false }; } return { value: undefined, done: true }; } }; } }; let out = []; for (let x of obj) { out.push(x); } out.join(',')", "0,10,20"),
        ("let iterable = { [Symbol.iterator]() { return { cur: 1, next() { return this.cur <= 3 ? { value: this.cur++, done: false } : { done: true }; } }; } }; let out = []; for (let v of iterable) { out.push(v); } out.join(',')", "1,2,3"),
        ("function makeRange(n) { return { [Symbol.iterator]() { let i = 1; return { next() { return i <= n ? { value: i++, done: false } : { done: true }; } }; } }; } let out = []; for (let a of makeRange(2)) { for (let b of makeRange(3)) { out.push(a * 10 + b); } } out.join(',')", "11,12,13,21,22,23"),
        ("class Counter { constructor(limit) { this.limit = limit; } } Counter.prototype[Symbol.iterator] = function() { let i = 0; let lim = this.limit; return { next() { return i < lim ? { value: i++, done: false } : { done: true }; } }; }; let out = []; for (let x of new Counter(4)) { out.push(x); } out.join(',')", "0,1,2,3"),
        ("let obj = { get [Symbol.iterator]() { return function() { let i = 0; return { get next() { return function() { return i < 2 ? { get value() { return i * 5; }, get done() { return (i++, false); } } : { done: true }; }; } }; }; } }; let out = []; for (let v of obj) { out.push(v); } out.join(',')", "5,10"),
        ("let words = { [Symbol.iterator]() { let list = ['alpha', 'beta', 'gamma']; let i = 0; return { next() { return i < list.length ? { value: list[i++], done: false } : { done: true }; } }; } }; let out = []; for (let w of words) { out.push(w); } out.join('|')", "alpha|beta|gamma"),
        ("let pairs = { [Symbol.iterator]() { let i = 0; return { next() { if (i < 2) { i++; return { value: [i, i * 10], done: false }; } return { done: true }; } }; } }; let s = ''; for (let [a, b] of pairs) { s += a + ':' + b + ';'; } s", "1:10;2:20;"),
        ("let bad = { [Symbol.iterator]() { let i = 0; return { next() { if (i === 1) { throw 'boom-next'; } return { value: i++, done: false }; } }; } }; let seen = []; let caught = ''; try { for (let v of bad) { seen.push(v); } } catch (e) { caught = e; } seen.join(',') + '|' + caught", "0|boom-next"),
        ("let bad = { [Symbol.iterator]() { throw 'boom-init'; } }; let caught = ''; try { for (let v of bad) {} } catch (e) { caught = e; } caught", "boom-init"),
        ("let empty = { [Symbol.iterator]() { return { next() { return { done: true }; } }; } }; 'keep' + 'me'; let [x] = empty;", "keepme"),
        ("let it = { [Symbol.iterator]() { let i = 1; return { next() { return i <= 3 ? { value: i++, done: false } : { done: true }; } }; } }; [0, ...it, 4].join(',')", "0,1,2,3,4"),
        ("function seq(a, b) { return { [Symbol.iterator]() { let cur = a; return { next() { return cur <= b ? { value: cur++, done: false } : { done: true }; } }; } }; } [...seq(1, 2), 99, ...seq(3, 5)].join(',')", "1,2,99,3,4,5"),
        ("let it = { [Symbol.iterator]() { let vals = ['hi', 7]; let i = 0; return { next() { return i < vals.length ? { value: vals[i++], done: false } : { done: true }; } }; } }; class Box { constructor(a, b) { this.r = a + ':' + b; } } new Box(...it).r", "hi:7"),
        ("let it = { [Symbol.iterator]() { let i = 0; return { next() { return i < 2 ? { value: 's' + (++i), done: false } : { done: true }; } }; } }; [...it].join('-')", "s1-s2"),
        ("let calls = 0; let inf = { [Symbol.iterator]() { return { next() { calls++; return { value: calls * 10, done: false }; } }; } }; let [a, , b] = inf; a + ':' + b + ':' + calls", "10:30:3"),
        ("let it = { [Symbol.iterator]() { let i = 1; return { next() { return i <= 4 ? { value: i++, done: false } : { done: true }; } }; } }; let [first, ...rest] = it; first + '|' + rest.join(',')", "1|2,3,4"),
        ("let it = { [Symbol.iterator]() { let i = 0; return { next() { return i < 1 ? { value: (i++, 42), done: false } : { done: true }; } }; } }; let [a, b = 99, ...rest] = it; a + ':' + b + ':' + rest.length", "42:99:0"),
        ("let [first, ...rest] = new Set([10, 20, 30]); first + ':' + rest.join(',')", "10:20,30"),
        ("let it = [5, 6, 7].values(); let [a, b] = it; let rem = it.next().value; a + ':' + b + ':' + rem", "5:6:7"),
        ("let it = { [Symbol.iterator]() { let i = 1; return { next() { return i <= 4 ? { value: i++, done: false } : { done: true }; } }; } }; let x = 0, y = 0, rest = []; let r = ([x, y, ...rest] = it); (r === it) + ':' + x + ':' + y + ':' + rest.join(',')", "true:1:2:3,4"),
        ("let a = 0, b = 0; [a, b] = new Set([7, 8, 9]); a + ':' + b", "7:8"),
        ("let a = 0, b = 0; [a, b] = [11, 22].values(); a + ':' + b", "11:22"),
        ("function f([a, b, ...c]) { return a + ':' + b + ':' + c.join(','); } let it = { [Symbol.iterator]() { let i = 1; return { next() { return i <= 4 ? { value: i++, done: false } : { done: true }; } }; } }; f(it)", "1:2:3,4"),
        ("let it = { [Symbol.iterator]() { let i = 1; return { next() { return i <= 3 ? { value: i++ * 2, done: false } : { done: true }; } }; } }; Array.from(it).join(',')", "2,4,6"),
        ("let it = { [Symbol.iterator]() { let i = 1; return { next() { return i <= 3 ? { value: i++, done: false } : { done: true }; } }; } }; Array.from(it, function(v, idx) { return v * this.m + idx; }, { m: 10 }).join(',')", "10,21,32"),
        ("Array.from([3, 4, 5].entries()).map(e => e[0] + ':' + e[1]).join(';')", "0:3;1:4;2:5"),
        ("let it = { [Symbol.iterator]() { let arr = [1, 2, 1, 3]; let i = 0; return { next() { return i < arr.length ? { value: arr[i++], done: false } : { done: true }; } }; } }; let s = new Set(it); s.size + ':' + [...s].join(',')", "3:1,2,3"),
        ("let it = { [Symbol.iterator]() { let arr = [['a', 1], ['b', 2]]; let i = 0; return { next() { return i < arr.length ? { value: arr[i++], done: false } : { done: true }; } }; } }; let m = new Map(it); m.size + ':' + m.get('a') + ':' + m.get('b')", "2:1:2"),
        ("class MyMap extends Map {} let it = { [Symbol.iterator]() { let i = 0; return { next() { return i < 2 ? { value: ['k' + i, ++i], done: false } : { done: true }; } }; } }; let m = new MyMap(it); (m instanceof MyMap) + ':' + m.get('k0') + ':' + m.get('k1')", "true:1:2"),
        ("class MySet extends Set { constructor(items) { super(items); this.tag = 'ok'; } } let it = { [Symbol.iterator]() { let i = 0; return { next() { return i < 2 ? { value: 'v' + (++i), done: false } : { done: true }; } }; } }; let s = new MySet(it); s.tag + ':' + [...s].join(',')", "ok:v1,v2"),
        ("let it = { [Symbol.iterator]() { let arr = [['x', 10], ['y', 20]]; let i = 0; return { next() { return i < arr.length ? { value: arr[i++], done: false } : { done: true }; } }; } }; let o = Object.fromEntries(it); o.x + ':' + o.y", "10:20"),
        ("let m = new Map([['a', 1]]); m[Symbol.iterator] = function() { let i = 0; return { next() { return i < 2 ? { value: 'custom' + (i++), done: false } : { done: true }; } }; }; let out = []; for (let v of m) { out.push(v); } out.join(',') + '|' + [...m].join(',')", "custom0,custom1|custom0,custom1"),
        ("let it = [1, 2].values(); let calls = 0; it.next = function() { calls++; return calls <= 2 ? { value: calls * 7, done: false } : { done: true }; }; [...it].join(',')", "7,14"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("for (let x of {}) {}", 14),
        ("for (let x of 42) {}", 14),
        ("for (let x of null) {}", 14),
        ("for (let x of { [Symbol.iterator]: 123 }) {}", 14),
        ("for (let x of { [Symbol.iterator]() { return 42; } }) {}", 14),
        ("for (let x of { [Symbol.iterator]() { return { next: 5 }; } }) {}", 14),
        ("for (let x of { [Symbol.iterator]() { return { next() { return 9; } }; } }) {}", 9),
        ("[...{}]", 0),
        ("[...{ [Symbol.iterator]() { return null; } }]", 0),
        ("[...{ [Symbol.iterator]() { return { next() { return 'bad'; } }; } }]", 0),
        ("let [a] = {};", 0),
        ("let a; [a] = {};", 11),
        ("new Set(42)", 0),
        ("new Map({})", 0),
        ("Object.fromEntries({})", 18),
        ("Array.prototype.values.call(null)", 27),
        ("String.prototype[Symbol.iterator].call(null)", 38),
    ]:
        yield source, ["unsupported", offset]
    # ES6 computed, quoted, and numeric class methods and accessors
    for source, text in [
        ("class Range { constructor(start, end) { this.start = start; this.end = end; } [Symbol.iterator]() { let cur = this.start; let end = this.end; return { next() { if (cur < end) { return { value: cur++, done: false }; } return { value: undefined, done: true }; } }; } } let out = []; for (let x of new Range(1, 5)) { out.push(x); } let [a, b, ...rest] = new Range(5, 9); out.join(',') + '|' + [...new Range(10, 13)].join(',') + '|' + a + ':' + b + ':' + rest.join(',')", "1,2,3,4|10,11,12|5:6:7,8"),
        ("class Box { get [Symbol.toStringTag]() { return 'Box'; } } (new Box())[Symbol.toStringTag]", "Box"),
        ("let sym = Symbol('k'); let k1 = 'hello'; class A { [k1]() { return 1; } ['a' + 'b']() { return 2; } [1 + 2]() { return 3; } [-0]() { return 4; } [NaN]() { return 5; } [true]() { return 6; } [false]() { return 7; } [null]() { return 8; } [undefined]() { return 9; } [sym]() { return 10; } } let a = new A(); [a.hello(), a.ab(), a[3](), a[0](), a['NaN'](), a['true'](), a['false'](), a['null'](), a['undefined'](), a[sym]()].join(',')", "1,2,3,4,5,6,7,8,9,10"),
        ("let s1 = Symbol('s'); let s2 = Symbol('s2'); let backing = 10; let sbacking = 1; class S { static ['m' + 1]() { return 42; } static [s1]() { return 99; } static get ['val']() { return backing; } static set ['val'](v) { backing = v * 2; } static get [s2]() { return sbacking; } static set [s2](v) { sbacking = v + 5; } } S.val = 15; S[s2] = 20; S.m1() + ',' + S[s1]() + ',' + S.val + ',' + S[s2]", "42,99,30,25"),
        ("let sk = Symbol('prop'); class Acc { constructor() { this._x = 1; this._s = 2; } get ['x']() { return this._x; } set ['x'](v) { this._x = v + 10; } get [sk]() { return this._s; } set [sk](v) { this._s = v + 100; } } let o = new Acc(); o.x = 5; o[sk] = 7; o.x + ',' + o[sk]", "15,107"),
        ("class Q { 'constructor'(v) { this.v = v; } 'a-b'() { return this.v + 1; } \"c d\"() { return this.v + 2; } 0() { return this.v + 3; } 1.5() { return this.v + 4; } 0x10() { return this.v + 5; } get 'g'() { return this.v * 2; } set 'g'(n) { this.v = n; } get 2() { return this.v * 3; } set 2(n) { this.v = n + 1; } static 'st'() { return 'ok'; } static 'constructor'() { return 'static-ctor'; } static 9() { return 90; } static get 'sg'() { return 'SG'; } static set 'sg'(v) { this._sg = v; } } let q = new Q(10); let r1 = q['a-b']() + ',' + q['c d']() + ',' + q[0]() + ',' + q['1.5']() + ',' + q[16]() + ',' + q.g; q.g = 20; let r2 = q[2]; q[2] = 30; r1 + '|' + r2 + ',' + q.v + '|' + Q.st() + ',' + Q.constructor() + ',' + Q[9]() + ',' + Q.sg", "11,12,13,14,15,20|60,31|ok,static-ctor,90,SG"),
        ("let k = 'dyn'; class Mix { 'constructor'(x) { this.x = x; } 0() { return this.x; } [k]() { return this.x * 2; } 'end'() { return this.x * 3; } } let m = new Mix(7); m[0]() + ',' + m.dyn() + ',' + m.end()", "7,14,21"),
        ("let ctorCalls = 0; class C { constructor() { ctorCalls++; this.x = 7; } ['constructor']() { return 'method:' + this.x; } } let c = new C(); ctorCalls + ',' + c.x + ',' + c.constructor() + ',' + (C.prototype.constructor !== C)", "1,7,method:7,true"),
        ("class C { ['constructor']() { return 'not-ctor'; } } let c = new C(); c.constructor() + ',' + (C.prototype.constructor !== C)", "not-ctor,true"),
        ("let log = []; function rec(tag, val) { log.push(tag); return val; } class Base { m() { return 'base'; } } class Sub extends (log.push('ext'), Base) { [rec('k1', 'a')]() { return 1; } static [rec('k2', 'b')]() { return 2; } normal() { return 3; } get [rec('k3', 'c')]() { return 4; } } let s = new Sub(); log.join(',') + '|' + s.a() + ',' + Sub.b() + ',' + s.normal() + ',' + s.c + ',' + s.m()", "ext,k1,k2,k3|1,2,3,4,base"),
        ("let sym = Symbol('fn'); let Base = class { [sym]() { return 10; } }; let Sub = class Inner extends Base { [sym]() { return super[sym]() + 5; } ['self']() { return Inner === Sub; } }; let o = new Sub(); o[sym]() + ',' + o.self()", "15,true"),
        ("function use(Cls, name) { return new Cls()[name](); } let tag = 'go'; use(class { [tag]() { return 'ran'; } }, tag)", "ran"),
        ("let k1 = 'a'; let k2 = 'b'; let C = class { [(class { static [k1]() { return k2; } })[k1]()]() { return 'deep'; } }; (new C()).b()", "deep"),
        ("class A { [(function() { return 'f1'; })()]() { return 1; } [(() => 'f2')()]() { return 2; } } let a = new A(); a.f1() + ',' + a.f2()", "1,2"),
        ("function boom(msg) { throw msg; } let r = []; try { class A { [boom('E1')]() {} } } catch (e) { r.push(e); } try { let X = class B { [boom('E2')]() {} }; } catch (e) { r.push(e); } try { class Outer { [(class Inner { [boom('E3')]() {} })]() {} } } catch (e) { r.push(e); } let after = 'ok'; r.join(',') + ':' + after", "E1,E2,E3:ok"),
        ("let log = []; try { try { class A { [(function(){ throw 'X'; })()]() {} } } finally { log.push('fin'); } } catch (e) { log.push(e); } log.join(',')", "fin,X"),
        ("function getK() { return 'hello' + 'World'; } 'keep' + 'Me'; class A { [getK()]() { return 1; } }", "keepMe"),
        ("class Base {} function getK() { return 'dyn' + 'Key'; } 'saved' + 'Val'; class Sub extends Base { [getK()]() { return 2; } }", "savedVal"),
        ("let k = 'm'; class A { [k]() { return 1; } static ['s']() { return 2; } 'q'() { return 3; } } let d1 = Object.getOwnPropertyDescriptor(A.prototype, 'm'); let d2 = Object.getOwnPropertyDescriptor(A, 's'); let d3 = Object.getOwnPropertyDescriptor(A.prototype, 'q'); [d1.writable, d1.enumerable, d1.configurable, d2.writable, d2.enumerable, d2.configurable, d3.enumerable].join(',')", "true,false,true,true,false,true,false"),
        ("class E { ''() { return 'empty'; } 'a\\nb'() { return 'nl'; } [1e2]() { return 'hundred'; } } let e = new E(); e['']() + ',' + e['a\\nb']() + ',' + e['100']()", "empty,nl,hundred"),
        ("let k = 'dup'; class D1 { [k]() { return 1; } [k]() { return 2; } } class D2 { get [k]() { return 10; } [k]() { return 20; } } class D3 { [k]() { return 30; } get [k]() { return 40; } } (new D1()).dup() + ',' + (new D2()).dup() + ',' + (new D3()).dup", "2,20,40"),
        ("class Kw { static 'static'() { return 1; } static 'get'() { return 2; } static ['set']() { return 3; } } Kw.static() + ',' + Kw.get() + ',' + Kw.set()", "1,2,3"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, value in [
        ("class C { constructor() { this.n = 5; } get ['constructor']() { return this.n * 10; } } (new C()).constructor", 50.0),
        ("let k = 'run'; let arr = [1, class { [k]() { return 77; } }, 3]; let C = arr[1]; arr[0] + new C().run() + arr[2]", 81.0),
        ("class Outer { [(class Inner { static ['key']() { return 'nested'; } }).key()]() { return 123; } } (new Outer()).nested()", 123.0),
        ("let t = 0; class A { [(t = 1, 'k')]() { return t + 10; } } (new A()).k()", 11.0),
        ("let s = Symbol('st'); class Base { static [s]() { return 40; } } class Child extends Base { static [s]() { return super[s]() + 2; } } Child[s]()", 42.0),
        ("function make(key, delta) { return class { [key](x) { return x + delta; } }; } let C = make('add5', 5); (new C()).add5(37)", 42.0),
    ]:
        yield source, pack(">d", value).hex()
    yield "let k = 'ping'; class NullSub extends null { [k]() { return 'pong'; } } Object.getPrototypeOf(NullSub.prototype) === null && NullSub.prototype.ping() === 'pong'", "true"
    for source, offset in [
        ("class A { 'constructor'() {} constructor() {} }", 40),
        ("class A { constructor() {} 'constructor'() {} }", 40),
        ("class A { 'constructor'() {} \"constructor\"() {} }", 42),
        ("class A { get 'constructor'() {} }", 14),
        ("class A { set 'constructor'(v) {} }", 14),
        ("class A { static 'prototype'() {} }", 17),
        ("class A { static get 'prototype'() {} }", 21),
        ("class A { static set 'prototype'(v) {} }", 21),
        ("class A { []() {} }", 11),
        ("class A { [1, 2]() {} }", 12),
        ("class A { static []() {} }", 18),
        ("class A { get []() {} }", 15),
        ("class A { set [](v) {} }", 15),
        ("class A { [1;]() {} }", 12),
        ("class A { [1)() {} }", 12),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("class A { static ['prototype']() {} }", 18),
        ("class A { static get ['prototype']() {} }", 22),
        ("class A { static set ['prototype'](v) {} }", 22),
        ("let p = 'proto' + 'type'; class A { static [p]() {} }", 44),
        ("class C { [C]() {} }", 11),
        ("let X = class C { [C]() {} };", 19),
        ("class A { [{}]() {} }", 11),
        ("class A { 1n() {} }", 10),
    ]:
        yield source, ["unsupported", offset]
    # ES2022 public and static class fields and static initialization blocks
    for source, text in [
        ("class C { x = 1; y; z = this.x + 2; } let c = new C(); c.x + ',' + String(c.y) + ',' + c.z + ',' + ('y' in c)", "1,undefined,3,true"),
        ("class C {\n  a = 10\n  b = 20\n  c\n  m() { return this.a + this.b; }\n}\nlet c = new C(); c.m() + ',' + String(c.c) + ',' + Object.prototype.hasOwnProperty.call(c, 'c')", "30,undefined,true"),
        ("class C { arr = []; push(v) { this.arr.push(v); } } let a = new C(), b = new C(); a.push(1); b.push(2); a.arr.join(',') + '|' + b.arr.join(',')", "1|2"),
        ("class C { static = 1; get = 2; set = 3; async = 4; } let c = new C(); c.static + ',' + c.get + ',' + c.set + ',' + c.async", "1,2,3,4"),
        ("class C { static; get; set; async; } let c = new C(); ('static' in c) + ',' + ('get' in c) + ',' + ('set' in c) + ',' + ('async' in c)", "true,true,true,true"),
        ("class C { async\nx = 7; } let c = new C(); ('async' in c) + ',' + String(c.async) + ',' + c.x", "true,undefined,7"),
        ("class C { static\nx = 8; } C.x + ',' + ('static' in new C())", "8,false"),
        ("class C { static static = 9; static get = 10; static set = 11; static async = 12; } C.static + ',' + C.get + ',' + C.set + ',' + C.async", "9,10,11,12"),
        ("class C { 'a-b' = 1; \"c d\" = 2; 0 = 3; 1.5 = 4; 0x10 = 5; } let c = new C(); c['a-b'] + ',' + c['c d'] + ',' + c[0] + ',' + c['1.5'] + ',' + c[16]", "1,2,3,4,5"),
        ("class C { if = 1; class = 2; return = 3; static if = 4; } let c = new C(); c.if + ',' + c.class + ',' + c.return + ',' + C.if", "1,2,3,4"),
        ("let k = 'dyn'; let s = Symbol('s'); class C { [k] = 42; [s] = 99; ['constructor'] = 'notctor'; } let c = new C(); c.dyn + ',' + c[s] + ',' + c.constructor + ',' + (c instanceof C)", "42,99,notctor,true"),
        ("let log = []; class C { [(log.push('k1'), 'a')] = (log.push('i1'), 1); static [(log.push('k2'), 'b')] = (log.push('i2'), 2); [(log.push('k3'), 'm')]() { return 3; } static { log.push('sb'); } } let c = new C(); log.join(',') + '|' + c.a + ',' + C.b + ',' + c.m()", "k1,k2,k3,i2,sb,i1|1,2,3"),
        ("let setCalls = 0; class Base { set x(v) { setCalls++; } } class Sub extends Base { x = 42; } let s = new Sub(); let d = Object.getOwnPropertyDescriptor(s, 'x'); setCalls + ',' + s.x + ',' + d.writable + ',' + d.enumerable + ',' + d.configurable", "0,42,true,true,true"),
        ("class C { x = 1; } let c = new C(); Object.keys(c).join(',') + ',' + (c.x = 2, c.x) + ',' + (delete c.x) + ',' + ('x' in c)", "x,2,true,false"),
        ("class C { x = 10; constructor(a = this.x + 5) { this.a = a; } } let c = new C(); let d = new C(99); c.x + ',' + c.a + '|' + d.x + ',' + d.a", "10,15|10,99"),
        ("class Base { val() { return 41; } get g() { return 100; } } class Sub extends Base { a = super.val() + 1; b = () => super.g; } let s = new Sub(); s.a + ',' + s.b()", "42,100"),
        ("let log = []; class A { a = log.push('A.f'); constructor() { log.push('A.c'); } } class B extends A { b = log.push('B.f'); } class C extends B { c = log.push('C.f'); constructor() { log.push('C.pre'); super(); log.push('C.post'); } } new C(); log.join(',')", "C.pre,A.f,A.c,B.f,C.f,C.post"),
        ("let log = []; class A { a = log.push('A.f'); } class B extends A { b = log.push('B.f'); } class C extends B { c = log.push('C.f'); } let x = new C(); log.join(',') + '|' + x.a + ',' + x.b + ',' + x.c + ',' + (x instanceof A) + ',' + (x instanceof B) + ',' + (x instanceof C)", "A.f,B.f,C.f|1,2,3,true,true,true"),
        ("let log = []; class A { a = log.push('A.f'); } class B extends A { } class C extends B { c = log.push('C.f'); } new C(); log.join(',')", "A.f,C.f"),
        ("class Base { constructor() { return { tag: 'custom' }; } } class Sub extends Base { x = 7; } let s = new Sub(); s.tag + ',' + s.x + ',' + (s instanceof Sub)", "custom,7,false"),
        ("class MyErr extends Error { code = 404; } let e = new MyErr('nf'); (e instanceof Error) + ',' + (e instanceof MyErr) + ',' + e.message + ',' + e.code", "true,true,nf,404"),
        ("class MyMap extends Map { label = 'm'; } let m = new MyMap([['k', 1]]); m.label + ',' + m.get('k') + ',' + (m instanceof Map)", "m,1,true"),
        ("class MySet extends Set { label = 's'; } let s = new MySet([1, 2]); s.label + ',' + s.size + ',' + (s instanceof Set)", "s,2,true"),
        ("class MyObj extends Object { v = 5; } let o = new MyObj(); o.v + ',' + (o instanceof MyObj)", "5,true"),
        ("class Base { static s() { return 10; } static baseVal = 20; } class Sub extends Base { static a = 1; static { this.b = this.a + super.s(); } static c = Sub.b + super.baseVal; static { this.d = this.c * 2; } } Sub.a + ',' + Sub.b + ',' + Sub.c + ',' + Sub.d", "1,11,31,62"),
        ("class C { static a; static { this.hasA = Object.prototype.hasOwnProperty.call(this, 'a'); } } String(C.a) + ',' + C.hasA", "undefined,true"),
        ("let r = []; class C { static {} static { r.push(1); } static x = (r.push(2), 3); static { r.push(this.x); } } r.join(',')", "1,2,3"),
        ("var v = 'outer'; class C { static { var v = 'inner'; let l = 2; const k = 3; function f() { return l + k; } this.res = v + ':' + f(); } } v + '|' + C.res", "outer|inner:5"),
        ("class C { static { let sum = 0; for (let i = 1; i <= 5; i++) { sum += i; } try { throw 'err'; } catch (e) { this.caught = e; } finally { this.sum = sum; } } } C.caught + ':' + C.sum", "err:15"),
        ("let caught = []; try { class C { static { throw 'sb'; } } } catch (e) { caught.push(e); } try { class C { static x = (() => { throw 'sf'; })(); } } catch (e) { caught.push(e); } class C { x = (() => { throw 'if'; })(); } try { new C(); } catch (e) { caught.push(e); } caught.join(',')", "sb,sf,if"),
        ("let C = class Named { static s = Named; x = 1 + 2 }; let c = new C(); (C.s === C) + ',' + c.x", "true,3"),
        ("class C { a = (1, 2); b = true ? 3 : 4; c = () => this.a + this.b; d = { k: 5 }; } let c = new C(); c.a + ',' + c.b + ',' + c.c() + ',' + c.d.k", "2,3,5,5"),
        ("let n = 0; class C { ['f' + (++n)] = ++n; } let a = new C(); let b = new C(); a.f1 + ',' + b.f1 + ',' + n", "2,3,3"),
        ("function make(seed) { return class { x = seed; static s = seed * 10; }; } let K = make(7); new K().x + ',' + K.s", "7,70"),
        ("class Counter { count = 0; inc = () => ++this.count; } let c = new Counter(); let fn = c.inc; fn() + ',' + fn() + ',' + c.count", "1,2,2"),
        ("class C { ['a']; ['b']\nstatic ['c']; } let x = new C(); ('a' in x) + ',' + ('b' in x) + ',' + ('c' in C) + ',' + String(x.a) + ',' + String(C.c)", "true,true,true,undefined,undefined"),
        ("class Base { constructor(v) { this.base = v; } } class Sub extends Base { own = this.base * 2; constructor(v) { super(v + 1); this.after = this.own + 1; } } let s = new Sub(5); s.base + ',' + s.own + ',' + s.after", "6,12,13"),
        ("let log = []; class C extends (log.push('ext'), Object) { [(log.push('k'), 'a')] = (log.push('fi'), 1); static s = (log.push('sf'), 2); static { log.push('sb'); } } new C(); log.join(',')", "ext,k,sf,sb,fi"),
        ("class C { a = (this.b = 1); b = 2; c = (this.d = 3); d; } let c = new C(); c.a + ',' + c.b + ',' + c.c + ',' + String(c.d)", "1,2,3,undefined"),
        ("let await = 4; class C { static { function f(await) { return await; } let g = function() { let await = 5; return await; }; class D { x = await; } this.res = f(9) + ',' + g() + ',' + new D().x; } } C.res", "9,5,4"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, value in [
        ("class C { a = 1; b = this.a * 2; c = this.b + this.m(); m() { return 5; } } new C().c", 7.0),
        ("class Outer { static Inner = class { v = 123 }; x = new Outer.Inner().v; } new Outer().x", 123.0),
        ("class A { B = class { v = 9 }; x = new this.B().v; } new A().x", 9.0),
        ("class A { static { class B { static k = 5; x = 6; } this.res = B.k + new B().x; } } A.res", 11.0),
        ("class Base { m() { return 10; } } class Sub extends Base { m = () => super.m() + 5; } new Sub().m()", 15.0),
        ("class C { x = 1; x = 2; } new C().x", 2.0),
    ]:
        yield source, pack(">d", value).hex()
    yield "class C { static { this.same = (C === this); } } C.same", "true"
    for source, offset in [
        ("class C { constructor = 1; }", 22),
        ("class C { constructor; }", 21),
        ("class C { 'constructor' = 1; }", 24),
        ("class C { static constructor = 1; }", 29),
        ("class C { static constructor; }", 28),
        ("class C { static 'constructor' = 1; }", 31),
        ("class C { static prototype = 1; }", 17),
        ("class C { static prototype; }", 17),
        ("class C { static 'prototype' = 1; }", 17),
        ("class C { static { return 1; } }", 19),
        ("class C { static { break; } }", 24),
        ("class C { static { continue; } }", 27),
        ("class C { x = 1, 2; }", 15),
        ("class C { get x = 1; }", 16),
        ("class C { set x = 1; }", 16),
        ("class C { get\nx = 1; }", 16),
        ("class C extends Object { x = super(); }", 34),
        ("class C extends Object { x = () => super(); }", 40),
        ("class C extends Object { static { super(); } }", 39),
        ("class C { x = ; }", 14),
        ("class C { [1, 2] = 3; }", 12),
        ("class C { x = arguments; }", 14),
        ("class C { x = () => arguments; }", 20),
        ("class C { static { arguments; } }", 19),
        ("class C { static { (class { [argument\\u0073]() {} }); } }", 29),
        ("class C { static { let await = 1; } }", 23),
        ("class C { static { await; } }", 19),
        ("class C { static { ({ await }); } }", 28),
        ("class C { static { var { await } = {}; } }", 31),
        ("class C { static { function await() {} } }", 28),
        ("class C { static { (await => 0); } }", 20),
        ("class C { static { ((x = await) => 0); } }", 25),
        ("class C { static { ({ await } = {}); } }", 28),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("class C { static ['prototype'] = 1; }", 18),
        ("class C { static ['prototype']; }", 18),
        ("class C { [C] = 1; }", 11),
        ("let X = class C { [C] = 1; };", 19),
        ("class C { x = function() { return arguments; }; } new C().x()", 34),
    ]:
        yield source, ["unsupported", offset]
    # ES2022 private class elements (#field, static #field, #method, get/set #x, #x in obj, brand checks)
    for source, text in [
        ("class C { #x = 1; #y; get() { return this.#x + ',' + String(this.#y); } } new C().get()", "1,undefined"),
        ("class C { #x = 1; set(v) { this.#x = v; } get() { return this.#x; } } let a = new C(), b = new C(); a.set(42); a.get() + ',' + b.get()", "42,1"),
        ("class C { #x = 1; inc() { return ++this.#x + ',' + this.#x++ + ',' + this.#x; } } new C().inc()", "2,2,3"),
        ("class C { #x = 10; #y = null; ops() { this.#x += 5; this.#x *= 2; this.#y ??= 99; this.#y &&= 77; this.#y ||= 11; return this.#x + ',' + this.#y; } } new C().ops()", "30,77"),
        ("class C { #a = 1; #b = 2; destr() { [this.#a, this.#b] = [10, 20]; ({x: this.#a, y: this.#b} = {x: 30, y: 40}); return this.#a + ',' + this.#b; } } new C().destr()", "30,40"),
        ("class C { #x = 7; get() { return this.#x + ',' + this['#x']; } } let c = new C(); c['#x'] = 99; c.get()", "7,99"),
        ("class C { static #x = 1; static { this.#x += 2; } static #y = this.#x * 10; static get() { return C.#x + ',' + C.#y; } } C.get()", "3,30"),
        ("class C { #v = 5; get #x() { return this.#v * 2; } set #x(n) { this.#v = n + 1; } run() { let a = this.#x; this.#x = 10; let b = this.#x; this.#x += 3; return a + ',' + b + ',' + this.#x + ',' + this.#v; } } new C().run()", "10,22,52,26"),
        ("class C { #v = 1; set #x(n) { this.#v = n; } get #x() { return this.#v; } run() { this.#x = 7; return ++this.#x + ',' + this.#x++ + ',' + this.#x; } } new C().run()", "8,8,9"),
        ("class C { static #v = 2; static get #x() { return this.#v * 3; } static set #x(n) { this.#v = n; } static run() { let a = C.#x; C.#x = 5; return a + ',' + C.#x; } } C.run()", "6,15"),
        ("class C { #x = 1; static read(o) { try { return o.#x; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } C.read(new C()) + ',' + C.read({}) + ',' + C.read(42) + ',' + C.read(null)", "1,TE,TE,TE"),
        ("class C { #x = 1; static write(o) { try { o.#x = 2; return 'OK'; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } C.write(new C()) + ',' + C.write({}) + ',' + C.write(1)", "OK,TE,TE"),
        ("class C { #m() { return 1; } static call(o) { try { return o.#m(); } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } static set(o) { try { o.#m = 2; return 'OK'; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } C.call(new C()) + ',' + C.call({}) + ',' + C.set(new C())", "1,TE,TE"),
        ("class C { get #g() { return 9; } set #s(v) { this.v = v; } run() { let r = []; try { this.#g = 1; } catch (e) { r.push(e instanceof TypeError); } try { let x = this.#s; } catch (e) { r.push(e instanceof TypeError); } this.#s = 4; r.push(this.v); r.push(this.#g); return r.join(','); } } new C().run()", "true,true,4,9"),
        ("class C { static #x = 1; static #m() { return 2; } static get(o) { try { return o.#x; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } static call(o) { try { return o.#m(); } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } class Sub extends C {} C.get(C) + ',' + C.get(Sub) + ',' + C.call(C) + ',' + C.call(Sub)", "1,TE,2,TE"),
        ("class C { #f = 1; #m() {} get #g() { return 2; } static #sf = 3; static #sm() {} static check(o) { return (#f in o) + ',' + (#m in o) + ',' + (#g in o) + ',' + (#sf in o) + ',' + (#sm in o); } } let c = new C(); C.check(c) + '|' + C.check(C) + '|' + C.check({})", "true,true,true,false,false|false,false,false,true,true|false,false,false,false,false"),
        ("class C { #x = 1; static test(v) { try { return #x in v; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } C.test(new C()) + ',' + C.test({}) + ',' + C.test(42) + ',' + C.test(null) + ',' + C.test('hi')", "true,false,TE,TE,TE"),
        ("class C { #a = (() => { try { return this.#b; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } })(); #b = 5; #c = (#b in this); get() { return this.#a + ',' + this.#b + ',' + this.#c; } } new C().get()", "TE,5,true"),
        ("class C { #m() { return 99; } #a = (#m in this) + ':' + this.#m(); get() { return this.#a; } } new C().get()", "true:99"),
        ("class C { static #a = (() => { try { return C.#b; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } })(); static #b = 10; static get() { return C.#a + ',' + C.#b; } } C.get()", "TE,10"),
        ("class Outer { #a = 10; #x = 'outer'; make() { let self = this; class Inner { #x = 'inner'; read() { let e1 = false; try { self.#x; } catch (e) { e1 = e instanceof TypeError; } return self.#a + ',' + e1 + ',' + this.#x; } } return new Inner().read(); } } new Outer().make()", "10,true,inner"),
        ("function make() { return class { #x = 1; static read(o) { try { return o.#x; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } static has(o) { return #x in o; } }; } let A = make(), B = make(); let a = new A(), b = new B(); A.read(a) + ',' + A.read(b) + ',' + A.has(a) + ',' + A.has(b)", "1,TE,true,false"),
        ("class Base { #b = 1; getB() { return this.#b; } } class Sub extends Base { #s = 2; getBoth() { return this.getB() + ',' + this.#s; } } new Sub().getBoth()", "1,2"),
        ("class Base { constructor(o) { return o; } } class Sub extends Base { #x = 42; static read(o) { return o.#x; } } let target = {}; new Sub(target); let dup = false; try { new Sub(target); } catch (e) { dup = e instanceof TypeError; } Sub.read(target) + ',' + dup", "42,true"),
        ("class Base { constructor(o) { return o; } } class Sub extends Base { #m() { return 7; } static call(o) { return o.#m(); } } let target = []; new Sub(target); let dup = false; try { new Sub(target); } catch (e) { dup = e instanceof TypeError; } Sub.call(target) + ',' + dup", "7,true"),
        ("class C { #\\u0078 = 5; get() { let f = () => this.#x; return f() + ',' + this.#\\u0078; } } new C().get()", "5,5"),
        ("let K = class Named { #m() { return 17; } run() { return this.#m(); } static check() { return Named === K; } }; new K().run() + ',' + K.check()", "17,true"),
        ("class C { #v = 10; #gets = 0; #sets = 0; get #x() { this.#gets++; return this.#v; } set #x(n) { this.#sets++; this.#v = n; } run() { this.#x += 5; this.#x ||= 99; [this.#x] = [42]; return this.#v + ',' + this.#gets + ',' + this.#sets; } } new C().run()", "42,2,2"),
        ("class C { #v = 10; #sets = 0; get #x() { return this.#v; } set #x(n) { this.#sets++; this.#v = n; } run() { let r1 = (this.#x ||= 99); let r2 = (this.#x ??= 88); return r1 + ',' + r2 + ',' + this.#sets; } } new C().run()", "10,10,0"),
        ("class C { get #x() { return 5; } run() { return (this.#x ||= 99) + ',' + (this.#x ??= 88); } } new C().run()", "5,5"),
        ("class C { get #x() { return 0; } run() { try { this.#x ||= 99; return 'NO'; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } new C().run()", "TE"),
        ("class C { get #g() { return 1; } run() { try { [this.#g] = [2]; return 'NO'; } catch (e) { return e instanceof TypeError ? 'TE' : 'OTHER'; } } } new C().run()", "TE"),
        ("class C { #v = '5'; get #x() { return this.#v; } set #x(n) { this.#v = n; } run() { let old = this.#x++; return old + ',' + this.#v + ',' + typeof old; } } new C().run()", "5,6,number"),
        ("class C { static #x = 2; static get #dbl() { return this.#x * 2; } static #y = this.#dbl + 1; static { this.#x = this.#y + 10; } static out() { return C.#x + ',' + C.#y + ',' + C.#dbl; } } C.out()", "15,5,30"),
        ("class Base { #x = 'base'; getBase() { return this.#x; } } class Sub extends Base { #x = 'sub'; getSub() { return this.#x; } } let s = new Sub(); s.getBase() + ',' + s.getSub()", "base,sub"),
        ("class Base { #x = 1; static hasBase(o) { return #x in o; } } class Sub extends Base { #x = 2; static hasSub(o) { return #x in o; } } let b = new Base(), s = new Sub(); Base.hasBase(b) + ',' + Base.hasBase(s) + ',' + Sub.hasSub(b) + ',' + Sub.hasSub(s)", "true,true,false,true"),
        ("class A { #a = 10; #fa() { return this.#a; } getA() { return this.#fa(); } } class B extends A { #b = 20; #fb() { return this.#b; } getB() { return this.#fb(); } } class C extends B { #c = 30; getAll() { return this.getA() + ',' + this.getB() + ',' + this.#c; } } new C().getAll()", "10,20,30"),
        ("class MyErr extends Error { #code = 500; code() { return this.#code; } } let e = new MyErr('boom'); e.message + ':' + e.code() + ':' + (e instanceof Error)", "boom:500:true"),
        ("class MyMap extends Map { #tag = 'm'; tag() { return this.#tag; } } let m = new MyMap([['a', 1]]); m.tag() + ':' + m.get('a')", "m:1"),
        ("let C = class Inner { static #n = 0; static inc() { return ++Inner.#n + ',' + ++this.#n; } }; C.inc()", "1,2"),
        ("class C { #a = 1; #b = 2; run() { ({ a: this.#a = 10, b: this.#b = 20 } = { a: undefined, b: 30 }); return this.#a + ',' + this.#b; } } new C().run()", "10,30"),
        ("class C { #a = 0; #b = 0; run() { [[this.#a], this.#b] = [[7], 8]; return this.#a + ',' + this.#b; } } new C().run()", "7,8"),
        ("class C { #obj = { a: 1, b: 2 }; run() { let ok = delete this.#obj.a; return ok + ',' + ('a' in this.#obj) + ',' + this.#obj.b; } } new C().run()", "true,false,2"),
        ("class C { #\\u0061 = 42; static test(o) { return (#a in o) + ',' + (#\\u0061 in o) + ',' + o.#a; } } C.test(new C())", "true,true,42"),
        ("let leaked; class Base { constructor() { leaked = this; } } class Sub extends Base { #a = 1; #b = (() => { throw 'stop'; })(); #c = 3; static check(o) { return (#a in o) + ',' + (#b in o) + ',' + (#c in o); } } let caught = ''; try { new Sub(); } catch (e) { caught = e; } caught + '|' + Sub.check(leaked)", "stop|true,false,false"),
        ("class C { #x = 1; static check(v) { try { return #x in v; } catch (e) { return e instanceof TypeError; } } } C.check(undefined) + ',' + C.check(true) + ',' + C.check(Symbol('s'))", "true,true,true"),
        ("class C { static #sf = 1; static #sm() {} static get #sg() { return 2; } static check(o) { return (#sf in o) + ',' + (#sm in o) + ',' + (#sg in o); } } class Sub extends C {} C.check(C) + '|' + C.check(Sub)", "true,true,true|false,false,false"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, value in [
        ("class C { #x = 10; #y = this.#x + 5; get() { return this.#y; } } new C().get()", 15.0),
        ("class C { #x = 3; #double(v) { return (this.#x + v) * 2; } run(v) { return this.#double(v); } } new C().run(4)", 14.0),
        ("class C { #m() { return 42; } x = this.#m(); } new C().x", 42.0),
        ("class C { static #s = 10; static #add(v) { return this.#s + v; } static run(v) { return this.#add(v); } } C.run(5)", 15.0),
        ("class Base { constructor(o) { return o; } } class Sub extends Base { #m() { return 9; } static call(o) { return o.#m(); } } function fn() {} new Sub(fn); Sub.call(fn)", 9.0),
        ("class C { #x = 10; #m() { return this.#x * 2; } constructor(a = this.#m()) { this.res = a + this.#x; } } new C().res", 30.0),
        ("class Base { constructor() { this.b = 1; } } class Sub extends Base { #m() { return this.b + 41; } constructor() { super(); this.r = this.#m(); } } new Sub().r", 42.0),
        ("class Base {} class Sub extends Base { #m() { return 88; } run() { return this.#m(); } } new Sub().run()", 88.0),
        ("let K = class { #v = 12; #add(n) { return this.#v + n; } run() { return this.#add(8); } }; new K().run()", 20.0),
        ("let K = class { #m() { return 7; } run() { return this.#m(); } }; new K().run()", 7.0),
        ("let K = class { get #g() { return 11; } run() { return this.#g; } }; new K().run()", 11.0),
        ("let K = class { static #m() { return 13; } static run() { return K.#m(); } }; K.run()", 13.0),
        ("class C { #x = 5; #m(a) { return this.#x + a; } getMethod() { return this.#m; } } let c = new C(); let fn = c.getMethod(); fn.call(c, 10)", 15.0),
        ("class C { #v; #next; constructor(v, n) { this.#v = v; this.#next = n; } sum() { return this.#v + this.#next.#v; } } new C(3, new C(4, null)).sum()", 7.0),
        ("class Base { constructor(n) { this.n = n; } } class Sub extends Base { #k = this.n * 2; #m() { return this.#k + 1; } constructor(n) { super(n); this.out = this.#m(); } } new Sub(5).out", 11.0),
        ("class C { #sum = 0; addAll(xs) { for (let x of xs) { this.#sum += x; } return this.#sum; } } new C().addAll([1, 2, 3, 4])", 10.0),
    ]:
        yield source, pack(">d", value).hex()
    for source in [
        "class C { #x = 1; #y = 2; static both(o) { return #x in o && #y in o && !(#x in {}); } } C.both(new C())",
        "class C { #x = 5; #m() { return this.#x; } getMethod() { return this.#m; } } let c = new C(); let fn = c.getMethod(); try { fn.call({}); } catch (e) { e instanceof TypeError; }",
        "class C { #m() {} static same(a, b) { return a.#m === b.#m; } } C.same(new C(), new C())",
        "function mk() { return class { #m() {} get() { return this.#m; } }; } let A = mk(), B = mk(); new A().get() !== new B().get()",
        "let ok = false; try { class C { static #a = 1; static #b = (() => { throw 'fail'; })(); } } catch (e) { ok = (e === 'fail'); } ok",
    ]:
        yield source, "true"
    for source, offset in [
        ("class C { #constructor = 1; }", 10),
        ("class C { #constructor() {} }", 10),
        ("class C { static #constructor = 1; }", 17),
        ("class C { #x = 1; #x = 2; }", 18),
        ("class C { #x() {} #x = 1; }", 18),
        ("class C { get #x() {} get #x() {} }", 26),
        ("class C { set #x(v) {} set #x(v) {} }", 27),
        ("class C { get #x() {} static set #x(v) {} }", 33),
        ("class C { static #x = 1; #x = 2; }", 25),
        ("class C { m() { return this.#missing; } }", 28),
        ("class C { m() { return #missing in this; } }", 23),
        ("let o = {}; o.#x;", 14),
        ("#x in {};", 0),
        ("class C { #x = 1; m() { delete this.#x; } }", 38),
        ("class C { #x = 1; m() { delete (this.#x); } }", 40),
        ("class C { #x = 1; m() { delete ((this.#x)); } }", 42),
        ("class Base {} class Sub extends Base { #x = 1; m() { return super.#x; } }", 66),
        ("'use strict'; delete x;", 22),
        ("class C { #x = 1; m() { delete x; } }", 32),
        ("class C { #x = 1; m() { return (#x) in this; } }", 34),
        ("class C { #x = 1; m() { return this.#x = 1, #x; } }", 46),
        ("class C { #x = 1; #\\u0078 = 2; }", 18),
        # ES2020 optional chaining early errors
        ("a?.`foo`", 3),
        ("a?.b`foo`", 4),
        ("a?.b[c?.d]`foo`", 10),
        ("super?.a", 0),
        ("new a?.b()", 5),
        ("o?.x = 2", 5),
        ("++a?.b", 6),
        ("a?.b++", 4),
        ("[a?.b] = [1]", 2),
        ("({ x: a?.b } = { x: 1 })", 7),
        ("for (a?.b of arr) {}", 10),
        ("class C { #x = 1; m() { delete this?.#x; } }", 39),
        ("class C { #x = 1; m() { delete (this?.#x); } }", 41),
        ("class C { m() { return this?.#missing; } }", 29),
    ]:
        yield source, ["invalid", offset]
    # ES2020 optional chaining runtime execution (?.prop, ?.#priv, ?.[expr], ?.(args),
    # short-circuiting, side-effect suppression, receiver preservation, delete a?.b).
    for source, text in [
        ("let a = { b: '' }; a?.b", ""),
        ("let n = 0; let a = null; let r = a?.[++n]; r + ':' + n", "undefined:0"),
        ("let n = 0; let a = undefined; let r = a?.b[++n]; r + ':' + n", "undefined:0"),
        ("let n = 0; let a = null; let r = a?.b.c[++n](++n); r + ':' + n", "undefined:0"),
        ("let n = 0; let f = null; let r = f?.(++n); r + ':' + n", "undefined:0"),
        ("let n = 0; let o = {}; let r = o.m?.(++n); r + ':' + n", "undefined:0"),
        ("let n = 0; let o = { m: null }; let r = o.m?.(++n); r + ':' + n", "undefined:0"),
        ("let n = 0; let o = null; let r = o?.m(++n); r + ':' + n", "undefined:0"),
        ("let n = 0; let o = { x: 10, m(a) { return this.x + a; } }; let r = o?.m(++n); r + ':' + n", "11:1"),
        ("let n = 0; let o = { x: 10, m(a) { return this.x + a; } }; let r = o.m?.(++n); r + ':' + n", "11:1"),
        ("let n = 0; let o = { x: 10, m(a) { return this.x + a; } }; let r = o?.m?.(++n); r + ':' + n", "11:1"),
        ("let o = { k: 5 }; let n = 0; let r = o?.['missing']?.(++n); r + ':' + n", "undefined:0"),
        ("let o = null; let n = 0; let r = o?.['f']?.(++n); r + ':' + n", "undefined:0"),
        ("let a = [null]; let n = 0; let r = a?.[0]?.(++n); r + ':' + n", "undefined:0"),
        ("let n = 0; let f = null; let r = f?.(...(++n, [1])); r + ':' + n", "undefined:0"),
        ("let f = (a, b, c) => [a, b, c].join(','); let x = null; f(1, x?.y.z, 3)", "1,,3"),
        ("let a = { b: (x) => x ? { d: x } : null }; a?.b(0)?.d + ':' + a?.b(5)?.d", "undefined:5"),
        ("let a = null; (a?.b ?? 'fallback') + ':' + ({ b: 0 }?.b ?? 'fallback')", "fallback:0"),
        ("let n = 0; let o = { get m() { n++; return null; } }; let r = o.m?.(++n); r + ':' + n", "undefined:1"),
        ("class C { #x = 42; static read(o) { return o?.#x; } } C.read(new C()) + ':' + C.read(null) + ':' + C.read(undefined)", "42:undefined:undefined"),
        ("class C { #v = 10; #m(a) { return this.#v + a; } static call(o, a) { return o?.#m(a); } } C.call(new C(), 5) + ':' + C.call(null, 5)", "15:undefined"),
        ("class C { #fn = null; static call(o) { let n = 0; let r = o?.#fn?.(++n); return r + ':' + n; } } C.call(new C()) + '|' + C.call(null)", "undefined:0|undefined:0"),
        ("class Base { greet(x) { return 'hi ' + x; } } class Sub extends Base { test() { let n = 0; return this.greet?.('a') + '|' + super.greet?.('b') + '|' + super.missing?.(++n) + ':' + n; } } new Sub().test()", "hi a|hi b|undefined:0"),
        ("let o = { a: 1, b: 2 }; let r = delete o?.a; r + ':' + ('a' in o) + ':' + ('b' in o)", "true:false:true"),
        ("let o = { a: { b: 1 } }; let r = delete o?.a.b; r + ':' + ('b' in o.a)", "true:false"),
        ("let n = 0; let o = null; let r = delete o?.[++n]; r + ':' + n", "true:0"),
        ("let n = 0; let o = null; let r = delete o?.a[++n]; r + ':' + n", "true:0"),
        ("let o = { x: 1, y: 2 }; let r = delete o?.['x']; r + ':' + ('x' in o) + ':' + ('y' in o)", "true:false:true"),
        ("let o = { a: 1 }; let r = delete (o?.a); r + ':' + ('a' in o)", "true:false"),
        ("let a = [10, 20]; let r = delete a?.[0]; r + ':' + (0 in a) + ':' + a[1]", "true:false:20"),
        ("let n = 0; let f = () => { n++; return 1; }; let r = delete f?.(); r + ':' + n", "true:1"),
        ("let n = 0; let f = null; let r = delete f?.(++n); r + ':' + n", "true:0"),
        ("let a = null; typeof a?.b", "undefined"),
        ("'hello'?.length + ':' + 'hello'?.slice(1, 4)", "5:ell"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, value in [
        ("let a = { b: 42 }; a?.b", 42.0),
        ("let a = { b: { c: { d: 99 } } }; a?.b.c.d", 99.0),
        ("let a = { b: { c: 0 } }; a?.b?.c", 0.0),
        ("let a = { b: { c: 7 } }; (a?.b).c", 7.0),
        ("let o = { k: 5, f(a, b) { return this.k + a + b; } }; o?.['f'](2, 3)", 10.0),
        ("let o = { k: 5, f(a, b) { return this.k + a + b; } }; o['f']?.(2, 3)", 10.0),
        ("let o = { k: 5, f(a, b) { return this.k + a + b; } }; o?.['f']?.(2, 3)", 10.0),
        ("let a = [10, 20, 30]; a?.[1]", 20.0),
        ("let a = [() => 1, (x) => x * 2]; a?.[1]?.(21)", 42.0),
        ("let f = (x, y) => x + y; f?.(3, 4)", 7.0),
        ("let f = () => 123; f?.()", 123.0),
        ("let f = (a, b, c) => a + b + c; f?.(...[10, 20, 30])", 60.0),
        ("let a = { b: { c: 1 } }; let x = null; a?.[x?.k ?? 'b']?.c", 1.0),
        ("let o = { v: 7, get m() { return function(x) { return this.v + x; }; } }; o.m?.(3)", 10.0),
        ("class C { #x = 1; m() { return this?.#x; } } new C().m()", 1.0),
        ("class C { #v = 3; #fn = function(x) { return this.#v * x; }; static call(o) { return o?.#fn?.(4); } } C.call(new C())", 12.0),
        ("function Foo(x) { this.x = x; } new Foo(11)?.x", 11.0),
        ("Math?.abs?.(-7)", 7.0),
        ("let a = true; a?.5:2", 0.5),
    ]:
        yield source, pack(">d", value).hex()
    for source, expected in [
        ("let a = null; a?.b", "undefined"),
        ("let a = undefined; a?.b", "undefined"),
        ("let a = null; a?.b.c.d", "undefined"),
        ("let a = { b: null }; a?.b?.c", "undefined"),
        ("let a = { b: false }; a?.b", "false"),
        ("let a = null; a?.[1]", "undefined"),
        ("let f = null; f?.()", "undefined"),
        ("let f = undefined; f?.(1, 2, 3)", "undefined"),
        ("class C { #x = 42; static read(o) { try { return o?.#x; } catch (e) { return e instanceof TypeError; } } } C.read({})", "true"),
        ("let o = null; delete o?.a", "true"),
        ("let o = undefined; delete o?.a.b.c", "true"),
        ("let o = null; let r = delete (o?.a); r", "true"),
    ]:
        yield source, expected
    # Non-optional member/call failures after a non-nullish optional step fail closed (never falsely short-circuit).
    for source, offset in [
        ("let a = { b: null }; a?.b.c", 26),
        ("let a = null; (a?.b).c", 21),
        ("let x = 42; x?.()", 15),
        ("let o = {}; o?.m()", 15),
    ]:
        yield source, ["unsupported", offset]
    # ES6 generators (function*, generator expressions, object/class/private *methods, yield, yield*, .next/.return/.throw)
    for source, text in [
        ("function* g() { yield 1; yield 2; return 3; } let it = g(); let a = it.next(), b = it.next(), c = it.next(), d = it.next(); a.value + ',' + a.done + '|' + b.value + ',' + b.done + '|' + c.value + ',' + c.done + '|' + String(d.value) + ',' + d.done", "1,false|2,false|3,true|undefined,true"),
        ("function* e() {} let it = e(); let r = it.next(); String(r.value) + ',' + r.done", "undefined,true"),
        ("function* b() { yield; yield 1; } let it = b(); let r1 = it.next(), r2 = it.next(), r3 = it.next(); String(r1.value) + ',' + r1.done + '|' + r2.value + ',' + r2.done + '|' + String(r3.value) + ',' + r3.done", "undefined,false|1,false|undefined,true"),
        ("function* echo() { let x = yield 'a'; let y = yield x * 10; return x + y; } let it = echo(); let a = it.next(999); let b = it.next(4); let c = it.next(7); a.value + ',' + b.value + ',' + c.value + ',' + c.done", "a,40,11,true"),
        ("function* expr() { return (yield 1) + (yield 2) * 10; } let it = expr(); let a = it.next(); let b = it.next(3); let c = it.next(5); a.value + ',' + b.value + ',' + c.value + ',' + c.done", "1,2,53,true"),
        ("function add3(a, b, c) { return a + b * 10 + c * 100; } function* g() { return add3(1, yield 'x', yield 'y'); } let it = g(); let r1 = it.next(); let r2 = it.next(2); let r3 = it.next(3); r1.value + ',' + r2.value + ',' + r3.value", "x,y,321"),
        ("function* range(n) { for (let i = 0; i < n; i++) { yield i * i; } } [...range(5)].join(',')", "0,1,4,9,16"),
        ("function* wh() { let i = 3; while (i > 0) { yield i--; } } [...wh()].join(',')", "3,2,1"),
        ("function* dw() { let i = 0; do { yield i; i += 2; } while (i < 6); } [...dw()].join(',')", "0,2,4"),
        ("function* fof() { for (let x of [10, 20, 30]) { yield x + 1; } } [...fof()].join(',')", "11,21,31"),
        ("function* fin() { let o = {a: 1, b: 2, c: 3}; for (let k in o) { yield k + ':' + o[k]; } } [...fin()].join(',')", "a:1,b:2,c:3"),
        ("let g = function* fib(n) { let a = 0, b = 1; for (let i = 0; i < n; i++) { yield a; let t = a + b; a = b; b = t; } }; [...g(6)].join(',')", "0,1,1,2,3,5"),
        ("let o = { v: 10, *gen(x) { yield this.v; yield this.v + x; } }; [...o.gen(5)].join(',')", "10,15"),
        ("class C { constructor(v) { this.v = v; } *m() { yield this.v; yield this.v * 2; } static *sm() { yield 's1'; yield 's2'; } } [...new C(7).m()].join(',') + '|' + [...C.sm()].join(',')", "7,14|s1,s2"),
        ("let k = 'iter'; class B { base() { return 100; } } class D extends B { *[k]() { yield super.base(); yield 200; } } [...new D().iter()].join(',')", "100,200"),
        ("class P { #x = 9; *#pg() { yield this.#x; yield this.#x + 1; } run() { return [...this.#pg()].join(','); } } new P().run()", "9,10"),
        ("let obj = { *[Symbol.iterator]() { yield 'x'; yield 'y'; yield 'z'; } }; let out = []; for (let v of obj) { out.push(v); } out.join(',')", "x,y,z"),
        ("function* g() { yield 10; yield 20; yield 30; return 99; } let [a, b, ...rest] = g(); a + ',' + b + ',' + rest.join(':') + '|' + Array.from(g()).join(',') + '|' + [...new Set(g())].join(',')", "10,20,30|10,20,30|10,20,30"),
        ("function* pairs() { yield ['k1', 1]; yield ['k2', 2]; } let m = new Map(pairs()); m.get('k1') + ',' + m.get('k2') + ',' + m.size", "1,2,2"),
        ("function* g() { yield 1; } let it = g(); (it[Symbol.iterator]() === it) + ',' + (it instanceof g) + ',' + (Object.getPrototypeOf(it) === g.prototype) + ',' + Object.prototype.toString.call(g) + ',' + Object.prototype.toString.call(it)", "true,true,true,[object GeneratorFunction],[object Generator]"),
        ("let o = { *m() { yield 1; } }; let it = o.m(); (Object.getPrototypeOf(it) === o.m.prototype) + ',' + Object.prototype.hasOwnProperty.call(o.m.prototype, 'constructor')", "true,false"),
        ("function* g() { yield 1; yield 2; } let it = g(); let a = it.return(42); let b = it.next(); a.value + ',' + a.done + '|' + String(b.value) + ',' + b.done", "42,true|undefined,true"),
        ("function* g() { try { yield 1; yield 2; } finally { log.push('fin'); } } let log = []; let it = g(); let a = it.next(); let b = it.return(99); let c = it.next(); a.value + ',' + a.done + '|' + b.value + ',' + b.done + '|' + String(c.value) + ',' + c.done + '|' + log.join(',')", "1,false|99,true|undefined,true|fin"),
        ("function* g() { try { yield 1; } finally { yield 'from-finally'; } } let it = g(); let a = it.next(); let b = it.return(77); let c = it.next(); a.value + ',' + a.done + '|' + b.value + ',' + b.done + '|' + c.value + ',' + c.done", "1,false|from-finally,false|77,true"),
        ("function* g() { try { yield 1; } finally { return 'override'; } } let it = g(); let a = it.next(); let b = it.return(77); a.value + ',' + a.done + '|' + b.value + ',' + b.done", "1,false|override,true"),
        ("function* g() { yield 1; } let it = g(); let r = ''; try { it.throw('boom'); } catch (e) { r = e; } let after = it.next(); r + '|' + String(after.value) + ',' + after.done", "boom|undefined,true"),
        ("function* g() { try { yield 1; } catch (e) { yield 'caught:' + e; } yield 'after'; } let it = g(); let a = it.next(); let b = it.throw('err'); let c = it.next(); let d = it.next(); a.value + '|' + b.value + '|' + c.value + '|' + d.done", "1|caught:err|after|true"),
        ("function* g() { yield 1; yield 2; } let it = g(); it.next(); let r = ''; try { it.throw('die'); } catch (e) { r = e; } let after = it.next(); r + '|' + String(after.value) + ',' + after.done", "die|undefined,true"),
        ("function* g() { yield 1; } let it = g(); it.next(); it.next(); let r = ''; try { it.throw('after-done'); } catch (e) { r = e; } r", "after-done"),
        ("function* g() { yield 1; throw 'fail'; yield 2; } let it = g(); let a = it.next(); let r = ''; try { it.next(); } catch (e) { r = e; } let b = it.next(); a.value + '|' + r + '|' + String(b.value) + ',' + b.done", "1|fail|undefined,true"),
        ("let it; function* g() { it.next(); } it = g(); let r = ''; try { it.next(); } catch (e) { r = e.name; } r", "TypeError"),
        ("function* g() {} let r = ''; try { new g(); } catch (e) { r = e.name; } r", "TypeError"),
        ("let log = []; function* g(a = (log.push('def'), 10), { b } = { b: 20 }) { log.push('body'); yield a + b; } let it = g(); let pre = log.join(','); let r = it.next(); pre + '|' + log.join(',') + '|' + r.value", "def|def,body|30"),
        ("function* counter(start, step) { let n = start; while (true) { yield n; n += step; } } let a = counter(1, 2), b = counter(10, 10); a.next().value + ',' + b.next().value + ',' + a.next().value + ',' + b.next().value", "1,10,3,20"),
        ("function* inner() { yield 'i1'; yield 'i2'; return 'ret-val'; } function* outer() { let r = yield* inner(); yield 'got:' + r; } [...outer()].join(',')", "i1,i2,got:ret-val"),
        ("function* g() { yield* [1, 2]; yield* 'ab'; yield* new Set([3, 4]); } [...g()].join(',')", "1,2,a,b,3,4"),
        ("function* inner() { let x = yield 'a'; return x + 100; } function* outer() { let r = yield* inner(); return r * 2; } let it = outer(); let r1 = it.next(); let r2 = it.next(5); r1.value + ',' + r1.done + '|' + r2.value + ',' + r2.done", "a,false|210,true"),
        ("let log = []; function* inner() { try { yield 1; yield 2; } finally { log.push('inner-fin'); } } function* outer() { try { yield* inner(); } finally { log.push('outer-fin'); } } let it = outer(); let a = it.next(); let b = it.return(55); a.value + '|' + b.value + ',' + b.done + '|' + log.join(',')", "1|55,true|inner-fin,outer-fin"),
        ("function* inner() { try { yield 1; } catch (e) { yield 'inner-caught:' + e; } } function* outer() { yield* inner(); yield 'done'; } let it = outer(); let a = it.next(); let b = it.throw('oops'); let c = it.next(); a.value + '|' + b.value + '|' + c.value", "1|inner-caught:oops|done"),
        ("let closed = false; let custom = { [Symbol.iterator]() { return { next() { return { value: 1, done: false }; }, return() { closed = true; return { value: undefined, done: true }; } }; } }; function* outer() { yield* custom; } let it = outer(); let a = it.next(); let err = ''; try { it.throw('x'); } catch (e) { err = e.name; } a.value + '|' + closed + '|' + err", "1|true|TypeError"),
        ("function* sw(x) { switch (x) { case 1: yield 'one'; case 2: yield 'two'; break; default: yield 'def'; } yield 'end'; } [...sw(1)].join(',') + '|' + [...sw(9)].join(',')", "one,two,end|def,end"),
        ("function* nf() { try { try { yield 1; } finally { yield 2; } } finally { yield 3; } } let it = nf(); let r1 = it.next(), r2 = it.return(99), r3 = it.next(), r4 = it.next(); r1.value + ',' + r2.value + ',' + r3.value + ',' + r4.value + ',' + r4.done", "1,2,3,99,true"),
        ("function* sc() { let x = 1; { let x = 2; yield x; { let x = 3; yield x; } yield x; } yield x; } [...sc()].join(',')", "2,3,2,1"),
        ("function* dd() { let [a = yield 'da', b = yield 'db'] = [undefined, 10]; return a + ':' + b; } let it = dd(); let r1 = it.next(), r2 = it.next(5); r1.value + '|' + r2.value + ',' + r2.done", "da|5:10,true"),
        ("function* lit() { let o = { a: yield 1, [yield 2]: yield 3 }; let arr = [yield 4, yield 5]; return o.a + ',' + o.k + ',' + arr.join(':') + ',' + `${yield 6}-${yield 7}`; } let it = lit(); let vs = []; let r = it.next(); vs.push(r.value); r = it.next(10); vs.push(r.value); r = it.next('k'); vs.push(r.value); r = it.next(20); vs.push(r.value); r = it.next(30); vs.push(r.value); r = it.next(40); vs.push(r.value); r = it.next('A'); vs.push(r.value); r = it.next('B'); vs.join(',') + '|' + r.value", "1,2,3,4,5,6,7|10,20,30:40,A-B"),
        ("function* ops() { let a = (yield 1) || (yield 2); let b = (yield 3) && (yield 4); let c = (yield 5) ?? (yield 6); let d = yield yield 7; return a + ',' + b + ',' + c + ',' + d; } let it = ops(); it.next(); it.next(0); it.next(11); it.next(1); it.next(22); it.next(null); it.next(33); it.next(); let r = it.next(44); r.value", "11,22,33,44"),
        ("function* g(x) { let f = (y) => x + y; yield f(1); yield f(2); } [...g(10)].join(',')", "11,12"),
        ("function* g() { let x = yield 1; return x + 2; } let it = g(); let nxt = it.next; let r1 = nxt.call(it); let r2 = nxt.apply(it, [40]); let b = it.return.bind(it); let r3 = b(99); r1.value + ',' + r2.value + ',' + r3.value + ',' + r3.done", "1,42,99,true"),
        ("let nxt = (function*(){})().next; let r = ''; try { nxt.call({}); } catch (e) { r = e.name; } r", "TypeError"),
        ("let g = function* countdown(n) { if (n > 0) { yield n; yield* countdown(n - 1); } }; [...g(4)].join(',')", "4,3,2,1"),
        ("function* inner() { yield 1; throw 'boom'; } function* outer() { try { yield* inner(); } catch (e) { yield 'caught:' + e; } yield 'end'; } [...outer()].join(',')", "1,caught:boom,end"),
        ("function* inner() { try { yield 1; } finally { yield 'inner-fin-yield'; } } function* outer() { yield* inner(); yield 'unreachable'; } let it = outer(); let r1 = it.next(), r2 = it.return(88), r3 = it.next(); r1.value + ',' + r1.done + '|' + r2.value + ',' + r2.done + '|' + r3.value + ',' + r3.done", "1,false|inner-fin-yield,false|unreachable,false"),
        ("function* g(x) { yield* x; } let r1 = '', r2 = ''; try { g(123).next(); } catch (e) { r1 = e.name; } try { g(null).next(); } catch (e) { r2 = e.name; } r1 + ',' + r2", "TypeError,TypeError"),
        ("let bad = { [Symbol.iterator]() { return { next() { return 42; } }; } }; function* g() { yield* bad; } let r = ''; try { g().next(); } catch (e) { r = e.name; } r", "TypeError"),
        ("function* g() { yield 1; } g.prototype.tag = 'ok'; let a = g().tag; g.prototype = { tag: 'custom' }; let b = g().tag; g.prototype = null; let c = Object.getPrototypeOf(g()) === Object.getPrototypeOf(Object.getPrototypeOf((function*(){})())); a + ',' + b + ',' + c", "ok,custom,true"),
        ("function* g() { yield this.x; } let o = { x: 42, g: g }; o.g().next().value + ',' + g.call({ x: 99 }).next().value", "42,99"),
        ("let r = [...hoisted()].join(','); function* hoisted() { yield 'h1'; yield 'h2'; } r", "h1,h2"),
        ("function* innerGen() { let o = { x: 1, y: 2 }; for (let k in o) { yield k; } } let outer = { a: 1, b: 2 }; let out = []; for (let k in outer) { let g = innerGen(); out.push(k + ':' + g.next().value + ':' + g.next().value); } out.join(',')", "a:x:y,b:x:y"),
        ("function* innerGen(arr) { for (let x of arr) { yield x * 2; } } let out = []; for (let row of [[1, 2], [3, 4]]) { for (let v of innerGen(row)) { out.push(v); } } out.join(',')", "2,4,6,8"),
        ("function* seq(n) { yield n; yield n + 1; } let gs = [seq(1), seq(10), seq(20), seq(30), seq(40), seq(50)]; gs.map(x => x.next().value).join(',') + '|' + gs.map(x => x.next().value).join(',')", "1,10,20,30,40,50|2,11,21,31,41,51"),
        ("function* g() { yield* new Map([['a', 1], ['b', 2]]); } let o = Object.fromEntries(g()); o.a + ',' + o.b", "1,2"),
        ("function* g() { let a = (yield 1)?.x; let b = (yield 2)?.x; return String(a) + ',' + b; } let it = g(); it.next(); it.next(null); let r = it.next({ x: 7 }); r.value", "undefined,7"),
        ("let proto = { val() { return 55; } }; let obj = { *gen() { yield super.val(); yield 66; } }; Object.setPrototypeOf(obj, proto); [...obj.gen()].join(',')", "55,66"),
        ("function* g() { try { yield 1; throw 'after'; } catch (e) { yield 'c:' + e; } finally { yield 'f'; } } [...g()].join(',')", "1,c:after,f"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, value in [
        ("let yield = 10; function* g() { function f() { let yield = 5; return yield; } yield f(); } yield + g().next().value", 15.0),
        ("function sum(a, b, c) { return a + b + c; } function* g() { yield 10; yield 20; yield 30; } sum(...g())", 60.0),
    ]:
        yield source, pack(">d", value).hex()
    # Generator syntax errors and fail-closed capacity limits
    for source, offset in [
        ("function* g(a = yield 1) {}", 16),
        ("function* g() { yield\n* 1; }", 22),
        ("function* g() { var yield = 1; }", 20),
        ("function* g(yield) {}", 12),
        ("function* g() { yield = 1; }", 22),
        ("function* g() { function yield() {} }", 25),
        ("class C { *constructor() {} }", 11),
        ("class C { static *prototype() {} }", 18),
        ("let o = { *get m() {} };", 15),
        ("let o = { get *m() {} };", 14),
    ]:
        yield source, ["invalid", offset]
    yield "function* g() { yield 1; } g(); g(); g(); g(); g(); g(); g(); g(); g();", ["limit", 0]
    # ES6+ Promise, AggregateError, and FIFO microtask queue (ECMA-262 §27.2)
    for source, value in [
        ("new Promise((resolve) => resolve(42))", 42.0),
        ("new Promise((resolve, reject) => { resolve(1); resolve(2); reject(3); })", 1.0),
        ("Promise.resolve(7).then(x => x * 6)", 42.0),
        ("Promise.resolve(1).then(x => x + 1).then(x => x * 10).then(x => x + 5)", 25.0),
        ("Promise.resolve(5).then(null, null).then(123).then(x => x * 2)", 10.0),
        ("Promise.resolve(1).then(v => Promise.resolve(v + 10)).then(v => v * 2)", 22.0),
        ("Promise.resolve(-9).then(Math.abs)", 9.0),
        ("Promise.resolve({ then(res) { res(123); } })", 123.0),
        ("Promise.resolve({ then: 42 }).then(o => o.then)", 42.0),
        ("Promise.resolve(7).finally(null)", 7.0),
        ("Promise.all([]).then(a => a.length)", 0.0),
        ("Promise.race([42, Promise.resolve(99)])", 42.0),
        ("Promise.allSettled([]).then(a => a.length)", 0.0),
    ]:
        yield source, pack(">d", value).hex()
    yield "let p = Promise.resolve(1); Promise.resolve(p) === p", "true"
    for source, text in [
        ("new Promise((resolve, reject) => { reject('err1'); reject('err2'); resolve('ok'); }).catch(e => 'caught:' + e)", "caught:err1"),
        ("let order = []; new Promise((resolve) => { order.push('exec'); resolve('done'); }).then(v => { order.push(v); return order.join(','); }); order.push('sync'); Promise.resolve().then(() => order.join(','))", "exec,sync,done"),
        ("let log = ''; let p = new Promise(r => { log += '1'; r(2); }); log += '3'; p.then(v => log + v)", "132"),
        ("new Promise(() => { throw 'boom'; }).catch(e => 'caught:' + e)", "caught:boom"),
        ("new Promise((res) => { res('kept'); throw 'ignored'; })", "kept"),
        ("new Promise((res, rej) => { rej('first'); throw 'second'; }).catch(e => e)", "first"),
        ("let r = ''; try { Promise(() => {}); } catch (e) { r = e.name; } r", "TypeError"),
        ("let r = ''; try { new Promise(); } catch (e) { r = e.name; } r", "TypeError"),
        ("let r = ''; try { new Promise(123); } catch (e) { r = e.name; } r", "TypeError"),
        ("let r; let p = new Promise(res => { r = res; }); r(p); p.catch(e => e.name)", "TypeError"),
        ("Promise.resolve('hi')", "hi"),
        ("Promise.reject('bad').catch(e => 'got:' + e)", "got:bad"),
        ("Promise.reject(99).then(x => 'ok:' + x, e => 'err:' + e)", "err:99"),
        ("Promise.reject('x').then(v => 'no').then(null).catch(e => 'end:' + e)", "end:x"),
        ("Promise.resolve(1).then(() => { throw 'mid'; }).then(() => 'skip').catch(e => 'rec:' + e).then(v => v + '!')", "rec:mid!"),
        ("Promise.resolve(1).then(() => Promise.reject('nested')).catch(e => 'c:' + e)", "c:nested"),
        ("Promise.resolve(42).then(String)", "42"),
        ("Promise.resolve({ then(res, rej) { rej('tErr'); } }).catch(e => 'c:' + e)", "c:tErr"),
        ("Promise.resolve({ then() { throw 'tThrow'; } }).catch(e => 'c:' + e)", "c:tThrow"),
        ("Promise.resolve({ then(res, rej) { res('win'); res('lose'); rej('lose2'); throw 'lose3'; } })", "win"),
        ("Promise.resolve({ then(res) { res({ then(r2) { r2('deep'); } }); } })", "deep"),
        ("new Promise(res => res({ then(r) { r(this.v); }, v: 'boundThis' }))", "boundThis"),
        ("let out = []; Promise.resolve().then(() => out.push('a1')).then(() => out.push('a2')); Promise.resolve().then(() => out.push('b1')).then(() => out.push('b2')).then(() => out.join(','))", "a1,b1,a2,b2"),
        ("let out = []; Promise.resolve().then(() => { out.push(1); return Promise.resolve(4); }).then(v => out.push(v)); Promise.resolve().then(() => out.push(2)).then(() => out.push(3)).then(() => out.push(5)).then(() => out.push(6)).then(() => out.join(','))", "1,2,3,5,4,6"),
        ("let out = []; let p = new Promise(r => r(Promise.resolve('p'))); p.then(v => out.push(v)); Promise.resolve().then(() => out.push(1)).then(() => out.push(2)).then(() => out.push(3)).then(() => out.join(','))", "1,2,p,3"),
        ("let ran = false; Promise.resolve(10).finally(() => { ran = true; return 999; }).then(v => v + ':' + ran)", "10:true"),
        ("let ran = false; Promise.reject('e1').finally(() => { ran = true; return 999; }).catch(e => e + ':' + ran)", "e1:true"),
        ("Promise.resolve(10).finally(() => { throw 'finThrow'; }).catch(e => 'c:' + e)", "c:finThrow"),
        ("Promise.reject('e1').finally(() => { throw 'finOverride'; }).catch(e => 'c:' + e)", "c:finOverride"),
        ("let log = []; Promise.resolve('ok').finally(() => Promise.resolve().then(() => log.push('fin'))).then(v => { log.push(v); return log.join(','); })", "fin,ok"),
        ("Promise.resolve('ok').finally(() => Promise.reject('asyncFinErr')).catch(e => 'c:' + e)", "c:asyncFinErr"),
        ("Promise.reject('orig').finally(() => Promise.resolve('ignored')).catch(e => 'kept:' + e)", "kept:orig"),
        ("Promise.reject('r').finally(123).catch(e => 'pass:' + e)", "pass:r"),
        ("let log = []; Promise.resolve('v').finally(() => log.push('f')).then(v => log.push(v)); Promise.resolve().then(() => log.push(1)).then(() => log.push(2)).then(() => log.push(3)).then(() => log.push(4)).then(() => log.join(','))", "f,1,2,3,v,4"),
        ("Promise.all([1, Promise.resolve(2), 3]).then(a => a.join(','))", "1,2,3"),
        ("let r1; let p1 = new Promise(r => { r1 = r; }); let all = Promise.all([p1, Promise.resolve('b'), 'c']); r1('a'); all.then(a => a.join(','))", "a,b,c"),
        ("Promise.all([Promise.resolve(1), Promise.reject('fail'), Promise.resolve(3)]).catch(e => 'err:' + e)", "err:fail"),
        ("Promise.all(new Set([Promise.resolve(10), 20])).then(a => a.join(','))", "10,20"),
        ("Promise.all('ab').then(a => a.join('-'))", "a-b"),
        ("Promise.all(123).catch(e => e.name)", "TypeError"),
        ("Promise.all(null).catch(e => e.name)", "TypeError"),
        ("let r1, r2; let p1 = new Promise(r => { r1 = r; }); let p2 = new Promise(r => { r2 = r; }); let race = Promise.race([p1, p2]); r2('second'); r1('first'); race", "second"),
        ("Promise.race([Promise.reject('fastErr'), Promise.resolve('slow')]).catch(e => 'c:' + e)", "c:fastErr"),
        ("Promise.race(null).catch(e => e.name)", "TypeError"),
        ("Promise.allSettled([Promise.resolve(1), Promise.reject('no'), 3]).then(a => a.map(x => x.status + ':' + (x.status === 'fulfilled' ? x.value : x.reason)).join('|'))", "fulfilled:1|rejected:no|fulfilled:3"),
        ("Promise.allSettled(undefined).catch(e => e.name)", "TypeError"),
        ("Promise.any([Promise.reject('e1'), Promise.resolve('win'), Promise.reject('e2')])", "win"),
        ("Promise.any([Promise.reject('e1'), Promise.reject('e2')]).catch(e => e.name + ':' + (e instanceof AggregateError) + ':' + (e instanceof Error) + ':' + e.errors.join(','))", "AggregateError:true:true:e1,e2"),
        ("Promise.any([]).catch(e => e.name + ':' + e.errors.length)", "AggregateError:0"),
        ("Promise.any(42).catch(e => e.name)", "TypeError"),
        ("let e = new AggregateError([1, 2], 'multi'); e.name + ':' + e.message + ':' + e.errors.join(',') + ':' + (e instanceof AggregateError) + ':' + (e instanceof Error)", "AggregateError:multi:1,2:true:true"),
        ("let e = AggregateError(['a', 'b']); e.name + ':' + e.message + ':' + e.errors.join(',')", "AggregateError::a,b"),
        ("let { promise, resolve } = Promise.withResolvers(); resolve('wr'); promise", "wr"),
        ("let { promise, reject } = Promise.withResolvers(); reject('wrErr'); promise.catch(e => 'c:' + e)", "c:wrErr"),
        ("let p = Promise.resolve(1); (p instanceof Promise) + ',' + Object.prototype.toString.call(p) + ',' + Promise.prototype[Symbol.toStringTag] + ',' + (Promise[Symbol.species] === Promise)", "true,[object Promise],Promise,true"),
        ("let r = ''; try { Promise.prototype.then.call({}, () => {}); } catch (e) { r = e.name; } r", "TypeError"),
        ("let r = ''; try { Promise.resolve.call(null, 1); } catch (e) { r = e.name; } r", "TypeError"),
        ("class MyPromise extends Promise {} let mp = new MyPromise(r => r(55)); mp.then(v => v + ':' + (mp instanceof MyPromise) + ':' + (mp instanceof Promise))", "55:true:true"),
        ("class MyPromise extends Promise { constructor(e) { super(e); this.tag = 'sub'; } } let mp = new MyPromise(r => r(7)); mp.then(v => v + ':' + mp.tag)", "7:sub"),
        ("let { promise, resolve } = Promise.withResolvers(); let f = resolve.bind(null, 'boundVal'); f(); promise", "boundVal"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "Promise.reject('unhandledTop')", ["throw", "s:" + "unhandledTop".encode("utf-16be").hex()]
    # Fail-closed unsettled Promises and bounded PromisePool capacity
    yield "new Promise(() => {})", ["unsupported", 0]
    yield "Promise.race([])", ["unsupported", 0]
    yield "for (let i = 0; i < 70; i++) { Promise.resolve(i); } 1", ["limit", 0]
    # ES2017 async functions, async arrows, async methods, and await (ECMA-262 §15.8 / §27.7)
    for source, value in [
        ("async function f() { return 42; } f()", 42.0),
        ("f(); async function f() { return 7; }", 7.0),
        ("async function f() { return await 42; } f()", 42.0),
        ("async function f() { return await Promise.resolve(Promise.resolve(99)); } f()", 99.0),
        ("async function f(a, b = a * 2) { return await Promise.resolve(a + b); } f(7)", 21.0),
        ("async function f({ a, b = 10 }, ...rest) { return (await a) + b + rest.length; } f({ a: Promise.resolve(5) }, 1, 2, 3)", 18.0),
        ("const f = async function(x) { return await x + 1; }; f(41)", 42.0),
        ("const fact = async function f(n) { return n <= 1 ? 1 : n * await f(n - 1); }; fact(5)", 120.0),
        ("(async function() { return await Promise.resolve(123); })()", 123.0),
        ("const f = async x => await Promise.resolve(x * 3); f(14)", 42.0),
        ("(async () => await 9)()", 9.0),
        ("const f = async (a, b) => { const c = await a; return c + await b; }; f(Promise.resolve(10), Promise.resolve(32))", 42.0),
        ("(async () => ({ v: await 5 }))().then(o => o.v)", 5.0),
        ("const obj = { k: 100, make() { return async x => this.k + await Promise.resolve(x); } }; obj.make()(23)", 123.0),
        ("const o = { x: 7, async m(y) { return this.x + await Promise.resolve(y); } }; o.m(5)", 12.0),
        ("const o = { async ['run'](x) { return await x * 2; } }; o.run(21)", 42.0),
        ("class Base { async val() { return await Promise.resolve(10); } } class Sub extends Base { async val() { return (await super.val()) + await Promise.resolve(32); } } new Sub().val()", 42.0),
        ("class C { #base = 10; async #add(x) { return this.#base + await Promise.resolve(x); } async run(x) { return await this.#add(x) * 2; } } new C().run(11)", 42.0),
        ("class C { async ['compute'](x) { return await Promise.resolve(x + 1); } } new C().compute(41)", 42.0),
        ("async function f() { const t = { then(res) { res(99); } }; return await t; } f()", 99.0),
        ("async function f() { return await await Promise.resolve(7); } f()", 7.0),
        ("async function f() { return -(await 5) + (!(await 0) ? 10 : 0) + ((await 2) ** 3); } f()", 13.0),
        ("async function f() { return (await Promise.resolve(1)) + (await Promise.resolve(2)) + (await Promise.resolve(3)); } f()", 6.0),
        ("async function f() { const add = (a, b) => a + b; return add(await Promise.resolve(19), await Promise.resolve(23)); } f()", 42.0),
        ("async function f() { return (await Promise.resolve(0)) || (await Promise.resolve(5)) && (await Promise.resolve(42)); } f()", 42.0),
        ("async function f() { let s = 0; for (let i = 1; i <= 20; i++) { s += await i; } return s; } f()", 210.0),
        ("async function inc(n) { return (await Promise.resolve(n)) + 1; } async function run() { let v = 0; for (let i = 0; i < 12; i++) { v = await inc(v); } return v; } run()", 12.0),
        ("Promise.resolve(5).then(async x => (await Promise.resolve(x * 2)) + 1)", 11.0),
        ("new Promise(async (resolve) => { const v = await Promise.resolve(7); resolve(v * 6); })", 42.0),
        ("let await = 10; await + 5", 15.0),
        ("let async = 3; async + 4", 7.0),
        ("function async(x) { return x * 2; } async(21)", 42.0),
        ("async function f() { function g(await) { return await + 1; } return await g(41); } f()", 42.0),
        ("async function f() { let x = 5; let g = () => x + 1; return await g(); } f()", 6.0),
        ("async function await() { return 77; } await()", 77.0),
        ("let async = 5; async\nfunction f() { return 1; } f()", 1.0),
    ]:
        yield source, pack(">d", value).hex()
    yield "async function f() {} f()", "undefined"
    yield "async function f() { return true; } f()", "true"
    yield "async function f() { return null; } f()", "null"
    yield "async function f() { return 1; } f() instanceof Promise", "true"
    yield "class A { async m() {} }", "undefined"
    for source, text in [
        ("async function f() { return 'hello'; } f()", "hello"),
        ("async function f() { return await Promise.resolve('ok'); } f()", "ok"),
        ("async function f() {} typeof f + ':' + Object.prototype.toString.call(f) + ':' + (f.prototype === undefined) + ':' + ('prototype' in f)", "function:[object AsyncFunction]:true:false"),
        ("async function f() {} let err = ''; try { new f(); } catch (e) { err = e.name; } err", "TypeError"),
        ("async function f(a = (() => { throw 'param_err'; })()) { return 1; } f().catch(e => 'caught:' + e)", "caught:param_err"),
        ("const f = async function g() { return typeof g + ':' + Object.prototype.toString.call(g); }; f()", "function:[object AsyncFunction]"),
        ("const syncArrow = async => async + 1; (syncArrow(41) instanceof Promise) + ':' + syncArrow(41)", "false:42"),
        ("const f = async x => x; Object.prototype.toString.call(f) + ':' + ('prototype' in f)", "[object AsyncFunction]:false"),
        ("const o = { async m() {} }; Object.prototype.toString.call(o.m) + ':' + ('prototype' in o.m)", "[object AsyncFunction]:false"),
        ("const o = { async m() {} }; let err = ''; try { new o.m(); } catch (e) { err = e.name; } err", "TypeError"),
        ("class C { static async s(v) { return await v * 3; } async i(v) { return await v + 1; } } Promise.all([C.s(4), new C().i(9)]).then(a => a.join(','))", "12,10"),
        ("async function f() { return [await 1, await 'a', await false, await null, await undefined].map(String).join(','); } f()", "1,a,false,null,undefined"),
        ("async function f() { const t = { then(_, rej) { rej('t_err'); } }; try { await t; return 'no'; } catch (e) { return 'c:' + e; } } f()", "c:t_err"),
        ("async function f() { return typeof await 'hi' + ':' + typeof await 1; } f()", "string:number"),
        ("async function f() { return [await Promise.resolve('x'), await Promise.resolve('y')].join('-'); } f()", "x-y"),
        ("async function f() { return (await Promise.resolve(null)) ?? (await Promise.resolve('fallback')); } f()", "fallback"),
        ("async function f() { throw 'sync_err'; } const p = f(); p.catch(e => 'r:' + e)", "r:sync_err"),
        ("async function f() { try { await Promise.reject('boom'); return 'no'; } catch (e) { return 'caught:' + e; } } f()", "caught:boom"),
        ("const log = []; async function f() { try { await Promise.resolve(1); await Promise.reject('e2'); } catch (e) { log.push(e); return 'ok'; } finally { log.push('fin'); } } f().then(v => log.join(',') + ':' + v)", "e2,fin:ok"),
        ("const log = []; async function f() { try { return await Promise.resolve('ok'); } finally { log.push('fin'); } } f().then(v => log.join(',') + ':' + v)", "fin:ok"),
        ("const log = []; async function f() { try { return await Promise.resolve('a'); } finally { await Promise.resolve(); log.push('afin'); } } f().then(v => log.join(',') + ':' + v)", "afin:a"),
        ("async function f() { try { await Promise.reject('ignored'); } finally { return 'override'; } } f()", "override"),
        ("async function f() { return Promise.reject('ret_rej'); } f().catch(e => 'c:' + e)", "c:ret_rej"),
        ("async function f() { let out = []; for (const x of [1, 2, 3, 4]) { const v = await Promise.resolve(x); if (v === 2) { continue; } if (v === 4) { break; } out.push(v); } return out.join(','); } f()", "1,3"),
        ("async function f(k) { switch (await Promise.resolve(k)) { case 1: return await Promise.resolve('one'); case 2: return await Promise.resolve('two'); default: return 'other'; } } f(2)", "two"),
        ("const log = []; async function f() { log.push(1); await Promise.resolve(); log.push(3); } f(); log.push(2); Promise.resolve().then(() => log.push(4)).then(() => log.join(','));", "1,2,3,4"),
        ("const log = []; async function f() { await Promise.resolve(); log.push('a'); } f(); Promise.resolve().then(() => log.push('p1')).then(() => log.push('p2')).then(() => log.join(','));", "a,p1,p2"),
        ("const log = []; async function a() { log.push('a1'); await Promise.resolve(); log.push('a2'); await Promise.resolve(); log.push('a3'); } async function b() { log.push('b1'); await Promise.resolve(); log.push('b2'); } Promise.all([a(), b()]).then(() => log.join(','));", "a1,b1,a2,b2,a3"),
        ("Promise.reject('e').catch(async e => 'fixed:' + await Promise.resolve(e))", "fixed:e"),
        ("const log = []; Promise.resolve('v').finally(async () => { await Promise.resolve(); log.push('fin'); }).then(v => log.join(',') + ':' + v)", "fin:v"),
        ("async function inner() { await Promise.resolve(); throw 'deep'; } Promise.resolve(1).then(async () => await inner()).catch(e => 'caught:' + e)", "caught:deep"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "async function f() { throw 'uncaught_err'; } f()", ["throw", "s:" + "uncaught_err".encode("utf-16be").hex()]
    yield "async function f() { await Promise.reject('rej_err'); } f()", ["throw", "s:" + "rej_err".encode("utf-16be").hex()]
    for source, offset in [
        ("async function f(a = await 1) {}", 21),
        ("async (a = await 1) => 1", 11),
        ("async function f() { let g = (await) => 1; }", 30),
        ("(async function await() {})", 16),
        ("async\n(x) => x", 10),
        ("async function f() { return await; }", 33),
    ]:
        yield source, ["invalid", offset]
    for source, offset in [
        ("async function f() { await new Promise(() => {}); } f()", 0),
        ("async function f() {} class C extends f {}", 38),
        ("async function f() {} ({}) instanceof f", 27),
    ]:
        yield source, ["unsupported", offset]
    # ES2018 async generators (async function*, async *methods, yield*, and for await...of)
    for source, value in [
        ("async function* g() { yield 1; yield 2; yield 3; } async function run() { let s = 0; for await (const x of g()) { s += x; } return s; } run()", 6.0),
    ]:
        yield source, pack(">d", value).hex()
    for source, text in [
        ("async function* g() { const a = await Promise.resolve(10); yield a + 1; yield Promise.resolve(20); return Promise.resolve(30); } async function run() { const it = g(); const r1 = await it.next(); const r2 = await it.next(); const r3 = await it.next(); const r4 = await it.next(); return [r1.value, r1.done, r2.value, r2.done, r3.value, r3.done, String(r4.value), r4.done].join(','); } run()",
         "11,false,20,false,30,true,undefined,true"),
        ("const o = { k: 5, async *m() { yield this.k; yield this.k + 1; } }; class C { async *inst() { yield 10; } static async *stat() { yield 20; } async *['comp']() { yield 30; } async *#priv() { yield 40; } async *pub() { yield* this.#priv(); } } async function run() { const out = []; for await (const x of o.m()) { out.push(x); } for await (const x of new C().inst()) { out.push(x); } for await (const x of C.stat()) { out.push(x); } for await (const x of new C().comp()) { out.push(x); } for await (const x of new C().pub()) { out.push(x); } return out.join(','); } run()",
         "5,6,10,20,30,40"),
        ("async function* g() {} const it = g(); const o = { async *m() {} }; [Object.prototype.toString.call(g), Object.prototype.toString.call(it), Object.prototype.toString.call(o.m), it[Symbol.asyncIterator]() === it, typeof it[Symbol.iterator], typeof g.prototype, typeof o.m.prototype, Object.getPrototypeOf(it) === g.prototype].join('|')",
         "[object AsyncGeneratorFunction]|[object AsyncGenerator]|[object AsyncGeneratorFunction]|true|undefined|object|object|true"),
        ("async function* g() {} let err = ''; try { new g(); } catch (e) { err = e.name; } err",
         "TypeError"),
        ("async function* g() { const a = yield 1; const b = yield a * 2; return b + 10; } async function run() { const it = g(); const r1 = await it.next(); const r2 = await it.next(5); const r3 = await it.next(7); return [r1.value, r2.value, r3.value, r3.done].join(','); } run()",
         "1,10,17,true"),
        ("async function* g() { try { yield Promise.reject('boom'); } catch (e) { yield 'caught:' + e; } } async function run() { const out = []; for await (const x of g()) { out.push(x); } return out.join(','); } run()",
         "caught:boom"),
        ("const log = []; async function* g() { try { yield 1; return Promise.resolve(99); } finally { log.push('fin'); } } async function run() { const it = g(); const r1 = await it.next(); const r2 = await it.next(); return [r1.value, r2.value, r2.done, log.join(',')].join('|'); } run()",
         "1|99|true|fin"),
        ("const log = []; async function* g() { try { yield 1; return Promise.reject('ret_rej'); } finally { log.push('fin'); } } async function run() { const it = g(); const r1 = await it.next(); let e1 = ''; try { await it.next(); } catch (e) { e1 = e; } return [r1.value, e1, log.join(',')].join('|'); } run()",
         "1|ret_rej|fin"),
        ("async function* g() { yield 1; return; } async function run() { const it = g(); const a = await it.next(); const b = await it.next(); return [a.value, a.done, String(b.value), b.done].join(','); } run()",
         "1,false,undefined,true"),
        ("const log = []; async function* g() { try { yield 1; yield 2; } finally { log.push('fin'); } } async function run() { const it = g(); const r1 = await it.next(); const r2 = await it.return(Promise.resolve(77)); const r3 = await it.next(); return [r1.value, r2.value, r2.done, String(r3.value), r3.done, log.join(',')].join('|'); } run()",
         "1|77|true|undefined|true|fin"),
        ("async function* g() { try { yield 1; } catch (e) { yield 'got:' + e; } } async function run() { const it = g(); const r1 = await it.next(); const r2 = await it.throw('err'); const r3 = await it.next(); return [r1.value, r2.value, r2.done, r3.done].join('|'); } run()",
         "1|got:err|false|true"),
        ("async function* g() { yield 1; } async function run() { const a = g(); const r1 = await a.return(42); const b = g(); let e1 = ''; try { await b.throw('bad'); } catch (e) { e1 = e; } const r2 = await b.next(); return [r1.value, r1.done, e1, r2.done].join('|'); } run()",
         "42|true|bad|true"),
        ("async function* g() { yield await Promise.resolve('a'); yield await Promise.resolve('b'); return 'c'; } Promise.all([(() => { const it = g(); return Promise.all([it.next(), it.next(), it.next()]).then(rs => rs.map(r => r.value + ':' + r.done).join('|')); })()]).then(a => a[0])",
         "a:false|b:false|c:true"),
        ("async function* g() {} const next = g().next; next.call({}).catch(e => e.name)",
         "TypeError"),
        ("async function* g(x = (() => { throw 'p_err'; })()) { yield x; } let out = ''; try { g(); } catch (e) { out = 'sync:' + e; } out",
         "sync:p_err"),
        ("async function* g() { throw 'body_err'; } g().next().catch(e => 'c:' + e)",
         "c:body_err"),
        ("const f = async function*(n) { for (let i = 0; i < n; i++) { yield i; } }; async function run() { const out = []; for await (const x of f(3)) { out.push(x); } return out.join(','); } run()",
         "0,1,2"),
        ("const f = async function* gen(n) { if (n > 0) { yield n; yield* gen(n - 1); } }; async function run() { const out = []; for await (const x of f(3)) { out.push(x); } return out.join(','); } run()",
         "3,2,1"),
        ("async function run() { const out = []; for await (const x of g()) { out.push(x); } return out.join(','); } async function* g() { yield 'h1'; yield 'h2'; } run()",
         "h1,h2"),
        ("async function* inner() { yield await Promise.resolve('x'); yield 'y'; return 'ret'; } async function* outer() { yield* [1, Promise.resolve(2)]; const r = yield* inner(); yield r; } async function run() { const out = []; for await (const v of outer()) { out.push(v); } return out.join(','); } run()",
         "1,2,x,y,ret"),
        ("async function* inner() { try { yield 1; } catch (e) { yield 'in:' + e; } } async function* outer() { yield* inner(); } async function run() { const it = outer(); const r1 = await it.next(); const r2 = await it.throw('boom'); const r3 = await it.next(); return [r1.value, r2.value, r2.done, r3.done].join('|'); } run()",
         "1|in:boom|false|true"),
        ("const log = []; async function* inner() { try { yield 1; yield 2; } finally { log.push('inner_fin'); } } async function* outer() { try { yield* inner(); } finally { log.push('outer_fin'); } } async function run() { const it = outer(); const r1 = await it.next(); const r2 = await it.return(99); return [r1.value, r2.value, r2.done, log.join(',')].join('|'); } run()",
         "1|99|true|inner_fin,outer_fin"),
        ("function* sg() { yield Promise.resolve('g1'); yield 'g2'; } const custom = { [Symbol.asyncIterator]() { let i = 0; return { next() { return Promise.resolve(i < 2 ? { value: 'c' + i++, done: false } : { value: undefined, done: true }); } }; } }; async function run() { const out = []; for await (const x of [Promise.resolve(1), 2]) { out.push(x); } for await (const x of 'ab') { out.push(x); } for await (const x of new Set([Promise.resolve('s')])) { out.push(x); } for await (const x of sg()) { out.push(x); } for await (const x of custom) { out.push(x); } return out.join(','); } run()",
         "1,2,a,b,s,g1,g2,c0,c1"),
        ("async function run() { const m = new Map([['a', 1], ['b', 2]]); const out = []; for await (const [k, v] of m) { out.push(k + '=' + v); } return out.join(','); } run()",
         "a=1,b=2"),
        ("const log = []; async function* g() { try { yield 1; yield 2; yield 3; } finally { log.push('ag_fin'); } } const custom = { [Symbol.asyncIterator]() { let i = 0; return { next() { return Promise.resolve({ value: ++i, done: false }); }, return() { log.push('custom_ret'); return Promise.resolve({ value: undefined, done: true }); } }; } }; async function run() { for await (const x of g()) { log.push('g' + x); if (x === 2) { break; } } for await (const x of custom) { log.push('c' + x); if (x === 1) { break; } } return log.join(','); } run()",
         "g1,g2,ag_fin,c1,custom_ret"),
        ("const log = []; async function* g() { try { yield 1; yield 2; } finally { log.push('gen_fin'); } } async function run() { for await (const x of g()) { try { log.push('v' + x); if (x === 1) { break; } } finally { log.push('inner_fin'); } } return log.join(','); } run()",
         "v1,inner_fin,gen_fin"),
        ("async function* g() { yield 1; yield 2; yield 3; yield 4; } async function run() { const out = []; for await (const x of g()) { if (x % 2 === 0) { continue; } out.push(x); } return out.join(','); } run()",
         "1,3"),
        ("async function* src() { yield await Promise.resolve(1); yield await Promise.resolve(2); } async function* double() { for await (const x of src()) { yield x * 10; } } async function run() { const out = []; for await (const y of double()) { out.push(y); } return out.join(','); } run()",
         "10,20"),
        ("async function run() { let r1 = '', r2 = ''; try { for await (const x of [Promise.reject('bad_el')]) {} } catch (e) { r1 = e; } try { for await (const x of 42) {} } catch (e) { r2 = e.name; } return r1 + '|' + r2; } run()",
         "bad_el|TypeError"),
        ("async function run() { let out = []; let async; for await (async of [1, 2]) { out.push(async); } return out.join(','); } run()",
         "1,2"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("for await (const x of [1]) {}", 4),
        ("function f() { for await (const x of [1]) {} }", 19),
        ("function* g() { for await (const x of [1]) {} }", 20),
        ("async function f() { for await (let i = 0; i < 1; i++) {} }", 41),
        ("async function f() { for await (let k in {}) {} }", 38),
        ("async function* g(a = yield 1) {}", 22),
        ("async function* g(a = await 1) {}", 22),
        ("async function* g(await) {}", 18),
        ("async function* g(yield) {}", 18),
        ("class C { async *constructor() {} }", 17),
        ("class C { static async *prototype() {} }", 24),
        ("const o = { async\n*m() {} };", 18),
    ]:
        yield source, ["invalid", offset]
    yield "async function* g() { yield 1; } const it = g(); for (let i = 0; i < 20; i++) { it.next(); } 1", ["limit", 0]
    # Labeled statements and labeled break / continue (ECMA-262 §14.13, §14.8, §14.9)
    for source, value in [
        ("let x = 0; a: { x = 1; break a; x = 2; } x;", 1.0),
        ("let x = 0; a: { b: { x += 1; break a; x += 10; } x += 100; } x;", 1.0),
        ("let x = 0; a: { b: { x += 1; break b; x += 10; } x += 100; } x;", 101.0),
        ("let x = 5; a: break a; x;", 5.0),
        ("let x = 5; a: ; x;", 5.0),
        ("let sum = 0; outer: for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) if (j === 2) continue outer; else sum += 1; sum;", 8.0),
        ("let sum = 0; outer: for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) if (i === 2 && j === 1) break outer; else sum += 1; sum;", 9.0),
        ("let x = 0; a: if (true) { x = 1; break a; x = 2; } else { x = 3; } x;", 1.0),
        ("let x = 0; a: if (false) { x = 1; } else { x = 3; break a; x = 4; } x;", 3.0),
        ("let x = 0; if (true) a: { x = 10; break a; x = 20; } else x = 30; x;", 10.0),
        ("let x = 0; sw: switch (2) { case 1: x = 1; break sw; case 2: x = 2; break sw; default: x = 9; } x;", 2.0),
        ("let x = 0; \\u0061: { x = 7; break a; x = 9; } x;", 7.0),
        ("let x = 0; a: { x = 8; break \\u0061; x = 9; } x;", 8.0),
        ("let r = 0; a: { const f = () => { a: { break a; return 1; } return 2; }; r = f(); break a; r = 99; } r;", 2.0),
        ("let x = 0; a: { x = 3; break a } x;", 3.0),
        ("let x = 0; a: { x = 4; break a\nx = 9; } x;", 4.0),
        ("let r = 0; a: { try { break a; } finally { r = 10; } r = 99; } r;", 10.0),
        ("function f() { a: { try { break a; } finally { return 7; } } return 9; } f();", 7.0),
    ]:
        yield source, pack(">d", value).hex()
    for source, text in [
        ("let s = ''; outer: for (let i = 0; i < 3; i++) { for (let j = 0; j < 3; j++) { if (j === 1) continue outer; s += i + ':' + j + ','; } } s;", "0:0,1:0,2:0,"),
        ("let s = ''; outer: for (let i = 0; i < 3; i++) { for (let j = 0; j < 3; j++) { if (i === 1 && j === 1) break outer; s += i + ':' + j + ','; } } s;", "0:0,0:1,0:2,1:0,"),
        ("let s = ''; a: b: for (let i = 0; i < 4; i++) { for (let j = 0; j < 3; j++) { if (i === 1 && j === 1) continue a; if (i === 2 && j === 1) break b; s += i + '' + j + ','; } } s;", "00,01,02,10,20,"),
        ("let i = 0, s = ''; outer: while (i < 3) { i++; let j = 0; while (j < 3) { j++; if (j === 2) continue outer; s += i + '' + j + ','; } } s;", "11,21,31,"),
        ("let i = 0, s = ''; outer: while (i < 5) { i++; let j = 0; while (j < 3) { j++; if (i === 2 && j === 2) break outer; s += i + '' + j + ','; } } s;", "11,12,13,21,"),
        ("let i = 0, s = ''; outer: do { i++; let j = 0; do { j++; if (j === 2) continue outer; s += i + '' + j + ','; } while (j < 3); } while (i < 3); s;", "11,21,31,"),
        ("let i = 0, s = ''; outer: do { i++; let j = 0; do { j++; if (i === 2 && j === 2) break outer; s += i + '' + j + ','; } while (j < 3); } while (i < 4); s;", "11,12,13,21,"),
        ("let log = ''; outer: for (let i = 0; i < 4; i++) { switch (i) { case 0: log += '0'; break; case 1: log += '1'; continue outer; case 2: log += '2'; break outer; } log += '!'; } log;", "0!12"),
        ("let log = ''; a: { try { log += 't'; break a; log += 'X'; } finally { log += 'f'; } log += 'Y'; } log;", "tf"),
        ("let log = ''; outer: for (let i = 0; i < 3; i++) { try { for (let j = 0; j < 2; j++) { try { log += i + '' + j; if (j === 0) continue outer; } finally { log += 'i'; } } } finally { log += 'o'; } log += 'Z'; } log;", "00io10io20io"),
        ("let log = ''; outer: for (let i = 0; i < 3; i++) { try { for (let j = 0; j < 2; j++) { try { log += i + '' + j; if (i === 1) break outer; } finally { log += 'i'; } } } finally { log += 'o'; } } log;", "00i01io10io"),
        ("let out = ''; outer: for (let a of [0, 1, 2]) { for (let b of [0, 1, 2]) { if (b === 1) continue outer; out += a + '' + b + ','; } } out;", "00,10,20,"),
        ("let out = ''; outer: for (let a of [0, 1, 2]) { for (let b of [0, 1, 2]) { if (a === 1 && b === 1) break outer; out += a + '' + b + ','; } } out;", "00,01,02,10,"),
        ("let s = ''; outer: for (let k in {a: 1, b: 2}) { for (let m in {x: 1, y: 2}) { if (m === 'y') continue outer; s += k + m + ','; } } s;", "ax,bx,"),
        ("let x = 'outer'; a: { let x = 'inner'; break a; } x;", "outer"),
        ("let log = ''; outer: for (let i = 0; i < 2; i++) { try { break outer; } finally { log += 'f' + i; } } log;", "f0"),
        ("let out = ''; async function f() { async function* g(tag) { try { yield tag + 1; yield tag + 2; } finally { out += 'c' + tag; } } outer: for await (let a of g('A')) { for await (let b of g('B')) { if (b === 'B1') continue outer; out += a + b; } } } f().then(() => out);", "cBcBcA"),
        ("let out = ''; async function f() { async function* g(tag) { try { yield tag + 1; yield tag + 2; } finally { out += 'c' + tag; } } outer: for await (let a of g('A')) { for await (let b of g('B')) { if (a === 'A2' && b === 'B1') break outer; out += a + b; } } } f().then(() => out);", "A1B1A1B2cBcBcA"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, offset in [
        ("a: a: ;", 3),
        ("a: { a: ; }", 5),
        ("a: \\u0061: ;", 3),
        ("a: { continue a; }", 14),
        ("a: continue a;", 12),
        ("a: x = 1; break a;", 16),
        ("'use strict'; a: function f() {}", 17),
        ("if (false) a: function f() {}", 14),
        ("a: function* g() {}", 3),
        ("a: async function f() {}", 3),
        ("a: const x = 1;", 3),
        ("a: let x = 1;", 7),
        ("a: let\n[x] = 1;", 7),
        ("a: class C {}", 3),
        ("a: while (false) { class C { static { break a; } } }", 44),
        ("a: while (false) { class C { static { continue a; } } }", 47),
        ("using x = null;", 0),
        ("{ using x; }", 9),
        ("{ using x = null, y; }", 19),
        ("switch (0) { case 0: using x = null; }", 21),
        ("for (using x in [1]) {}", 13),
        ("{ using {} = null; }", 8),
        ("{ using [] = null; }", 8),
        ("{ using x = null, [] = null; }", 18),
        ("if (true) using x = null;", 10),
        ("label: using x = null;", 7),
        ("function f() { await using x = null; }", 15),
        ("async function f() { await using x; }", 34),
        ("async function f() { for (await using x in [1]) {} }", 40),
        ("{ \\u0075sing x = null; }", 13),
        ("async function f() { \\u0061wait using x = null; }", 21),
        ("async function f() { await \\u0075sing x = null; }", 38),
    ]:
        yield source, ["invalid", offset]
    # Explicit Resource Management built-ins (Symbol.dispose, Symbol.asyncDispose,
    # SuppressedError) and fail-closed runtime status for using / await using.
    for source, text in [
        ("typeof Symbol.dispose", "symbol"),
        ("typeof Symbol.asyncDispose", "symbol"),
        ("String(Symbol.dispose)", "Symbol(Symbol.dispose)"),
        ("String(Symbol.asyncDispose)", "Symbol(Symbol.asyncDispose)"),
        ("Symbol.dispose.description", "Symbol.dispose"),
        ("Symbol.asyncDispose.description", "Symbol.asyncDispose"),
        ("typeof SuppressedError", "function"),
        ("SuppressedError.name", "SuppressedError"),
        ("SuppressedError.prototype.name", "SuppressedError"),
        ("SuppressedError.prototype.message", ""),
        ("var e = new SuppressedError(1, 2, 'm'); Object.getOwnPropertyNames(e).join(',')", "message,error,suppressed"),
        ("var e = new SuppressedError(1, 2); Object.getOwnPropertyNames(e).join(',')", "error,suppressed"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    for source, number in [
        ("SuppressedError.length", 3),
        ("var using = 40; using + 2", 42),
        ("var out = 0; var using = 0; for (using of [1, 2, 3]) { out += using; } out", 6),
        ("var o = { [Symbol.dispose]() { return 7; }, [Symbol.asyncDispose]() { return 9; } }; o[Symbol.dispose]() + o[Symbol.asyncDispose]()", 16),
    ]:
        yield source, pack(">d", number).hex()
    for source in [
        "Symbol.dispose !== Symbol.asyncDispose && Symbol.dispose !== Symbol.iterator",
        "Object.getPrototypeOf(SuppressedError) === Error",
        "Object.getPrototypeOf(SuppressedError.prototype) === Error.prototype",
        "SuppressedError.prototype.constructor === SuppressedError",
        "var e = new SuppressedError(1, 2, 'boom'); (e instanceof SuppressedError) && (e instanceof Error) && e.name === 'SuppressedError' && e.message === 'boom' && e.error === 1 && e.suppressed === 2 && e.toString() === 'SuppressedError: boom'",
        "var e = SuppressedError('a', 'b'); (e instanceof SuppressedError) && e.error === 'a' && e.suppressed === 'b' && e.message === '' && !Object.prototype.hasOwnProperty.call(e, 'message') && e.toString() === 'SuppressedError'",
        "var e = new SuppressedError(1, 2, undefined); !Object.prototype.hasOwnProperty.call(e, 'message')",
        "var e = new SuppressedError(1, 2, 'm'); Object.keys(e).length === 0",
        "class SubSuppressed extends SuppressedError {} var e = new SubSuppressed(10, 20, 'sub'); (e instanceof SubSuppressed) && (e instanceof SuppressedError) && (e instanceof Error) && e.error === 10 && e.suppressed === 20 && e.message === 'sub'",
    ]:
        yield source, "true"
    yield "var e = new SuppressedError(1, 2, 'm', { cause: 99 }); 'cause' in e", "false"
    yield "Symbol.keyFor(Symbol.dispose)", "undefined"
    yield "Symbol.keyFor(Symbol.asyncDispose)", "undefined"
    # ES2025 Explicit Resource Management runtime: using / await using LIFO disposal & SuppressedError chaining
    for source, text in [
        ("let log = []; { using a = { [Symbol.dispose]() { log.push('a'); } }; using b = { [Symbol.dispose]() { log.push('b'); } }; log.push('body'); } log.join(',')", "body,b,a"),
        ("let log = []; { using a = null; using b = undefined; using c = { [Symbol.dispose]() { log.push('c'); } }; log.push(String(a) + ':' + String(b)); } log.join(',')", "null:undefined,c"),
        ("let err = ''; try { { using x = 42; } } catch (e) { err = e.name; } err", "TypeError"),
        ("let err = ''; try { { using x = {}; } } catch (e) { err = e.name; } err", "TypeError"),
        ("let err = ''; try { { using x = { [Symbol.dispose]: 123 }; } } catch (e) { err = e.name; } err", "TypeError"),
        ("let log = []; { using x = { tag: 'g', get [Symbol.dispose]() { log.push('get'); return function() { log.push('call:' + this.tag); }; } }; log.push('body'); } log.join(',')", "get,body,call:g"),
        ("let res = ''; try { { using a = { [Symbol.dispose]() { throw new RangeError('dispA'); } }; throw new TypeError('body'); } } catch (e) { res = e.name + '|' + e.error.message + '|' + e.suppressed.message + '|' + (e instanceof SuppressedError); } res", "SuppressedError|dispA|body|true"),
        ("let res = ''; try { { using a = { [Symbol.dispose]() { throw 'eA'; } }; using b = { [Symbol.dispose]() { throw 'eB'; } }; throw 'body'; } } catch (e) { res = e.error + '|' + e.suppressed.error + '|' + e.suppressed.suppressed; } res", "eA|eB|body"),
        ("let res = ''; try { { using a = { [Symbol.dispose]() { throw new RangeError('only'); } }; } } catch (e) { res = e.name + ':' + e.message; } res", "RangeError:only"),
        ("let log = []; function f() { using a = { [Symbol.dispose]() { log.push('a'); } }; { using b = { [Symbol.dispose]() { log.push('b'); } }; log.push('ret'); return 7; } } f() + ':' + log.join(',')", "7:ret,b,a"),
        ("let log = []; outer: { using a = { [Symbol.dispose]() { log.push('a'); } }; { using b = { [Symbol.dispose]() { log.push('b'); } }; log.push('in'); break outer; } } log.join(',')", "in,b,a"),
        ("let log = []; try { using a = { [Symbol.dispose]() { log.push('disp'); } }; log.push('try'); } finally { log.push('finally'); } log.join(',')", "try,disp,finally"),
        ("let log = []; let items = [{ id: 1, [Symbol.dispose]() { log.push('d1'); } }, { id: 2, [Symbol.dispose]() { log.push('d2'); } }]; for (using x of items) { log.push('v' + x.id); } log.join(',')", "v1,d1,v2,d2"),
        ("let log = []; let items = [{ id: 1, [Symbol.dispose]() { log.push('d1'); } }, { id: 2, [Symbol.dispose]() { log.push('d2'); } }]; for (using x of items) { log.push('v' + x.id); break; } log.join(',')", "v1,d1"),
        ("let log = []; for (using a = { [Symbol.dispose]() { log.push('a'); } }, b = { [Symbol.dispose]() { log.push('b'); } }; log.length < 1; ) { log.push('body'); } log.join(',')", "body,b,a"),
        ("let disposed = false; let r = { [Symbol.dispose]() { disposed = true; } }; function fail() { throw new Error('boom'); } let msg = ''; try { using a = r, b = fail(); } catch (e) { msg = e.message; } msg + '|' + disposed", "boom|true"),
        ("let log = []; function* g() { using a = { [Symbol.dispose]() { log.push('dispA'); } }; log.push('before'); yield 1; log.push('after'); } let it = g(); let r1 = it.next().value; let r2 = it.return(99).value; r1 + '|' + r2 + '|' + log.join(',')", "1|99|before,dispA"),
        ("let log = []; async function f() { await using a = { async [Symbol.asyncDispose]() { await Promise.resolve(); log.push('a'); } }; await using b = { [Symbol.dispose]() { log.push('b-sync'); } }; log.push('body'); return 'ok'; } f().then(v => v + ':' + log.join(','))", "ok:body,b-sync,a"),
        ("let log = []; async function f() { { await using x = null; log.push('in'); } log.push('after'); } Promise.resolve().then(() => log.push('tick')); f().then(() => log.join(','))", "in,tick,after"),
        ("async function f() { await using a = { async [Symbol.asyncDispose]() { throw 'asyncErr'; } }; throw 'bodyErr'; } f().catch(e => (e instanceof SuppressedError) + '|' + e.error + '|' + e.suppressed)", "true|asyncErr|bodyErr"),
        ("let log = []; async function f() { let iter = { i: 0, [Symbol.asyncIterator]() { return this; }, async next() { this.i += 1; if (this.i > 2) return { done: true }; let id = this.i; return { done: false, value: { id, async [Symbol.asyncDispose]() { log.push('disp' + id); } } }; }, async return() { log.push('iterReturn'); return { done: true }; } }; for await (await using x of iter) { log.push('body' + x.id); break; } return log.join(','); } f()", "body1,disp1,iterReturn"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()
    yield "{ using x = null; }", "undefined"
    yield "async function f() { await using x = null; } f();", "undefined"
    yield "async function f() { try { for (await using x of [1]) {} } catch (e) { return e.name; } } f();", "s:" + "TypeError".encode("utf-16be").hex()
    # ES6 / ES2023 WeakMap and WeakSet built-ins
    for source, text in [
        ("let wm = new WeakMap(); let k1 = { a: 1 }, k2 = [1], k3 = function() {}, k4 = /a/; let r = wm.set(k1, 42).set(k2, 'hi').set(k3, true).set(k4, null); [r === wm, wm.get(k1), wm.get(k2), wm.get(k3), wm.get(k4), wm.has(k1), wm.delete(k1), wm.has(k1), wm.delete(k1), wm.get(k1)].join(',')", "true,42,hi,true,,true,true,false,false,"),
        ("let wm = new WeakMap(); let k = {}; wm.set(k, 'first'); wm.set(k, 'second'); wm.get(k)", "second"),
        ("let wm = new WeakMap(); let s1 = Symbol('local'); let s2 = Symbol.for('wm_reg_ctrl'); wm.set(s1, 99); let regErr = false; try { wm.set(s2, 100); } catch (e) { regErr = e instanceof TypeError; } [wm.has(s1), wm.get(s1), wm.delete(s1), wm.has(s1), regErr, wm.has(s2), wm.get(s2), wm.delete(s2)].join(',')", "true,99,true,false,true,false,,false"),
        ("let wm = new WeakMap(); let prims = [null, undefined, 0, 1, NaN, 's', true, false]; let t = 0, u = 0, h = 0, d = 0; for (let p of prims) { try { wm.set(p, 1); } catch (e) { if (e instanceof TypeError) t++; } if (wm.get(p) === undefined) u++; if (wm.has(p) === false) h++; if (wm.delete(p) === false) d++; } [t, u, h, d].join(',')", "8,8,8,8"),
        ("let a = {}, b = {}; let wm = new WeakMap([[a, 10], [b, 20]]); let wmNull = new WeakMap(null); let wmUndef = new WeakMap(undefined); function* g() { yield [a, 30]; yield [b, 40]; } let wmGen = new WeakMap(g()); [wm.get(a), wm.get(b), wmNull.has(a), wmUndef.has(a), wmGen.get(a), wmGen.get(b)].join(',')", "10,20,false,false,30,40"),
        ("let r = []; try { WeakMap(); } catch (e) { r.push(e instanceof TypeError); } try { new WeakMap({}); } catch (e) { r.push(e instanceof TypeError); } try { new WeakMap([123]); } catch (e) { r.push(e instanceof TypeError); } try { new WeakMap([[123, 'v']]); } catch (e) { r.push(e instanceof TypeError); } try { new WeakMap([[Symbol.for('wm_c_reg'), 'v']]); } catch (e) { r.push(e instanceof TypeError); } r.join(',')", "true,true,true,true,true"),
        ("let ws = new WeakSet(); let k1 = {}, k2 = [], s1 = Symbol('ws_local'), s2 = Symbol.for('ws_reg_ctrl'); let r = ws.add(k1).add(k2).add(s1).add(k1); let e1 = false, e2 = false; try { ws.add(42); } catch (e) { e1 = e instanceof TypeError; } try { ws.add(s2); } catch (e) { e2 = e instanceof TypeError; } [r === ws, ws.has(k1), ws.has(k2), ws.has(s1), ws.delete(k1), ws.has(k1), ws.delete(k1), e1, e2, ws.has(42), ws.delete(42), ws.has(s2)].join(',')", "true,true,true,true,true,false,false,true,true,false,false,false"),
        ("let a = {}, b = {}; let ws = new WeakSet([a, b]); function* g() { yield a; yield b; } let wsGen = new WeakSet(g()); let r = []; try { WeakSet(); } catch (e) { r.push(e instanceof TypeError); } try { new WeakSet({}); } catch (e) { r.push(e instanceof TypeError); } try { new WeakSet([123]); } catch (e) { r.push(e instanceof TypeError); } try { new WeakSet([Symbol.for('ws_c_reg')]); } catch (e) { r.push(e instanceof TypeError); } [ws.has(a), ws.has(b), wsGen.has(a), wsGen.has(b), r.join(':')].join(',')", "true,true,true,true,true:true:true:true"),
        ("let wm = new WeakMap(), ws = new WeakSet(), o = {}, k = {}; let c = 0; let fns = [() => WeakMap.prototype.get.call(o, k), () => WeakMap.prototype.set.call(o, k, 1), () => WeakMap.prototype.has.call(o, k), () => WeakMap.prototype.delete.call(o, k), () => WeakMap.prototype.get.call(ws, k), () => WeakMap.prototype.set.call(ws, k, 1), () => WeakSet.prototype.add.call(o, k), () => WeakSet.prototype.has.call(o, k), () => WeakSet.prototype.delete.call(o, k), () => WeakSet.prototype.add.call(wm, k), () => WeakSet.prototype.has.call(wm, k), () => WeakMap.prototype.get.call(null, k)]; for (let fn of fns) { try { fn(); } catch (e) { if (e instanceof TypeError) c++; } } String(c)", "12"),
        ("let wm = new WeakMap(), ws = new WeakSet(); class MyWM extends WeakMap {} class MyWS extends WeakSet {} let k = {}; let mwm = new MyWM([[k, 7]]); let mws = new MyWS([k]); let subErr = false; try { new MyWM([[1, 2]]); } catch (e) { subErr = e instanceof TypeError; } [wm instanceof WeakMap, ws instanceof WeakSet, mwm instanceof MyWM, mwm instanceof WeakMap, mws instanceof MyWS, mws instanceof WeakSet, mwm.get(k), mws.has(k), subErr, Object.prototype.toString.call(wm), Object.prototype.toString.call(ws), WeakMap.prototype[Symbol.toStringTag], WeakSet.prototype[Symbol.toStringTag], WeakMap.length, WeakSet.length, WeakMap.prototype.get.length, WeakMap.prototype.set.length, WeakMap.prototype.has.length, WeakMap.prototype.delete.length, WeakSet.prototype.add.length, WeakSet.prototype.has.length, WeakSet.prototype.delete.length, Symbol.iterator in wm, Symbol.iterator in ws, Array.from(wm).length].join('|')", "true|true|true|true|true|true|7|true|true|[object WeakMap]|[object WeakSet]|WeakMap|WeakSet|0|0|1|2|1|1|1|1|1|false|false|0"),
    ]:
        yield source, "s:" + text.encode("utf-16be").hex()


def summarize(cases, results, total):
    if not 0 < len(cases) <= total:
        raise ValueError("Missing or inconsistent raw Script cases")
    failed, unsupported = [], []
    for (path, mode, expected, _), outcome in zip(cases, results, strict=True):
        if mode != "raw" or expected is not None:
            raise ValueError("Expected only positive raw Scripts")
        if isinstance(outcome, str):
            continue  # Every normal completion satisfies a positive raw Script.
        if outcome[0] == "unsupported":
            unsupported.append([path, outcome[1]])
        else:
            failed.append([path, *outcome])
    return {"total": total, "selected": len(cases),
            "passed": len(cases) - len(failed) - len(unsupported),
            "failed": len(failed), "unsupported": len(unsupported),
            "skipped": 0, "unrun": total - len(cases),
            "failures": failed, "unsupported_sources": unsupported}


def main():
    pin = UPSTREAM["test262"]
    unit = next(u for u in INVENTORY["units"] if u["id"] == "javascript.raw_execution")
    cases = list(sources(pin, ROOT / "build/corpus/test262", select))
    checks = list(controls())
    # No strict prefix, harness, source rewriting or injected assert calls.
    inputs = [s.encode("utf-8") for s, _ in checks] + [s.encode("utf-8") for _, _, _, s in cases]
    batches = [inputs[start:start + BATCH] for start in range(0, len(inputs), BATCH)]
    native = []
    for batch in batches:
        native.extend(evaluate(NATIVE, batch, script=True))
    with ThreadPoolExecutor(max_workers=min(len(batches), 2)) as pool:
        psi = [item for chunk in pool.map(lambda b: evaluate(PSI, b, script=True), batches) for item in chunk]
    if native != psi:
        raise ValueError(f"Script completion disagreement: {list(zip(native, psi, strict=True))}")
    for (source, expected), actual in zip(checks, native[:len(checks)], strict=True):
        if actual != expected:
            raise ValueError(f"Script control {source!r}: expected {expected}, got {actual}")
    results = native[len(checks):]
    summary = summarize(cases, results, pin["inventory"]["variants"])
    for (path, _, _, _), outcome in zip(cases, results, strict=True):
        print(json.dumps({"path": path, "native": outcome, "psi": outcome}))
    print(json.dumps({"revision": pin["commit"], "controls": len(checks),
                      "psi_agreed": len(results), "native": summary}))
    if summary["failed"] or not summary["passed"] or summary != unit["baseline"]:
        raise ValueError("Raw Script execution baseline changed")


if __name__ == "__main__":
    main()
