import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile] = process.argv.slice(2);
assert.match(origin, /^https:\/\/fixture\.test:\d+$/);
assert.ok(['127.0.0.1', '::1'].includes(peer));
const grant = {backend: 'native', origin, peer, caFile, http3Source: peer,
  credentials: 'same-origin', stylesheets: true};
for (const bad of [{http3Source: 'host.invalid'}, {http3Source: peer === '::1' ? '127.0.0.1' : '::1'},
  {webSockets: true}]) {
  await assert.rejects(withOrigin({...grant, ...bad}, () => assert.fail()), /Invalid HTTP\/3 grant/);
}
await withOrigin({...grant, caFile: '/etc/ssl/certs/ca-certificates.crt'}, async browser => {
  await assert.rejects(browser.openURL(origin + '/index.html'), /refused/);
});
await withOrigin({...grant, stylesheets: false}, async browser => {
  const indexURL = origin + '/index.html';
  for (const invalid of [[], Array(9).fill(indexURL), [indexURL, null], [indexURL, '']]) {
    await assert.rejects(browser.navigatePages(invalid), /navigation URL/);
  }
  const refused = await browser.navigatePages([indexURL, 'https://other.test/never']);
  assert.deepEqual(refused, [{status: 'refused'}, {status: 'refused'}]);
  const events = browser.networkEvents();
  const urls = [indexURL + '#fragment', origin + '/wrong.css', origin + '/invalid.html', indexURL + '?last'];
  const pending = browser.navigatePages(urls);
  urls[0] = 'https://other.test/changed';
  const after = browser.openURL(indexURL);
  const entries = await pending;
  const page = await after;
  assert.deepEqual(entries.map(entry => entry.status), ['ok', 'invalid', 'invalid', 'ok']);
  assert.deepEqual((await entries[0].page.history()).urls, [indexURL]);
  assert.equal((await entries[3].page.navigation()).requestURL, indexURL + '?last');
  assert.deepEqual(await entries[0].page.screenshot(), await page.screenshot());
  for (const [kind, id] of [['start', 3], ['start', 4], ['start', 5], ['start', 6],
    ['response', 3], ['failure', 4], ['failure', 5], ['response', 6], ['start', 7], ['response', 7]]) {
    const event = (await events.next()).value;
    assert.equal(event.kind, kind);
    assert.equal(event.id, id);
  }
  await events.return();
  await entries[0].page.close();
  await entries[3].page.close();
  await page.close();
  const stopped = await browser.navigatePages([indexURL, origin + '/oversize.html', indexURL + '?never']);
  assert.deepEqual(stopped.map(entry => entry.status), ['ok', 'failed', 'skipped']);
  await stopped[0].page.close();
  const plain = await browser.openURL(origin + '/index.html');
  assert.equal((await plain.navigation()).version, 3);
  assert.equal((await plain.navigation()).stylesheets, undefined);
});
await withOrigin(grant, async browser => {
  assert.equal(browser.navigatePages, undefined);
  const page = await browser.openURL(origin + '/docs/page.html#start');
  const before = await page.navigation();
  assert.equal(before.version, 3);
  assert.equal(before.stylesheets, 2);
  assert.equal(before.requestURL, origin + '/docs/page.html');
  const image = await page.screenshot();
  for (const path of ['https://other.test/', origin + '/away.html', origin + '/bad.html']) {
    await assert.rejects(page.navigateURL(path), /refused/);
    assert.equal(await page.navigation(), before);
    assert.deepEqual(await page.screenshot(), image);
  }
  await page.navigateURL(origin + '/index.html');
  assert.equal((await page.navigation()).stylesheets, 0);
  assert.equal((await page.navigation()).version, 3);
  await page.navigateURL(origin + '/eight.html');
  assert.equal((await page.navigation()).stylesheets, 8);
  assert.deepEqual(await page.screenshot(), image);
  process.stdout.write(image);
});
