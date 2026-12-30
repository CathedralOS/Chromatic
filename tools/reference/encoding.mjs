// Only the fixed decoder runs in the page. Fixture bytes travel as CDP data.
import {readFileSync} from 'node:fs';
import {withChromium} from './session.mjs';

const {upstream} = JSON.parse(readFileSync(new URL('../../docs/inventory.json', import.meta.url)));
const raw = process.argv[2] === '--raw';
if (process.argv.length !== (raw ? 3 : 2)) throw new Error('Usage: encoding.mjs [--raw]');
const inputs = JSON.parse(await new Response(process.stdin).text());
if (!Array.isArray(inputs) || !inputs.length || inputs.length > 128 ||
    !inputs.every(row => Array.isArray(row) && row.length === 2 &&
      typeof row[0] === 'string' && /^[a-zA-Z0-9_.:\t\n\r\f -]{1,64}$/.test(row[0]) &&
      typeof row[1] === 'string' && row[1].length <= 8192 &&
      Buffer.from(row[1], 'base64').toString('base64') === row[1])) {
  throw new Error('Invalid byte fixtures');
}

function decode(batch, raw) {
  const allowed = new Set([
    'big5', 'iso-2022-jp', 'euc-jp', 'euc-kr', 'shift_jis',
    'gbk', 'gb18030', 'utf-8', 'utf-16be', 'utf-16le', 'ibm866', 'koi8-r', 'koi8-u', 'macintosh',
    'iso-8859-2', 'iso-8859-3', 'iso-8859-4', 'iso-8859-5', 'iso-8859-6',
    'iso-8859-7', 'iso-8859-8', 'iso-8859-8-i', 'iso-8859-10', 'iso-8859-13',
    'iso-8859-14', 'iso-8859-15', 'iso-8859-16', 'windows-874', 'windows-1250',
    'windows-1251', 'windows-1252', 'windows-1253', 'windows-1254', 'windows-1255',
    'windows-1256', 'windows-1257', 'windows-1258', 'x-mac-cyrillic', 'x-user-defined',
  ]);
  return batch.map(([label, data]) => {
    // Validate even when the BOM will override the supplied label.
    const decoder = new TextDecoder(label, {ignoreBOM: raw});
    if (!allowed.has(decoder.encoding)) throw new Error('Unsupported fixture encoding');
    const bytes = Uint8Array.fromBase64(data);
    if (raw) return decoder.decode(bytes);
    // TextDecoder consumes a matching signature. Choose the effective
    // encoding up front since it does not override a conflicting label.
    if (bytes[0] === 0xff && bytes[1] === 0xfe) label = 'utf-16le';
    else if (bytes[0] === 0xfe && bytes[1] === 0xff) label = 'utf-16be';
    else if (bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) label = 'utf-8';
    else return decoder.decode(bytes);
    return new TextDecoder(label).decode(bytes);
  });
}

const result = await withChromium(async ({version, revision, createPage}) => {
  if (version.split('/')[1] !== upstream.chromium.version || revision !== '@' + upstream.chromium.commit) {
    throw new Error('Chromium reference revision drift');
  }
  const {page, close} = await createPage('<!doctype html>');
  try {
    const {result: {objectId}} = await page('Runtime.evaluate', {expression: 'document'});
    const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
      objectId, functionDeclaration: decode.toString(), arguments: [{value: inputs}, {value: raw}], returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? 'Decoder failed');
    return result.value;
  } finally {
    await close();
  }
});
console.log(JSON.stringify(result));
