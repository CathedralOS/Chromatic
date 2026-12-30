// Pure startup policy. Take copies of every endpoint, mode and startup
// frame before the launcher reads a worker binary or starts a process.
import {isIP} from 'node:net';
import {isAbsolute} from 'node:path';
import {authorizeTransfer} from './transfer.mjs';
import {authorizeCors} from './cors.mjs';

export function boundedText(value, limit) {
  return typeof value === 'string' && value.length > 0 && value.isWellFormed() &&
    !value.includes('\0') && Buffer.byteLength(value) <= limit;
}

function navigationGrants(origin, peers, http3Source, stylesheets, pageCache) {
  const approved = new Set([origin]);
  const mode = stylesheets ? (pageCache ? 'site-cache-css' : 'site-styles')
    : (http3Source && pageCache ? 'site-cache' : 'sites');
  const args = [mode];
  if (!Array.isArray(peers) || peers.length < 1 || peers.length > 7) throw new TypeError('Invalid navigation grants');
  const count = peers.length;
  for (let siteIndex = 0; siteIndex < count; siteIndex++) {
    const entry = peers[siteIndex];
    if (!entry || Object.keys(entry).length !== 2 || !Object.hasOwn(entry, 'origin') || !Object.hasOwn(entry, 'peer')) {
      throw new TypeError('Invalid navigation grant');
    }
    const {origin: site, peer} = entry;
    if (!boundedText(site, 267) || !site.startsWith('https://') || URL.parse(site)?.origin !== site ||
        approved.has(site) || !numericAddress(peer) || (http3Source && isIP(peer) !== isIP(http3Source))) throw new TypeError('Invalid navigation grant');
    approved.add(site);
    args.push(site, peer);
  }
  return {approved, args};
}

function numericAddress(address) {
  return boundedText(address, 63) && !address.includes('%') && isIP(address) !== 0;
}

function numericProxy(address) {
  if (!boundedText(address, 63)) return false;
  const parsed = URL.parse(address);
  if (!parsed || parsed.protocol !== 'http:' || parsed.origin !== address) return false;
  const host = parsed.hostname;
  return numericAddress(host.startsWith('[') ? host.slice(1, -1) : host);
}

function trustFile(path) {
  return boundedText(path, 4095) && isAbsolute(path);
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
  if (!numericAddress(peer) || !Number.isInteger(port) || port < 1 || port > 65535 ||
      !boundedText(identity, 253) || !/^[a-z0-9.-]+$/.test(identity) ||
      identity.split('.').some(label => !label || label.length > 63 || label.startsWith('-') || label.endsWith('-')) ||
      isIP(identity) || URL.parse('https://' + identity)?.hostname !== identity ||
      !trustFile(caFile) || (doq ? !numericAddress(transport) || isIP(peer) !== isIP(transport) : !trustFile(transport))) throw new TypeError(message);
  return [peer, String(port), identity, caFile, transport];
}

function startupField(value) {
  const bytes = Buffer.from(value);
  const size = Buffer.alloc(4);
  size.writeUInt32BE(bytes.length);
  return Buffer.concat([size, bytes]);
}

function stylesheetAsset(origin, http3Source, asset) {
  if (!asset || typeof asset !== 'object') throw new TypeError('Invalid stylesheet asset grant');
  const names = ['url', 'peer', 'integrity'];
  if ('revalidate' in asset) names.push('revalidate');
  if ('allowLocalSheets' in asset) names.push('allowLocalSheets');
  if (Reflect.ownKeys(asset).length !== names.length || !names.every(name => Object.hasOwn(asset, name))) {
    throw new TypeError('Invalid stylesheet asset grant');
  }
  const revalidate = Object.hasOwn(asset, 'revalidate') ? asset.revalidate : false;
  if (typeof revalidate !== 'boolean') throw new TypeError('Invalid stylesheet revalidation grant');
  const mixed = Object.hasOwn(asset, 'allowLocalSheets') ? asset.allowLocalSheets : false;
  if (typeof mixed !== 'boolean') throw new TypeError('Invalid local stylesheet grant');
  const {url, peer, integrity} = asset;
  const target = boundedText(url, 4096) && URL.parse(url);
  if (!target || target.protocol !== 'https:' || target.origin === origin || target.href !== url ||
      !url.startsWith(target.origin + '/') || url.includes('#') || !numericAddress(peer) ||
      (http3Source && isIP(http3Source) !== isIP(peer)) || typeof integrity !== 'string' ||
      !/^sha256-[A-Za-z0-9+/]{43}=$/.test(integrity)) throw new TypeError('Invalid stylesheet asset grant');
  const pin = Buffer.from(integrity.slice(7), 'base64');
  if (pin.length !== 32 || 'sha256-' + pin.toString('base64') !== integrity) {
    throw new TypeError('Invalid stylesheet integrity grant');
  }
  return {
    mode: mixed ? (revalidate ? 'mixed-refresh' : 'mixed-asset') : (revalidate ? 'refresh-asset' : 'asset-styles'),
    setup: Buffer.concat([startupField(url), startupField(peer), startupField(pin)]),
  };
}

export function authorizeOrigin(options) {
  const {
    backend, origin, peer, connectProxy, caFile, credentials = 'omit', stylesheets = false, pageCache = false,
    webSockets = false, webSocketProtocol, webSocketDeflate = false, serverEvents = false, profileSocket, profileEventSource,
    http3Source, http3AlternativePort, signal,
  } = options;
  if (typeof webSocketDeflate !== 'boolean' || (webSocketDeflate &&
      (webSockets !== true || credentials !== 'omit' || profileSocket !== undefined))) {
    throw new TypeError('Invalid WebSocket compression grant');
  }
  if (webSocketProtocol !== undefined && ((webSockets !== true && !['h2', 'h3'].includes(options.profileSocketTransport)) ||
      typeof webSocketProtocol !== 'string' ||
      webSocketProtocol.length < 1 || webSocketProtocol.length > 128 || /[^a-zA-Z0-9!#$%&'*+.^_`|~-]/.test(webSocketProtocol))) {
    throw new TypeError('Invalid WebSocket protocol grant');
  }
  const tunnel = connectProxy !== undefined;
  const subscription = profileEventSource !== undefined;
  if (tunnel && (peer !== undefined || 'dnssec' in options || http3Source !== undefined || profileSocket !== undefined ||
      subscription || serverEvents || webSockets || !numericProxy(connectProxy))) throw new TypeError('Invalid proxy grant');
  const resolver = 'dnssec' in options ? resolverArguments(options.dnssec) : undefined;
  if (typeof serverEvents !== 'boolean' || typeof webSockets !== 'boolean' || typeof stylesheets !== 'boolean' || backend !== 'native' || !boundedText(origin, 267) || !origin.startsWith('https://') ||
      (!tunnel && !numericAddress(peer)) || !trustFile(caFile) || !['omit', 'same-origin'].includes(credentials)) {
    throw new TypeError('Invalid origin grant');
  }
  const http3 = http3Source !== undefined;
  if (http3 && (!boundedText(http3Source, 63) || http3Source.includes('%') ||
      isIP(peer) !== isIP(http3Source) || webSockets)) throw new TypeError('Invalid HTTP/3 grant');
  if (resolver && webSockets) throw new TypeError('Incompatible DNSSEC grant');
  if (serverEvents && (resolver || 'doq' in options || http3AlternativePort !== undefined)) {
    throw new TypeError('Incompatible event stream grant');
  }
  if (subscription && (http3AlternativePort !== undefined || 'doq' in options || resolver ||
      serverEvents || webSockets || stylesheets || profileSocket !== undefined ||
      !boundedText(profileEventSource, 4363) || !profileEventSource.startsWith(origin + '/') ||
      /[\0-\x20#]/.test(profileEventSource) || URL.parse(profileEventSource)?.href !== profileEventSource)) {
    throw new TypeError('Invalid profile event grant');
  }
  const shared = profileSocket !== undefined;
  const http2Socket = options.profileSocketTransport === 'h2';
  const http3Socket = options.profileSocketTransport === 'h3';
  const extendedSocket = http2Socket || http3Socket;
  if ('profileSocketTransport' in options && (!extendedSocket || !shared ||
      webSockets || serverEvents || stylesheets || http3 !== http3Socket ||
      http3AlternativePort !== undefined || 'doq' in options)) {
    throw new TypeError('Invalid extended profile socket grant');
  }
  if (shared && (http3 !== http3Socket || resolver || !boundedText(profileSocket, 4361) ||
      !profileSocket.startsWith('wss://' + origin.slice(8) + '/') ||
      /[\0-\x20#]/.test(profileSocket) || URL.parse(profileSocket)?.href !== profileSocket)) {
    throw new TypeError('Invalid profile socket grant');
  }
  const cors = 'cors' in options ? authorizeCors(origin, options.cors, numericAddress, http3Source, Boolean(resolver)) : undefined;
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
      shared || subscription || cors || transfer))) {
    throw new TypeError('Invalid page cache grant');
  }
  const asset = 'stylesheetAsset' in options;
  if (asset && (!pageCache || !stylesheets || 'navigationOrigins' in options || resolver || credentials !== 'omit')) throw new TypeError('Invalid stylesheet asset grant');
  const sheet = asset ? stylesheetAsset(origin, http3Source, options.stylesheetAsset) : undefined;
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
  const tcpFallback = options.http3Fallback === 'tcp';
  if ('http3Fallback' in options && (!tcpFallback || !http3 || credentials !== 'omit' ||
      resolver || doq || alternate || sites || stylesheets || pageCache || shared || subscription ||
      webSockets || serverEvents || cors || transfer || tunnel)) {
    throw new TypeError('Invalid HTTP/3 fallback grant');
  }
  if (signal !== undefined && !(signal instanceof AbortSignal)) throw new TypeError('Invalid signal');
  signal?.throwIfAborted();
  if (URL.parse(origin)?.origin !== origin) throw new TypeError('Noncanonical origin grant');

  // The worker also checks the exact argument count and ordering for each
  // mode. Keep the choice of worker, startup word and setup bytes together.
  const args = [origin, tunnel ? connectProxy : peer, caFile, credentials];
  if (tunnel) args.push(stylesheets ? 'proxy-styles' : 'proxy');
  if (resolver) args.push(...resolver);
  if (doq) args.push(...doq);
  if (http3) {
    args.push(http3Source);
    if (tcpFallback) args.push('quic-first');
    if (alternate) args.push('alt=' + http3AlternativePort);
  }
  if (sites) args.push(...sites.args);
  else if (sheet) args.push(sheet.mode);
  else if (pageCache && resolver) args.push(stylesheets ? 'signed-styles' : 'signed-cache');
  else if (pageCache && stylesheets) args.push(credentials === 'omit' ? 'cached-styles' : 'private-styles');
  else if (pageCache) args.push('page-cache');
  if (cors) {
    const signed = cors.mode === 'cors-refresh' ? 'signed-refresh' : 'signed-cors';
    args.push(resolver ? signed : cors.mode);
  }
  if (transfer) args.push(transfer.decoded ? 'decoded-get' : 'transfer');
  if (subscription) args.push('profile-events');
  const negotiate = extendedSocket && webSocketProtocol !== undefined;
  if (extendedSocket) args.push((credentials === 'omit' ? 'profile-' : 'private-') +
    (http3Socket ? 'h3' : 'h2') + (negotiate ? '-sub' : ''));
  else if (shared) args.push(stylesheets ? 'profile-styles' : 'profile');
  else if (stylesheets && !tunnel && !sites && !pageCache) args.push('styles');

  const worker = tcpFallback ? 'quicSelection' : doq ? 'quicConfirmed' : http3 ? (resolver ? 'quicValidated' : 'quic') : (resolver ? 'validated' : 'https');
  const protocol = pageCache ? (stylesheets ? 'CHC2' : 'CHC1') : (stylesheets ? 'CHO2' : 'CHO1');
  const setup = negotiate ? Buffer.concat([startupField(profileSocket), startupField(webSocketProtocol)])
    : shared || subscription ? startupField(subscription ? profileEventSource : profileSocket)
    : cors?.setup ?? transfer?.setup ?? sheet?.setup;

  // Pools require direct transport. Ordered batches can use an explicit
  // proxy, while signed profiles revalidate authority between page loads.
  const independentPages = !tcpFallback && !doq && !sites && !alternate && !pageCache && !transfer && !cors &&
    !shared && !subscription && !stylesheets;
  return Object.freeze({
    worker, args: Object.freeze(args), setup, protocol, signal,
    origin, peer, caFile, http3, http3Source, tcpFallback, sites, pageCache, stylesheets, cors, transfer,
    serverEvents, webSockets, webSocketProtocol, webSocketDeflate, extendedSocket,
    allowProfileSocket: shared, allowProfileEvents: subscription,
    allowLinkedPool: pageCache && stylesheets && !resolver && !sites && !sheet,
    allowPagePool: independentPages && !tunnel, allowOrderedPages: independentPages && !resolver,
  });
}
