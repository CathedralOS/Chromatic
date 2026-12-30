// Only expressions from these fixed lists reach Runtime.evaluate.
// No command-line input, external scripts, Test262 sources or page data.
import {withChromium} from '../../tools/reference/session.mjs';

const atoms = [
  'null', 'true', 'false', '(void 0)', '0', '(-0)', '1', '(-2)', '3',
  '(1 / 3)', '(1 / 0)', '(-1 / 0)', '(0 / 0)', '9_007_199_254_740_991',
];
const operators = [
  '+', '-', '*', '/', '==', '===', '!=', '!==', '<', '<=', '>', '>=', '&&', '||', '??',
];
const rows = [];
for (const left of atoms) {
  rows.push(['atom', left]);
  for (const prefix of ['+', '-', '!', 'void']) rows.push(['prefix', prefix + ' ' + left]);
  for (const op of operators) {
    for (const right of atoms) rows.push(['binary', [left, op, right].join(' ')]);
  }
}
for (const a of operators) {
  for (const b of operators) {
    // The grammar excludes unparenthesized mixing of ?? with && or ||.
    const mixed = [a, b].includes('??') && [a, b].some(op => op === '||' || op === '&&');
    if (!mixed) rows.push(['chain', ['3', a, '2', b, '1'].join(' ')]);
    rows.push(['group', '(3 ' + a + ' 2) ' + b + ' 1']);
    rows.push(['group', '3 ' + a + ' (2 ' + b + ' 1)']);
  }
}

function encode(value) {
  if (value === undefined) return 'undefined';
  if (value === null || typeof value === 'boolean') return String(value);
  if (typeof value !== 'number') throw new TypeError('Unexpected expression type');
  if (Number.isNaN(value)) return 'NaN';
  const bits = new DataView(new ArrayBuffer(8));
  bits.setFloat64(0, value);
  return bits.getBigUint64(0).toString(16).padStart(16, '0');
}

// Generate once, independently of either browser's results. Both
// reference engines run the same reviewed, closed expression list.
const batches = [];
for (let i = 0; i < rows.length; i += 128) {
  const elements = rows.slice(i, i + 128).map(([, source]) => '(' + source + ')');
  batches.push('() => [' + elements.join(',') + '].map(' + encode.toString() + ')');
}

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
console.log(JSON.stringify({rows, batches, chromium}));
