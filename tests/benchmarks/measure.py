"""Diagnostic only. Run with an existing native build and/or pinned Chromium."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
import math
import os
import platform
from subprocess import PIPE, run

from ..rendering.png import decode as native_rgb
from ..corpus import ROOT, UPSTREAM


def fixture(rules):
    # Same classes on all documents. Each stripe matches exactly one rule.
    prefix = "p" if rules == 2 else "s"
    css = "".join(f".{prefix}{i}{{height:2px;background-color:#{'073b4c' if i % 2 else 'ffd166'}}}"
                  for i in range(rules))
    body = "".join(f'<div class="p{i % 2} s{i % 64}"></div>' for i in range(256))
    return f"<!doctype html><style>{css}</style>{body}".encode()


def expected_rgb():
    white = b"\xff" * 3
    row = white * 800

    def stripe(color):
        return (white * 8 + bytes.fromhex(color) * 784 + white * 8) * 2

    return row * 8 + (stripe("ffd166") + stripe("073b4c")) * 128 + row * 80


def trial(backend, source, expected, revision):
    result = run(["node", "tests/benchmarks/measure.mjs", backend], cwd=ROOT, input=source,
                 stdout=PIPE, check=True, timeout=80)
    sample = json.loads(result.stdout)
    if sample["backend"] != backend or sample["revision"] != revision:
        raise ValueError(f"{backend} backend or revision drift")
    if backend == "chromium" and sample["version"].split("/")[-1] != UPSTREAM["chromium"]["version"]:
        raise ValueError("Chromium version drift")
    times = [sample["setup_ms"], sample["open_to_png_ms"], sample["total_to_png_ms"], *sample["warm_ms"]]
    if len(times) != 5 or not all(math.isfinite(t) and t > 0 for t in times):
        raise ValueError("Missing or invalid timings")
    frames = sample.pop("frames")
    if len(frames) != 3:
        raise ValueError("Missing screenshot")
    sizes = []
    for i, frame in enumerate(frames):
        png = b64decode(frame, validate=True)
        if backend == "native":
            pixels = native_rgb(png, 800, 600)
        else:
            from ..rendering.reference import decode
            pixels = decode(png).tobytes()
        if pixels != expected:
            raise ValueError(f"{backend} frame {i} differs from expected stripes")
        sizes.append(len(png))
    sample["png_bytes"] = sizes
    rss = sample["rss"]
    pages = rss.pop("pages")
    rss["bytes"] = pages * os.sysconf("SC_PAGE_SIZE") if pages is not None else None
    return sample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["both", "native", "chromium"], default="both")
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=3)
    args = parser.parse_args()
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        parser.error("requires Linux x86-64")
    backends = ["native", "chromium"] if args.backend == "both" else [args.backend]
    revisions = {"chromium": "@" + UPSTREAM["chromium"]["commit"]}
    pillow_version = None
    if "chromium" in backends:
        from PIL import __version__ as pillow_version
    if "native" in backends:
        revisions["native"] = "sha256:" + sha256((ROOT / "build/chromatic").read_bytes()).hexdigest()
    expected = expected_rgb()
    if len(expected) != 800 * 600 * 3:
        raise ValueError("Invalid stripe fixture")
    fixtures = {count: fixture(count) for count in (2, 64)}
    schedule = [(n, backend) for n in fixtures for backend in backends]
    samples = []
    for repeat in range(args.repeats):
        for count, backend in schedule if repeat % 2 == 0 else reversed(schedule):
            row = trial(backend, fixtures[count], expected, revisions[backend])
            samples.append(dict(repeat=repeat + 1, rules=count, **row))
    print(json.dumps({
        "schema": 1, "platform": platform.platform(), "python": platform.python_version(),
        "pillow": pillow_version, "repeats": args.repeats, "viewport": [800, 600],
        "html_sha256": {n: sha256(source).hexdigest() for n, source in fixtures.items()},
        "verified_rgb_sha256": sha256(expected).hexdigest(),
        "timing": "Fresh worker per trial. Setup starts at withBrowser. Warm captures reuse one page.",
        "memory": "Summed /proc stat RSS of live worker descendants after warm captures. "
                  "Excludes Node, double-counts shared pages, approximate non-atomic sample, not peak.",
        "samples": samples,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
