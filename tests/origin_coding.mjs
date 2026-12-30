import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile, retiring] = process.argv.slice(2);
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

await withOrigin({...grant, stylesheets: false}, async browser => {
  const stopped = await browser.navigatePages(['/begin', '/halt', '/never'].map(path => origin + path));
  assert.deepEqual(stopped.map(entry => entry.status), ['ok', 'invalid', 'skipped']);
  await stopped[0].page.close();
  const urls = Array.from({length: 8}, (unused, pageIndex) => origin + '/index.html?ordered=' + pageIndex);
  const entries = await browser.navigatePages(urls.map(url => url.replace('https:', 'http:')));
  assert.equal(entries.length, 8);
  for (const [pageIndex, entry] of entries.entries()) {
    assert.equal(entry.status, 'ok');
    assert.equal((await entry.page.navigation()).requestURL, urls[pageIndex]);
    await entry.page.close();
  }
});
await withOrigin({...grant, origin: retiring, stylesheets: false}, async browser => {
  const entries = await browser.navigatePages([retiring + '/retire', retiring + '/never']);
  assert.deepEqual(entries.map(entry => entry.status), ['ok', 'skipped']);
  await entries[0].page.close();
});
