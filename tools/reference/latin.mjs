// Controlled offline documents with exactly one verified custom face.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {withChromium} from './session.mjs';

const {upstream} = JSON.parse(readFileSync(new URL('../../docs/inventory.json', import.meta.url)));
const font = readFileSync('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf');
if (createHash('sha256').update(font).digest('hex') !== upstream.latin_shaping.sha256['DejaVuSans.ttf']) {
  throw new Error('Unexpected font');
}
const {inputs, pixels = false} = JSON.parse(await new Response(process.stdin).text());
if (typeof pixels !== 'boolean' || !Array.isArray(inputs) || !inputs.length || inputs.length > 64 ||
    !inputs.every(html => typeof html === 'string' && html.isWellFormed() && Buffer.byteLength(html) <= 65536)) {
  throw new Error('Invalid Latin fixture batch');
}

async function measure(data) {
  const face = new FontFace('DejaVuSans', Uint8Array.fromBase64(data));
  document.fonts.add(face);
  await face.load();
  void document.body.offsetHeight;
  await document.fonts.ready;
  if (document.fonts.size !== 1 || face.status !== 'loaded') throw new Error('Missing font');
  const boxes = [];
  const runs = [];
  for (const node of document.querySelectorAll('html,body,main,div,section')) {
    if (!node.getClientRects().length) continue;
    const rect = node.getBoundingClientRect();
    const units = [rect.x, rect.y, rect.width, rect.height].map(v => v * 64);
    if (!units.every(Number.isSafeInteger)) throw new Error('Inexact layout coordinates');
    boxes.push([node.localName, ...units]);
  }
  for (const div of document.querySelectorAll('div')) {
    const active = div.getClientRects().length > 0 && div.textContent.trim().length > 0;
    const style = getComputedStyle(div);
    if (active && (style.fontFamily !== 'DejaVuSans' || style.fontSize !== '20px' ||
        style.lineHeight !== '20px')) throw new Error('Unexpected font style');
    runs.push(active);
  }
  // The bottom of an empty inline block lies on the line baseline.
  // Remove the probe before the screenshot and platform font queries.
  const probe = document.createElement('div');
  probe.style.cssText = 'font:20px/20px DejaVuSans;width:300px';
  probe.textContent = 'Hq';
  const marker = document.createElement('span');
  marker.style.cssText = 'display:inline-block;width:0;height:0';
  probe.append(marker);
  document.body.append(probe);
  const baseline = marker.getBoundingClientRect().y - probe.getBoundingClientRect().y;
  probe.remove();
  return {boxes, runs, baseline};
}

async function capture(createPage, html) {
  const {page, close} = await createPage(html);
  try {
    await page('Emulation.setScrollbarsHidden', {hidden: true});
    await page('Emulation.setEmulatedMedia', {
      features: [{name: 'prefers-color-scheme', value: 'light'}],
    });
    const {result: {objectId}} = await page('Runtime.evaluate', {expression: 'document'});
    const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
      objectId, functionDeclaration: measure.toString(), arguments: [{value: font.toString('base64')}],
      awaitPromise: true, returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? 'Measurement failed');
    const {boxes, runs, baseline} = result.value;
    if (baseline !== 17) throw new Error('Unexpected line baseline ' + baseline);
    await page('DOM.enable');
    await page('CSS.enable');
    const {root} = await page('DOM.getDocument');
    const {nodeIds} = await page('DOM.querySelectorAll', {nodeId: root.nodeId, selector: 'div'});
    if (!nodeIds.length || nodeIds.length !== runs.length) throw new Error('Missing block');
    for (const [index, nodeId] of nodeIds.entries()) {
      const {fonts} = await page('CSS.getPlatformFontsForNode', {nodeId});
      if (fonts.length !== Number(runs[index]) || !fonts.every(f => f.isCustomFont &&
          f.postScriptName === 'DejaVuSans' && f.familyName === 'DejaVu Sans' && f.glyphCount > 0)) {
        throw new Error('Unexpected font usage ' + JSON.stringify(fonts));
      }
    }
    if (!pixels) return {boxes};
    const {data} = await page('Page.captureScreenshot', {
      format: 'png', fromSurface: true, captureBeyondViewport: false,
    });
    return {boxes, png: data};
  } finally {
    await close();
  }
}

const result = await withChromium(async ({version, revision, createPage}) => {
  if (version.split('/')[1] !== upstream.chromium.version || revision !== '@' + upstream.chromium.commit) {
    throw new Error('Chromium reference revision drift');
  }
  const cases = [];
  for (const html of inputs) cases.push(await capture(createPage, html));
  return {backend: 'chromium', version, revision, cases};
}, {timeoutMs: 60000});
console.log(JSON.stringify(result));
