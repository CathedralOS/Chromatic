import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, http3Source] = process.argv.slice(2);
const grant = {backend: 'native', origin, peer, caFile, http3Source, pageCache: true, stylesheets: true};
for (const extension of [{credentials: 'include'}, {navigationOrigins: [{origin, peer}]},
  {http3AlternativePort: 8443}, {serverEvents: true}]) {
  await assert.rejects(withOrigin({...grant, ...extension}, () => assert.fail()), /grant/);
}
await withOrigin(grant, async browser => {
  assert.equal(typeof browser.withPagePool, 'function');
  assert.equal(browser.navigatePages, undefined);
  const events = browser.networkEvents();
  const path = origin + '/styles/page';
  const page = await browser.openURL(path);
  const elapsed = {};

  async function check(cacheStatus) {
    const info = await page.navigation();
    assert.equal(info.cacheStatus, cacheStatus);
    assert.equal(info.requestURL, path);
    assert.equal(info.stylesheets, 2);
    assert.equal((await events.next()).value.kind, 'start');
    const response = (await events.next()).value;
    assert.equal(response.kind, 'response');
    assert.equal(response.id, info.id);
    assert.equal(response.cacheStatus, cacheStatus);
    assert.ok(Number.isFinite(response.durationMs));
    elapsed[cacheStatus] = response.durationMs;
    return info;
  }

  const first = await check('network');
  const inline = await browser.open('<!doctype html><style>body{background-color:navy}div{height:20px;background-color:blue}</style><body><div></div>');
  const expected = await inline.screenshot();
  await inline.close();
  assert.deepEqual(await page.screenshot(), expected);
  await page.navigateURL(path);
  assert.equal((await check('fresh')).sha256, first.sha256);
  assert.deepEqual(await page.screenshot(), expected);
  await page.reload();
  const current = await check('revalidated');
  assert.equal(current.sha256, first.sha256);
  assert.deepEqual(await page.screenshot(), expected);
  for (const refused of ['/styles/tampered', '/styles/ungranted', '/styles/redirect',
    '/styles/damaged', '/styles/damaged']) {
    await assert.rejects(page.navigateURL(origin + refused), /refused/);
    assert.deepEqual(await page.navigation(), current);
    assert.deepEqual(await page.screenshot(), expected);
    assert.equal((await events.next()).value.kind, 'start');
    assert.equal((await events.next()).value.kind, 'failure');
  }
  console.log(JSON.stringify(elapsed));
  await events.return();
  await page.close();
});
