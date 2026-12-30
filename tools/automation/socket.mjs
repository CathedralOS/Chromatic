// The default connection has a private worker. A profile connection holds
// exclusive ownership of the navigation channel until a clean close.
// Only the adapter writes to the child's local command stream.
import {spawn} from 'node:child_process';
import {reader} from './reader.mjs';

function runSocket(executable, origin, peer, caFile, address, run, protocol, deflate) {
  const child = spawn(executable, [origin, peer, caFile, 'socket'],
    {env: {PATH: ''}, stdio: ['pipe', 'pipe', 'ignore']});
  const exited = new Promise(resolve => child.once('close', resolve));
  return exchangeSocket(child, reader(child.stdout), exited, run, address, {protocol, deflate});
}

export function profileSession(child, read, exited, run, stop, extended = false, protocol = '') {
  return exchangeSocket(child, read, exited, run, undefined, {stop, protocol, limit: extended ? 4096 : 16384}).session();
}

function exchangeSocket(child, read, exited, run, address, {stop, protocol = '', deflate = false, limit = 16384}) {
  const shared = address === undefined;
  const closed = Promise.withResolvers();
  const open = Promise.withResolvers();
  const failed = Promise.withResolvers();
  const inbox = [];
  let active = false;
  let closing = false;
  let stopped = false;
  let sender;
  let receiver;

  function abort() {
    if (stopped) return;
    stopped = true;
    active = false;
    if (shared) stop();
    else child.kill('SIGKILL');
    const error = new Error('WebSocket session failed or stopped');
    failed.reject(error);
    sender?.reject(error);
    receiver?.reject(error);
  }

  const watchdog = setTimeout(abort, 305000);
  child.on('error', abort);
  child.stdin.on('error', abort);
  child.stdout.on('error', abort);

  async function observe() {
    const first = await read(3);
    if (!first.equals(Buffer.alloc(3))) throw new Error();
    active = true;
    open.resolve();
    for (;;) {
      const header = await read(3);
      const payloadLength = header.readUInt16BE(1);
      if (shared && closing && header[0] === 4 && !payloadLength) {
        closed.resolve(0);
        return;
      }
      if (header[0] === 3 && !payloadLength && sender) {
        sender.resolve();
        sender = undefined;
        continue;
      }
      if (![1, 2].includes(header[0]) || payloadLength > limit || inbox.length >= 16) throw new Error();
      const bytes = await read(payloadLength);
      const value = header[0] === 1 ?
        new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes) : bytes;
      if (receiver) {
        receiver.resolve(value);
        receiver = undefined;
      } else inbox.push(value);
    }
  }

  function check() {
    if (stopped || !active || closing) throw new Error('WebSocket session ended');
  }

  const socket = Object.freeze({
    protocol,
    deflate,
    async send(value) {
      check();
      if (sender) throw new Error('Another send is pending');
      const text = typeof value === 'string';
      if (text ? !value.isWellFormed() : !(value instanceof Uint8Array)) {
        throw new TypeError('Expected text or bytes');
      }
      if (Buffer.byteLength(value) > limit) throw new RangeError(`Message exceeds ${limit / 1024} KiB`);
      const bytes = Buffer.from(value);
      const header = Buffer.alloc(3);
      header[0] = text ? 1 : 2;
      header.writeUInt16BE(bytes.length, 1);
      sender = Promise.withResolvers();
      child.stdin.write(Buffer.concat([header, bytes]));
      return sender.promise;
    },
    async receive() {
      check();
      if (receiver) throw new Error('Another receive is pending');
      if (inbox.length) return inbox.shift();
      receiver = Promise.withResolvers();
      return receiver.promise;
    },
  });

  async function session() {
    try {
      if (shared) {
        child.stdin.write(Buffer.from([0, 0, 255, 255]));
      } else {
        const bytes = Buffer.from(address);
        const header = Buffer.alloc(4);
        header.writeUInt32BE(bytes.length);
        if (protocol || deflate) {
          const offer = Buffer.alloc(4 + protocol.length);
          offer.writeUInt32BE((deflate ? 16384 : 8192) + protocol.length);
          offer.write(protocol, 4, 'ascii');
          child.stdin.write(offer);
        }
        child.stdin.write(Buffer.concat([header, bytes]));
      }
      observe().catch(() => { if (shared || !closing) abort(); });
      await Promise.race([open.promise, failed.promise]);
      const result = await Promise.race([run(socket), failed.promise]);
      if (sender || receiver) throw new Error('Pending WebSocket operation at callback return');
      check();
      closing = true;
      child.stdin.write(Buffer.from([4, 0, 0]));
      const grace = setTimeout(abort, 2500);
      try {
        if (await Promise.race([shared ? closed.promise : exited, failed.promise]) !== 0) throw new Error('WebSocket close failed');
        stopped = true;
        return result;
      } finally {
        clearTimeout(grace);
      }
    } finally {
      if (!stopped) abort();
      clearTimeout(watchdog);
      child.off('error', abort);
      child.stdin.off('error', abort);
      child.stdout.off('error', abort);
      if (!shared) await exited;
    }
  }
  return {abort, session, exited};
}

export function socketGroup(executable, origin, peer, caFile, protocol, deflate) {
  const children = new Set();
  let ended = false;
  function abort() {
    ended = true;
    for (const child of children) child.abort();
  }
  return {
    async withSocket(url, run) {
      if (ended) throw new Error('Origin session ended');
      if (children.size >= 4) throw new Error('WebSocket connection limit reached');
      if (typeof run !== 'function' || typeof url !== 'string' || !url.isWellFormed() ||
          !url.startsWith('wss://' + origin.slice(8) + '/') || /[\0-\x20#]/.test(url) ||
          Buffer.byteLength(url) > 4606) throw new TypeError('Invalid WebSocket request');
      const child = runSocket(executable, origin, peer, caFile, url, run, protocol, deflate);
      children.add(child);
      try {
        return await child.session();
      } finally {
        children.delete(child);
      }
    },
    abort,
    async shutdown() {
      abort();
      await Promise.all([...children].map(child => child.exited));
    },
  };
}
