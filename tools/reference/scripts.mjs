// Parse trusted Script sources without running them or installing bindings.
// Runtime.compileScript has no Module goal. Callers must exclude modules.
import {withChromium} from './session.mjs';

const chunks = [];
let bytes = 0;
for await (const chunk of process.stdin) {
  bytes += chunk.length;
  if (bytes > 32 * 1024 * 1024) throw new RangeError('Source batch too large');
  chunks.push(chunk);
}
const scripts = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(Buffer.concat(chunks)));
if (!Array.isArray(scripts) || !scripts.length || scripts.length > 10000 ||
    scripts.some(source => typeof source !== 'string')) {
  throw new TypeError('Expected one to 10000 script strings');
}

async function compile(page, expression) {
  const result = await page('Runtime.compileScript', {expression, sourceURL: '', persistScript: false});
  if (!Object.keys(result).length) return null;
  const error = result.exceptionDetails?.exception;
  if (error?.subtype !== 'error' || !error.className || !error.objectId || result.scriptId) {
    throw new Error('Unexpected compile response');
  }
  await page('Runtime.releaseObject', {objectId: error.objectId});
  return error.className;
}

async function capture({version, revision, createPage}) {
  const {page, close} = await createPage('');
  try {
    await page('Runtime.enable');
    const outcomes = [];
    for (let i = 0; i < scripts.length; i += 16) {
      const batch = scripts.slice(i, i + 16);
      outcomes.push(...await Promise.all(batch.map(source => compile(page, source))));
    }
    return {backend: 'chromium', version, revision, outcomes};
  } finally {
    await close();
  }
}

console.log(JSON.stringify(await withChromium(capture, {timeoutMs: 60000})));
