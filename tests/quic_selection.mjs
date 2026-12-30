import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, mode] = process.argv.slice(2);
const controller = new AbortController();
const grant = {backend: 'native', origin, peer, caFile, credentials: 'omit',
  http3Source: peer, http3Fallback: 'tcp', signal: controller.signal};
if (mode === 'strict') delete grant.http3Fallback;

await withOrigin(grant, async browser => {
  if (mode !== 'strict') {
    assert.equal(browser.withPagePool, undefined);
    assert.equal(browser.navigatePages, undefined);
  }
  if (mode === 'abort') {
    const pending = browser.openURL(origin + '/start');
    const queued = browser.openURL(origin + '/never');
    const stopped = Promise.all([pending, queued].map(operation => assert.rejects(operation)));
    process.stdin.once('data', () => {
      controller.abort();
      process.stdin.destroy();
    });
    await stopped;
    return;
  }
  if (!['silent', 'quic'].includes(mode)) {
    await assert.rejects(browser.openURL(origin + '/start'), /refused or failed/);
    return;
  }
  const version = mode === 'silent' ? 1 : 3;
  const page = await browser.openURL(origin + '/start');
  const navigation = await page.navigation();
  assert.equal(navigation.version, version);
  assert.equal(navigation.redirects, 1);
  assert.equal(navigation.requestURL, origin + '/document');
  const image = await page.screenshot();
  assert.deepEqual(image.subarray(0, 8), Buffer.from('89504e470d0a1a0a', 'hex'));
  const next = await page.navigateURL(origin + '/again');
  assert.equal(next.version, version);
  assert.equal(next.redirects, 0);
  assert.deepEqual(await page.screenshot(), image);
  await page.close();
});
