import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, url, destinationPeer, mode, source] = process.argv.slice(2);
const cors = {url, peer: destinationPeer, allowOptions: mode !== 'no-options'};
if (mode !== 'simple') cors.requestedWith = 'Chromatic';
const options = {backend: 'native', origin, peer, caFile, credentials: 'same-origin', cors};

if (source) options.http3Source = source;

if (mode === 'allowed') {
  for (const change of [{url: origin + '/docs'}, {url: url + '#other'}, {peer: 'localhost'}, {allowOptions: 1},
    {credential: 'include'}, {requestedWith: 'x\r\nCookie: stolen'}, {requestedWith: 'a'.repeat(257)}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
  for (const change of [{stylesheets: true}, {serverEvents: true}, {webSockets: true}, {http3Source: '::1'},
    {profileSocket: 'wss://' + origin.slice(8) + '/chat'}, {connectProxy: 'http://127.0.0.1:80'}]) {
    await assert.rejects(withOrigin({...options, ...change}, assert.fail), /grant/);
  }
  if (source) {
    await assert.rejects(withOrigin({...options, cors: {...cors, peer: '::1'}}, assert.fail), /grant/);
  }
  await withOrigin({origin, peer, caFile, backend: 'native', http3Source: source}, browser => {
    assert.equal(browser.fetchCors, undefined);
  });
}

const controller = new AbortController();
options.signal = controller.signal;
const session = withOrigin(options, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  await assert.rejects(browser.fetchCors(url), /Visit a page/);
  const page = await browser.openURL(origin + '/seed');
  if (source) assert.equal((await page.navigation()).version, 3);
  await assert.rejects(browser.openURL(url));
  await assert.rejects(browser.fetchCors(url + '&x'), /outside grant/);
  await assert.rejects(browser.fetchCors(origin + '/seed'), /outside grant/);
  if (mode === 'cancel') {
    const pending = browser.fetchCors(url);
    process.stdin.once('data', () => controller.abort());
    await assert.rejects(pending, /failed|ended/);
    await assert.rejects(browser.fetchCors(url), /ended/);
  } else {
    const request = browser.fetchCors(url);
    const later = page.navigateURL(origin + '/check');
    if (['allowed', 'simple', 'gzip', 'deflate'].includes(mode)) {
      const response = await request;
      assert.equal(response.status, mode === 'simple' ? 403 : 200);
      assert.deepEqual(response.body, Uint8Array.of(0, 255, 65));
      assert.deepEqual(response.headers.filter(([name]) => name === 'x-share'), [['x-share', 'first'], ['x-share', 'second']]);
      assert.equal(response.headers.some(([name]) => ['set-cookie', 'set-cookie2', 'x-private', 'content-encoding'].includes(name)), false);
      assert.equal(response.headers.some(([name]) => name === 'content-type'), true);
      if (mode === 'gzip' || mode === 'deflate') {
        const [, encodedLength] = response.headers.find(([name]) => name === 'content-length');
        assert.ok(Number(encodedLength) > response.body.byteLength);
      }
    } else {
      await assert.rejects(request, {message: 'CORS request failed'});
    }
    await later;
  }
  await page.close();
});
// Caller-owned configuration can change while the executable is being read.
cors.url = origin + '/substitution';
cors.peer = peer;
cors.allowOptions = !cors.allowOptions;
await session;
