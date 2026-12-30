import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, http3Source] = process.argv.slice(2);
const grant = {backend: 'native', origin, peer, caFile, credentials: 'same-origin', pageCache: true, http3Source};
for (const change of [{pageCache: 1}, {stylesheets: 1}, {serverEvents: true},
                      {stylesheets: true, navigationOrigins: [{origin, peer}]}, {webSockets: true},
                      {http3AlternativePort: 443}, {profileEventSource: origin + '/events'}]) {
  await assert.rejects(withOrigin({...grant, ...change}, () => assert.fail()), /grant/);
}

const item = origin + '/item';
await withOrigin(grant, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  const events = browser.networkEvents();
  const page = await browser.openURL(item);
  async function check(expected) {
    const info = await page.navigation();
    assert.equal(info.cacheStatus, expected);
    assert.equal(info.version, http3Source ? 3 : 1);
    assert.equal((await events.next()).value.kind, 'start');
    const response = (await events.next()).value;
    assert.equal(response.kind, 'response');
    assert.equal(response.id, info.id);
    assert.equal(response.cacheStatus, expected);
    return info.sha256;
  }
  const visitor = await check('network');
  await page.navigateURL(item);
  assert.equal(await check('fresh'), visitor);
  await page.reload();
  assert.equal(await check('revalidated'), visitor);
  await page.navigateURL(item + '?q=1');
  await check('network');
  await page.back();
  await check('fresh');
  await page.forward();
  await check('revalidated');
  for (const path of ['/star', '/star', '/sensitive', '/sensitive']) {
    await page.navigateURL(origin + path);
    await check('network');
  }
  await page.navigateURL(origin + '/change');
  await check('network');
  const before = await page.navigation();
  await assert.rejects(page.reload(), /refused/);
  assert.deepEqual(await page.navigation(), before);
  assert.equal((await events.next()).value.kind, 'start');
  assert.equal((await events.next()).value.kind, 'failure');
  await page.reload();
  await check('network');
  const replace = origin + '/replace';
  await page.navigateURL(replace);
  const original = await check('network');
  await page.navigateURL(replace);
  const replacement = await check('network');
  assert.notEqual(replacement, original);
  await page.navigateURL(replace);
  assert.equal(await check('fresh'), replacement);
  for (const path of ['/private', '/private', '/sign-in']) {
    await page.navigateURL(origin + path);
    await check('network');
  }
  await page.navigateURL(item);
  const member = await check('network');
  assert.notEqual(member, visitor);
  await page.navigateURL(item);
  assert.equal(await check('network'), member);
  await events.return();
  await page.close();
});

await withOrigin(grant, async browser => {
  const page = await browser.openURL(item);
  assert.equal((await page.navigation()).cacheStatus, 'network');
  await page.close();
});
