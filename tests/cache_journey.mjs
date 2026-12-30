import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, protocol] = process.argv.slice(2);
const grant = {
  backend: 'native', origin, peer, caFile, pageCache: true, stylesheets: true,
  ...(protocol === '3' && {http3Source: peer}),
};
const dashboard = origin + '/dashboard';
const activity = origin + '/activity?range=today';

await withOrigin(grant, async browser => {
  const page = await browser.openURL(dashboard);
  const frames = new Map();
  for (const [url, height] of [[dashboard, 30], [activity, 70]]) {
    const inline = await browser.open(`<!doctype html><style>body{background-color:navy}div{height:${height}px;width:60px;background-color:gold}</style><body><div id="chart"></div>`);
    frames.set(url, await inline.screenshot());
    await inline.close();
  }
  assert.notDeepEqual(frames.get(dashboard), frames.get(activity));

  async function inspect(url, sheets) {
    const visit = await page.navigation();
    assert.equal(visit.requestURL, url);
    assert.equal(visit.version, Number(protocol));
    assert.equal(visit.stylesheets, sheets);
    assert.equal(visit.cacheStatus, 'network'); // HTML is never stored.
    assert.deepEqual(await page.screenshot(), frames.get(url));
  }
  await inspect(dashboard, 4);
  await page.navigateURL(activity);
  await inspect(activity, 5);
  await page.back();
  await inspect(dashboard, 4);
  await page.forward();
  await inspect(activity, 5);
  await page.reload();
  await inspect(activity, 5);
  assert.deepEqual(await page.history(), {index: 1, urls: [dashboard, activity]});
  await page.close();
});
