import assert from 'node:assert/strict';
import {once} from 'node:events';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, port, identity, resolverCA, anchorFile, mode, transport] = process.argv.slice(2);
const dnssec = {peer: '127.0.0.1', port: Number(port), identity, caFile: resolverCA, anchorFile};
const grant = {backend: 'native', origin, peer, caFile, dnssec};
assert.match(origin, /^https:\/\/(app|bogus|other|short|zero)\.signed\.example\.net:\d+$/);
assert.ok(peer === '::1' || peer === '127.0.0.1');
if (transport === 'quic') grant.http3Source = peer;

if (mode === 'invalid') {
  await assert.rejects(withOrigin({...grant, transfer: {url: origin + '/data', method: 'GET'}}, assert.fail),
    /Incompatible transfer grant/);
  for (const invalid of [null, undefined, {}, {...dnssec, extra: true}, {...dnssec, peer: 'localhost'},
    {...dnssec, peer: 'fe80::1%2'}, {...dnssec, port: 65536}, {...dnssec, port: 0}, {...dnssec, port: '853'},
    {...dnssec, identity: 'resolver:853'}, {...dnssec, identity: '127.0.0.1'}, {...dnssec, identity: 'Resolver.test'},
    {...dnssec, caFile: './resolver.pem'}, {...dnssec, anchorFile: '/anchor\0'}]) {
    await assert.rejects(withOrigin({...grant, dnssec: invalid}, assert.fail), /Invalid DNSSEC grant/);
  }
  await assert.rejects(withOrigin({...grant, webSockets: true}, assert.fail), /Incompatible DNSSEC|Invalid HTTP\/3/);
  await assert.rejects(withOrigin({...grant, http3Source: 'invalid'}, assert.fail), /Invalid HTTP\/3 grant/);
  if (transport === 'quic') {
    await withOrigin({...grant, http3Source: '0.0.0.0'}, async browser => {
      await assert.rejects(browser.openURL(origin + '/start'), /refused/);
    });
  }
} else if (mode === 'cache-styles' || mode === 'cache-styles-expired') {
  const path = origin + '/styles/page';
  await withOrigin({...grant, pageCache: true, stylesheets: true}, async browser => {
    const page = await browser.openURL(path);
    const first = await page.navigation();
    assert.equal(first.cacheStatus, 'network');
    assert.equal(first.stylesheets, 2);
    const pixels = await page.screenshot();
    if (mode === 'cache-styles-expired') {
      await new Promise(resolve => setTimeout(resolve, 2200));
    } else {
      const fresh = await page.navigateURL(path);
      assert.equal(fresh.cacheStatus, 'fresh');
      assert.equal(fresh.stylesheets, 2);
      assert.deepEqual(await page.screenshot(), pixels);
      const validated = await page.reload();
      assert.equal(validated.cacheStatus, 'revalidated');
      assert.equal(validated.stylesheets, 2);
      for (const name of ['ungranted', 'partial']) {
        await assert.rejects(page.navigateURL(origin + '/styles/' + name), /refused/);
        assert.deepEqual(await page.navigation(), validated);
        assert.deepEqual(await page.screenshot(), pixels);
      }
    }
    const restored = await page.navigateURL(path);
    assert.equal(restored.cacheStatus, 'network');
    assert.equal(restored.stylesheets, 2);
    assert.deepEqual(await page.screenshot(), pixels);
    await page.close();
  });
} else if (mode === 'cache' || mode === 'cache-expired' || mode === 'cache-denied') {
  for (const options of [{credentials: 'same-origin'}, {credentials: 'same-origin', stylesheets: true}]) {
    await assert.rejects(withOrigin({...grant, pageCache: true, ...options}, assert.fail), /Invalid page cache grant/);
  }
  await withOrigin({...grant, pageCache: true}, async browser => {
    assert.equal(browser.navigatePages, undefined);
    assert.equal(browser.withPagePool, undefined);
    const item = origin + '/item';
    if (mode === 'cache-denied') {
      await assert.rejects(browser.openURL(item));
      return;
    }
    const page = await browser.openURL(item);
    const initial = await page.navigation();
    assert.equal(initial.cacheStatus, 'network');
    if (mode === 'cache-expired') {
      await new Promise(resolve => setTimeout(resolve, 2200));
      await page.navigateURL(item);
      assert.equal((await page.navigation()).cacheStatus, 'network');
    } else {
      await page.navigateURL(item);
      assert.equal((await page.navigation()).cacheStatus, 'fresh');
      await page.reload();
      assert.equal((await page.navigation()).cacheStatus, 'revalidated');
    }
    assert.equal((await page.navigation()).sha256, initial.sha256);
    await page.close();
  });
} else if (mode === 'quic') {
  assert.equal(transport, 'quic');
  await withOrigin({...grant, credentials: 'same-origin', stylesheets: true}, async browser => {
    assert.equal(browser.withPagePool, undefined);
    const page = await browser.openURL(origin + '/start');
    const document = await page.navigation();
    assert.equal(document.version, 3);
    assert.equal(document.redirects, 1);
    assert.equal(document.stylesheets, 2);
    assert.equal(document.requestURL, origin + '/docs/page.html');
    for (const url of ['https://wrong.invalid/', origin + '/reject/truncated']) {
      await assert.rejects(page.navigateURL(url), /refused/);
      assert.equal(await page.navigation(), document);
    }
    process.stdout.write(await page.screenshot());
    await page.close();
  });
} else if (mode === 'pool') {
  const firstURL = origin + (transport === 'quic' ? '/begin' : '/docs/seed');
  const secondURL = origin + (transport === 'quic' ? '/docs/page.html' : '/docs/index');
  await withOrigin({...grant, credentials: 'same-origin'}, async browser => {
    assert.equal(browser.navigatePages, undefined);
    await browser.withPagePool(async pool => {
      const mixed = await pool.navigatePages([firstURL, 'https://wrong.invalid/never']);
      assert.deepEqual(mixed, [{status: 'refused'}, {status: 'refused'}]);
    });
    await browser.withPagePool(async pool => {
      const [first] = await pool.navigatePages([firstURL]);
      assert.equal(first.status, 'ok');
      await first.page.close();
      const [second] = await pool.navigatePages([secondURL]);
      assert.equal(second.status, 'ok');
      assert.equal((await second.page.navigation()).requestURL, secondURL);
      await second.page.close();
      const rejected = await pool.navigatePages(['https://wrong.invalid/never']);
      assert.deepEqual(rejected, [{status: 'refused'}]);
      await assert.rejects(pool.navigatePages([firstURL]), /ended/);
    });
  });
} else if (mode === 'expired') {
  const seed = origin + (transport === 'quic' ? '/begin' : '/docs/seed');
  await withOrigin(grant, async browser => {
    await browser.withPagePool(async pool => {
      const [entry] = await pool.navigatePages([seed]);
      assert.equal(entry.status, 'ok');
      await entry.page.close();
      await new Promise(resolve => setTimeout(resolve, 2200));
      const late = await pool.navigatePages([origin + '/never', origin + '/late']);
      assert.deepEqual(late, [{status: 'failed'}, {status: 'skipped'}]);
      await assert.rejects(pool.navigatePages([seed]), /ended/);
    });
    // A new call must validate a new answer, even in the same browser.
    await browser.withPagePool(async pool => {
      const [entry] = await pool.navigatePages([seed]);
      assert.equal(entry.status, 'ok');
      await entry.page.close();
    });
  });
} else if (mode === 'denied') {
  await withOrigin(grant, async browser => {
    await browser.withPagePool(async pool => {
      const [entry] = await pool.navigatePages([origin + '/never']);
      assert.equal(entry.status, origin.includes('bogus.') ? 'failed' : 'refused');
    });
  });
} else if (mode === 'abort-cache') {
  const controller = new AbortController();
  await withOrigin({...grant, signal: controller.signal, pageCache: true}, async browser => {
    const item = origin + '/item';
    const page = await browser.openURL(item);
    const previous = await page.navigation();
    assert.equal(previous.cacheStatus, 'network');
    // The DNS relay requires proof of the first page before it can
    // interpret a reset as the client closing a completed exchange.
    process.stdout.write('1');
    const events = browser.networkEvents();
    const hit = assert.rejects(page.navigateURL(item), /transport failed/);
    assert.equal((await events.next()).value.kind, 'start');
    const queued = assert.rejects(browser.openURL(origin + '/never'), /session ended/);
    await once(process.stdin, 'data');
    controller.abort();
    await Promise.all([hit, queued]);
    assert.equal((await events.next()).value.kind, 'abort');
    assert.equal(await page.navigation(), previous);
    await events.return();
    await page.close();
  });
} else if (mode === 'abort-pool') {
  const controller = new AbortController();
  await withOrigin({...grant, signal: controller.signal}, async browser => {
    const active = assert.rejects(browser.withPagePool(async pool => {
      await pool.navigatePages([origin + '/start', origin + '/late']);
    }), /transport failed|session ended/);
    await once(process.stdin, 'data');
    controller.abort();
    await active;
    await assert.rejects(browser.openURL(origin + '/never'), /session ended/);
  });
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
    assert.equal(browser.withPagePool, undefined);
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
