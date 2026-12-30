// One local, digest-pinned font in a network-disabled reference context.
// No page string is parsed as markup or executed as JavaScript.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {withChromium} from './session.mjs';

const {upstream} = JSON.parse(readFileSync(new URL('../../docs/inventory.json', import.meta.url)));
const font = readFileSync('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf');
const expected = upstream.latin_shaping.sha256['DejaVuSans.ttf'];
if (createHash('sha256').update(font).digest('hex') !== expected) throw new Error('Unexpected font');
const {words, wrap = false} = JSON.parse(await new Response(process.stdin).text());
if (typeof wrap !== 'boolean' || !Array.isArray(words) || !words.length || words.length > 256 ||
    !words.every(word => typeof word === 'string' && word.isWellFormed() &&
      word.length && Buffer.byteLength(word) <= 256)) throw new Error('Invalid shaping batch');

async function measure(data, words, wrap) {
  const face = new FontFace('Pinned', new Uint8Array(data));
  document.fonts.add(face);
  await face.load();
  const context = document.createElement('canvas').getContext('2d');
  context.font = '20px Pinned';
  context.fontKerning = 'normal';
  const elements = words.map(text => {
    const span = document.createElement('span');
    span.style.cssText = 'display:block;width:max-content;white-space:pre;' +
      'font:20px/20px Pinned;font-kerning:normal';
    span.textContent = text;
    document.body.append(span);
    return span;
  });
  await document.fonts.ready;
  if (document.fonts.size !== 1 || face.status !== 'loaded') throw new Error('Missing font');
  return elements.map(node => {
    const range = new Range();
    range.selectNodeContents(node);
    if (wrap) {
      const full = range.getBoundingClientRect().width * 64;
      const widths = [0, 3000, Math.floor(full / 2), full - 2, full - 1, full];
      node.style.whiteSpace = 'normal';
      return {cases: widths.map(width => {
        node.style.width = width / 64 + 'px';
        const box = node.getBoundingClientRect();
        if (box.width * 64 !== width) throw new Error('Inexact block width');
        const rects = [...range.getClientRects()];
        return {width, height: box.height, lines: rects.map(rect => [
          (rect.x - box.x) * 64, (rect.y - rects[0].y) * 64, rect.width * 64,
        ])};
      })};
    }
    return {
      canvas512: context.measureText(node.textContent).width * 512,
      range64: range.getBoundingClientRect().width * 64,
      block64: node.getBoundingClientRect().width * 64,
    };
  });
}

const results = await withChromium(async ({version, revision, createPage}) => {
  if (version.split('/')[1] !== upstream.chromium.version || revision !== '@' + upstream.chromium.commit) {
    throw new Error('Chromium reference revision drift');
  }
  const {page, close} = await createPage('<!doctype html><html lang=en><body>');
  try {
    const {result: {objectId}} = await page('Runtime.evaluate', {expression: 'document'});
    const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
      objectId, functionDeclaration: measure.toString(),
      arguments: [{value: [...font]}, {value: words}, {value: wrap}], awaitPromise: true, returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? 'Measurement failed');
    await page('DOM.enable');
    await page('CSS.enable');
    const {root} = await page('DOM.getDocument');
    const {nodeIds} = await page('DOM.querySelectorAll', {nodeId: root.nodeId, selector: 'span'});
    if (nodeIds.length !== words.length) throw new Error('Missing run');
    const rows = result.value;
    for (const [index, nodeId] of nodeIds.entries()) {
      const {fonts} = await page('CSS.getPlatformFontsForNode', {nodeId});
      if (fonts.length !== 1 || !fonts[0].isCustomFont || fonts[0].postScriptName !== 'DejaVuSans' ||
          fonts[0].glyphCount < 1) throw new Error('Unexpected font fallback in run ' + index);
      rows[index].glyphs = fonts[0].glyphCount;
    }
    return {backend: 'chromium', version, revision, rows};
  } finally {
    await close();
  }
}, {timeoutMs: 60000});
console.log(JSON.stringify(results));
