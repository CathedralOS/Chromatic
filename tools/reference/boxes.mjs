// Capture trusted fixtures in document order, with Chromium's default
// viewport styles and the session's offline, script-disabled contexts.
import {withChromium} from './session.mjs';

function dumpBoxes() {
  const rows = [];
  // Preorder visits every parent first. Keep visibility:hidden and zero
  // sizes, but skip the whole subtree of a display:none element.
  const excluded = new Set();
  for (const node of document.querySelectorAll('*')) {
    if (excluded.has(node.parentElement) || getComputedStyle(node).display === 'none') {
      excluded.add(node);
      continue;
    }
    const {x, y, width, height} = node.getBoundingClientRect();
    const units = [x * 64, y * 64, width * 64, height * 64];
    if (!units.every(Number.isSafeInteger)) throw new Error('Inexact box coordinate');
    rows.push([node.localName, ...units]);
  }
  return rows;
}

async function capture(createPage, html) {
  const {page, close} = await createPage(html);
  try {
    await page('Emulation.setEmulatedMedia', {
      features: [{name: 'prefers-color-scheme', value: 'light'}],
    });
    const {result, exceptionDetails} = await page('Runtime.evaluate', {
      expression: '(' + dumpBoxes.toString() + ')()', returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? 'Box capture failed');
    if (!Array.isArray(result.value)) throw new Error('Missing boxes');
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
  const boxes = [];
  for (let start = 0; start < inputs.length; start += 3) {
    const batch = inputs.slice(start, start + 3);
    boxes.push(...await Promise.all(batch.map(html => capture(createPage, html))));
  }
  return {backend: 'chromium', version, revision, boxes};
}, {timeoutMs: 60000});
console.log(JSON.stringify(output));
