// A private transport for an explicitly trusted HTTPS origin and numeric peer.
// It shares the static document backend, never its network authority.
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {authorizeOrigin, boundedText} from './origin-grant.mjs';
import {fileURLToPath} from 'node:url';
import {withNative} from './native.mjs';
import {networkJournal} from './events.mjs';
import {eventSources, profileEvents} from './event-source.mjs';
import {profileSession, socketGroup} from './socket.mjs';
import {reader} from './reader.mjs';
import {transferSession} from './transfer.mjs';
import {corsSession, putCommand, readCors} from './cors.mjs';
import {encodePages, readPages, pagePool, linkedPool} from './batch.mjs';

const https = fileURLToPath(new URL('../../build/targets/origin/chromatic_origin', import.meta.url));
const validated = fileURLToPath(new URL('../../build/targets/origin_dnssec/chromatic_origin_dnssec', import.meta.url));
const quic = fileURLToPath(new URL('../../build/targets/origin_quic/chromatic_origin_quic', import.meta.url));
const quicConfirmed = fileURLToPath(new URL('../../build/targets/origin_quic_doq/chromatic_origin_quic_doq', import.meta.url));
const quicValidated = fileURLToPath(new URL('../../build/targets/origin_quic_dnssec/chromatic_origin_quic_dnssec', import.meta.url));
const quicSelection = fileURLToPath(new URL('../../build/targets/origin_selection/chromatic_origin_selection', import.meta.url));
const workers = {https, validated, quic, quicSelection, quicConfirmed, quicValidated};
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

function attachments(bytes) {
  if (bytes.length < 4) throw new Error('Missing stylesheet count');
  const count = bytes.readUInt32BE();
  if (count > 8) throw new Error('Too many stylesheets');
  const seen = new Set();
  let offset = 4;
  for (let sheetIndex = 0; sheetIndex < count; sheetIndex++) {
    if (offset + 8 > bytes.length) throw new Error('Truncated stylesheet');
    const node = bytes.readUInt32BE(offset);
    const sheetLength = bytes.readUInt32BE(offset + 4);
    if (!node || node > 1048576 || seen.has(node) || sheetLength > 65536) throw new Error('Invalid stylesheet');
    seen.add(node);
    offset += 8 + sheetLength;
  }
  if (offset !== bytes.length) throw new Error('Invalid stylesheet lengths');
  return count ? bytes : undefined;
}

function decode(origin, bytes, id, styled, http3, pageCache = false, sites) {
  const version = bytes[0];
  const redirects = bytes[1];
  const cacheStatus = ['network', 'fresh', 'revalidated'][bytes[2]];
  if (!cacheStatus || (!pageCache && bytes[2] !== 0) || bytes[3] !== 0) throw new Error('Invalid cache metadata');
  const urlLength = bytes.readUInt16BE(4);
  if ((http3 ? version !== 3 : ![1, 2].includes(version)) || redirects > 5 || !urlLength || urlLength > 4363 || urlLength + 6 > bytes.length ||
      (styled && bytes.length < urlLength + 14)) throw new Error('Invalid origin response');
  const requestURL = bytes.toString('latin1', 6, 6 + urlLength);
  const pathStart = requestURL.indexOf('/', 8);
  const granted = sites ? pathStart > 8 && sites.approved.has(requestURL.slice(0, pathStart)) : requestURL.startsWith(origin + '/');
  if (!granted || /[^!-~]|#/.test(requestURL)) {
    throw new Error('Invalid response URL');
  }
  const start = urlLength + (styled ? 10 : 6);
  const size = styled ? bytes.readUInt32BE(urlLength + 6) : bytes.length - start;
  if (size > 65536 || start + size > bytes.length) throw new Error('Invalid document length');
  const body = bytes.subarray(start, start + size);
  const linked = styled ? attachments(bytes.subarray(start + size)) : undefined;
  const html = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(body);
  const navigation = Object.freeze({id, requestURL, redirects, version, ...(pageCache && {cacheStatus}),
    ...(styled && {stylesheets: linked?.readUInt32BE() ?? 0}), sha256: digest(body)});
  return {html, navigation, linked};
}

export async function withOrigin(options, run) {
  const grant = authorizeOrigin(options);
  const {origin, peer, caFile, http3, sites, pageCache, stylesheets, cors, transfer, signal,
    serverEvents, webSockets, webSocketProtocol, webSocketDeflate, extendedSocket} = grant;
  const executable = workers[grant.worker];
  const revision = 'sha256:' + digest(await readFile(executable));
  signal?.throwIfAborted();
  // Only the explicitly selected native QUIC provider needs this path.
  const env = {PATH: ''};
  if (http3 && process.env.LD_LIBRARY_PATH) env.LD_LIBRARY_PATH = process.env.LD_LIBRARY_PATH;
  const child = spawn(executable, grant.args, {env, stdio: ['pipe', 'pipe', 'ignore']});
  const streams = serverEvents && eventSources(executable, origin, peer, caFile, grant.http3Source);
  const sockets = webSockets && socketGroup(executable, origin, peer, caFile, webSocketProtocol, webSocketDeflate);
  const read = reader(child.stdout);
  const journal = networkJournal();
  let serial = 0;
  let visited = false;
  let exclusive = false;
  let transferred = false;
  let rangeStarted = false;
  let active = true;
  let failed = false;
  const exited = new Promise(resolve => child.once('close', resolve));
  function stop() {
    failed = true;
    if (sockets) sockets.abort();
    if (streams) streams.abort();
    child.kill('SIGKILL');
  }
  signal?.addEventListener('abort', stop, {once: true});
  child.on('error', stop);
  child.stdin.on('error', stop);
  child.stdout.on('error', stop);

  async function guarded(exchange, timeout = stylesheets ? 40000 : 35000) {
    if (!active || failed) throw new Error('Origin session ended');
    const timer = setTimeout(stop, timeout);
    try {
      const result = await exchange();
      if (!active || failed) throw new Error();
      return result;
    } catch {
      stop();
      throw new Error('Native origin transport failed');
    } finally {
      clearTimeout(timer);
    }
  }

  // Lock the reported family on the first accepted page. A selected
  // TCP connection can negotiate either HTTP/1.1 or HTTP/2 on later hops.
  let quicSelected = grant.tcpFallback ? undefined : http3;
  async function request(url, id, reload) {
    const bytes = Buffer.from(url);
    const result = await guarded(async () => {
      const header = Buffer.alloc(4);
      header.writeUInt32BE(bytes.length + (pageCache && reload ? 65536 : 0));
      child.stdin.write(Buffer.concat([header, bytes]));
      const reply = await read(5);
      const length = reply.readUInt32BE(1);
      if (reply[0] !== 0) {
        if (length || reply[0] > 3) throw new Error();
        return null;
      }
      if (length < 6 || length > 6 + 4363 + 65536 + (stylesheets ? 8 + 8 * (8 + 65536) : 0)) throw new Error();
      return read(length);
    });
    if (!result) throw new Error('Origin navigation refused or failed');
    const usingQuic = quicSelected ?? (result[0] === 3);
    const page = decode(origin, result, id, stylesheets, usingQuic, pageCache, sites);
    quicSelected = usingQuic;
    return page;
  }

  async function observe(url, reload) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!boundedText(url, 4363)) throw new TypeError('Invalid navigation URL');
    if (rangeStarted) transferred = true;
    const id = ++serial;
    const start = performance.now();
    journal.emit({kind: 'start', id});
    try {
      const result = await request(url, id, reload);
      visited = true;
      const {version, redirects, cacheStatus} = result.navigation;
      journal.emit({kind: 'response', id, version, redirects, ...(pageCache && {cacheStatus}), bytes: Buffer.byteLength(result.html),
        durationMs: performance.now() - start});
      return result;
    } catch (error) {
      journal.emit({kind: signal?.aborted ? 'abort' : 'failure', id, durationMs: performance.now() - start});
      throw error;
    }
  }

  // All pages share one cookie and HSTS profile. Preserve submission order
  // across page queues and keep a rejected request from poisoning the queue.
  let queue = Promise.resolve();
  function enqueue(task) {
    if (exclusive) return Promise.reject(new Error('Profile operation is active'));
    const pending = queue.then(task);
    queue = pending.catch(() => {});
    return pending;
  }
  const load = (url, _destination, reload = false) => enqueue(() => observe(url, reload));

  function loadPages(urls) {
    const command = encodePages(urls, boundedText);
    return enqueue(() => submitPages(command));
  }

  async function submitPages({count, bytes}) {
    if (!active || failed) throw new Error('Origin session ended');
    const start = performance.now();
    const ids = Array.from({length: count}, () => ++serial);
    for (const id of ids) journal.emit({kind: 'start', id});
    let entries;
    try {
      entries = await guarded(() => {
        child.stdin.write(bytes);
        return readPages(read, ids, (body, id) => decode(origin, body, id, false, http3));
      });
    } finally {
      const durationMs = performance.now() - start;
      for (const [pageIndex, id] of ids.entries()) {
        const result = entries?.[pageIndex].result;
        if (result) {
          visited = true;
          const {version, redirects} = result.navigation;
          journal.emit({kind: 'response', id, version, redirects, bytes: Buffer.byteLength(result.html), durationMs});
        } else {
          journal.emit({kind: signal?.aborted ? 'abort' : 'failure', id, durationMs});
        }
      }
    }
    return entries;
  }

  async function withPagePool(render, callback) {
    if (exclusive) throw new Error('Profile operation is active');
    exclusive = true;
    try {
      await queue;
      return await guarded(() => Promise.race([
        grant.allowLinkedPool
          ? linkedPool(boundedText, observe, read, bytes => child.stdin.write(bytes), render, callback)
          : pagePool(boundedText, submitPages, read, bytes => child.stdin.write(bytes), render, callback),
        exited.then(() => { throw new Error('Origin session ended'); }),
      ]), grant.allowLinkedPool ? 30000 : 35000);
    } finally {
      exclusive = false;
    }
  }

  // A grant is consumed before the first byte can reach the server.
  // Unhandled producer/consumer errors close the private profile. A normal
  // iterator return explicitly cancels delivery and drains its terminal frame.
  async function withTransfer(url, callback) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!visited) throw new Error('Visit a page before a transfer');
    if (url !== transfer.url || typeof callback !== 'function') throw new TypeError('Invalid transfer request');
    if (transferred || exclusive) throw new Error('Transfer grant already used');
    transferred = true;
    return consume((receive, send) => transferSession(receive, send, transfer, callback));
  }

  async function clearCorsValidator(url) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!visited) throw new Error('Visit a page before a CORS request');
    if (url !== cors.url) throw new TypeError('CORS URL outside grant');
    if (exclusive) throw new Error('Profile operation is active');
    await consume(async (receive, send) => {
      send(Buffer.of(0, 0, 255, 253, 0, 0, 0, 2));
      if (!(await receive(3)).equals(Buffer.of(4, 0, 0))) throw new Error('Validator reset failed');
    });
  }

  async function withCorsReader(url, callback, bytes) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!visited) throw new Error('Visit a page before a CORS request');
    if (url !== cors.url) throw new TypeError('CORS URL outside grant');
    if (typeof callback !== 'function') throw new TypeError('Expected a CORS callback');
    if (exclusive) throw new Error('Profile operation is active');
    if (cors.events) {
      return consume((receive, send) => {
        send(Buffer.of(0, 0, 255, 253));
        return profileEvents(receive, cors.destination, callback, stop, true);
      }, 305000);
    }
    let command;
    if (cors.revalidate) command = Buffer.of(0, 0, 255, 253, 0, 0, 0, 1);
    if (cors.putLimit) {
      if (transferred) throw new Error('CORS PUT grant already used');
      command = putCommand(bytes, cors.putLimit);
      transferred = true;
    }
    const range = cors.mode === 'cors-range';
    if (range) {
      if (transferred) throw new Error('CORS range grant already used');
      transferred = true;
      rangeStarted = true;
    }
    const response = await consume((receive, send) => corsSession(receive, send, callback, command, cors.mode));
    if (!response) throw new Error('CORS request failed');
    if (range) {
      transferred = !response.more;
      return response;
    }
    return response.value;
  }

  async function consume(session, timeout) {
    exclusive = true;
    function checkScope() {
      if (!active || failed || !exclusive) throw new Error('Transfer scope ended');
    }
    function send(message) {
      checkScope();
      child.stdin.write(message);
    }
    async function receive(size) {
      const bytes = await read(size);
      checkScope();
      return bytes;
    }
    try {
      await queue;
      return await guarded(() => Promise.race([
        session(receive, send),
        exited.then(() => { throw new Error('Origin session ended'); }),
      ]), timeout);
    } finally {
      exclusive = false;
    }
  }

  async function fetchCors(url) {
    if (url !== cors.url) throw new TypeError('CORS URL outside grant');
    if (!visited) throw new Error('Visit a page before a CORS request');
    return enqueue(async () => {
      const response = await guarded(() => {
        child.stdin.write(Buffer.of(0, 0, 255, 253));
        return readCors(read);
      });
      if (!response) throw new Error('CORS request failed');
      return response;
    });
  }

  async function withProfileEvents(callback) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!visited) throw new Error('Visit a page before opening a profile event stream');
    if (typeof callback !== 'function') throw new TypeError('Expected an event callback');
    if (exclusive) throw new Error('Profile operation is active');
    exclusive = true;
    try {
      await queue;
      return await guarded(() => {
        child.stdin.write(Buffer.of(0, 0, 255, 250));
        return Promise.race([
          profileEvents(read, origin, callback, stop),
          exited.then(() => { throw new Error('Origin session ended'); }),
        ]);
      }, 305000);
    } finally {
      exclusive = false;
    }
  }

  async function withProfileSocket(callback) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!visited) throw new Error('Visit a page before opening a profile socket');
    if (typeof callback !== 'function') throw new TypeError('Expected a socket callback');
    if (exclusive) throw new Error('Profile socket is active');
    exclusive = true;
    try {
      await queue;
      if (!active || failed) throw new Error('Origin session ended');
      return await profileSession(child, read, exited, callback, stop, extendedSocket, webSocketProtocol);
    } finally {
      exclusive = false;
    }
  }

  try {
    await guarded(async () => {
      if (grant.setup) child.stdin.write(grant.setup);
      if (!(await read(4)).equals(Buffer.from(grant.protocol))) throw new Error();
    });
    return await withNative(run, undefined, undefined, {
      load, revision, events: journal.subscribe,
      withPagePool: (grant.allowPagePool || grant.allowLinkedPool) && withPagePool,
      linkedPool: grant.allowLinkedPool,
      loadPages: grant.allowOrderedPages && loadPages,
      fetchCors: cors?.mode === 'cors' && fetchCors,
      withCorsRange: cors?.mode === 'cors-range' && withCorsReader,
      withCorsPut: cors?.putLimit && ((url, bytes, callback) => withCorsReader(url, callback, bytes)),
      withCorsStream: cors?.stream && withCorsReader,
      clearCorsValidator: cors?.revalidate && clearCorsValidator,
      withCorsEvents: cors?.events && withCorsReader,
      withTransfer: transfer && withTransfer,
      withProfileEvents: grant.allowProfileEvents && withProfileEvents,
      withProfileSocket: grant.allowProfileSocket && withProfileSocket,
      withSocket: sockets && sockets.withSocket, eventSource: streams && streams.open,
    });
  } finally {
    active = false;
    signal?.removeEventListener('abort', stop);
    if (exclusive) stop();
    if (!failed && child.stdin.writable) child.stdin.end(Buffer.alloc(4));
    const timer = setTimeout(stop, 500);
    if (streams) await streams.shutdown();
    if (sockets) await sockets.shutdown();
    await exited;
    clearTimeout(timer);
    await queue;
    journal.close();
  }
}
