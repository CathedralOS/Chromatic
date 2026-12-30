// One child per subscription. Pull complete records directly from the
// bounded stdout reader. Never queue an unbounded list of JS events.
import {spawn} from 'node:child_process';
import {reader} from './reader.mjs';

async function readEvent(read, origin) {
  const decoder = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true});
  async function field(tag, limit, header) {
    const length = header.readUInt16BE(1);
    if (header[0] !== tag || length > limit) throw new Error('Invalid event frame');
    return decoder.decode(await read(length));
  }
  const header = await read(3);
  if (header.equals(Buffer.alloc(3))) return {done: true};
  const lastEventId = await field(1, 1024, header);
  const type = await field(2, 256, await read(3));
  const data = await field(3, 8192, await read(3));
  return {done: false, value: Object.freeze({lastEventId, type, data, origin})};
}

// The navigation worker is reusable only after a terminal 204. If the
// caller leaves earlier, unread frames must never become page replies.
export async function profileEvents(read, origin, callback, stop, waitForSharing = false) {
  // A cross-origin callback cannot observe a rejected response. Wait
  // for the first permitted event or a terminal, shared 204.
  let first = waitForSharing ? await readEvent(read, origin) : null;
  let pending = false;
  let closed = false;
  let complete = first?.done ?? false;
  const events = Object.freeze({
    [Symbol.asyncIterator]() { return this; },
    async next() {
      if (closed) throw new Error('Profile event scope ended');
      if (pending) throw new Error('Another event read is pending');
      if (complete) return {done: true};
      pending = true;
      try {
        const event = first ?? await readEvent(read, origin);
        first = null;
        if (closed) throw new Error('Profile event scope ended');
        complete = event.done;
        return event;
      } catch (error) {
        closed = true;
        stop();
        throw error;
      } finally {
        pending = false;
      }
    },
    async return() {
      closed = true;
      if (!complete) stop();
      return {done: true};
    },
  });
  try {
    return await callback(events);
  } finally {
    closed = true;
    if (!complete) stop();
  }
}

function subscribe(executable, origin, peer, caFile, source, url, signal, remove) {
  const env = {PATH: ''};
  if (source && process.env.LD_LIBRARY_PATH) env.LD_LIBRARY_PATH = process.env.LD_LIBRARY_PATH;
  const profile = source ? ['omit', source, 'events'] : ['events'];
  const child = spawn(executable, [origin, peer, caFile, ...profile],
    {env, stdio: ['pipe', 'pipe', 'ignore']});
  const exited = new Promise(resolve => child.once('close', resolve));
  const read = reader(child.stdout);
  let stopped = false;
  let aborted = false;
  let reading = false;
  const watchdog = setTimeout(abort, 305000);

  function stop() {
    if (!stopped) {
      stopped = true;
      clearTimeout(watchdog);
      signal?.removeEventListener('abort', abort);
      child.kill('SIGKILL');
      // A reader might have stopped with a partial frame still buffered.
      child.stdout.destroy();
      exited.then(() => remove(handle));
    }
    return exited;
  }

  function abort() {
    if (!stopped) aborted = true;
    stop();
  }

  const iterator = Object.freeze({
    [Symbol.asyncIterator]() { return this; },
    async next() {
      if (reading) throw new Error('Another event read is pending');
      if (aborted) throw new Error('Event stream aborted');
      if (stopped) return {done: true};
      reading = true;
      try {
        const event = await readEvent(read, origin);
        if (stopped) throw new Error();
        if (event.done) {
          if (await exited !== 0 || stopped) throw new Error();
          await stop();
        }
        return event;
      } catch {
        abort();
        await exited;
        throw new Error('Event stream failed or stopped');
      } finally {
        reading = false;
      }
    },
    async return() {
      await stop();
      return {done: true};
    },
  });

  const handle = {iterator, abort, exited};
  child.on('error', abort);
  child.stdin.on('error', abort);
  child.stdout.on('error', abort);
  signal?.addEventListener('abort', abort, {once: true});
  const address = Buffer.from(url);
  const size = Buffer.alloc(4);
  size.writeUInt32BE(address.length);
  child.stdin.end(Buffer.concat([size, address]));
  return handle;
}

export function eventSources(executable, origin, peer, caFile, source) {
  const active = new Set();
  let closed = false;
  function abort() {
    closed = true;
    for (const child of active) child.abort();
  }
  return {
    open(url, {signal} = {}) {
      if (closed) throw new Error('Origin session ended');
      if (active.size >= 4) throw new Error('Event stream limit reached');
      if (signal !== undefined && !(signal instanceof AbortSignal)) throw new TypeError('Invalid signal');
      signal?.throwIfAborted();
      if (typeof url !== 'string' || !url.isWellFormed() || !url.startsWith(origin + '/') ||
          /[\0-\x20#]/.test(url) || Buffer.byteLength(url) > 4363 ||
          (source && URL.parse(url)?.href !== url)) throw new TypeError('Invalid event URL');
      const child = subscribe(executable, origin, peer, caFile, source, url, signal, handle => active.delete(handle));
      active.add(child);
      return child.iterator;
    },
    abort,
    async shutdown() {
      abort();
      await Promise.all([...active].map(child => child.exited));
    },
  };
}
