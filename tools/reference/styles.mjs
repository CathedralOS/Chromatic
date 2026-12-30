// Computed sRGB colors and selector matches for trusted static fixtures. The session disables
// page scripts and networking before any fixture HTML enters Chromium.
import {withChromium} from './session.mjs';

function dumpStyles() {
  function byte(value) {
    if (!Number.isInteger(value) || value < 0 || value > 255) throw new Error('Invalid color byte');
    return value.toString(16).padStart(2, '0');
  }
  function hex(value) {
    const match = /^rgb\((\d{1,3}), (\d{1,3}), (\d{1,3})\)$/.exec(value)
      ?? /^rgba\((\d{1,3}), (\d{1,3}), (\d{1,3}), (0(?:\.\d+)?|1)\)$/.exec(value);
    if (!match) throw new Error('Unsupported computed color: ' + value);
    const [, r, g, b, alpha = '1'] = match;
    return '#' + byte(Number(r)) + byte(Number(g)) + byte(Number(b)) + byte(Math.round(Number(alpha) * 255));
  }
  return Array.from(document.querySelectorAll('*'), node => {
    const style = getComputedStyle(node);
    return [node.localName, hex(style.color), hex(style.backgroundColor)];
  });
}

function dumpQueries(selectors) {
  const elements = Array.from(this.querySelectorAll('*'));
  return selectors.map(selector => {
    const matches = new Set(this.querySelectorAll(selector));
    return elements.flatMap((node, index) => matches.has(node) ? [index] : []);
  });
}

async function capture(createPage, input, queries) {
  const {page, close} = await createPage(queries ? input.html : input);
  try {
    if (!queries) {
      await page('Emulation.setEmulatedMedia', {
        features: [{name: 'prefers-color-scheme', value: 'light'}],
      });
    }
    const doc = await page('Runtime.evaluate', {expression: 'document'});
    if (doc.exceptionDetails || !doc.result.objectId) throw new Error('Missing document');
    const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
      objectId: doc.result.objectId,
      functionDeclaration: (queries ? dumpQueries : dumpStyles).toString(),
      arguments: queries ? [{value: input.selectors}] : [],
      returnByValue: true,
    });
    if (exceptionDetails || !Array.isArray(result.value)) throw new Error('Style capture failed');
    return result.value;
  } finally {
    await close();
  }
}

const queries = process.argv[2] === '--queries';
if (process.argv.length !== (queries ? 3 : 2)) throw new Error('Usage: styles.mjs [--queries]');
const inputs = JSON.parse(await new Response(process.stdin).text());
const valid = queries
  ? x => typeof x?.html === 'string' && Array.isArray(x.selectors) && x.selectors.length
      && x.selectors.every(selector => typeof selector === 'string')
  : x => typeof x === 'string';
if (!Array.isArray(inputs) || !inputs.length || !inputs.every(valid)) {
  throw new Error('Expected a nonempty array of ' + (queries ? 'query fixtures' : 'HTML strings'));
}
const output = await withChromium(async ({version, revision, createPage}) => {
  const results = [];
  for (let start = 0; start < inputs.length; start += 3) {
    const batch = inputs.slice(start, start + 3);
    results.push(...await Promise.all(batch.map(input => capture(createPage, input, queries))));
  }
  return {backend: 'chromium', version, revision, [queries ? 'queries' : 'styles']: results};
}, {timeoutMs: 60000});
console.log(JSON.stringify(output));
