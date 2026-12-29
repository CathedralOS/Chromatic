// Trusted, static documents. The shared session creates an offline,
// script-disabled context per fixture with an 800×600 viewport at 1×.
import {withChromium} from './session.mjs';

async function capture(createPage, html) {
  const {page, close} = await createPage(html);
  try {
    await page('Emulation.setEmulatedMedia', {
      features: [{name: 'prefers-color-scheme', value: 'light'}],
    });
    const {data} = await page('Page.captureScreenshot', {
      format: 'png', fromSurface: true, captureBeyondViewport: false,
    });
    if (typeof data !== 'string' || !data.length) throw new Error('Missing screenshot');
    return data;
  } finally {
    await close();
  }
}

const inputs = JSON.parse(await new Response(process.stdin).text());
if (!Array.isArray(inputs) || !inputs.length || !inputs.every(x => typeof x === 'string')) {
  throw new Error('Expected a nonempty array of HTML strings');
}
const output = await withChromium(async ({version, revision, createPage}) => {
  const pixels = [];
  for (let start = 0; start < inputs.length; start += 3) {
    const batch = inputs.slice(start, start + 3);
    pixels.push(...await Promise.all(batch.map(html => capture(createPage, html))));
  }
  return {backend: 'chromium', version, revision, pixels};
}, {timeoutMs: 60000});
console.log(JSON.stringify(output));
