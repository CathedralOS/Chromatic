"""Check static 20px Ahem boxes and every RGB pixel separately per backend."""
import argparse
from base64 import b64decode, b64encode
import json
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

from ahem_font import verified_font
from encoder import decode
from corpus import INVENTORY, ROOT, UPSTREAM

# Width in CSS pixels, literal HTML, expected visible lines after collapse.
CASES = {
    "basic": (100, "XXp X", ["XXp X"]),
    "spaces": (100, "  A \n  \t  B  ", ["A B"]),
    "exact": (100, "AB CD", ["AB CD"]),
    "wrap": (99, "AB CD", ["AB", "CD"]),
    "overflow": (40, "ABC X", ["ABC", "X"]),
    "zero width": (0, "A XX B", ["A", "XX", "B"]),
    "comments": (100, "AB<!--x--> C", ["AB C"]),
    "entity": (100, "A &amp; B", ["A & B"]),
    "blank": (100, "   \n \t", []),
    "descender": (100, "p", ["p"]),
    "numbers": (60, "12 3 4 5678", ["12", "3 4", "5678"]),
    "exact rows": (60, "A p B 9 p C", ["A p", "B 9", "p C"]),
    "clip right": (40, "A" * 40, ["A" * 40]),
    "clip bottom": (20, "p " * 31, ["p"] * 31),
}


def fixture(width, content, lines):
    return ('<!doctype html><main style="color:#23509a;font:20px/20px Ahem">'
            f'<div style="width:{width}px;background-color:#fff2c9">{content}</div>'
            '<section style="width:15px;height:4px;background-color:red"></section></main>')


def expected(name, tops):
    width, _, lines = CASES[name]
    height = 20 * len(lines)

    def units(x, y, w, h):
        return [64 * v for v in (x, y, w, h)]

    boxes = [["html", *units(0, 0, 800, height + 20)],
             ["body", *units(8, 8, 784, height + 4)],
             ["main", *units(8, 8, 784, height + 4)],
             ["div", *units(8, 8, width, height)],
             ["section", *units(8, 8 + height, 15, 4)]]
    rects = [units(8, 8 + 20 * i, len(line) * 20, 20) for i, line in enumerate(lines)]
    if name == "comments":  # Range rectangles split at the text node boundary.
        rects = [units(8, 8, 40, 20), units(48, 8, 40, 20)]
    rgb = bytearray(b"\xff" * (800 * 600 * 3))

    def fill(x, y, w, h, color):
        w = max(0, min(w, 800 - x))
        for row in range(y, min(y + h, 600)):
            offset = (row * 800 + x) * 3
            rgb[offset:offset + w * 3] = color * w

    fill(8, 8, width, height, b"\xff\xf2\xc9")
    fill(8, 8 + height, 15, 4, b"\xff\x00\x00")
    for i, line in enumerate(lines):
        for j, char in enumerate(line):
            top = tops[char]
            fill(8 + 20 * j, 8 + 20 * i + top, 20, 20 - top, b"\x23\x50\x9a")
    return boxes, rects, rgb


def native(inputs):
    for source in inputs:
        with TemporaryDirectory() as cwd:
            def invoke(mode):
                return run([ROOT / "build/chromatic", mode], input=source.encode(), cwd=cwd,
                           env={"PATH": ""}, stdout=PIPE, timeout=10, check=True).stdout

            boxes = []
            for line in invoke("boxes-ahem").decode().splitlines():
                x, y, width, height, tag = line.split(" ")
                boxes.append([tag, int(x), int(y), int(width), int(height)])
            yield boxes, None, decode(invoke("png-ahem"), 800, 600)


def chromium(inputs, font, platform):
    from rendering.reference import decode as screenshot
    batch = {"font": b64encode(font).decode(), "inputs": inputs, "platformScrollbars": platform}
    result = run(["node", "tools/reference/ahem.mjs"], cwd=ROOT, input=json.dumps(batch).encode(),
                 stdout=PIPE, timeout=75, check=True)
    response = json.loads(result.stdout)
    pin = UPSTREAM["chromium"]
    if (response["backend"] != "chromium" or response["revision"] != "@" + pin["commit"]
            or response["version"].split("/")[1] != pin["version"]):
        raise ValueError("Unexpected Chromium revision")
    for row in response["cases"]:
        yield row["boxes"], row["rects"], screenshot(b64decode(row["png"], validate=True)).tobytes()


def measure(backend, platform):
    unit = next(row for row in INVENTORY["units"] if row["id"] == "render.ahem")
    if len(CASES) != unit["documents"] or len(CASES) * 800 * 600 != unit["pixels"]:
        raise ValueError("Ahem fixture inventory changed")
    font, tops = verified_font()
    sources = [fixture(*case) for case in CASES.values()]
    rows = native(sources) if backend == "native" else chromium(sources, font, platform)
    failed = []
    for name, (boxes, rects, rgb) in zip(CASES, rows, strict=True):
        target, fragments, wanted = expected(name, tops)
        if boxes != target:
            failed.append((name, f"expected boxes {target}, got {boxes}"))
        elif backend == "chromium" and rects != fragments:
            failed.append((name, f"expected ranges {fragments}, got {rects}"))
        elif rgb != wanted:
            i = next(i for i, (a, b) in enumerate(zip(rgb, wanted, strict=True)) if a != b)
            failed.append((name, f"first different pixel at {i // 3 % 800},{i // 3 // 800}"))
    print(json.dumps(dict(backend=backend, platform_scrollbars=platform, total=len(CASES), passed=len(CASES) - len(failed),
                          failed=len(failed), unrun=0, failures=failed)))
    return bool(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["native", "chromium"], required=True)
    parser.add_argument("--platform-scrollbars", action="store_true",
                        help="include platform scrollbar differences in the Chromium comparison")
    args = parser.parse_args()
    if args.platform_scrollbars and args.backend != "chromium":
        parser.error("platform scrollbars require Chromium")
    raise SystemExit(measure(args.backend, args.platform_scrollbars))
