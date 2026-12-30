"""Fixed-width block layout with the verified DejaVu Sans fixture face."""
import argparse
import json
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

from .shaping import CRYPTO, FONT, HB, verified
from ...corpus import INVENTORY, ROOT, UPSTREAM

STYLE = 'font:20px/20px DejaVuSans'
PREFIX = '<!doctype html><main style="color:#23509a;' + STYLE + '">'
FOOT = '<section style="width:15px;height:4px;background-color:red"></section></main>'
# Block width, source, expected line count. A single unbreakable word
# overflows even at zero width. Comments and character references exercise
# the DOM-to-shaper boundary, including splits inside a cluster.
CASES = {
    'basic': [(150, 'Hello world', 1)],
    'wrap': [(80, 'Hello world', 2)],
    'kern': [(65, 'AV AV', 1)],
    'ligature': [(56, 'office', 1)],
    'ligature split': [(56, 'of<!-- -->fice', 1)],
    'accent split': [(62, 'q<!-- -->\u0301 f\u0301 café', 2)],
    'entity': [(52, 'caf&eacute; au lait', 3)],
    'spaces': [(60, ' \t  café  <!-- --> \r\n au   ', 2)],
    'blank': [(10, ' \t\r\n ', 0)],
    'zero': [(0, 'A I am', 3)],
    'overflow': [(10, 'Hello world', 2)],
    'digits': [(50, '12 34 56', 3)],
    'descenders': [(200, 'jggygy q\u0301', 1)],
    'right clip': [(400, 'W' * 50, 1)],
    'bottom clip': [(20, 'p ' * 31, 31)],
    'max length': [(700, 'a' * 256, 1)],
    'multiple': [(100, 'office AV', 1), (30, 'g A B', 3), (200, 'WAVY', 1)],
    'max runs': [(100, 'A', 1)] * 16,
    'sheet': [(75, 'AV café', 2)],
}


def fixture(name):
    prefix = PREFIX
    if name == 'sheet':
        prefix = ('<!doctype html><style>main{' + STYLE + ';color:#23509a}'
                  'div{font:20px/20px DejaVuSans!important}</style><main>')
    body = ''.join(f'<div style="width:{w}px;background-color:#fff2c9">{s}</div>'
                   for w, s, _ in CASES[name])
    return prefix + body + FOOT


def expected(name):
    def box(tag, x, y, width, height):
        return [tag, x * 64, y * 64, width * 64, height * 64]

    height = sum(lines * 20 for _, _, lines in CASES[name])
    boxes = [box('html', 0, 0, 800, height + 20), box('body', 8, 8, 784, height + 4),
             box('main', 8, 8, 784, height + 4)]
    y = 8
    for width, _, lines in CASES[name]:
        boxes.append(box('div', 8, y, width, lines * 20))
        y += lines * 20
    return [*boxes, box('section', 8, y, 15, 4)]


def invoke(payload, code=0, args=('boxes',)):
    with TemporaryDirectory() as cwd:
        result = run([ROOT / 'build/targets/latin/latin_document', *args], input=payload, cwd=cwd,
                     env={}, stdout=PIPE, timeout=15)
    if result.returncode != code or (code and result.stdout):
        raise ValueError(f'Expected {code}, got {result.returncode} and {len(result.stdout)} bytes')
    return result.stdout


def native(inputs, font):
    for source in inputs:
        boxes = []
        for line in invoke(font + source.encode()).decode().splitlines():
            x, y, width, height, tag = line.split(' ')
            boxes.append([tag, int(x), int(y), int(width), int(height)])
        yield boxes


def rejected(font, mode='boxes'):
    bad = ['<div>Hello', '<div style="font:20px/20px Ahem">A',
           '<div style="font:16px/20px DejaVuSans">A', '<div dir=rtl>A',
           '<div style="color:#1238">A', '<div>A<section>B</section>',
           '<div>🌐', '<div>你好', '<div>\u0301', '<div>A-B', '<div>A&nbsp;B',
           '<div>' + 'a' * 257, '<div>A</div>' * 17, '<div></div>' * 256]
    for index, tail in enumerate(bad):
        source = ('<!doctype html>' if index == 0 else PREFIX) + tail
        invoke(font + source.encode(), 65, (mode,))
    for args in [(), ('other',), (mode, 'extra')]:
        invoke(b'', 64, args)
    invoke(font[:-1], 64, (mode,))
    invoke(font, 64, (mode,))
    invoke(font + b' ' * 65537, 64, (mode,))
    invoke(bytes(len(font)) + b'<!doctype html><div>', 66, (mode,))
    return len(bad) + 7


def chromium(inputs, *, pixels=False):
    result = run(['node', 'tools/reference/latin.mjs'], cwd=ROOT,
                 input=json.dumps({'inputs': inputs, 'pixels': pixels}).encode(), stdout=PIPE, timeout=75, check=True)
    response = json.loads(result.stdout)
    pin = UPSTREAM['chromium']
    if (response['backend'] != 'chromium' or response['revision'] != '@' + pin['commit']
            or response['version'].split('/')[1] != pin['version']):
        raise ValueError('Unexpected Chromium revision')
    return response['cases']


def check(backend):
    sources = [fixture(name) for name in CASES]
    negatives = 0
    if backend == 'native':
        verified(CRYPTO)
        verified(HB)
        font = verified(FONT)
        rows = native(sources, font)
        negatives = rejected(font)
    else:
        rows = [row['boxes'] for row in chromium(sources)]
    failed = []
    count = 0
    for name, boxes in zip(CASES, rows, strict=True):
        target = expected(name)
        count += len(target)
        if boxes != target:
            failed.append((name, target, boxes))
    print(json.dumps(dict(backend=backend, total=len(CASES), passed=len(CASES) - len(failed),
                          failed=len(failed), unrun=0, boxes=count, expected_rejections=negatives,
                          failures=failed)))
    unit = 'layout.latin' if backend == 'native' else 'compare.latin'
    baseline = next(row['baseline'] for row in INVENTORY['units'] if row['id'] == unit)
    if baseline != dict(boxes=count, expected_rejections=negatives, passed=len(CASES) - len(failed),
                        failed=len(failed), unrun=0):
        raise ValueError('Unexpected Latin layout baseline')
    return bool(failed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=['native', 'chromium'], required=True)
    raise SystemExit(check(parser.parse_args().backend))
