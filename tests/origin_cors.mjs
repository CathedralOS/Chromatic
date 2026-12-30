import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, url, destinationPeer, mode, source] = process.argv.slice(2);
const cors = {url, peer: destinationPeer, allowOptions: !['no-options', 'stream-no-options'].includes(mode)};
const writing = mode.startsWith('put-');
const ranging = mode.startsWith('range-');
const firstByte = 2 ** 32 + 3;
if (ranging) {
  cors.allowOptions = mode !== 'range-single';
  cors.range = {first: firstByte, last: firstByte + (cors.allowOptions ? 9999 : 510), partSize: 4096};
}
if (writing) cors.putLimit = mode === 'put-max' ? 65536 : 3;
const streaming = mode.startsWith('stream-');
const events = mode.startsWith('events-');
if (events) {
  cors.events = true;
  cors.allowOptions = false;
}
if (streaming) cors.stream = true;
const permit = mode.startsWith('stream-permit');
if (permit) cors.preflightCache = true;
if (!events && !writing && !ranging && mode !== 'simple' && mode !== 'stream-simple') cors.requestedWith = 'Chromatic';
const options = {backend: 'native', origin, peer, caFile, credentials: 'same-origin', cors};

if (source) options.http3Source = source;

if (mode === 'range-ok') {
  for (const change of [{first: -1}, {first: firstByte + 10000}, {last: firstByte + 268435456},
    {last: Number.MAX_SAFE_INTEGER + 1}, {partSize: 0}, {partSize: '4'}, {partSize: 1},
    {partSize: 1.5}, {partSize: 16777217}, {ifRange: 'untrusted'}]) {
    const range = {...cors.range, ...change};
    await assert.rejects(withOrigin({...options, cors: {...cors, range}}, assert.fail), /grant/);
  }
  for (const change of [{range: null}, {range: {}}, {allowOptions: false}, {requestedWith: ''},
    {stream: true}, {putLimit: 1}, {events: true}, {preflightCache: true}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
}

if (mode === 'put-ok') {
  const dnssec = {peer, port: 853, identity: 'resolver.test', caFile, anchorFile: caFile};
  await assert.rejects(withOrigin({...options, dnssec}, assert.fail), /Incompatible CORS grant/);
  if (source) {
    await assert.rejects(withOrigin({...options, http3AlternativePort: 8443}, assert.fail), /alternative grant/);
  }
  for (const change of [{putLimit: 0}, {putLimit: 65537}, {putLimit: 1.5}, {putLimit: '2'}, {allowOptions: false},
    {requestedWith: ''}, {stream: true}, {events: true}, {preflightCache: true}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
}

if (mode === 'events-empty') {
  const navigationOrigins = [{origin: URL.parse(url).origin, peer: destinationPeer}];
  for (const pageCache of [false, true]) {
    await assert.rejects(withOrigin({...options, credentials: 'omit', pageCache, navigationOrigins}, assert.fail), /grant/);
  }
  for (const change of [{events: false}, {events: 1}, {allowOptions: true}, {stream: true}, {requestedWith: 'Cross'}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
}

if (mode === 'stream-permit') {
  for (const change of [{preflightCache: false}, {preflightCache: 1}, {stream: false}, {allowOptions: false}, {requestedWith: ''}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
  const {stream, ...buffered} = cors;
  await assert.rejects(withOrigin({...options, cors: buffered}, assert.fail), /grant/);
}

if (mode === 'allowed') {
  for (const change of [{url: origin + '/docs'}, {url: url + '#other'}, {peer: 'localhost'}, {allowOptions: 1},
    {stream: false}, {stream: 1}, {credential: 'include'}, {requestedWith: 'x\r\nCookie: stolen'}, {requestedWith: 'a'.repeat(257)}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
  for (const change of [{pageCache: true}, {stylesheets: true}, {serverEvents: true}, {webSockets: true}, {http3Source: '::1'},
    {profileSocket: 'wss://' + origin.slice(8) + '/chat'}, {connectProxy: 'http://127.0.0.1:80'}]) {
    await assert.rejects(withOrigin({...options, ...change}, assert.fail), /grant/);
  }
  if (source) {
    await assert.rejects(withOrigin({...options, cors: {...cors, peer: '::1'}}, assert.fail), /grant/);
  }
  await withOrigin({origin, peer, caFile, backend: 'native', http3Source: source}, browser => {
    assert.equal(browser.fetchCors, undefined);
    assert.equal(browser.withCorsStream, undefined);
    assert.equal(browser.withCorsEvents, undefined);
  });
}

const controller = new AbortController();
options.signal = controller.signal;
async function stream(browser, page) {
  await assert.rejects(browser.withCorsStream(url + '&x', assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsStream(origin + '/seed', assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsStream(url, null), /callback/);
  let calls = 0;
  let delivered = 0;
  let held;
  const operation = browser.withCorsStream(url, async ({status, headers, body}) => {
    calls++;
    held = body;
    assert.equal(status, mode === 'stream-simple' ? 403 : 200);
    assert.deepEqual(headers.filter(([name]) => name === 'x-share'), [['x-share', 'first'], ['x-share', 'second']]);
    assert.ok(headers.every(([name]) => ['content-type', 'content-length', 'x-share'].includes(name)));
    assert.equal(headers.some(([name]) => name === 'content-type'), true);
    assert.ok(Object.isFrozen(headers) && headers.every(Object.isFrozen));
    await assert.rejects(browser.withCorsStream(url, assert.fail), /active/);
    await assert.rejects(page.navigateURL(origin + '/busy'), /active/);
    if (mode === 'stream-stop-head') return 'head';
    for await (const part of body) {
      assert.ok(part instanceof Uint8Array && part.length > 0 && part.length <= 2048);
      if (!delivered && mode === 'stream-prefix') process.stdout.write('!');
      for (const byte of part) assert.equal(byte, delivered++ % 256);
      if (mode === 'stream-stop-data') break;
      if (mode === 'stream-error') throw new Error('callback failed');
      if (mode === 'stream-abort') controller.abort();
    }
    return delivered;
  });
  if (['stream-denied', 'stream-preflight', 'stream-identity', 'stream-no-options', 'stream-redirect'].includes(mode)) {
    await assert.rejects(operation, {message: 'CORS request failed'});
    assert.equal(calls, 0);
  } else if (['stream-error', 'stream-abort', 'stream-trailing'].includes(mode)) {
    await assert.rejects(operation, /failed|ended/);
    assert.equal(calls, 1);
    assert.ok(delivered > 0);
    await assert.rejects(browser.withCorsStream(url, assert.fail), /ended/);
    return;
  } else {
    const value = await operation;
    assert.equal(calls, 1);
    assert.equal(value, mode === 'stream-stop-head' ? 'head' : delivered);
    if (mode === 'stream-stop-head') assert.equal(delivered, 0);
    else if (mode === 'stream-stop-data') assert.ok(delivered > 0 && delivered <= 2048);
    else assert.equal(delivered, 256 * 513);
    await assert.rejects(held.next(), /scope ended/);
  }
  if (permit || mode === 'stream-fresh') {
    if (mode === 'stream-permit-lost') {
      // Sharing is checked even on a cache hit. The denied GET cannot
      // publish a head and the third read has to send OPTIONS again.
      await assert.rejects(browser.withCorsStream(url, assert.fail), {message: 'CORS request failed'});
    }
    if (mode === 'stream-permit-break') {
      const prefix = await browser.withCorsStream(url, async ({body}) => {
        for await (const part of body) return part.byteLength;
      });
      assert.ok(prefix > 0 && prefix <= 2048);
    }
    const size = await browser.withCorsStream(url, async ({body}) => {
      let decoded = 0;
      for await (const part of body) decoded += part.length;
      return decoded;
    });
    assert.equal(size, 256 * 513);
  }
  if (mode === 'stream-stop-data') {
    // A normal iterator break drains the terminal frame. A later call
    // needs its own preflight and cannot inherit an old iterator.
    const status = await browser.withCorsStream(url, async response => {
      await assert.rejects(held.next(), /scope ended/);
      return response.status;
    });
    assert.equal(status, 200);
  }
  await page.navigateURL(origin + '/check');
}

async function ranges(browser, page) {
  await assert.rejects(browser.withCorsRange(url + '&other', assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsRange(url, null), /callback/);
  let calls = 0;
  let delivered = 0;
  const readPart = () => browser.withCorsRange(url, async ({status, headers, body}) => {
    calls++;
    assert.equal(status, 206);
    assert.deepEqual(headers.filter(([name]) => name === 'etag'), [['etag', '"version"']]);
    assert.ok(headers.every(([name]) => ['content-type', 'content-length', 'content-range', 'etag'].includes(name)));
    const first = firstByte + delivered;
    const last = Math.min(first + 4095, firstByte + (mode === 'range-single' ? 510 : 8500));
    const interval = headers.find(([name]) => name === 'content-range');
    assert.equal(interval[1], `bytes ${first}-${last}/${firstByte + 8501}`);
    await assert.rejects(browser.withCorsRange(url, assert.fail), /active/);
    for await (const part of body) {
      for (const byte of part) assert.equal(byte, (firstByte + delivered++) % 256);
      if (mode === 'range-stop') break;
      if (mode === 'range-abort') controller.abort();
    }
    return delivered;
  });

  if (mode === 'range-abort') {
    await assert.rejects(readPart(), /failed|ended/);
    assert.ok(delivered > 0);
    await assert.rejects(readPart(), /ended/);
    return;
  }
  if (['range-hidden', 'range-weak', 'range-416', 'range-no-tag'].includes(mode)) {
    await assert.rejects(readPart(), {message: 'CORS request failed'});
    assert.equal(calls, 0);
  } else if (mode === 'range-stop') {
    const result = await readPart();
    assert.ok(result.value > 0 && result.value <= 2048);
    assert.equal(result.complete, false);
    assert.equal(result.more, false);
  } else if (mode === 'range-single') {
    assert.deepEqual(await readPart(), {value: 511, more: false, complete: true});
  } else {
    assert.deepEqual(await readPart(), {value: 4096, more: true, complete: true});
    if (mode === 'range-ok') {
      assert.deepEqual(await readPart(), {value: 8192, more: true, complete: true});
      assert.deepEqual(await readPart(), {value: 8501, more: false, complete: true});
    } else if (mode !== 'range-navigate') {
      await assert.rejects(readPart(), {message: 'CORS request failed'});
      assert.equal(calls, 1);
    }
  }
  if (mode !== 'range-navigate') await assert.rejects(readPart(), /already used/);
  await page.navigateURL(origin + '/check');
  await assert.rejects(readPart(), /already used/);
}

async function put(browser, page) {
  const size = mode === 'put-max' ? 65536 : 3;
  const upload = Uint8Array.from({length: size}, (_, offset) => offset * 127);
  await assert.rejects(browser.withCorsPut(url + '&other', upload, assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsPut(url, new Uint8Array(), assert.fail), /outside grant/);
  const oversized = new Uint8Array(size + 1);
  Object.defineProperty(oversized, 'byteLength', {value: 1});
  await assert.rejects(browser.withCorsPut(url, oversized, assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsPut(url, [1], assert.fail), /Uint8Array/);
  await assert.rejects(browser.withCorsPut(url, upload, null), /callback/);
  let calls = 0;
  const result = browser.withCorsPut(url, upload, async ({status, headers, body}) => {
    calls++;
    assert.equal(status, 200);
    assert.deepEqual(headers.filter(([name]) => name === 'x-share'), [['x-share', 'saved']]);
    assert.ok(headers.every(([name]) => ['content-type', 'content-length', 'x-share'].includes(name)));
    await assert.rejects(browser.withCorsPut(url, upload, assert.fail), /active/);
    if (mode === 'put-error') throw new Error('callback failed');
    let decoded = 0;
    for await (const part of body) {
      for (const byte of part) assert.equal(byte, decoded++ % 256);
      if (mode === 'put-abort') controller.abort();
      if (mode === 'put-break') break;
    }
    return decoded;
  });
  upload.fill(42);
  if (mode === 'put-error' || mode === 'put-abort') {
    await assert.rejects(result, /failed|ended/);
    assert.equal(calls, 1);
    await assert.rejects(browser.withCorsPut(url, upload, assert.fail), /ended/);
    return;
  }
  if (['put-ok', 'put-max', 'put-break'].includes(mode)) {
    const count = await result;
    assert.equal(calls, 1);
    if (mode === 'put-break') assert.ok(count > 0 && count <= 2048);
    else assert.equal(count, 256 * 513);
  } else {
    await assert.rejects(result, {message: 'CORS request failed'});
    assert.equal(calls, 0);
  }
  await page.navigateURL(origin + '/check');
  await assert.rejects(browser.withCorsPut(url, upload, assert.fail), /already used/);
}

async function subscribe(browser, page) {
  await assert.rejects(browser.withCorsEvents(origin + '/seed', assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsEvents(url + '&new', assert.fail), /outside grant/);
  await assert.rejects(browser.withCorsEvents(url, null), /callback/);
  const messages = [];
  let calls = 0;
  let held;
  const operation = browser.withCorsEvents(url, async iterator => {
    held = iterator;
    calls++;
    await assert.rejects(browser.withCorsEvents(url, assert.fail), /active/);
    await assert.rejects(page.navigateURL(origin + '/busy'), /active/);
    for await (const event of iterator) {
      messages.push(event);
      if (mode === 'events-live') process.stdout.write('!');
      if (mode === 'events-break') break;
      if (mode === 'events-abort') controller.abort();
      if (mode === 'events-error') throw new Error('callback failed');
    }
    return 'closed';
  });
  const complete = ['events-live', 'events-resume', 'events-empty'].includes(mode);
  if (complete) {
    assert.equal(await operation, 'closed');
    await assert.rejects(held.next(), /scope ended/);
    await page.navigateURL(origin + '/check');
  } else {
    await assert.rejects(operation, /failed|ended/);
    await assert.rejects(browser.withCorsEvents(url, assert.fail), /ended/);
  }
  const hidden = ['events-denied', 'events-redirect', 'events-mime'].includes(mode);
  assert.equal(calls, hidden ? 0 : 1);
  const expected = {lastEventId: '海', type: 'update', data: 'first\nsecond', origin: new URL(url).origin};
  assert.deepEqual(messages, hidden || mode === 'events-empty' ? [] : [expected]);
}

const session = withOrigin(options, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  if (!events) assert.equal(browser.withCorsEvents, undefined);
  if (!writing) assert.equal(browser.withCorsPut, undefined);
  if (!ranging) assert.equal(browser.withCorsRange, undefined);
  if (ranging) {
    assert.equal(browser.fetchCors, undefined);
    assert.equal(browser.withCorsStream, undefined);
    await assert.rejects(browser.withCorsRange(url, assert.fail), /Visit a page/);
  } else if (writing) {
    assert.equal(browser.fetchCors, undefined);
    assert.equal(browser.withCorsStream, undefined);
    await assert.rejects(browser.withCorsPut(url, Uint8Array.of(1), assert.fail), /Visit a page/);
  } else if (events) {
    assert.equal(browser.fetchCors, undefined);
    assert.equal(browser.withCorsStream, undefined);
    await assert.rejects(browser.withCorsEvents(url, assert.fail), /Visit a page/);
  } else if (streaming) {
    assert.equal(browser.fetchCors, undefined);
    await assert.rejects(browser.withCorsStream(url, assert.fail), /Visit a page/);
  } else {
    assert.equal(browser.withCorsStream, undefined);
    await assert.rejects(browser.fetchCors(url), /Visit a page/);
  }
  const page = await browser.openURL(origin + '/seed');
  if (source) assert.equal((await page.navigation()).version, 3);
  await assert.rejects(browser.openURL(url));
  if (ranging || writing || events || streaming) {
    if (ranging) await ranges(browser, page);
    else if (writing) await put(browser, page);
    else if (events) await subscribe(browser, page);
    else await stream(browser, page);
    await page.close();
    return;
  }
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
cors.stream = !streaming;
cors.events = !events;
cors.allowOptions = !cors.allowOptions;
cors.preflightCache = !permit;
cors.putLimit = 1;
if (ranging) cors.range.first = 0;
await session;
