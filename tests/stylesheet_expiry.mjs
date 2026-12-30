import assert from 'node:assert/strict';
import {once} from 'node:events';
import {withOrigin} from '../tools/automation/origin.mjs';

const [mode, origin, asset, caFile, integrity, http3Source] = process.argv.slice(2);
const controller = new AbortController();
const grant = {
  backend: 'native', origin, peer: '127.0.0.1', caFile, http3Source,
  pageCache: true, stylesheets: true, signal: controller.signal,
  stylesheetAsset: {url: asset + '/stale.css', peer: '127.0.0.2', integrity, revalidate: true},
};
await withOrigin(grant, async browser => {
  const page = await browser.openURL(origin + '/start');
  const initial = await page.navigation();
  const pixels = await page.screenshot();
  const events = browser.networkEvents();
  const abort = mode !== 'expiry';
  const pending = assert.rejects(page.navigateURL(origin + '/next'), abort ? /transport failed/ : /refused/);
  const start = (await events.next()).value;
  assert.equal(start.kind, 'start');
  if (abort) {
    // The independent peer confirms a pending OPTIONS or 304 exchange.
    await once(process.stdin, 'data');
    const queued = assert.rejects(browser.openURL(origin + '/never'), /session ended/);
    controller.abort();
    await queued;
  }
  await pending;
  const terminal = (await events.next()).value;
  assert.equal(terminal.kind, abort ? 'abort' : 'failure');
  assert.equal(terminal.id, start.id);
  assert.equal(await page.navigation(), initial);
  assert.deepEqual(await page.screenshot(), pixels);
  if (!abort) {
    // The late reply cannot fill the cache or replace the old document.
    const retry = await page.navigateURL(origin + '/retry');
    assert.equal(retry.stylesheets, 1);
    assert.notDeepEqual(await page.screenshot(), pixels);
    assert.equal((await events.next()).value.kind, 'start');
    assert.equal((await events.next()).value.kind, 'response');
  }
  await events.return();
  await page.close();
});
