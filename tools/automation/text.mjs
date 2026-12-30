// Trusted fixtures opt into one fixed local face. Both backends receive
// the same verified bytes independently of page content.
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';

const fontFile = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';

export async function loadTextProfile(name) {
  if (name !== 'dejavu-sans-20') throw new TypeError('Unsupported text profile');
  const {upstream} = JSON.parse(await readFile(new URL('../../docs/inventory.json', import.meta.url)));
  const bytes = await readFile(fontFile);
  const digest = createHash('sha256').update(bytes).digest('hex');
  if (bytes.length !== 759720 || digest !== upstream.latin_shaping.sha256['DejaVuSans.ttf']) {
    throw new Error('Unexpected DejaVu Sans face');
  }
  return {name, bytes, digest};
}

export function checkDocument(html) {
  if (!html.isWellFormed()) throw new TypeError('Expected well-formed HTML');
  const length = Buffer.byteLength(html);
  if (!length || length > 65536) throw new RangeError('Expected 1 to 65536 bytes for Latin fixtures');
}

// The function body is fixed. Only the pinned font crosses CDP as data.
async function installFace(encoded) {
  const face = new FontFace('DejaVuSans', Uint8Array.fromBase64(encoded));
  document.fonts.add(face);
  await face.load();
  void document.body.offsetHeight;
  await document.fonts.ready;
  return document.fonts.size === 1 && face.status === 'loaded';
}

export async function installChromiumFace({page}, profile) {
  const {result: {objectId}} = await page('Runtime.evaluate', {expression: 'document'});
  try {
    const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
      objectId, functionDeclaration: installFace.toString(), awaitPromise: true,
      arguments: [{value: profile.bytes.toString('base64')}], returnByValue: true,
    });
    if (exceptionDetails || result.value !== true) throw new Error('Could not install DejaVu Sans');
  } finally {
    await page('Runtime.releaseObject', {objectId});
  }
}
