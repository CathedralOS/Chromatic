// Both generators pass only fixed, locally authored primitive programs.
import {withChromium} from '../../../tools/reference/session.mjs';

export function encode(value) {
  if (value === undefined) return 'undefined';
  if (value === null || typeof value === 'boolean') return String(value);
  if (typeof value === 'string') {
    let hex = 's:';
    for (let i = 0; i < value.length; ++i) hex += value.charCodeAt(i).toString(16).padStart(4, '0');
    return hex;
  }
  if (typeof value !== 'number') throw new TypeError('Unexpected expression type');
  if (Number.isNaN(value)) return 'NaN';
  const bits = new DataView(new ArrayBuffer(8));
  bits.setFloat64(0, value);
  return bits.getBigUint64(0).toString(16).padStart(16, '0');
}

export async function measure(rows, batches) {
  async function capture({version, revision, createPage}) {
    const {page, close} = await createPage('');
    const outcomes = [];
    try {
      for (const batch of batches) {
        const {result, exceptionDetails} = await page('Runtime.evaluate', {
          expression: '(' + batch + ')()', returnByValue: true,
        });
        if (exceptionDetails || !Array.isArray(result.value)) throw new Error('Value capture failed');
        outcomes.push(...result.value);
      }
      return {version, revision, outcomes};
    } finally {
      await close();
    }
  }

  const chromium = await withChromium(capture);
  return {rows, batches, chromium};
}
