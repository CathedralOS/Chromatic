// Computed sRGB colors for trusted static fixtures. The session disables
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

async function capture(createPage, html) {
  const {page, close} = await createPage(html);
  try {
    await page('Emulation.setEmulatedMedia', {
      features: [{name: 'prefers-color-scheme', value: 'light'}],
    });
    const {result, exceptionDetails} = await page('Runtime.evaluate', {
      expression: '(' + dumpStyles.toString() + ')()', returnByValue: true,
    });
    if (exceptionDetails || !Array.isArray(result.value)) throw new Error('Style capture failed');
    return result.value;
  } finally {
    await close();
  }
}

const inputs = JSON.parse(await new Response(process.stdin).text());
if (!Array.isArray(inputs) || !inputs.length || !inputs.every(x => typeof x === 'string')) {
  throw new Error('Expected a nonempty array of HTML strings');
}
const output = await withChromium(async ({version, revision, createPage}) => {
  const styles = [];
  for (let start = 0; start < inputs.length; start += 3) {
    const batch = inputs.slice(start, start + 3);
    styles.push(...await Promise.all(batch.map(html => capture(createPage, html))));
  }
  return {backend: 'chromium', version, revision, styles};
}, {timeoutMs: 60000});
console.log(JSON.stringify(output));
