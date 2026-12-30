import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, next] = process.argv.slice(2);
const second = {origin: next, peer: '::1'};
const grant = {backend: 'native', origin, peer, caFile, pageCache: true, navigationOrigins: [second]};
for (const change of [{pageCache: false}, {credentials: 'same-origin'}, {stylesheets: true},
                      {http3Source: peer}, {webSockets: true}, ...[
                        [], [second, second], [{origin, peer}], [{...second, peer: 'localhost'}],
                        [{...second, origin: next + '/'}], [{...second, path: '/only'}], [null],
                        Array.from({length: 8}, (_, siteIndex) => ({origin: 'https://site' + siteIndex + '.invalid', peer})),
                      ].map(navigationOrigins => ({navigationOrigins}))]) {
  await assert.rejects(withOrigin({...grant, ...change}, () => assert.fail()), /grant/);
}

await withOrigin(grant, async browser => {
  // The worker and decoder must use the same immutable grant snapshot.
  second.origin = 'https://unlisted.invalid';
  const page = await browser.openURL(origin + '/home');
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  const landing = next + '/docs/index';
  const visit = await page.navigateURL(origin + '/depart');
  assert.equal(visit.requestURL, landing);
  assert.equal(visit.redirects, 2);
  assert.equal(visit.cacheStatus, 'network');
  const [form, away] = (await page.links()).nodes;
  await assert.rejects(page.follow(away.handle), /refused/);
  await assert.rejects(page.navigateURL(second.origin + '/'), /refused/);
  assert.deepEqual(await page.history(), {index: 1, urls: [origin + '/home', landing]});
  assert.equal((await page.follow(form.handle)).requestURL, next + '/docs/form?x=1');
  assert.equal((await page.back()).cacheStatus, 'fresh');
  assert.equal((await page.back()).requestURL, origin + '/home');
  const forward = await page.forward();
  assert.equal(forward.requestURL, landing);
  assert.equal(forward.cacheStatus, 'network');
  assert.equal(forward.redirects, 0);
  assert.equal((await page.reload()).cacheStatus, 'network');
  await assert.rejects(page.navigateURL(origin + '/away'), /refused/);
  assert.equal((await page.navigation()).requestURL, landing);
  await page.close();
});
