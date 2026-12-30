"""Control rectangles for the supported single-line default Linux layout."""
import json
from struct import pack, unpack, unpack_from
from subprocess import run, PIPE, Popen
import unittest

from ..corpus import ROOT, UPSTREAM
from .session.wire import COMMAND, READY, UNSUPPORTED, exact, opening

CHECK = "<input type=checkbox>"
TEXT = "<input>"
ROWS = [
    CHECK, TEXT, "<input readonly><input disabled>",
    TEXT + CHECK, CHECK + TEXT, TEXT + " " + CHECK, CHECK + " \t " + CHECK,
    CHECK + "<!---->" + TEXT, CHECK + " <!--comment--> " + TEXT,
    "<body>  " + CHECK + "\n\t " + CHECK + "  ", CHECK * 39, TEXT * 4,
    "<input type=checkbox checked disabled><input value='abc'>",
    TEXT * 4 + CHECK * 2, TEXT * 4 + " " + CHECK * 2,
]


def exchange(html, commands):
    return run(COMMAND, input=opening(html.encode()) + commands + b"Q",
               stdout=PIPE, check=True, timeout=10).stdout


def measure(html):
    # Read the native IDs from one snapshot and exercise every control
    # inside the same process. Commands contain no page-provided bytes.
    with Popen(COMMAND, stdin=PIPE, stdout=PIPE, bufsize=0) as child:
        try:
            child.stdin.write(opening(html.encode()) + b"S")
            if exact(child.stdout, 5) != READY:
                raise ValueError("missing ready response")
            status, size = unpack(">BI", exact(child.stdout, 5))
            if status or size > 2**21:
                raise ValueError("invalid snapshot")
            packet = exact(child.stdout, size)
            results = []
            cursor = 0
            while cursor < len(packet):
                index, _, name, value = unpack_from(">IBII", packet, cursor)
                cursor += 13 + name + value
                child.stdin.write(b"B" + pack(">I", index))
                header = exact(child.stdout, 5)
                if header == UNSUPPORTED:
                    results.append(None)
                elif header == pack(">BI", 0, 16):
                    results.append(list(unpack(">4I", exact(child.stdout, 16))))
                else:
                    raise ValueError("invalid bounds response")
            child.stdin.write(b"Q")
            if child.wait(timeout=5) or cursor != len(packet):
                raise ValueError("invalid end of snapshot")
            return results
        finally:
            if child.poll() is None:
                child.kill()


class ControlBounds(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(measure(CHECK + " " + TEXT), [[12, 11, 13, 13], [32, 9, 185, 21]])
        for html, count in ((CHECK * 40, 40), (TEXT * 5, 5), ("<form>" + CHECK, 1),
                            ("<div>" + TEXT, 1), (CHECK + "<div></div>", 1)):
            with self.subTest(html=html):
                self.assertEqual(measure(html), [None] * count)

    def test_target_requires_successful_snapshot_and_valid_id(self):
        for index in (0, 1, 2, 3, 4, 5):
            command = b"B" + pack(">I", index)
            self.assertEqual(exchange(CHECK, command), READY + UNSUPPORTED)
            if index != 4:
                self.assertEqual(exchange(CHECK, b"S" + command), exchange(CHECK, b"S") + UNSUPPORTED)
        self.assertEqual(exchange("<input hidden>", b"SB" + pack(">I", 4)),
                         READY + 2 * UNSUPPORTED)

    def test_reference(self):
        inputs = [prefix + row for prefix in ("", "<!doctype html>") for row in ROWS]
        result = run(["node", "tools/reference/boxes.mjs"], cwd=ROOT, input=json.dumps(inputs).encode(),
                     stdout=PIPE, timeout=75, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["backend"], "chromium")
        self.assertEqual(data["revision"], "@" + UPSTREAM["chromium"]["commit"])
        self.assertEqual(data["version"].split("/")[1], UPSTREAM["chromium"]["version"])
        for html, boxes in zip(inputs, data["boxes"], strict=True):
            with self.subTest(html=html):
                expected = [rect for name, *rect in boxes if name == "input"]
                self.assertEqual(len(expected), html.count("<input"))
                self.assertEqual([[n * 64 for n in box] for box in measure(html)], expected)


if __name__ == "__main__":
    unittest.main()
