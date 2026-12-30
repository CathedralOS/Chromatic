"""Measure and pin exact RGB differences against the offline Chromium fixture."""
from base64 import b64decode
from hashlib import sha256
import json
import numpy as np

from ..png import decode
from . import latin
from .latin_pixels import checked_font, WIDTH, HEIGHT
from ..reference import decode as screenshot
from ...corpus import ROOT, INVENTORY


def stem(font, source, capture):
    """Reduced case outside the document denominator. Check all pixels."""
    raw = latin.invoke(font + source.encode(), args=('png',))
    native = decode(raw, WIDTH, HEIGHT)
    blink = screenshot(b64decode(capture['png'], validate=True)).tobytes()
    for label, observed, edge in [('Omega', native, 32), ('Chromium', blink, 21)]:
        target = np.full((HEIGHT, WIDTH, 3), 255, dtype=np.uint8)
        target[11:25, 10] = 0
        target[11:25, 11] = edge
        if label == 'Omega':
            target[10, 10] = 96
            target[10, 11] = 116
        if target.tobytes() != observed:
            raise ValueError(f'Changed {label} single I raster')
    print('Single I reduction reproduced, 16 differing pixels')


def compare():
    font = checked_font()
    sources = [latin.fixture(name) for name in latin.CASES]
    single = '<!doctype html><div style="font:20px/20px DejaVuSans">I</div>'
    captures = latin.chromium([*sources, single], pixels=True)
    stem(font, single, captures.pop())
    details = {}
    for name, source, capture in zip(latin.CASES, sources, captures, strict=True):
        if capture['boxes'] != latin.expected(name):
            raise ValueError(f'Unexpected reference geometry for {name}')
        png = latin.invoke(font + source.encode(), args=('png',))
        native = decode(png, WIDTH, HEIGHT)
        blink = screenshot(b64decode(capture['png'], validate=True)).tobytes()
        rgb = np.frombuffer(native, dtype=np.uint8).reshape(-1, 3)
        reference = np.frombuffer(blink, dtype=np.uint8).reshape(-1, 3)
        delta = np.abs(rgb.astype(np.int16) - reference)
        changed = np.flatnonzero(delta.any(axis=1))
        count = len(changed)
        first = int(changed[0]) if count else None
        details[name] = dict(differing_pixels=count, max_delta=int(delta.max()), sum_delta=int(delta.sum()),
                             native_sha256=sha256(native).hexdigest(), chromium_sha256=sha256(blink).hexdigest(),
                             first=None if first is None else [first % WIDTH, first // WIDTH,
                                                              rgb[first].tolist(), reference[first].tolist()])
    failed = sum(row['differing_pixels'] != 0 for row in details.values())
    summary = dict(passed=len(details) - failed, failed=failed, unrun=0, pixels=len(details) * WIDTH * HEIGHT,
                   differing_pixels=sum(row['differing_pixels'] for row in details.values()),
                   max_delta=max(row['max_delta'] for row in details.values()),
                   sum_delta=sum(row['sum_delta'] for row in details.values()),
                   details_sha256=sha256(json.dumps(details, sort_keys=True, separators=(',', ':')).encode()).hexdigest())
    output = ROOT / 'build/targets/latin/differences.json'
    output.write_text(json.dumps(dict(summary=summary, cases=details), indent=2) + '\n')
    print(json.dumps(summary))
    return summary


if __name__ == '__main__':
    summary = compare()
    baseline = next(row['baseline'] for row in INVENTORY['units'] if row['id'] == 'compare.latin_pixels')
    if summary != baseline:
        raise SystemExit('Latin pixel differences changed, inspect build/targets/latin/differences.json')
