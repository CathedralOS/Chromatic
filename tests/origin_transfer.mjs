import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile, method, mode, http3Source] = process.argv.slice(2);
const controller = new AbortController();
const url = origin + '/' + mode + '?exact';
const transfer = {url, method};
const decoded = mode.startsWith('decode-');
if (decoded) transfer.decode = true;
let provided = 0;
if (method !== 'GET') {
  transfer.length = 131091;
  transfer.provide = async (offset, capacity) => {
    assert.equal(offset, provided);
    assert.ok(capacity > 0 && capacity <= 8192);
    if (mode === 'bad-source') throw new Error('producer unavailable');
    if (mode === 'overflow') return new Uint8Array(capacity + 1);
    const size = Math.min(capacity, 3271);
    provided += size;
    return Uint8Array.from({length: size}, (_, position) => (offset + position) % 251);
  };
}
const options = {backend: 'native', credentials: mode === 'omit' ? 'omit' : 'same-origin', origin, peer: '127.0.0.1',
  caFile, http3Source, transfer, signal: controller.signal};
if (mode === 'live') {
  for (const change of [{decode: 'yes'}, {decode: false},
    {method: 'PUT', length: 1, provide() {}, decode: true},
    {url: url + '#frag'}, {method: 'DELETE'}, {length: 1}, {url: 'https://other.test/'},
    {method: 'PUT', provide: null, length: 1}, {method: 'POST', length: 16777217, provide() {}}]) {
    await assert.rejects(withOrigin({...options, transfer: {...transfer, ...change}}, assert.fail), /grant|source/);
  }
  await assert.rejects(withOrigin({...options, http3Source: undefined, transfer: {...transfer, decode: true}}, assert.fail), /grant/);
  for (const change of [{stylesheets: true}, {http3Source: '::1'}, {serverEvents: true}, {webSockets: true},
    {cors: {url: 'https://other.test/', peer: '127.0.0.1', allowOptions: false}}]) {
    await assert.rejects(withOrigin({...options, ...change}, assert.fail), /grant/);
  }
}

const session = withOrigin(options, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.fetchCors, undefined);
  assert.equal(browser.withPagePool, undefined);
  await assert.rejects(browser.withTransfer(url, assert.fail), /Visit a page/);
  const page = await browser.openURL(origin + '/seed');
  await assert.rejects(browser.withTransfer(url + '&wrong', assert.fail), /Invalid transfer/);
  let saved;
  let late;
  let received = 0;
  const request = browser.withTransfer(url, async response => {
    saved = response.body;
    assert.deepEqual(Object.keys(response), ['status', 'contentType', 'body']);
    assert.equal(response.status, 200);
    assert.equal(response.contentType, 'application/octet-stream');
    await assert.rejects(browser.openURL(origin + '/nested'), /active/);
    await assert.rejects(browser.withTransfer(url, assert.fail), /already used/);
    if (mode === 'pending') {
      late = response.body.next();
      late.catch(() => {});
      throw new Error('consumer left with a pending read');
    }
    if (mode === 'head') return 'finished';
    for await (const chunk of response.body) {
      assert.ok(chunk.length > 0 && chunk.length <= 2048);
      if (mode === 'failure') throw new Error('consumer unavailable');
      if (mode === 'abort') {
        controller.abort();
        return new Promise(() => {});
      }
      if ((mode === 'live' || mode === 'decode-live') && !received) process.stdout.write('ready\n');
      for (const byte of chunk) assert.equal(byte, received++ % 251);
      if (mode === 'cancel' || mode === 'decode-cancel') break;
    }
    return 'finished';
  });
  if (['live', 'roundtrip', 'omit', 'cancel', 'head', 'decode-gzip', 'decode-live', 'decode-cancel'].includes(mode) || (!http3Source && mode === 'compressed')) {
    assert.equal(await request, 'finished');
    assert.equal(provided, method === 'GET' ? 0 : 131091);
    if (mode === 'cancel' || mode === 'decode-cancel') assert.ok(received > 0 && received <= 2048);
    else assert.equal(received, mode === 'head' ? 0 : 131091);
    await assert.rejects(saved.next(), /scope ended/);
    await assert.rejects(browser.withTransfer(url, assert.fail), /already used/);
    await page.navigateURL(origin + '/check');
  } else {
    await assert.rejects(request, /failed|ended|interrupted/);
    if (decoded) assert.ok(saved && received > 0);
    else if (!['failure', 'abort', 'pending', 'truncated'].includes(mode)) assert.equal(saved, undefined);
    await assert.rejects(browser.openURL(origin + '/blocked'), /ended/);
    if (late) await assert.rejects(late);
    if (saved) await assert.rejects(saved.next(), /ended|stopped|interrupted|Truncated/);
  }
  await page.close();
});
transfer.url = origin + '/substitution';
transfer.method = 'DELETE';
transfer.decode = !decoded;
transfer.provide = assert.fail;
await session;
