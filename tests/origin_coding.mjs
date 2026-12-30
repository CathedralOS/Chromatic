import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile, retiring] = process.argv.slice(2);
assert.match(origin, /^https:\/\/fixture\.test:\d+$/);
const grant = {backend: 'native', origin, peer: '127.0.0.1', caFile,
  http3Source: '127.0.0.1', credentials: 'same-origin', stylesheets: true};
await withOrigin(grant, async browser => {
  assert.equal(browser.withPagePool, undefined);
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

await withOrigin({...grant, stylesheets: false}, async browser => {
  let expired;
  await browser.withPagePool(async pool => {
    expired = pool;
    await assert.rejects(browser.navigatePages([origin + '/never']), /active/);
    const [first] = await pool.navigatePages([origin + '/begin?pool']);
    assert.equal(first.status, 'ok');
    const {requestURL, version} = await first.page.navigation();
    assert.equal(version, 3);
    await first.page.close();
    for (let groupIndex = 0; groupIndex < 5; groupIndex++) {
      const paths = [0, 1].map(offset => new URL('/index.html?refill=' + (groupIndex * 2 + offset), requestURL));
      const entries = await pool.navigatePages(paths.map(url => url.href.replace('https:', 'http:')));
      for (const [pageIndex, entry] of entries.entries()) {
        assert.equal(entry.status, 'ok');
        assert.equal((await entry.page.navigation()).requestURL, paths[pageIndex].href);
        await entry.page.close();
      }
    }
    const refused = await pool.navigatePages([origin + '/never', 'https://other.invalid/never']);
    assert.deepEqual(refused, [{status: 'refused'}, {status: 'refused'}]);
    await assert.rejects(pool.navigatePages([origin + '/never']), /ended/);
  });
  await assert.rejects(expired.navigatePages([origin + '/never']), /ended/);
  await browser.withPagePool(async pool => {
    const [entry] = await pool.navigatePages([origin + '/index.html?release']);
    await entry.page.close();
  });
  const page = await browser.openURL(origin + '/index.html?after');
  await page.close();
});
await withOrigin({...grant, origin: retiring, stylesheets: false}, async browser => {
  await browser.withPagePool(async pool => {
    const entries = await pool.navigatePages([retiring + '/retire?pool', retiring + '/never']);
    assert.deepEqual(entries.map(entry => entry.status), ['ok', 'skipped']);
    await entries[0].page.close();
    await assert.rejects(pool.navigatePages([retiring + '/never']), /ended/);
  });
});

// A callback exception cannot release an open native pool back to a
// session that might subsequently interpret its outstanding count.
await withOrigin({...grant, stylesheets: false}, async browser => {
  let saved;
  await assert.rejects(browser.withPagePool(async pool => {
    saved = pool;
    const [entry] = await pool.navigatePages([origin + '/index.html?interrupt']);
    await entry.page.close();
    throw new Error('application stopped');
  }), /failed/);
  await assert.rejects(saved.navigatePages([origin + '/never']), /ended/);
  await assert.rejects(browser.openURL(origin + '/never'), /ended/);
});
