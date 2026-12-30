import {types} from 'node:util';
import {isIP} from 'node:net';
import {consumeBody} from './transfer.mjs';

function rangeFrame(range, allowOptions) {
  const keys = ['first', 'last', 'partSize'];
  if (!range || typeof range !== 'object' || Array.isArray(range) ||
      Reflect.ownKeys(range).length !== keys.length || !keys.every(key => Object.hasOwn(range, key))) {
    throw new TypeError('Invalid CORS range grant');
  }
  const {first, last, partSize} = range;
  if (![first, last, partSize].every(Number.isSafeInteger) || first < 0 || last < first ||
      last - first >= 268435456 || partSize < 1 || partSize > 16777216 || last - first >= partSize * 1023 ||
      (!allowOptions && last - first >= partSize)) throw new TypeError('Invalid CORS range grant');
  const bounds = Buffer.alloc(20);
  bounds.writeBigUInt64BE(BigInt(first));
  bounds.writeBigUInt64BE(BigInt(last), 8);
  bounds.writeUInt32BE(partSize, 16);
  return bounds;
}

function targetURL(source, url, peer, allowOptions, numeric, http3Source) {
  const target = typeof url === 'string' && url.length <= 4363 && URL.parse(url);
  if (!target || target.protocol !== 'https:' || target.origin === source || target.href !== url ||
      !url.startsWith(target.origin + '/') || url.includes('#') || !numeric(peer) ||
      typeof allowOptions !== 'boolean' || (http3Source && isIP(peer) !== isIP(http3Source))) {
    throw new TypeError('Invalid CORS grant');
  }
  return target;
}

function field(bytes) {
  const length = Buffer.alloc(4);
  length.writeUInt32BE(bytes.length);
  return [length, bytes];
}

function redirectFrames(source, initial, redirects, requestedWith, numeric, http3Source, requiredOrigin) {
  const count = Array.isArray(redirects) ? redirects.length : 0;
  if (!Number.isInteger(count) || count < 1 || count > 5) {
    throw new TypeError('Invalid CORS redirect grant');
  }
  const visited = new Set([initial]);
  const frames = [Buffer.of(0, 0, 0, count)];
  for (let routeIndex = 0; routeIndex < count; routeIndex++) {
    const entry = redirects[routeIndex];
    if (!entry || typeof entry !== 'object' || Array.isArray(entry) || Reflect.ownKeys(entry).length !== 3 ||
        !['url', 'peer', 'allowOptions'].every(key => Object.hasOwn(entry, key))) {
      throw new TypeError('Invalid CORS redirect grant');
    }
    const {url, peer, allowOptions} = entry;
    const target = targetURL(source, url, peer, allowOptions, numeric, http3Source);
    if (requiredOrigin && (target.origin !== requiredOrigin || (routeIndex + 1 === count && !allowOptions))) {
      throw new TypeError('Invalid conditional CORS redirect grant');
    }
    if (visited.has(url) || (requestedWith && !allowOptions)) throw new TypeError('Invalid CORS redirect grant');
    visited.add(url);
    frames.push(...field(Buffer.from(url)), ...field(Buffer.from(peer)), ...field(Buffer.of(Number(allowOptions))));
  }
  return frames;
}

// The destination is a trusted setup input. Copy the complete grant ahead
// of any asynchronous operation. Runtime reads only send a control word.
export function authorizeCors(source, grant, numeric, http3Source, signed) {
  const fields = ['url', 'peer', 'allowOptions', 'requestedWith', 'stream', 'events', 'preflightCache', 'putLimit', 'range', 'redirects', 'revalidate'];
  if (!grant || typeof grant !== 'object' || Array.isArray(grant) ||
      Reflect.ownKeys(grant).some(key => !fields.includes(key)) ||
      !fields.slice(0, 3).every(key => Object.hasOwn(grant, key))) throw new TypeError('Invalid CORS grant');
  const {url, peer, allowOptions} = grant;
  const stream = Object.hasOwn(grant, 'stream');
  if (stream && grant.stream !== true) throw new TypeError('Invalid CORS stream grant');
  const events = Object.hasOwn(grant, 'events');
  if (events && (grant.events !== true || stream || allowOptions || Object.hasOwn(grant, 'requestedWith'))) {
    throw new TypeError('Invalid CORS event grant');
  }
  const requestedWith = Object.hasOwn(grant, 'requestedWith') ? grant.requestedWith : '';
  const cached = Object.hasOwn(grant, 'preflightCache');
  if (cached && (grant.preflightCache !== true || !stream || !allowOptions || !requestedWith)) {
    throw new TypeError('Invalid CORS preflight cache grant');
  }
  const revalidate = Object.hasOwn(grant, 'revalidate');
  const follows = Object.hasOwn(grant, 'redirects');
  if (revalidate && (grant.revalidate !== true || !stream || cached || Object.hasOwn(grant, 'requestedWith') ||
      (follows ? signed : !allowOptions))) {
    throw new TypeError('Invalid CORS revalidation grant');
  }
  const put = Object.hasOwn(grant, 'putLimit');
  const putLimit = put ? grant.putLimit : 0;
  if (put && (!Number.isInteger(putLimit) || putLimit < 1 || putLimit > 65536 ||
      !allowOptions || stream || cached || events || Object.hasOwn(grant, 'requestedWith'))) {
    throw new TypeError('Invalid CORS PUT grant');
  }
  const range = Object.hasOwn(grant, 'range');
  if (range && (put || stream || cached || events || Object.hasOwn(grant, 'requestedWith'))) {
    throw new TypeError('Invalid CORS range grant');
  }
  const target = targetURL(source, url, peer, allowOptions, numeric, http3Source);
  if (typeof requestedWith !== 'string' || !/^[\x20-\x7e]{0,256}$/.test(requestedWith) ||
      requestedWith.trim() !== requestedWith) throw new TypeError('Invalid CORS grant');
  if (signed && requestedWith && !allowOptions) throw new TypeError('Incompatible CORS grant');
  const fieldsToSend = [Buffer.from(url), Buffer.from(peer), Buffer.of(Number(allowOptions)), Buffer.from(requestedWith)];
  const frames = fieldsToSend.flatMap(field);
  let mode = 'cors';
  if (follows) {
    if (!stream || cached || (requestedWith && !allowOptions)) throw new TypeError('Invalid CORS redirect grant');
    mode = revalidate ? 'cors-follow-tag' : 'cors-follow';
    frames.push(...redirectFrames(source, url, grant.redirects, requestedWith, numeric, http3Source,
      revalidate ? target.origin : undefined));
  } else if (range) {
    mode = 'cors-range';
    frames.push(rangeFrame(grant.range, allowOptions));
  } else if (put) {
    mode = 'cors-put';
    const maximum = Buffer.alloc(4);
    maximum.writeUInt32BE(putLimit);
    frames.push(maximum);
  } else if (events) mode = 'cors-events';
  else if (cached) mode = 'cors-permit';
  else if (revalidate) mode = 'cors-refresh';
  else if (stream) mode = 'cors-stream';
  return Object.freeze({url, peer, setup: Buffer.concat(frames), stream, events, mode, putLimit, revalidate, destination: target.origin});
}

export async function readCors(read) {
  const envelope = await read(5);
  const size = envelope.readUInt32BE(1);
  if (envelope[0] === 1 && !size) return null;
  if (envelope[0] || size < 8 || size > 8 + 8192 + 65536) throw new Error('Invalid CORS response');
  const metadata = await read(8);
  const status = metadata.readUInt32BE();
  const fieldLength = metadata.readUInt32BE(4);
  const bodyLength = size - 8 - fieldLength;
  if (status < 200 || status > 599 || (status >= 300 && status < 400) ||
      fieldLength > 8192 || bodyLength < 0 || bodyLength > 65536) throw new Error('Invalid CORS metadata');
  const headers = filteredHeaders(await read(fieldLength));
  return Object.freeze({status, headers, body: Uint8Array.from(await read(bodyLength))});
}

function filteredHeaders(fields) {
  const lines = fields.toString('latin1').split('\r\n');
  if (lines.pop() !== '' || lines.length > 64) throw new Error('Invalid CORS headers');
  const headers = lines.map(line => {
    const colon = line.indexOf(':');
    const name = line.slice(0, colon).toLowerCase();
    if (colon <= 0 || name === 'set-cookie' || name === 'set-cookie2') throw new Error('Invalid CORS field');
    return Object.freeze([name, line.slice(colon + 1).trim()]);
  });
  return Object.freeze(headers);
}

// Copy before joining the navigation queue. A mutable caller view
// cannot replace the granted body while the page operation is pending.
export function putCommand(bytes, maximum) {
  if (!types.isUint8Array(bytes)) throw new TypeError('Expected a Uint8Array body');
  // Read the actual view size even if a subclass shadows byteLength.
  const length = Reflect.get(Uint8Array.prototype, 'byteLength', bytes);
  if (!Number.isInteger(length) || length < 1 || length > maximum) throw new RangeError('PUT body outside grant');
  const packet = Buffer.alloc(8 + length);
  packet.writeUInt32BE(65533);
  packet.writeUInt32BE(length, 4);
  packet.set(bytes, 8);
  return packet;
}

// A refusal has no status or fields. Only a valid head enters the
// callback scope. After that, a failure may follow a decoded prefix.
export async function corsSession(read, send, run, command = Buffer.of(0, 0, 255, 253), mode) {
  send(command);
  const header = await read(3);
  const length = header.readUInt16BE(1);
  if (header[0] === 5 && !length) return null;
  if (header[0] !== 1 || length < 4 || length > 8196) throw new Error('Invalid CORS head');
  const metadata = await read(length);
  const status = metadata.readUInt32BE();
  const range = mode === 'cors-range';
  const validated = (mode === 'cors-refresh' || mode === 'cors-follow-tag') && status === 304;
  if (status < 200 || status > 599 || (status >= 300 && status < 400 && !validated)) throw new Error('Invalid CORS status');
  const headers = filteredHeaders(metadata.subarray(4));
  if (range && status !== 206) throw new Error('Invalid partial response');
  const progress = range ? {complete: false, more: false} : undefined;
  const value = await consumeBody(read, send, {status, headers}, run, progress);
  return Object.freeze({value, ...progress});
}
