// Controlled text fixtures only. Keep networking blocked, even data URLs.
// Install the verified bytes directly in each fresh font set via CDP.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {withChromium} from './session.mjs';

const {upstream} = JSON.parse(readFileSync(new URL('../../docs/inventory.json', import.meta.url)));
const {font, inputs, platformScrollbars} = JSON.parse(await new Response(process.stdin).text());
if (typeof platformScrollbars !== 'boolean' || typeof font !== 'string' || !Array.isArray(inputs) || !inputs.length ||
    !inputs.every(html => typeof html === 'string')) throw new Error('Invalid Ahem fixture batch');
const pin = upstream.wpt.ahem;
const bytes = Buffer.from(font, 'base64');
if (pin.path !== 'fonts/Ahem.ttf' || bytes.length !== pin.bytes || bytes.toString('base64') !== font ||
    createHash('sha256').update(bytes).digest('hex') !== pin.sha256) throw new Error('Unexpected Ahem font');

function install(data) {
  const face = new FontFace('Ahem', new Uint8Array(data));
  document.fonts.add(face);
  return face.load();
}

function geometry() {
  const div = document.querySelector('div');
  const style = getComputedStyle(div);
  if (style.fontFamily !== 'Ahem' || style.fontSize !== '20px' || style.lineHeight !== '20px' ||
      document.fonts.size !== 1) throw new Error('Unexpected font setup');
  for (const face of document.fonts) {
    if (face.family !== 'Ahem' || face.status !== 'loaded') throw new Error('Ahem failed to load');
  }
  function units(rect) {
    const values = [rect.x * 64, rect.y * 64, rect.width * 64, rect.height * 64];
    if (!values.every(Number.isSafeInteger)) throw new Error('Inexact layout coordinates');
    return values;
  }
  const boxes = [];
  for (const node of document.querySelectorAll('html,body,main,div,section')) {
    boxes.push([node.localName, ...units(node.getBoundingClientRect())]);
  }
  const range = new Range();
  range.selectNodeContents(div);
  const rects = [];
  for (const rect of range.getClientRects()) rects.push(units(rect));
  return {boxes, rects};
}

async function capture(createPage, html) {
  const {page, close} = await createPage(html);
  async function call(method, params) {
    const {result, exceptionDetails} = await page(method, params);
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? 'Ahem probe failed');
    return result;
  }
  try {
    // Match the explicit 800x600 content viewport of the CPU rasterizer.
    if (!platformScrollbars) await page('Emulation.setScrollbarsHidden', {hidden: true});
    await page('Emulation.setEmulatedMedia', {
      features: [{name: 'prefers-color-scheme', value: 'light'}],
    });
    const {objectId} = await call('Runtime.evaluate', {expression: 'document'});
    await call('Runtime.callFunctionOn', {
      objectId, functionDeclaration: install.toString(), arguments: [{value: [...bytes]}], awaitPromise: true,
    });
    await call('Runtime.evaluate', {
      expression: '(document.body.offsetHeight, document.fonts.ready)', awaitPromise: true,
    });
    const {value} = await call('Runtime.evaluate', {
      expression: '(' + geometry.toString() + ')()', returnByValue: true,
    });
    await page('DOM.enable');
    await page('CSS.enable');
    const {root} = await page('DOM.getDocument');
    const {nodeId} = await page('DOM.querySelector', {nodeId: root.nodeId, selector: 'div'});
    const {fonts} = await page('CSS.getPlatformFontsForNode', {nodeId});
    if (Boolean(fonts.length) !== Boolean(value.rects.length) ||
        !fonts.every(f => f.isCustomFont && f.familyName === 'Ahem' && f.glyphCount > 0)) {
      throw new Error('Missing Ahem glyphs or unexpected font fallback');
    }
    const {data} = await page('Page.captureScreenshot', {
      format: 'png', fromSurface: true, captureBeyondViewport: false,
    });
    return {...value, png: data};
  } finally {
    await close();
  }
}

const output = await withChromium(async ({version, revision, createPage}) => {
  if (version.split('/')[1] !== upstream.chromium.version || revision !== '@' + upstream.chromium.commit) {
    throw new Error('Chromium reference revision drift');
  }
  const cases = [];
  for (const html of inputs) cases.push(await capture(createPage, html));
  return {backend: 'chromium', version, revision, cases};
}, {timeoutMs: 60000});
console.log(JSON.stringify(output));
