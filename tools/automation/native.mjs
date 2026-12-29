// Temporary CLI transport for trusted static fixtures on Linux. The Omega
// executable owns all document processing. Never turn page bytes into argv.
import {execFile} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';

const executable = fileURLToPath(new URL('../../build/chromatic', import.meta.url));
const maxInput = 1024 * 1024;
const signature = Buffer.from('89504e470d0a1a0a', 'hex');

async function fingerprint() {
  const bytes = await readFile(executable);
  return 'sha256:' + createHash('sha256').update(bytes).digest('hex');
}

function capture(html, children) {
  return new Promise((resolve, reject) => {
    let inputError;
    const child = execFile(executable, ['png'], {
      env: {PATH: ''}, encoding: 'buffer', timeout: 10_000, maxBuffer: 2 * 1024 * 1024,
    }, (error, png) => {
      children.delete(child);
      if (error?.code === 65) return reject(new Error('Unsupported native layout'));
      if (error || inputError) return reject(error ?? inputError);
      if (png.length < 33 || !png.subarray(0, 8).equals(signature) ||
          png.readUInt32BE(16) !== 800 || png.readUInt32BE(20) !== 600) {
        return reject(new Error('Unexpected native screenshot'));
      }
      resolve(png);
    });
    children.add(child);
    child.stdin.on('error', error => { inputError = error; });
    child.stdin.end(html);
  });
}

export async function withNative(run) {
  const revision = await fingerprint();
  const documents = new Set();
  const children = new Set();
  let active = true;
  function assertActive() {
    if (!active) throw new Error('Browser session ended');
  }

  async function open(html) {
    assertActive();
    if (typeof html !== 'string') throw new TypeError('Expected a static HTML string');
    if (Buffer.byteLength(html) > maxInput) throw new RangeError('Native fixture exceeds 1 MiB');
    const doc = {input: Buffer.from(html), queue: Promise.resolve()};
    documents.add(doc);
    function enqueue(task) {
      const result = doc.queue.then(() => {
        assertActive();
        if (!doc.input) throw new Error('Closed document');
        return task();
      });
      doc.queue = result.catch(() => {});
      return result;
    }
    function unsupported() {
      return enqueue(() => { throw new Error('Unsupported native operation'); });
    }
    return {
      snapshot: unsupported, click: unsupported, press: unsupported, insertText: unsupported,
      screenshot: () => enqueue(async () => {
        if (await fingerprint() !== revision) throw new Error('Native executable changed');
        assertActive();
        return capture(doc.input, children);
      }),
      close: () => enqueue(() => {
        doc.input = null;
        documents.delete(doc);
      }),
    };
  }

  try {
    return await run({backend: 'native', version: 'Chromatic/experimental', revision, open});
  } finally {
    active = false;
    for (const child of children) child.kill();
    for (const doc of documents) doc.input = null;
    await Promise.all([...documents].map(doc => doc.queue));
    documents.clear();
  }
}
