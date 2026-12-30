import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, next, nextPeer] = process.argv.slice(2);
const second = {origin: next, peer: nextPeer};
const grant = {backend: 'native', origin, peer, caFile, http3Source: peer, navigationOrigins: [second]};
for (const change of [
  {http3Source: undefined}, {credentials: 'same-origin'}, {pageCache: true},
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
  for (const path of [second.origin + '/', origin + '/blocked', next + '/cross', next + '/broken']) {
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
