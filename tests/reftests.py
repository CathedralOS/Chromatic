"""Run the pinned, single-match WPT rendering pairs at 800x600."""
import argparse
from html.parser import HTMLParser
import posixpath
import re
import unittest

from rendering.png import decode
from paint import invoke
from corpus import ROOT, UPSTREAM, wpt_file


class Metadata(HTMLParser):
    """Inspect links only. Always render the original document."""
    def __init__(self):
        super().__init__()
        self.links = []
        self.fuzzy = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "link" and fields.get("rel") in ("match", "mismatch"):
            self.links.append((fields["rel"], fields["href"]))
        if tag == "meta" and fields.get("name") == "fuzzy":
            self.fuzzy.append(fields["content"])


def interval(value):
    if not re.fullmatch(r"[0-9]+(?:-[0-9]+)?", value):
        raise ValueError(f"Unsupported fuzzy range {value!r}")
    lo, _, hi = value.partition("-")
    limits = int(lo), int(hi or lo)
    if limits[0] > limits[1]:
        raise ValueError("Reversed fuzzy range")
    return limits


def matches(actual, fuzzy):
    # WPT tools/wptrunner/wptrunner/executors/base.py, check_pass.
    # Identical images qualify when either allowed interval includes zero.
    if fuzzy is None:
        return actual == (0, 0)
    channels, pixels = fuzzy.split(";")
    bounds = interval(channels), interval(pixels)
    if actual == (0, 0):
        return any(lo == 0 for lo, hi in bounds)
    return all(lo <= v <= hi for v, (lo, hi) in zip(actual, bounds, strict=True))


def difference(a, b):
    if len(a) != 800 * 600 * 3 or len(b) != len(a):
        raise ValueError("Expected packed RGB8 viewports")
    if a == b:
        return 0, 0
    count = maximum = 0
    for i in range(0, len(a), 3):
        if a[i:i + 3] != b[i:i + 3]:
            count += 1
            for j in range(i, i + 3):
                maximum = max(maximum, abs(a[j] - b[j]))
    return maximum, count


def render(source):
    result = invoke(source)
    result.check_returncode()
    return decode(result.stdout, 800, 600)


class Reftests(unittest.TestCase):
    def test_pair_limits(self):
        self.assertFalse(matches((0, 0), "255;100"))
        self.assertFalse(matches((255, 99), "255;100"))
        self.assertFalse(matches((255, 100), "0-254;100"))
        self.assertFalse(matches((255, 100), None))
        self.assertTrue(matches((13, 5), "10-13;5-7"))
        for invalid in ("2-1;3", "2;-1", "0;1;2"):
            with self.assertRaises(ValueError):
                matches((0, 0), invalid)

    def test_pinned_pairs(self):
        groups = UPSTREAM["wpt"]["reftests"]
        self.assertTrue(groups)
        for group in groups:
            self.assertTrue(group["cases"])
            ref = group["reference"]
            path = ref["path"]
            inputs = [wpt_file(item).decode("utf-8") for item in [ref, *group["cases"]]]
            images = [render(source) for source in inputs]
            if compare_chromium:
                from rendering.reference import capture, decode as read_image
                captures = capture("pixels", inputs, root=ROOT, pin=UPSTREAM["chromium"])
                for source, actual, png in zip(inputs, images, captures, strict=True):
                    with self.subTest(chromium=source[:80]):
                        self.assertEqual(difference(actual, read_image(png).tobytes()), (0, 0))
            for case, source, image in zip(group["cases"], inputs[1:], images[1:], strict=True):
                with self.subTest(path=case["path"]):
                    href = posixpath.relpath(path, posixpath.dirname(case["path"]))
                    meta = Metadata()
                    meta.feed(source)
                    meta.close()
                    self.assertEqual(meta.links, [("match", href)])
                    self.assertLessEqual(len(meta.fuzzy), 1)
                    tolerance = None
                    if meta.fuzzy:
                        target, tolerance = meta.fuzzy[0].split(":")
                        self.assertEqual(target, href)
                    actual = difference(image, images[0])
                    print(case["path"], "max channel delta, different pixels", actual)
                    self.assertEqual(actual, (case["max_difference"], case["different_pixels"]))
                    self.assertTrue(matches(actual, tolerance))


compare_chromium = False
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--compare-chromium", action="store_true")
    opts, remaining = parser.parse_known_args()
    compare_chromium = opts.compare_chromium
    unittest.main(argv=[__file__, *remaining])
