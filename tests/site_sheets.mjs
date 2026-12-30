import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, other, otherPeer, protocol] = process.argv.slice(2);
const grant = {
  backend: 'native', origin, peer, caFile, pageCache: true, stylesheets: true,
  navigationOrigins: [{origin: other, peer: otherPeer}],
  ...(protocol === '3' && {http3Source: peer}),
};
for (const denied of [{credentials: 'same-origin'}, {serverEvents: true}, {webSockets: true},
  {stylesheetAsset: {url: other + '/theme.css', peer: otherPeer, integrity: 'sha256-' + Buffer.alloc(32).toString('base64')}}]) {
  await assert.rejects(withOrigin({...grant, ...denied}, assert.fail), /grant/);
}

await withOrigin(grant, async browser => {
  const primary = origin + '/docs/page';
  const secondary = other + '/docs/page';
  const page = await browser.openURL(primary);
  const expected = new Map();
  for (const [url, color] of [[primary, 'blue'], [secondary, 'gold']]) {
    const inline = await browser.open(`<!doctype html><style>div{height:25px;background-color:${color}}</style><body><div></div>`);
    expected.set(url, await inline.screenshot());
    await inline.close();
  }
  async function check(url, cacheStatus, redirects = 0) {
    const visit = await page.navigation();
    assert.equal(visit.requestURL, url);
    assert.equal(visit.version, Number(protocol));
    assert.equal(visit.redirects, redirects);
    assert.equal(visit.cacheStatus, cacheStatus);
    assert.equal(visit.stylesheets, 1);
    assert.deepEqual(await page.screenshot(), expected.get(url));
  }
  await check(primary, 'network');
  await page.navigateURL(primary);
  await check(primary, 'fresh');
  await page.reload();
  await check(primary, 'revalidated');
  await page.navigateURL(origin + '/move');
  await check(secondary, 'network', 1);
  await page.reload();
  await check(secondary, 'revalidated');
  const prior = await page.history();
  for (const path of ['/cross', '/wrong-type', '/bad-child']) {
    await assert.rejects(page.navigateURL(other + path), /refused/);
    assert.deepEqual(await page.history(), prior);
    await check(secondary, 'revalidated');
  }
  await page.back();
  await check(primary, 'network');
  await page.forward();
  await check(secondary, 'network');
  await page.close();
});
