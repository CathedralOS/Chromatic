import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile] = process.argv.slice(2);
assert.match(origin, /^https:\/\/fixture\.test:\d+$/);
const grant = {backend: 'native', origin, peer: '127.0.0.1', caFile,
  http3Source: '127.0.0.1', credentials: 'same-origin', stylesheets: true};
await withOrigin(grant, async browser => {
  const page = await browser.openURL(origin + '/start');
  const before = await page.navigation();
  assert.equal(before.version, 3);
  assert.equal(before.redirects, 1);
  assert.equal(before.stylesheets, 2);
  assert.equal(before.requestURL, origin + '/docs/page.html');
  const image = await page.screenshot();
  for (const path of ['/reject/oversize', '/reject/truncated']) {
    await assert.rejects(page.navigateURL(origin + path), /refused/);
    assert.equal(await page.navigation(), before);
    assert.deepEqual(await page.screenshot(), image);
  }
  await page.navigateURL(origin.replace('https:', 'http:') + '/index.html');
  assert.equal((await page.navigation()).requestURL, origin + '/index.html');
  process.stdout.write(image);
});
