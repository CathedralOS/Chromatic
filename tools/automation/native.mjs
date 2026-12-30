// Trusted offline fixtures on Linux. The native process owns its DOM for
// the entire page lifetime. Page bytes never become arguments or commands.
import {controlSnapshots} from './controls.mjs';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

const executable = fileURLToPath(new URL('../../build/chromatic', import.meta.url));
const maxInput = 1024 * 1024;
const maxPayload = 2 * 1024 * 1024;
const signature = Buffer.from('89504e470d0a1a0a', 'hex');

async function fingerprint() {
  const bytes = await readFile(executable);
  return 'sha256:' + createHash('sha256').update(bytes).digest('hex');
}

// A frame may cross any number of stream chunks. Retain only the unread
// suffix of the current chunk in addition to the bounded response.
function reader(stream) {
  const chunks = stream[Symbol.asyncIterator]();
  let buffer = Buffer.alloc(0);
  return async size => {
    const bytes = Buffer.allocUnsafe(size);
    let offset = 0;
    while (offset < size) {
      if (!buffer.length) {
        const {value, done} = await chunks.next();
        if (done) throw new Error('Truncated native response');
        buffer = value;
      }
      const count = buffer.copy(bytes, offset);
      offset += count;
      buffer = buffer.subarray(count);
    }
    return bytes;
  };
}

async function openSession(documents, assertActive, html) {
  const child = spawn(executable, ['session'], {env: {PATH: ''}, stdio: ['pipe', 'pipe', 'ignore']});
  const read = reader(child.stdout);
  const snapshots = controlSnapshots();
  const exited = new Promise(resolve => child.once('close', status => {
    snapshots.clear();
    resolve(status);
  }));
  let failure;
  let closed = false;
  let queue = Promise.resolve();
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

  function enqueue(task) {
    const result = queue.then(async () => {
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
    });
    queue = result.catch(() => {});
    return result;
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

  async function activate(handle, command) {
    const request = Buffer.alloc(5);
    request[0] = command.charCodeAt(0);
    request.writeUInt32BE(snapshots.checkbox(handle), 1);
    const response = await exchange(request);
    if (!response) throw new Error('Unsupported native control geometry');
    if (response.length) throw new Error('Unexpected activation response');
  }

  function unsupported() {
    return enqueue(() => { throw new Error('Unsupported native operation'); });
  }

  const page = {
    snapshot: () => enqueue(async () => {
      const payload = await exchange('S');
      if (!payload) throw new Error('Unsupported native control projection');
      return snapshots.decode(payload);
    }),
    click: handle => enqueue(() => activate(handle, 'C')),
    press: (handle, code) => enqueue(() => {
      if (code !== 'Space') throw new TypeError('Unsupported key');
      return activate(handle, 'K');
    }),
    insertText: unsupported,
    screenshot: () => enqueue(async () => {
      const png = await exchange('P');
      if (!png) throw new Error('Unsupported native layout');
      if (png.length < 33 || !png.subarray(0, 8).equals(signature) ||
          png.readUInt32BE(16) !== 800 || png.readUInt32BE(20) !== 600) {
        throw new Error('Unexpected native screenshot');
      }
      return png;
    }),
    close: () => enqueue(async () => {
      closed = true;
      child.stdin.end('Q');
      const status = await exited;
      documents.delete(stop);
      if (status !== 0) throw new Error('Native document failed to close');
    }),
  };

  try {
    const length = Buffer.byteLength(html);
    const request = Buffer.allocUnsafe(4 + length);
    request.writeUInt32BE(length);
    request.write(html, 4);
    const ready = await enqueue(() => exchange(request));
    if (ready?.length !== 0) throw new Error('Native document did not open');
    return page;
  } catch (error) {
    await stop();
    throw error;
  }
}

export async function withNative(run) {
  const revision = await fingerprint();
  const documents = new Set();
  let active = true;
  function assertActive() {
    if (!active) throw new Error('Browser session ended');
  }
  async function open(html) {
    assertActive();
    if (typeof html !== 'string') throw new TypeError('Expected a static HTML string');
    if (Buffer.byteLength(html) > maxInput) throw new RangeError('Native fixture exceeds 1 MiB');
    if (await fingerprint() !== revision) throw new Error('Native executable changed');
    assertActive();
    return openSession(documents, assertActive, html);
  }
  try {
    return await run({backend: 'native', version: 'Chromatic/experimental', revision, open});
  } finally {
    active = false;
    await Promise.all([...documents].map(stop => stop()));
  }
}
