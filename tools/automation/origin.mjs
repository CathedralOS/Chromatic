// A private transport for an explicitly trusted HTTPS origin and numeric peer.
// It shares the static document backend, never its network authority.
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {isIP} from 'node:net';
import {isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';
import {withNative} from './native.mjs';
import {networkJournal} from './events.mjs';
import {eventSources, profileEvents} from './event-source.mjs';
import {profileSession, socketGroup} from './socket.mjs';
import {reader} from './reader.mjs';
import {authorizeTransfer, transferSession} from './transfer.mjs';
import {authorizeCors, corsSession, putCommand, readCors} from './cors.mjs';
import {encodePages, readPages, pagePool} from './batch.mjs';

const https = fileURLToPath(new URL('../../build/targets/origin/chromatic_origin', import.meta.url));
const validated = fileURLToPath(new URL('../../build/targets/origin_dnssec/chromatic_origin_dnssec', import.meta.url));
const quic = fileURLToPath(new URL('../../build/targets/origin_quic/chromatic_origin_quic', import.meta.url));
const quicConfirmed = fileURLToPath(new URL('../../build/targets/origin_quic_doq/chromatic_origin_quic_doq', import.meta.url));
const quicValidated = fileURLToPath(new URL('../../build/targets/origin_quic_dnssec/chromatic_origin_quic_dnssec', import.meta.url));
const digest = bytes => createHash('sha256').update(bytes).digest('hex');

function text(value, limit) {
  return typeof value === 'string' && value.length > 0 && value.isWellFormed() &&
    !value.includes('\0') && Buffer.byteLength(value) <= limit;
}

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

function navigationGrants(origin, peers, http3Source, stylesheets, pageCache) {
  const approved = new Set([origin]);
  const args = [stylesheets ? 'site-styles' : (http3Source && pageCache ? 'site-cache' : 'sites')];
  if (!Array.isArray(peers) || peers.length < 1 || peers.length > 7) throw new TypeError('Invalid navigation grants');
  const count = peers.length;
  for (let siteIndex = 0; siteIndex < count; siteIndex++) {
    const entry = peers[siteIndex];
    if (!entry || Object.keys(entry).length !== 2 || !Object.hasOwn(entry, 'origin') || !Object.hasOwn(entry, 'peer')) {
      throw new TypeError('Invalid navigation grant');
    }
    const {origin: site, peer} = entry;
    if (!text(site, 267) || !site.startsWith('https://') || URL.parse(site)?.origin !== site ||
        approved.has(site) || !numeric(peer) || (http3Source && isIP(peer) !== isIP(http3Source))) throw new TypeError('Invalid navigation grant');
    approved.add(site);
    args.push(site, peer);
  }
  return {approved, args};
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

function numeric(address) {
  return text(address, 63) && !address.includes('%') && isIP(address) !== 0;
}

function numericProxy(address) {
  if (!text(address, 63)) return false;
  const parsed = URL.parse(address);
  if (!parsed || parsed.protocol !== 'http:' || parsed.origin !== address) return false;
  const host = parsed.hostname;
  return numeric(host.startsWith('[') ? host.slice(1, -1) : host);
}

function trustFile(path) {
  return text(path, 4095) && isAbsolute(path);
}

// Snapshot these independent permissions before any asynchronous file I/O.
// A misspelled field or incomplete configuration must never select plain HTTPS.
function resolverArguments(config, doq = false) {
  const message = doq ? 'Invalid DoQ grant' : 'Invalid DNSSEC grant';
  const fields = ['peer', 'port', 'identity', 'caFile', doq ? 'source' : 'anchorFile'];
  if (!config || typeof config !== 'object' || Reflect.ownKeys(config).length !== fields.length ||
      !fields.every(field => Object.hasOwn(config, field))) throw new TypeError(message);
  const {peer, port, identity, caFile} = config;
  const transport = doq ? config.source : config.anchorFile;
  if (!numeric(peer) || !Number.isInteger(port) || port < 1 || port > 65535 ||
      !text(identity, 253) || !/^[a-z0-9.-]+$/.test(identity) ||
      identity.split('.').some(label => !label || label.length > 63 || label.startsWith('-') || label.endsWith('-')) ||
      isIP(identity) || URL.parse('https://' + identity)?.hostname !== identity ||
      !trustFile(caFile) || (doq ? !numeric(transport) || isIP(peer) !== isIP(transport) : !trustFile(transport))) throw new TypeError(message);
  return [peer, String(port), identity, caFile, transport];
}

export async function withOrigin(options, run) {
  const {backend, origin, peer, connectProxy, caFile, credentials = 'omit', stylesheets = false, pageCache = false,
    webSockets = false, webSocketProtocol, webSocketDeflate = false, serverEvents = false, profileSocket, profileEventSource, http3Source, http3AlternativePort, signal} = options;
  if (typeof webSocketDeflate !== 'boolean' || (webSocketDeflate &&
      (webSockets !== true || credentials !== 'omit' || profileSocket !== undefined))) {
    throw new TypeError('Invalid WebSocket compression grant');
  }
  if (webSocketProtocol !== undefined && (webSockets !== true || typeof webSocketProtocol !== 'string' ||
      webSocketProtocol.length < 1 || webSocketProtocol.length > 128 || /[^a-zA-Z0-9!#$%&'*+.^_`|~-]/.test(webSocketProtocol))) {
    throw new TypeError('Invalid WebSocket protocol grant');
  }
  const tunnel = connectProxy !== undefined;
  const subscription = profileEventSource !== undefined;
  if (tunnel && (peer !== undefined || 'dnssec' in options || http3Source !== undefined || profileSocket !== undefined ||
      subscription || serverEvents || webSockets || !numericProxy(connectProxy))) throw new TypeError('Invalid proxy grant');
  const resolver = 'dnssec' in options ? resolverArguments(options.dnssec) : undefined;
  if (typeof serverEvents !== 'boolean' || typeof webSockets !== 'boolean' || typeof stylesheets !== 'boolean' || backend !== 'native' || !text(origin, 267) || !origin.startsWith('https://') ||
      (!tunnel && !numeric(peer)) || !trustFile(caFile) || !['omit', 'same-origin'].includes(credentials)) {
    throw new TypeError('Invalid origin grant');
  }
  const http3 = http3Source !== undefined;
  if (http3 && (!text(http3Source, 63) || http3Source.includes('%') ||
      isIP(peer) !== isIP(http3Source) || webSockets)) throw new TypeError('Invalid HTTP/3 grant');
  if (resolver && webSockets) throw new TypeError('Incompatible DNSSEC grant');
  if (serverEvents && (http3 || resolver)) throw new TypeError('Incompatible event stream grant');
  if (subscription && (http3 || resolver || serverEvents || webSockets || stylesheets || profileSocket !== undefined ||
      !text(profileEventSource, 4363) || !profileEventSource.startsWith(origin + '/') ||
      /[\0-\x20#]/.test(profileEventSource) || URL.parse(profileEventSource)?.href !== profileEventSource)) {
    throw new TypeError('Invalid profile event grant');
  }
  const shared = profileSocket !== undefined;
  const http2Socket = options.profileSocketTransport === 'h2';
  if ('profileSocketTransport' in options && (!http2Socket || !shared || credentials !== 'omit' ||
      webSockets || serverEvents || stylesheets)) {
    throw new TypeError('Invalid HTTP/2 profile socket grant');
  }
  if (shared && (http3 || resolver || !text(profileSocket, 4361) ||
      !profileSocket.startsWith('wss://' + origin.slice(8) + '/') ||
      /[\0-\x20#]/.test(profileSocket) || URL.parse(profileSocket)?.href !== profileSocket)) {
    throw new TypeError('Invalid profile socket grant');
  }
  const cors = 'cors' in options ? authorizeCors(origin, options.cors, numeric, http3Source, Boolean(resolver)) : undefined;
  if (cors && (tunnel || (resolver && cors.mode !== 'cors-stream' && cors.mode !== 'cors-refresh') || shared || subscription || stylesheets || serverEvents || webSockets)) {
    throw new TypeError('Incompatible CORS grant');
  }
  const transfer = 'transfer' in options ? authorizeTransfer(origin, options.transfer, http3) : undefined;
  if (transfer && (cors || tunnel || resolver || shared || subscription || stylesheets || serverEvents || webSockets)) {
    throw new TypeError('Incompatible transfer grant');
  }
  if (typeof pageCache !== 'boolean' || (pageCache && (tunnel || serverEvents || webSockets ||
      (http3 && (http3AlternativePort !== undefined || 'doq' in options)) ||
      (resolver && credentials !== 'omit') ||
      (stylesheets && (credentials !== 'omit' || 'navigationOrigins' in options)) ||
      shared || subscription || cors || transfer))) {
    throw new TypeError('Invalid page cache grant');
  }
  const alternate = http3AlternativePort !== undefined;
  const sites = 'navigationOrigins' in options
    ? navigationGrants(origin, options.navigationOrigins, http3Source, stylesheets, pageCache)
    : undefined;
  if (sites && (credentials !== 'omit' || (!pageCache && !http3 && !stylesheets) || resolver || alternate ||
      cors || transfer || shared || subscription || webSockets || serverEvents || tunnel)) {
    throw new TypeError('Incompatible navigation grant');
  }
  if (alternate && (!http3 || resolver || cors || transfer || stylesheets || !Number.isInteger(http3AlternativePort) ||
      http3AlternativePort < 1 || http3AlternativePort > 65535 || http3AlternativePort === Number(URL.parse(origin)?.port || 443))) {
    throw new TypeError('Invalid HTTP/3 alternative grant');
  }
  const doq = 'doq' in options ? resolverArguments(options.doq, true) : undefined;
  if (doq && (!http3 || resolver || alternate || sites || stylesheets || cors || transfer)) {
    throw new TypeError('Incompatible DoQ grant');
  }
  const executable = doq ? quicConfirmed : http3 ? (resolver ? quicValidated : quic) : (resolver ? validated : https);
  if (signal !== undefined && !(signal instanceof AbortSignal)) throw new TypeError('Invalid signal');
  signal?.throwIfAborted();
  if (URL.parse(origin)?.origin !== origin) throw new TypeError('Noncanonical origin grant');
  const revision = 'sha256:' + digest(await readFile(executable));
  signal?.throwIfAborted();
  const args = [origin, tunnel ? connectProxy : peer, caFile, credentials];
  if (tunnel) args.push(stylesheets ? 'proxy-styles' : 'proxy');
  if (resolver) args.push(...resolver);
  if (doq) args.push(...doq);
  const env = {PATH: ''};
  if (http3) {
    args.push(http3Source);
    if (alternate) args.push('alt=' + http3AlternativePort);
    // Only the explicitly selected native QUIC provider needs this path.
    if (process.env.LD_LIBRARY_PATH) env.LD_LIBRARY_PATH = process.env.LD_LIBRARY_PATH;
  }
  if (sites) args.push(...sites.args);
  else if (pageCache && resolver) args.push(stylesheets ? 'signed-styles' : 'signed-cache');
  else if (pageCache) args.push(stylesheets ? 'cached-styles' : 'page-cache');
  if (cors) {
    const signed = cors.mode === 'cors-refresh' ? 'signed-refresh' : 'signed-cors';
    args.push(resolver ? signed : cors.mode);
  }
  if (transfer) args.push(transfer.decoded ? 'decoded-get' : 'transfer');
  if (subscription) args.push('profile-events');
  if (http2Socket) args.push('profile-h2');
  else if (shared) args.push(stylesheets ? 'profile-styles' : 'profile');
  else if (stylesheets && !tunnel && !sites && !pageCache) args.push('styles');
  const child = spawn(executable, args, {env, stdio: ['pipe', 'pipe', 'ignore']});
  const streams = serverEvents && eventSources(executable, origin, peer, caFile);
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
    return decode(origin, result, id, stylesheets, http3, pageCache, sites);
  }

  async function observe(url, reload) {
    if (!active || failed) throw new Error('Origin session ended');
    if (!text(url, 4363)) throw new TypeError('Invalid navigation URL');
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
    const command = encodePages(urls, text);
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
        pagePool(text, submitPages, read, bytes => child.stdin.write(bytes), render, callback),
        exited.then(() => { throw new Error('Origin session ended'); }),
      ]));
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
      return await profileSession(child, read, exited, callback, stop, http2Socket);
    } finally {
      exclusive = false;
    }
  }

  try {
    await guarded(async () => {
      if (cors) child.stdin.write(cors.setup);
      if (transfer) child.stdin.write(transfer.setup);
      if (shared || subscription) {
        const bytes = Buffer.from(subscription ? profileEventSource : profileSocket);
        const size = Buffer.alloc(4);
        size.writeUInt32BE(bytes.length);
        child.stdin.write(Buffer.concat([size, bytes]));
      }
      const protocol = pageCache ? (stylesheets ? 'CHC2' : 'CHC1') : (stylesheets ? 'CHO2' : 'CHO1');
      if (!(await read(4)).equals(Buffer.from(protocol))) throw new Error();
    });
    return await withNative(run, undefined, undefined, {
      load, revision, events: journal.subscribe,
      withPagePool: !doq && !sites && !alternate && !pageCache && !tunnel && !transfer && !cors && !shared && !subscription && !stylesheets && withPagePool,
      loadPages: !doq && !sites && !alternate && !pageCache && !transfer && !cors && !shared && !subscription && !resolver && !stylesheets && loadPages,
      fetchCors: cors?.mode === 'cors' && fetchCors,
      withCorsRange: cors?.mode === 'cors-range' && withCorsReader,
      withCorsPut: cors?.putLimit && ((url, bytes, callback) => withCorsReader(url, callback, bytes)),
      withCorsStream: cors?.stream && withCorsReader,
      clearCorsValidator: cors?.revalidate && clearCorsValidator,
      withCorsEvents: cors?.events && withCorsReader,
      withTransfer: transfer && withTransfer,
      withProfileEvents: subscription && withProfileEvents,
      withProfileSocket: shared && withProfileSocket,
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
