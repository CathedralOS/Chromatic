import assert from 'node:assert/strict';
import {once} from 'node:events';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, port, identity, resolverCA, anchorFile, mode] = process.argv.slice(2);
const dnssec = {peer: '127.0.0.1', port: Number(port), identity, caFile: resolverCA, anchorFile};
const grant = {backend: 'native', origin, peer, caFile, dnssec};
assert.match(origin, /^https:\/\/(app|bogus|other)\.signed\.example\.net:\d+$/);
assert.equal(peer, mode === 'ipv6' ? '::1' : '127.0.0.1');

if (mode === 'invalid') {
  for (const invalid of [null, undefined, {}, {...dnssec, extra: true}, {...dnssec, peer: 'localhost'},
    {...dnssec, peer: 'fe80::1%2'}, {...dnssec, port: 65536}, {...dnssec, port: 0}, {...dnssec, port: '853'},
    {...dnssec, identity: 'resolver:853'}, {...dnssec, identity: '127.0.0.1'}, {...dnssec, identity: 'Resolver.test'},
    {...dnssec, caFile: './resolver.pem'}, {...dnssec, anchorFile: '/anchor\0'}]) {
    await assert.rejects(withOrigin({...grant, dnssec: invalid}, assert.fail), /Invalid DNSSEC grant/);
  }
  for (const option of [{webSockets: true}, {http3Source: peer}]) {
    await assert.rejects(withOrigin({...grant, ...option}, assert.fail), /Incompatible DNSSEC grant/);
  }
} else if (mode === 'abort') {
  const controller = new AbortController();
  await withOrigin({...grant, signal: controller.signal}, async browser => {
    const active = assert.rejects(browser.openURL(origin + '/start'), /transport failed/);
    const queued = assert.rejects(browser.openURL(origin + '/late'), /session ended/);
    await once(process.stdin, 'data');
    controller.abort();
    await Promise.all([active, queued]);
  });
} else if (mode === 'ipv6') {
  await withOrigin(grant, async browser => {
    const page = await browser.openURL(origin + '/docs/index');
    assert.equal((await page.navigation()).requestURL, origin + '/docs/index');
    await page.close();
  });
} else if (mode === 'refuse') {
  await withOrigin(grant, async browser => {
    await assert.rejects(browser.openURL(origin + '/start'), /refused/);
  });
} else {
  assert.equal(mode, 'pages');
  await withOrigin({...grant, credentials: 'same-origin'}, async browser => {
    assert.equal(browser.withSocket, undefined);
    const page = await browser.openURL(origin + '/start');
    const original = await page.navigation();
    assert.equal(original.requestURL, origin + '/docs/index');
    assert.equal(original.redirects, 1);
    for (const url of ['https://wrong.invalid/', origin + '/away', origin + '/plain']) {
      await assert.rejects(page.navigateURL(url), /refused/);
      assert.equal(await page.navigation(), original);
    }
    await page.close();
  });
  const styled = withOrigin({...grant, credentials: 'same-origin', stylesheets: true}, async browser => {
    const page = await browser.openURL(origin + '/layout');
    const layout = await page.navigation();
    assert.equal(layout.stylesheets, 2);
    assert.equal(layout.requestURL, origin + '/layout');
    await page.close();
  });
  // Grant values were captured before the asynchronous executable digest.
  dnssec.identity = 'wrong.invalid';
  await styled;
}
