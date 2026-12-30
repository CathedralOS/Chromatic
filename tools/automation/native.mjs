// Trusted offline fixtures on Linux. The native process owns its DOM for
// the entire page lifetime. Page bytes never become arguments or commands.
import {checkDocument} from './text.mjs';
import {openPage} from './page.mjs';
import {reader} from './reader.mjs';
import {linkRequest, decodeLinks, linkSnapshots} from './links.mjs';
import {
  idRequest, classRequest, tagRequest, tagNSRequest, queryRequest, withinRequest, matchRequest, closestRequest, decodeMatches, textRequest, decodeText, attributeRequest, attributeNSRequest,
  decodeAttribute, querySnapshots,
} from './queries.mjs';
import {controlSnapshots} from './controls.mjs';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

const browser = fileURLToPath(new URL('../../build/chromatic', import.meta.url));
const unicode = fileURLToPath(new URL('../../build/targets/input-session/unicode_session', import.meta.url));
const latin = fileURLToPath(new URL('../../build/targets/latin/latin_document', import.meta.url));
const maxInput = 1024 * 1024;
const maxPayload = 2 * 1024 * 1024;
const keys = new Map([
  ['Home', 'H'], ['End', 'E'], ['ArrowLeft', 'L'], ['ArrowRight', 'R'],
  ['Backspace', 'A'], ['Delete', 'D'], ['Space', 'K'],
]);
const signature = Buffer.from('89504e470d0a1a0a', 'hex');

async function fingerprint(executable) {
  const bytes = await readFile(executable);
  return 'sha256:' + createHash('sha256').update(bytes).digest('hex');
}


async function openSession(documents, assertActive, html, executable, profile, linked) {
  const child = spawn(executable, [linked ? 'linked' : 'session'], {env: {PATH: ''}, stdio: ['pipe', 'pipe', 'ignore']});
  const read = reader(child.stdout);
  const queries = querySnapshots('native');
  const links = linkSnapshots('native');
  const snapshots = controlSnapshots();
  const exited = new Promise(resolve => child.once('close', status => {
    snapshots.clear();
    links.clear();
    queries.clear();
    resolve(status);
  }));
  let failure;
  let closed = false;
  function fail(error) {
    failure ??= error;
    child.kill();
  }
  child.on('error', fail);
  child.stdin.on('error', fail);
  child.stdout.on('error', fail);

  async function stop() {
    closed = true;
    child.kill();
    await exited;
    documents.delete(stop);
  }
  documents.add(stop);

  async function timed(task) {
    assertActive();
    if (closed) throw new Error('Closed document');
    const timer = setTimeout(() => fail(new Error('Native operation timed out')), 10_000);
    try {
      const value = await task();
      assertActive();
      return value;
    } catch (error) {
      assertActive();
      throw failure ?? error;
    } finally {
      clearTimeout(timer);
    }
  }

  async function exchange(request) {
    if (failure) throw failure;
    try {
      child.stdin.write(request);
      const header = await read(5);
      const status = header[0];
      const length = header.readUInt32BE(1);
      if (status === 65 && length === 0) return null;
      if (status !== 0 || length > maxPayload) throw new Error('Invalid native frame');
      return await read(length);
    } catch (error) {
      fail(error);
      throw error;
    }
  }

  async function act(handle, command, text) {
    const target = snapshots.resolve(handle);
    const focusAction = command === 'O' || command === 'o';
    const checkbox = command === 'C' || command === '+' || command === '-';
    if (checkbox && target.role !== 'checkbox') throw new Error('Expected a checkbox');
    if (target.role === 'checkbox' && !checkbox && command !== 'K' && !focusAction) {
      throw new Error('Expected a text field');
    }
    if (target.readonly && !focusAction) throw new Error('Read-only target');
    const payload = command === 'T' || command === 't';
    const size = payload ? Buffer.byteLength(text) : 0;
    if (size > 4096) throw new RangeError('Text exceeds 4096 bytes');
    const request = Buffer.alloc(payload ? 9 + size : command === 'u' ? 13 : 5);
    request[0] = command.charCodeAt(0);
    request.writeUInt32BE(target.id, 1);
    if (command === 'u') {
      request.writeUInt32BE(text.start, 5);
      request.writeUInt32BE(text.end, 9);
    } else if (payload) {
      request.writeUInt32BE(size, 5);
      request.write(text, 9);
    }
    const response = await exchange(request);
    if (!response) throw new Error('Unsupported native control geometry or edit');
    if (command === 'r') {
      if (response.length !== 8) throw new Error('Invalid selection response');
      const start = response.readUInt32BE(0);
      const end = response.readUInt32BE(4);
      if (start > end || end > 4096) throw new Error('Invalid selection range');
      return {start, end};
    }
    if (response.length) throw new Error('Unexpected input response');
  }

  function find(selector, first, scope) {
    return timed(async () => {
      const request = scope ? withinRequest(queries.resolve(scope.handle), selector, first) :
        queryRequest(selector, first);
      const payload = await exchange(request);
      if (!payload) throw new Error('Unsupported native selector, document or query limit');
      const rows = decodeMatches(payload);
      return first ? queries.first(rows) : queries.project(rows);
    });
  }

  async function collect(request) {
    const payload = await exchange(request);
    if (!payload) throw new RangeError('Query exceeds 256 matches');
    return queries.project(decodeMatches(payload));
  }

  const page = {
    title: () => timed(async () => decodeText(await exchange('I'), 'Document title')),
    setFragment: text => timed(async () => {
      const size = Buffer.byteLength(text);
      const request = Buffer.alloc(5 + size);
      request[0] = 90; // Z
      request.writeUInt32BE(size, 1);
      request.write(text, 5);
      const payload = await exchange(request);
      if (!payload || payload.length) throw new Error('Unsupported native fragment target');
    }),
    getElementById: key => timed(async () => {
      const payload = await exchange(idRequest(key));
      if (!payload) throw new Error('Unsupported native element ID');
      return queries.first(decodeMatches(payload));
    }),
    getElementsByClassName: names => timed(() => collect(classRequest(names))),
    getElementsByTagName: name => timed(() => collect(tagRequest(name))),
    getElementsByTagNameNS: (namespace, local) => timed(() => collect(tagNSRequest(namespace, local))),
    query: selector => find(selector, true),
    queryAll: selector => find(selector, false),
    queryWithin: (handle, selector) => find(selector, true, {handle}),
    queryAllWithin: (handle, selector) => find(selector, false, {handle}),
    closest: (handle, selector) => timed(async () => {
      const id = queries.resolve(handle);
      const payload = await exchange(closestRequest(id, selector));
      if (!payload) throw new Error('Unsupported native selector or element');
      return queries.first(decodeMatches(payload));
    }),
    matches: (handle, selector) => timed(async () => {
      const id = queries.resolve(handle);
      const payload = await exchange(matchRequest(id, selector));
      if (!payload) throw new Error('Unsupported native selector or element');
      const rows = decodeMatches(payload);
      if (rows.length > 1 || (rows.length && rows[0].id !== id)) throw new Error('Invalid element match');
      return rows.length === 1;
    }),
    textContent: handle => timed(async () => {
      const id = queries.resolve(handle);
      return decodeText(await exchange(textRequest(id)));
    }),
    getAttribute: (handle, name) => timed(async () => {
      const id = queries.resolve(handle);
      return decodeAttribute(await exchange(attributeRequest(id, name)));
    }),
    getAttributeNS: (handle, namespace, local) => timed(async () => {
      const id = queries.resolve(handle);
      return decodeAttribute(await exchange(attributeNSRequest(id, namespace, local)));
    }),
    linkDestination: links.resolve,
    links: base => timed(async () => {
      const payload = await exchange(linkRequest(base));
      if (!payload) throw new Error('Unsupported native link projection');
      return links.project(decodeLinks(payload));
    }),
    snapshot: () => timed(async () => {
      const payload = await exchange('S');
      if (!payload) throw new Error('Unsupported native control projection');
      return snapshots.decode(payload);
    }),
    selection: handle => timed(() => act(handle, 'r')),
    selectText: (handle, range) => timed(() => act(handle, range ? 'u' : 's', range)),
    focus: handle => timed(() => act(handle, 'O')),
    blur: handle => timed(() => act(handle, 'o')),
    click: handle => timed(() => act(handle, 'C')),
    setChecked: (handle, checked) => timed(() => act(handle, checked ? '+' : '-')),
    press: (handle, code) => timed(() => {
      if (!keys.has(code)) throw new TypeError('Unsupported key');
      return act(handle, keys.get(code));
    }),
    fill: (handle, text) => timed(() => act(handle, 't', text)),
    insertText: (handle, text) => timed(() => {
      if (typeof text !== 'string' || !text.isWellFormed()) throw new TypeError('Expected well-formed text');
      return act(handle, 'T', text);
    }),
    screenshot: () => timed(async () => {
      const png = await exchange('P');
      if (!png) throw new Error('Unsupported native layout');
      if (png.length < 33 || !png.subarray(0, 8).equals(signature) ||
          png.readUInt32BE(16) !== 800 || png.readUInt32BE(20) !== 600) {
        throw new Error('Unexpected native screenshot');
      }
      return png;
    }),
    close: () => timed(async () => {
      closed = true;
      child.stdin.end('Q');
      const status = await exited;
      documents.delete(stop);
      if (status !== 0) throw new Error('Native document failed to close');
    }),
  };

  try {
    const length = Buffer.byteLength(html);
    const prefix = profile?.bytes.length ?? 0;
    const request = Buffer.allocUnsafe(prefix + 4 + length);
    if (profile) profile.bytes.copy(request);
    request.writeUInt32BE(length, prefix);
    request.write(html, prefix + 4);
    const ready = await timed(() => exchange(linked ? Buffer.concat([request, linked]) : request));
    if (ready?.length !== 0) throw new Error('Native document did not open');
    return page;
  } catch (error) {
    await stop();
    throw error;
  }
}

export async function withNative(run, fixtures, profile, origin) {
  return runNative(run, {executable: profile ? latin : browser, fixtures, profile, origin});
}

export async function withUnicodeInput(run) {
  return runNative(run, {executable: unicode, inputProfile: 'unicode'});
}

async function runNative(run, {executable, fixtures, profile, origin, inputProfile}) {
  const revision = await fingerprint(executable);
  const documents = new Set();
  let active = true;
  function assertActive() {
    if (!active) throw new Error('Browser session ended');
  }
  async function create(html, linked) {
    assertActive();
    if (typeof html !== 'string') throw new TypeError('Expected a static HTML string');
    if (profile) checkDocument(html);
    if (Buffer.byteLength(html) > maxInput) throw new RangeError('Native fixture exceeds 1 MiB');
    if (await fingerprint(executable) !== revision) throw new Error('Native executable changed');
    assertActive();
    return openSession(documents, assertActive, html, executable, profile, linked);
  }
  async function navigatePages(urls) {
    assertActive();
    return renderPages(await origin.loadPages(urls));
  }
  async function renderPages(entries) {
    assertActive();
    const opened = [];
    try {
      for (const {status, result} of entries) {
        if (!result) {
          opened.push(Object.freeze({status}));
          continue;
        }
        const page = await openPage(create, assertActive, result.html, origin.load, result.navigation, true);
        opened.push(Object.freeze({status, page}));
      }
      return Object.freeze(opened);
    } catch (error) {
      await Promise.allSettled(opened.map(entry => entry.page?.close()));
      throw error;
    }
  }
  try {
    return await run({
      ...(inputProfile && {inputProfile}),
      ...(profile && {textProfile: profile.name, fontSha256: profile.digest}),
      backend: 'native', version: 'Chromatic/experimental', revision,
      open: html => openPage(create, assertActive, html),
      ...(origin && {
        transportRevision: origin.revision,
        networkEvents: origin.events,
        ...(origin.loadPages && {navigatePages}),
        ...(origin.withPagePool && {withPagePool: async callback => {
          assertActive();
          if (typeof callback !== 'function') throw new TypeError('Expected a page pool callback');
          const renderLinked = ({html, navigation, linked}, load) =>
            openPage(create, assertActive, html, load, navigation, true, linked);
          return origin.withPagePool(origin.linkedPool ? renderLinked : renderPages, callback);
        }}),
        ...(origin.eventSource && {eventSource: (url, options) => {
          assertActive();
          return origin.eventSource(url, options);
        }}),
        ...(origin.withTransfer && {withTransfer: (url, callback) => {
          assertActive();
          return origin.withTransfer(url, callback);
        }}),
        ...(origin.withCorsRange && {withCorsRange: (url, callback) => {
          assertActive();
          return origin.withCorsRange(url, callback);
        }}),
        ...(origin.withCorsPut && {withCorsPut: (url, bytes, callback) => {
          assertActive();
          return origin.withCorsPut(url, bytes, callback);
        }}),
        ...(origin.withCorsEvents && {withCorsEvents: (url, callback) => {
          assertActive();
          return origin.withCorsEvents(url, callback);
        }}),
        ...(origin.clearCorsValidator && {clearCorsValidator: url => {
          assertActive();
          return origin.clearCorsValidator(url);
        }}),
        ...(origin.withCorsStream && {withCorsStream: (url, callback) => {
          assertActive();
          return origin.withCorsStream(url, callback);
        }}),
        ...(origin.fetchCors && {fetchCors: url => {
          assertActive();
          return origin.fetchCors(url);
        }}),
        ...(origin.withProfileEvents && {withProfileEvents: callback => {
          assertActive();
          return origin.withProfileEvents(callback);
        }}),
        ...(origin.withProfileSocket && {withProfileSocket: fn => {
          assertActive();
          return origin.withProfileSocket(fn);
        }}),
        ...(origin.withSocket && {withSocket: (url, fn) => {
          assertActive();
          return origin.withSocket(url, fn);
        }}),
        openURL: async url => {
          assertActive();
          const {html, navigation, linked} = await origin.load(url);
          return openPage(create, assertActive, html, origin.load, navigation, true, linked);
        },
      }),
      ...(fixtures && {
        transportRevision: fixtures.revision,
        openFixture: async name => {
          assertActive();
          const {html, navigation} = await fixtures.load(name);
          return openPage(create, assertActive, html, fixtures.load, navigation);
        },
      }),
    });
  } finally {
    active = false;
    await Promise.all([...documents].map(stop => stop()));
  }
}
