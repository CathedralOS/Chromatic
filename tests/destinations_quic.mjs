import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, next, nextPeer] = process.argv.slice(2);
const second = {origin: next, peer: nextPeer};
const grant = {backend: 'native', origin, peer, caFile, http3Source: peer, navigationOrigins: [second]};
for (const change of [
  {http3Source: undefined}, {credentials: 'same-origin'}, {pageCache: true, stylesheets: true, credentials: 'same-origin'},
  {http3AlternativePort: 443}, {serverEvents: true}, {webSockets: true},
  {dnssec: {peer, port: 853, identity: 'resolver.test', caFile, anchorFile: caFile}},
  {navigationOrigins: [{...second, peer: '::1'}]}, {navigationOrigins: [second, second]},
]) {
  await assert.rejects(withOrigin({...grant, ...change}, assert.fail), /grant/);
}

await withOrigin(grant, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  const page = await browser.openURL(next + '/docs/page');
  assert.equal((await page.navigation()).stylesheets, undefined);
  await page.close();
});

const cacheGrant = {...grant, pageCache: true};
for (const change of [{credentials: 'same-origin'}, {http3AlternativePort: 443}, {serverEvents: true}]) {
  await assert.rejects(withOrigin({...cacheGrant, ...change}, assert.fail), /grant/);
}
await withOrigin(cacheGrant, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  const primary = origin + '/paired/item?q=1';
  const secondary = next + '/paired/item?q=1';
  const page = await browser.openURL(primary);
  const first = await page.navigation();
  assert.equal(first.cacheStatus, 'network');
  assert.equal((await page.navigateURL(primary)).cacheStatus, 'fresh');
  assert.equal((await page.reload()).cacheStatus, 'revalidated');
  const moved = await page.navigateURL(origin + '/paired/to-b');
  assert.equal(moved.requestURL, secondary);
  assert.equal(moved.cacheStatus, 'network');
  assert.equal(moved.redirects, 1);
  assert.notEqual(moved.sha256, first.sha256);
  assert.equal((await page.navigateURL(secondary)).cacheStatus, 'fresh');
  assert.equal((await page.reload()).cacheStatus, 'revalidated');
  const back = await page.navigateURL(next + '/paired/to-a');
  assert.equal(back.requestURL, primary);
  assert.equal(back.cacheStatus, 'network');
  assert.equal(back.sha256, first.sha256);
  await assert.rejects(page.navigateURL(origin + '/paired/denied'), /refused/);
  assert.equal((await page.navigateURL(primary)).cacheStatus, 'fresh');
  await assert.rejects(page.navigateURL(next + '/paired/broken'), /refused/);
  assert.equal((await page.navigateURL(primary)).cacheStatus, 'network');
  assert.equal((await page.back()).cacheStatus, 'fresh');
  await page.close();
});

await withOrigin({...grant, stylesheets: true}, async browser => {
  second.origin = 'https://unlisted.invalid';
  const page = await browser.openURL(origin + '/home');
  const [link] = (await page.links()).nodes;
  const visit = await page.follow(link.handle);
  const landing = next + '/docs/page';
  assert.equal(visit.version, 3);
  assert.equal(visit.requestURL, landing);
  assert.equal(visit.stylesheets, 1);
  assert.equal(visit.redirects, 2);
  const image = await page.screenshot();
  for (const path of [second.origin + '/', origin + '/blocked', next + '/cross', next + '/inactive', next + '/conflict', next + '/broken']) {
    await assert.rejects(page.navigateURL(path), /refused/);
    assert.deepEqual(await page.history(), {index: 1, urls: [origin + '/home', landing]});
    assert.deepEqual(await page.screenshot(), image);
  }
  assert.equal((await page.back()).requestURL, origin + '/home');
  assert.equal((await page.forward()).requestURL, landing);
  const end = await page.navigateURL(next + '/return');
  assert.equal(end.requestURL, origin + '/home');
  assert.equal(end.redirects, 1);
  await page.close();
  process.stdout.write(image);
});
