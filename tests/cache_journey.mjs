import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, protocol, mode] = process.argv.slice(2);
const grant = {
  backend: 'native', origin, peer, caFile, pageCache: true, stylesheets: true,
  ...(protocol === '3' && {http3Source: peer}),
};
const dashboard = origin + '/dashboard';
const activity = origin + '/activity?range=today';

await withOrigin(grant, async browser => {
  if (mode === 'idle') {
    let saved;
    let first;
    const started = performance.now();
    await assert.rejects(browser.withPagePool(async pool => {
      saved = pool;
      const page = await pool.openURL(dashboard);
      first = (await page.navigation()).requestURL;
      await page.close();
      await new Promise(resolve => setTimeout(resolve, 30500));
      await pool.openURL(origin + '/never');
    }), /transport failed/);
    const elapsed = performance.now() - started;
    assert.equal(first, dashboard);
    assert.ok(elapsed >= 29500 && elapsed < 35000);
    await assert.rejects(saved.openURL(origin + '/never'), /ended/);
    await assert.rejects(browser.openURL(origin + '/never'), /ended/);
    return;
  }
  if (mode !== 'pool') return journey(browser, browser);
  let prior;
  await browser.withPagePool(async pool => {
    prior = pool;
    assert.equal(pool.navigatePages, undefined);
    await assert.rejects(browser.openURL(dashboard), /active/);
    await assert.rejects(browser.withPagePool(() => assert.fail()), /active/);
    await journey(browser, pool);
  });
  await assert.rejects(prior.openURL(dashboard), /ended/);
});

async function journey(browser, scope) {
  const events = browser.networkEvents();
  const durations = [];
  const page = await scope.openURL(dashboard);
  const frames = new Map();
  for (const [url, height] of [[dashboard, 30], [activity, 70]]) {
    const inline = await browser.open(`<!doctype html><style>body{background-color:navy}div{height:${height}px;width:60px;background-color:gold}</style><body><div id="chart"></div>`);
    frames.set(url, await inline.screenshot());
    await inline.close();
  }
  assert.notDeepEqual(frames.get(dashboard), frames.get(activity));

  async function inspect(url, sheets) {
    const visit = await page.navigation();
    const start = (await events.next()).value;
    const response = (await events.next()).value;
    assert.equal(start.kind, 'start');
    assert.equal(start.id, visit.id);
    assert.equal(response.kind, 'response');
    assert.equal(response.id, visit.id);
    assert.equal(response.missed, 0);
    assert.ok(Number.isFinite(response.durationMs) && response.durationMs >= 0);
    durations.push(response.durationMs);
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
  await events.return();
  console.log(JSON.stringify(durations));
}
