"""Compare each native viewport pixel with the pinned Chromium screenshot."""
from base64 import b64decode
from io import BytesIO
import json
from subprocess import PIPE, run
import unittest

from PIL import Image, ImageChops, __version__ as pillow_version

from boxes import DOCTYPE
from corpus import ROOT, UPSTREAM

CASES = {
    "blank": "",
    "root canvas": "<html style='background-color:#123456'>",
    "body canvas": "<body style='width:16px;height:9px;background-color:tomato'>",
    "root and body": ("<html style='background-color:#203040'>"
                      "<body style='width:16px;height:9px;background-color:#405060'>"),
    "transparent": ("<html style='background-color:#ff000000'>"
                    "<body style='background-color:teal'>"
                    "<div style='height:30px;background-color:transparent'>"),
    "nested blocks": ("<main style='width:44px;background-color:navy'>"
                      "<div style='width:18px;height:6px;background-color:lime'></div>"
                      "<section style='height:5px;background-color:orange'></section></main>"),
    "opaque overlap": ("<main style='width:40px;height:8px;background-color:teal'>"
                       "<div style='width:21px;height:32px;background-color:red'></div></main>"
                       "<footer style='width:15px;height:9px;background-color:blue'>"),
    "zero parent overflow": ("<div style='height:0;width:0;background-color:red'>"
                             "<aside style='width:70px;height:3px;background-color:#476583'>"),
    "horizontal overflow": ("<article style='width:5px;height:11px;background-color:purple'>"
                            "<div style='width:27px;height:6px;background-color:yellow'>"),
    "half pixel": "<div style='height:0.5px;width:17.5px;background-color:red'>",
    "sub-half crossing": ("<div style='height:0.25px'></div>"
                          "<div style='height:0.25px;background-color:blue'>"),
    "half-height at half origin": ("<div style='height:0.5px'></div>"
                                   "<div style='height:0.5px;background-color:lime'>"),
    "one unit crossing": ("<div style='height:0.484375px'></div>"
                          "<div style='height:0.015625px;background-color:lime'>"),
    "height below minimum": "<div style='height:0.0625px;background-color:red'>",
    "height at minimum": "<div style='height:0.078125px;background-color:red'>",
    "width below minimum": "<div style='width:0.0625px;height:3px;background-color:red'>",
    "width at minimum": "<div style='width:0.078125px;height:3px;background-color:red'>",
    "one pixel after snapping": ("<div style='height:0.5px'></div>"
                                 "<div style='height:1.75px;background-color:blue'>"),
    "fractional stack": ("<div style='width:20.49px;height:3.25px;background-color:blue'></div>"
                         "<div style='width:20.5px;height:2.25px;background-color:navy'></div>"
                         "<div style='width:20.51px;height:0.75px;background-color:lime'></div>"),
    "currentColor": ("<body style='color:rebeccapurple'>"
                     "<section style='height:3px;background-color:currentColor'></section>"
                     "<div style='height:4px;color:orange;background-color:currentColor'>"),
    "half red over white": "<div style='height:20px;background-color:#ff000080'>",
    "half blue over red": ("<main style='background-color:red'>"
                           "<div style='height:12px;width:24px;background-color:#0000ff80'>"),
    "half body canvas": "<body style='height:18px;background-color:#00ff0080'>",
    "half root canvas": ("<html style='background-color:#0000ff80'>"
                         "<body style='height:18px;background-color:lime'>"),
}


# Vary every alpha byte over light and dark, neutral and colored surfaces.
for source, backdrop in (("6293cb", "ffffff"), ("6293cb", "204680"),
                         ("000000", "ffffff"), ("ffffff", "000000"), ("ff0000", "676767")):
    CASES[f"alpha sweep {source} over {backdrop}"] = (
        f"<body style='background-color:#{backdrop}'>" +
        "".join(f"<div style='height:2px;background-color:#{source}{a:02x}'></div>"
                for a in range(256))
    )


def reference(inputs):
    result = run(["node", "tools/reference/pixels.mjs"], cwd=ROOT,
                 input=json.dumps(inputs).encode(), stdout=PIPE, timeout=75, check=True)
    output = json.loads(result.stdout)
    pin = UPSTREAM["chromium"]
    if (output["backend"] != "chromium" or output["revision"] != "@" + pin["commit"]
            or output["version"].split("/")[1] != pin["version"]):
        raise ValueError("Chromium reference revision drift")
    return [b64decode(png, validate=True) for png in output["pixels"]]


def decode(png):
    with Image.open(BytesIO(png), formats=["PNG"]) as image:
        if image.size != (800, 600) or image.mode not in ("RGB", "RGBA"):
            raise ValueError(f"Unexpected PNG size or format: {image.size} {image.mode}")
        if image.mode == "RGBA" and image.getchannel("A").getextrema() != (255, 255):
            raise ValueError("Viewport must be opaque")
        return image.convert("RGB")


class BackgroundComparison(unittest.TestCase):
    def test_backgrounds(self):
        inputs = [DOCTYPE + html for html in CASES.values()]
        print(f"Pillow {pillow_version}, {len(inputs)} documents at 800x600")
        for name, source, png in zip(CASES, inputs, reference(inputs), strict=True):
            with self.subTest(case=name):
                expected = decode(png)
                result = run([ROOT / "build/chromatic", "png"], cwd=ROOT,
                             input=source.encode(), stdout=PIPE, timeout=10, check=True)
                actual = decode(result.stdout)
                delta = ImageChops.difference(expected, actual)
                bounds = delta.getbbox()
                if bounds:
                    x, y, right, _ = bounds
                    x += delta.crop((x, y, right, y + 1)).getbbox()[0]
                    self.fail(f"First differing pixel at {(x, y)}, "
                              f"Chromium {expected.getpixel((x, y))}, "
                              f"native {actual.getpixel((x, y))}, difference bounds {bounds}")


if __name__ == "__main__":
    unittest.main()
