"""Check the identity and batch size of each Chromium rendering probe."""
from base64 import b64decode
from io import BytesIO
import json
from subprocess import PIPE, run


PROBES = {
    "queries": ("styles.mjs", "--queries"),
    "styles": ("styles.mjs",),
    "boxes": ("boxes.mjs",),
    "pixels": ("pixels.mjs",),
}


def capture(kind, inputs, *, root, pin):
    # Each document opens a fresh isolated context. Bound the work per
    # browser session and verify every response before returning the list.
    if not inputs:
        raise ValueError("Empty rendering fixture batch")
    rows = []
    for start in range(0, len(inputs), 16):
        rows.extend(_batch(kind, inputs[start:start + 16], root, pin))
    return rows


def _batch(kind, inputs, root, pin):
    script, *flags = PROBES[kind]
    result = run(["node", f"tools/reference/{script}", *flags], cwd=root,
                 input=json.dumps(inputs).encode(), stdout=PIPE, timeout=75, check=True)
    output = json.loads(result.stdout)
    if (output["backend"] != "chromium" or output["revision"] != "@" + pin["commit"]
            or output["version"].split("/")[1] != pin["version"]):
        raise ValueError("Chromium reference revision drift")
    rows = output[kind]
    if not isinstance(rows, list) or len(rows) != len(inputs):
        raise ValueError(f"Unexpected Chromium {kind} batch size")
    if kind == "pixels":
        return [b64decode(png, validate=True) for png in rows]
    return rows


def decode(png):
    from PIL import Image

    with Image.open(BytesIO(png), formats=["PNG"]) as image:
        if image.size != (800, 600) or image.mode not in ("RGB", "RGBA"):
            raise ValueError(f"Unexpected PNG size or format: {image.size} {image.mode}")
        if image.mode == "RGBA" and image.getchannel("A").getextrema() != (255, 255):
            raise ValueError("Viewport must be opaque")
        return image.convert("RGB")
