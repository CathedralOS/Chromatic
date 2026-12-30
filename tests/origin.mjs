import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, mode] = process.argv.slice(2);
const grant = {backend: 'native', origin, peer, caFile};
assert.match(origin, /^https:\/\/browser\.invalid:\d+$/);
assert.ok(['127.0.0.1', '::1'].includes(peer));
const styledTunnel = mode === 'styled-tunnel' || mode === 'anonymous-tunnel';
if (styledTunnel || mode === 'tunnel' || mode === 'ordered-proxy' || mode === 'denied-proxy') {
  delete grant.peer;
  grant.connectProxy = process.argv[6];
  grant.credentials = mode === 'anonymous-tunnel' ? 'omit' : 'same-origin';
  if (styledTunnel) grant.stylesheets = true;
  for (const change of [{peer}, {webSockets: true}, {serverEvents: true}, {stylesheets: 1}, {http3Source: peer},
    {connectProxy: 'http://127.1:1'}, {connectProxy: 'http://localhost:1'}, {connectProxy: 'http://127.0.0.1/path'},
    {connectProxy: 'https://127.0.0.1'}, {connectProxy: 'http://user@127.0.0.1'}]) {
    await assert.rejects(withOrigin({...grant, ...change}, () => assert.fail()), /grant/);
  }
}
if (mode === 'styled' || mode === 'styled-h2') grant.stylesheets = true;
if (mode === 'shared' || mode === 'anonymous' || mode === 'cancel-shared') {
  grant.profileSocket = 'wss://' + origin.slice(8) + '/chat?id=1';
  if (mode === 'shared') grant.credentials = 'same-origin';
}
if (mode === 'protocol') {
  await assert.rejects(withOrigin({...grant, webSocketProtocol: 'chat.v2'}, assert.fail), /protocol grant/);
  grant.webSockets = true;
  for (const webSocketProtocol of ['', 1, 'chat.v2\n', 'v1,v2', 'x y', 'x/y', 'á', 'x'.repeat(129)]) {
    await assert.rejects(withOrigin({...grant, webSocketProtocol}, assert.fail), /protocol grant/);
  }
  grant.webSocketProtocol = 'chat.v2';
}
if (mode === 'compressed' || mode === 'compressed-protocol') {
  await assert.rejects(withOrigin({...grant, webSocketDeflate: true}, assert.fail), /compression grant/);
  grant.webSockets = true;
  grant.webSocketDeflate = true;
  if (mode === 'compressed-protocol') grant.webSocketProtocol = 'chat.v2';
  for (const invalid of [{credentials: 'same-origin'}, {webSocketDeflate: 1}, {profileSocket: origin}]) {
    await assert.rejects(withOrigin({...grant, ...invalid}, assert.fail), /compression grant/);
  }
}
if (mode === 'socket') grant.webSockets = true;
if (mode === 'socket' || mode === 'pool' || mode === 'pages' || mode === 'ordered' || mode === 'styled') grant.credentials = 'same-origin';

if (mode === 'cancel-styles') Object.assign(grant, {stylesheets: true, pageCache: true});
const controller = new AbortController();
grant.signal = controller.signal;
let old;
await withOrigin(grant, async browser => {
  old = browser;
  assert.equal(browser.openFixture, undefined);
  const offline = await browser.open('');
  assert.equal(offline.navigateURL, undefined);
  await offline.close();
  if (grant.connectProxy || (grant.stylesheets && !grant.pageCache) || grant.profileSocket) assert.equal(browser.withPagePool, undefined);
  if (mode === 'pool' || mode === 'pool-h2') {
    const seed = origin + '/docs/seed';
    let expired;
    await assert.rejects(browser.withPagePool(1), /callback/);
    assert.equal(await browser.withPagePool(() => 42), 42);
    const version = await browser.withPagePool(async pool => {
      expired = pool;
      await assert.rejects(pool.navigatePages([]), /navigation URL/);
      await assert.rejects(browser.withPagePool(() => assert.fail()), /active/);
      await assert.rejects(browser.navigatePages([seed]), /active/);
      const pending = pool.navigatePages([seed]);
      await assert.rejects(pool.navigatePages([seed]), /active/);
      const [first] = await pending;
      assert.equal(first.status, 'ok');
      const navigation = await first.page.navigation();
      const second = navigation.requestURL.replace(/seed$/, 'second');
      await first.page.close();
      const entries = await pool.navigatePages([second, origin + '/docs/last']);
      assert.deepEqual(entries.map(entry => entry.status), ['ok', 'ok']);
      for (const {page} of entries) {
        assert.equal((await page.navigation()).version, navigation.version);
        await page.close();
      }
      if (mode === 'pool') {
        const refused = await pool.navigatePages([seed, 'https://other.invalid/never']);
        assert.deepEqual(refused, [{status: 'refused'}, {status: 'refused'}]);
        await assert.rejects(pool.navigatePages([seed]), /ended/);
      }
      return navigation.version;
    });
    assert.equal(version, mode === 'pool' ? 1 : 2);
    await assert.rejects(expired.navigatePages([seed]), /ended/);
    if (mode === 'pool') {
      await browser.withPagePool(async pool => {
        const [last] = await pool.navigatePages([origin + '/docs/again']);
        await last.page.close();
      });
      const [entry] = await browser.navigatePages([origin + '/docs/after']);
      await entry.page.close();
    }
    return;
  }
  if (mode === 'ordered-h2') {
    const urls = Array.from({length: 8}, (_, pageIndex) => origin + '/docs/h2-' + pageIndex);
    const entries = await browser.navigatePages(urls);
    assert.deepEqual(entries.map(entry => entry.status), Array(8).fill('ok'));
    for (const [pageIndex, entry] of entries.entries()) {
      const navigation = await entry.page.navigation();
      assert.equal(navigation.requestURL, urls[pageIndex]);
      assert.equal(navigation.version, 2);
      await entry.page.close();
    }
    return;
  }
  if (mode === 'ordered' || mode === 'ordered-proxy') {
    const seed = origin + '/docs/seed';
    await assert.rejects(browser.navigatePages(Array(9).fill(seed)), /navigation URL/);
    const denied = await browser.navigatePages([seed, 'https://other.invalid/never']);
    assert.deepEqual(denied, [{status: 'refused'}, {status: 'refused'}]);
    const urls = [seed, ...Array.from({length: 7}, (_, pageIndex) => origin + '/docs/page' + pageIndex)];
    const entries = await browser.navigatePages(urls);
    assert.deepEqual(entries.map(entry => entry.status), Array(8).fill('ok'));
    for (const [pageIndex, entry] of entries.entries()) {
      const navigation = await entry.page.navigation();
      assert.equal(navigation.requestURL, urls[pageIndex]);
      assert.equal(navigation.version, 1);
      await entry.page.close();
    }
    const stopped = await browser.navigatePages([origin + '/docs/second', origin + '/start', origin + '/never']);
    assert.deepEqual(stopped.map(entry => entry.status), ['ok', 'invalid', 'skipped']);
    await stopped[0].page.close();
    return;
  }
  if (mode === 'denied-proxy') {
    await assert.rejects(browser.openURL(origin + '/start'));
    return;
  }
  if (grant.profileSocket) {
    assert.equal(browser.navigatePages, undefined);
    assert.equal(browser.withSocket, undefined);
    await assert.rejects(browser.withProfileSocket(() => assert.fail()), /Visit a page/);
    const page = await browser.openURL(origin + '/seed');
    if (mode === 'cancel-shared') {
      await assert.rejects(browser.withProfileSocket(async socket => {
        const pending = socket.receive();
        controller.abort();
        await pending;
      }), /failed|stopped/);
      await assert.rejects(browser.openURL(origin + '/blocked'), /ended/);
      await page.close();
      return;
    }
    for (const message of ['Hello', Buffer.from([0, 255])]) {
      const result = await browser.withProfileSocket(async socket => {
        await assert.rejects(browser.openURL(origin + '/blocked'), /active/);
        await assert.rejects(browser.withProfileSocket(() => assert.fail()), /active/);
        await socket.send(message);
        assert.deepEqual(await socket.receive(), message);
        return 'finished';
      });
      assert.equal(result, 'finished');
      await page.navigateURL(origin + '/check');
    }
    await page.close();
    return;
  }
  assert.equal(browser.withProfileSocket, undefined);
  if (mode === 'protocol') {
    const target = origin.replace('https:', 'wss:');
    let unexpected = 0;
    for (const path of ['/missing', '/changed', '/duplicate']) {
      await assert.rejects(browser.withSocket(target + path, () => unexpected++), /WebSocket/);
    }
    assert.equal(unexpected, 0);
    await browser.withSocket(target + '/ok', async socket => {
      assert.equal(socket.protocol, 'chat.v2');
      await socket.send('hello Ω');
      assert.equal(await socket.receive(), 'hello Ω');
    });
    return;
  }
  if (grant.webSocketDeflate) {
    const target = origin.replace('https:', 'wss:');
    let opened = 0;
    for (const path of ['/declined', '/context']) {
      await assert.rejects(browser.withSocket(target + path, () => opened++), /WebSocket/);
    }
    assert.equal(opened, 0);
    await browser.withSocket(target + '/compressed', async socket => {
      assert.equal(socket.deflate, true);
      assert.equal(socket.protocol, grant.webSocketProtocol || '');
      const message = 'hello Ω'.repeat(2048);
      await socket.send(message);
      assert.equal(await socket.receive(), message);
      const binary = Buffer.alloc(8192, 241);
      await socket.send(binary);
      assert.deepEqual(Buffer.from(await socket.receive()), binary);
    });
    await assert.rejects(browser.withSocket(target + '/large', async socket => {
      opened++;
      await socket.receive();
      assert.fail('oversized message reached caller');
    }), /WebSocket/);
    assert.equal(opened, 1);
    return;
  }
  if (mode === 'socket') {
    const target = origin.replace('https:', 'wss:');
    const page = await browser.openURL(origin + '/doc');
    for (const path of ['ws://other.invalid/chat', 'wss://other.invalid/chat', target + '/#no']) {
      await assert.rejects(browser.withSocket(path, () => {}), /Invalid/);
    }
    let closed;
    const result = await browser.withSocket(target + '/chat?cursor=1', async chat => {
      assert.equal(chat.protocol, '');
      assert.equal(chat.deflate, false);
      closed = chat;
      assert.equal(await chat.receive(), 'hello 🌍');
      const first = chat.receive();
      await assert.rejects(chat.receive(), /pending/);
      await assert.rejects(chat.send(Buffer.alloc(16385)), /16 KiB/);
      await assert.rejects(chat.send('\ud800'), /text or bytes/);
      const written = chat.send('café');
      await assert.rejects(chat.send('interleaved'), /pending/);
      await written;
      assert.equal(await first, 'café');
      await page.reload();
      for (const message of [Buffer.from([0, 255, 1]), Buffer.alloc(16384, 120), '']) {
        await chat.send(message);
        assert.deepEqual(await chat.receive(), message);
      }
      return 42;
    });
    assert.equal(result, 42);
    await assert.rejects(closed.send('late'), /ended/);
    const started = Promise.withResolvers();
    const release = Promise.withResolvers();
    let live = 0;
    const sessions = Array.from({length: 4}, () => browser.withSocket(target + '/concurrent', async socket => {
      assert.equal(await socket.receive(), 'ready');
      if (++live === 4) started.resolve();
      await release.promise;
    }));
    const settled = Promise.all(sessions);
    await Promise.race([started.promise, settled]);
    await assert.rejects(browser.withSocket(target + '/fifth', () => {}), /connection limit/);
    release.resolve();
    await settled;
    await assert.rejects(browser.withSocket(target + '/idle', async chat => {
      assert.equal(await chat.receive(), 'ready');
      const pending = assert.rejects(chat.receive(), /stopped/);
      controller.abort();
      await pending;
    }), /stopped/);
    assert.equal((await page.snapshot()).nodes[0].name, 'Done');
    await page.close();
    return;
  }
  assert.equal(browser.withSocket, undefined);
  if (mode === 'plain') {
    const page = await browser.openURL(origin + '/layout');
    assert.equal((await page.navigation()).stylesheets, undefined);
    await page.close();
    return;
  }
  if (mode === 'cancel' || mode === 'cancel-styles') {
    const initial = origin + (grant.stylesheets ? '/bare' : '/form');
    const target = origin + (grant.stylesheets ? '/waiting-style' : '/waiting');
    const page = await browser.openURL(initial);
    const events = browser.networkEvents();
    const pending = assert.rejects(page.navigateURL(target), /transport failed/);
    await new Promise(resolve => process.stdin.once('data', resolve));
    const queued = assert.rejects(browser.openURL(origin + '/late'), /session ended/);
    controller.abort();
    await Promise.all([pending, queued]);
    assert.equal((await events.next()).value.kind, 'start');
    assert.equal((await events.next()).value.kind, 'abort');
    assert.equal((await page.navigation()).requestURL, initial);
    if (!grant.stylesheets) assert.equal((await page.snapshot()).nodes[0].name, 'Done');
    await page.close();
    return;
  }
  if (grant.stylesheets) {
    const page = await browser.openURL(origin + (mode === 'styled' ? '/sheet-start' : '/layout'));
    const before = await page.navigation();
    assert.equal(before.stylesheets, 2);
    assert.equal(before.redirects, mode === 'styled' ? 1 : 0);
    const inline = await browser.open('<!doctype html><style>body{background-color:navy}div{height:40px;background-color:gold}</style>' +
      '<style>div{background-color:lime}</style><style>div{height:20px;background-color:blue}</style><body><div></div>');
    const expected = await inline.screenshot();
    assert.ok(expected.length > 0);
    assert.deepEqual(await page.screenshot(), expected);
    assert.deepEqual(await page.screenshot(), expected);
    if (styledTunnel) {
      for (const path of ['/cross', '/tampered']) {
        await assert.rejects(page.navigateURL(origin + path), /refused/);
        assert.equal(await page.navigation(), before);
      }
    }
    if (mode === 'styled') for (const path of [
      '/cross', '/tampered', '/css-type', '/css-limit', '/sheet-away', '/many',
      '/legacy', '/repeat', '/duplicate', '/css-label', '/mixed', '/preload',
      '/conflict', '/retype', '/twice', '/unsupported', '/combination', '/query-list', '/inactive-url', '/print-peer',
    ]) {
      await assert.rejects(page.navigateURL(origin + path), /refused/);
      assert.equal(await page.navigation(), before);
    }
    assert.deepEqual(await page.screenshot(), expected);
    if (mode === 'styled') {
      const selected = await page.navigateURL(origin + '/screen');
      assert.equal(selected.stylesheets, 2);
      assert.deepEqual(await page.screenshot(), expected);
      await page.navigateURL(origin + '/bare');
      assert.equal((await page.navigation()).stylesheets, 0);
    }
    await page.replaceContent('<!doctype html><body><div></div>');
    assert.notDeepEqual(await page.screenshot(), expected);
    await page.close();
    await inline.close();
    return;
  }
  if (mode === 'history') {
    const events = browser.networkEvents();
    const page = await browser.openURL(origin + '/start');
    const initial = await page.navigation();
    assert.deepEqual((await events.next()).value, {kind: 'start', id: initial.id, missed: 0});
    const response = (await events.next()).value;
    assert.equal(response.kind, 'response');
    assert.equal(response.redirects, 1);
    assert.equal(response.id, initial.id);
    assert.ok(response.durationMs >= 0 && response.bytes > 0);
    assert.equal(JSON.stringify(response).includes(origin), false);
    await assert.rejects(page.back(), /history/);
    await page.navigateURL(origin + '/form');
    const [back, forward, fresh] = await Promise.all([page.back(), page.forward(), page.reload()]);
    assert.equal(back.requestURL, initial.requestURL);
    assert.equal(forward.requestURL, fresh.requestURL);
    assert.notEqual(forward.id, fresh.id);
    await page.back();
    await assert.rejects(page.navigateURL(origin + '/plain'));
    assert.deepEqual(await page.history(), {index: 0, urls: [initial.requestURL, origin + '/form']});
    await page.navigateURL(origin + '/next');
    assert.deepEqual(await page.history(), {index: 1, urls: [initial.requestURL, origin + '/next']});
    await assert.rejects(page.forward(), /history/);
    const rest = [];
    for (let i = 0; i < 14; i++) rest.push((await events.next()).value);
    assert.equal(rest.filter(e => e.kind === 'failure').length, 1);
    assert.equal(rest.filter(e => e.kind === 'response').length, 6);
    await events.return();
    await page.replaceContent('');
    await assert.rejects(page.reload(), /history/);
    await page.close();
    return;
  }
  if (mode === 'h2') {
    const http = origin.replace('https:', 'http:');
    await assert.rejects(browser.openURL(http + '/before'));
    const page = await browser.openURL(origin + '/secure');
    assert.equal((await page.navigation()).version, 2);
    const next = await page.navigateURL(http + '/café?q=雪#fragment');
    assert.equal(next.requestURL, origin + '/caf%C3%A9?q=%E9%9B%AA');
    assert.equal(next.version, 2);
    await page.close();
    return;
  }
  if (mode === 'limits') {
    await assert.rejects(browser.openURL(origin + '/loop'), /refused/);
    await assert.rejects(browser.openURL(origin + '/' + 'a'.repeat(4363)), /Invalid/);
    await assert.rejects(browser.openURL('file:///etc/hosts'), /refused/);
    return;
  }
  const page = await browser.openURL(origin + '/start');
  const before = await page.navigation();
  assert.equal(before.requestURL, origin + '/docs/index');
  assert.equal(before.redirects, 1);
  assert.equal(before.version, 1);
  assert.match(before.sha256, /^[a-f0-9]{64}$/);
  const [form, away] = (await page.links()).nodes;
  assert.equal(form.name, 'Form');
  if (mode === 'tunnel') {
    await assert.rejects(page.follow(away.handle), /refused/);
    await assert.rejects(page.navigateURL(origin + '/away'));
    assert.equal(await page.navigation(), before);
  }
  if (mode === 'pages') {
    away.href = form.href;
    await assert.rejects(page.follow(away.handle), /refused/);
    for (const url of ['https://other.invalid/', origin + '/away', origin + '/plain',
      origin + '/docs/bad', origin + '/large']) {
      await assert.rejects(page.navigateURL(url));
      assert.equal(await page.navigation(), before);
    }
  }
  form.href = origin + '/substitution';
  const [next, snapshot] = await Promise.all([page.follow(form.handle), page.snapshot()]);
  assert.equal(next.requestURL, origin + '/docs/form?x=1');
  assert.equal(snapshot.nodes[0].name, 'Done');
  await assert.rejects(page.follow(form.handle), /stale link/);
  if (mode === 'pages') {
    await page.navigateURL(origin + '/docs/next');
    await assert.rejects(page.click(snapshot.nodes[0].handle));
    const pages = await Promise.all(['first', 'second'].map(s => browser.openURL(origin + '/docs/' + s)));
    await Promise.all(pages.map(p => p.close()));
    await page.replaceContent('<a href="/private">test</a>');
    assert.equal(await page.navigation(), null);
    await assert.rejects(page.follow(1), /origin document/);
  }
  await page.close();
});
await assert.rejects(old.openURL(origin + '/end'), /ended/);
if (mode === 'pages') {
  await withOrigin(grant, async browser => (await browser.openURL(origin + '/docs/new-profile')).close());
  for (const change of [{origin: origin + '/'}, {peer: 'localhost'}, {credentials: 'include'}, {webSockets: 1}, {profileSocket: 'wss://other.invalid/chat'}]) {
    await assert.rejects(withOrigin({...grant, ...change}, () => assert.fail()), /grant/);
  }
}
