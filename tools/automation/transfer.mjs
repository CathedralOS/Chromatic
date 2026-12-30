// One trusted startup operation. Runtime page input cannot choose a method,
// a new URL or a different body producer.
export function authorizeTransfer(origin, grant, http3) {
  if (!grant || typeof grant !== 'object' || Array.isArray(grant)) throw new TypeError('Invalid transfer grant');
  const {method, url} = grant;
  const methodCode = ['GET', 'POST', 'PUT'].indexOf(method) + 1;
  const fields = method === 'GET' ? ['method', 'url'] : ['method', 'url', 'length', 'provide'];
  const decoded = http3 && method === 'GET' && Object.hasOwn(grant, 'decode') && grant.decode === true;
  if (decoded) fields.push('decode');
  const target = typeof url === 'string' && url.length <= 4363 && URL.parse(url);
  if (!methodCode || Reflect.ownKeys(grant).length !== fields.length ||
      !fields.every(key => Object.hasOwn(grant, key)) || !target || target.origin !== origin ||
      target.href !== url || !url.startsWith(origin + '/') || url.includes('#')) {
    throw new TypeError('Invalid transfer grant');
  }
  const length = method === 'GET' ? 0 : grant.length;
  const provide = method === 'GET' ? null : grant.provide;
  if (method !== 'GET' && (!Number.isInteger(length) || length <= 0 || length > 16777216 ||
      typeof provide !== 'function')) throw new TypeError('Invalid transfer source');
  const address = Buffer.from(url);
  const setup = Buffer.alloc(9 + address.length);
  setup.writeUInt32BE(address.length);
  address.copy(setup, 4);
  setup[4 + address.length] = methodCode;
  setup.writeUInt32BE(length, 5 + address.length);
  return Object.freeze({url, length, provide, decoded, setup});
}

async function frame(read) {
  const header = await read(3);
  const size = header.readUInt16BE(1);
  if (size > 2052) throw new Error('Oversized transfer frame');
  return {tag: header[0], bytes: await read(size)};
}

async function upload(read, send, {length, provide}) {
  let offset = 0;
  while (true) {
    const {tag, bytes} = await frame(read);
    if (tag === 1 && bytes.length >= 4 && offset === length) {
      const status = bytes.readUInt32BE();
      if (status < 200 || status >= 300) throw new Error('Invalid transfer status');
      return {status, contentType: bytes.length === 4 ? null : bytes.toString('latin1', 4)};
    }
    if (tag !== 3 || bytes.length !== 8 || !provide || bytes.readUInt32BE() !== offset) {
      throw new Error('Transfer refused or failed');
    }
    const capacity = bytes.readUInt32BE(4);
    if (capacity < 1 || capacity > 8192 || capacity > length - offset) throw new Error('Invalid upload window');
    const part = await provide(offset, capacity);
    if (!(part instanceof Uint8Array) || !part.length || part.length > capacity) throw new Error('Invalid upload chunk');
    const message = Buffer.alloc(2 + part.length);
    message.writeUInt16BE(part.length);
    message.set(part, 2);
    offset += part.length;
    send(message);
  }
}

export async function transferSession(read, send, grant, run) {
  send(Buffer.of(0, 0, 255, 252));
  const metadata = await upload(read, send, grant);
  return consumeBody(read, send, metadata, run);
}

// One outstanding frame for either a transfer or a shared CORS response.
// Only the transport-specific reader can validate and publish the head.
export async function consumeBody(read, send, metadata, run, progress) {
  let pending = false;
  let finished = false;
  let revoked = false;
  let received = 0;

  async function advance(accept) {
    if (revoked) throw new Error('Transfer scope ended');
    if (pending) throw new Error('A read is already pending');
    if (finished) return {done: true};
    pending = true;
    try {
      // Acknowledge the previous frame only when the caller wants more.
      send(Buffer.of(Number(accept)));
      const {tag, bytes} = await frame(read);
      if (revoked) throw new Error('Transfer scope ended');
      // Only the range reader can accept a continuation. It is emitted
      // after the worker verifies all bytes and retains the validator.
      const more = progress && accept && tag === 7;
      if ((more || tag === (accept ? 4 : 6)) && !bytes.length) {
        if (progress) {
          progress.complete = accept;
          progress.more = more;
        }
        finished = true;
        return {done: true};
      }
      received += bytes.length;
      if (!accept || tag !== 2 || !bytes.length || bytes.length > 2048 || received > 16777216) {
        throw new Error('Transfer interrupted');
      }
      return {done: false, value: Uint8Array.from(bytes)};
    } catch (error) {
      revoked = true;
      throw error;
    } finally {
      pending = false;
    }
  }

  const body = Object.freeze({
    [Symbol.asyncIterator]() { return this; },
    next: () => advance(true),
    return: () => advance(false),
  });
  try {
    const result = await run(Object.freeze({...metadata, body}));
    if (!finished) await body.return();
    return result;
  } finally {
    revoked = true;
  }
}
