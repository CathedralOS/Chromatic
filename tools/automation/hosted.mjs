// Explicit trusted-fixture transport. Never install it on normal offline
// pages or accept a network address in place of a preselected name.
import {execFile} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';
import {withNative} from './native.mjs';

const executable = fileURLToPath(new URL('../../build/targets/hosted/chromatic_hosted', import.meta.url));
const maximum = 14 + 8192 + 262144;
const hash = bytes => createHash('sha256').update(bytes).digest('hex');

function argument(value, limit) {
  return typeof value === 'string' && value.length > 0 && value.isWellFormed() &&
    !value.includes('\0') && Buffer.byteLength(value) <= limit;
}

function entries(fixtures) {
  const selected = new Map();
  if (!Array.isArray(fixtures) || fixtures.length === 0) throw new TypeError('Expected named fixtures');
  for (const {name, url, sha256} of fixtures) {
    if (!argument(name, 128) || selected.has(name) || !argument(url, 4096) ||
        typeof sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(sha256)) {
      throw new TypeError('Invalid fixture or duplicate name');
    }
    selected.set(name, {url, sha256});
  }
  return selected;
}

export function decodeDocument(bytes, origin, digest) {
  if (bytes.length < 14 || bytes.length > maximum || !bytes.subarray(0, 4).equals(Buffer.from('CHD1'))) {
    throw new Error('Invalid native document header');
  }
  const redirects = bytes[4];
  const length = bytes.readUInt32BE(5);
  const end = 9 + length;
  if (redirects > 5 || length === 0 || length > 8192 || end + 5 > bytes.length || bytes[end] !== 0) {
    throw new Error('Invalid native navigation record');
  }
  const requestURL = bytes.toString('latin1', 9, end);
  if (!requestURL.startsWith(origin + '/') || /[^!-~]|#/.test(requestURL)) {
    throw new Error('Unexpected native request URL');
  }
  const body = bytes.subarray(end + 5);
  if (body.length > 262144 || bytes.readUInt32BE(end + 1) !== body.length || hash(body) !== digest) {
    throw new Error('Invalid native document body');
  }
  // Preserve a leading U+FEFF for the HTML input layer.
  const html = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(body);
  return {html, navigation: Object.freeze({requestURL, redirects, sha256: digest})};
}

export async function withHostedFixtures({backend, origin, caFile, fixtures}, run) {
  if (backend !== 'native') throw new TypeError('Select the native fixture transport explicitly');
  if (!argument(origin, 512) || !origin.startsWith('https://') ||
      !argument(caFile, 4095) || !isAbsolute(caFile)) throw new TypeError('Invalid fixture grant');
  const selected = entries(fixtures);
  const revision = 'sha256:' + hash(await readFile(executable));
  const jobs = new Map();
  let active = true;

  async function load(name, destination) {
    const fixture = selected.get(name);
    if (!fixture) throw new Error('Unknown fixture');
    // Compare before any transport work. Only the independently registered
    // URL and pin ever reach the child, even when a document supplies a link.
    if (destination !== undefined && destination !== fixture.url) {
      throw new Error('Link does not match the named fixture');
    }
    if ('sha256:' + hash(await readFile(executable)) !== revision) {
      throw new Error('Hosted executable changed');
    }
    if (!active) throw new Error('Browser session ended');
    // No shell, inherited proxy configuration or inherited loader options.
    // Discard child diagnostics and command text, which may contain URLs.
    let child;
    const result = new Promise((resolve, reject) => {
      child = execFile(executable, [origin, fixture.url, caFile, fixture.sha256, 'document'],
        {encoding: 'buffer', env: {PATH: ''}, timeout: 45000, killSignal: 'SIGKILL', maxBuffer: maximum},
        (error, bytes) => {
          if (error) reject(new Error('Native HTTPS fixture load failed'));
          else resolve(bytes);
        });
      child.stdin.end();
    });
    jobs.set(result, child);
    try {
      const bytes = await result;
      if (!active) throw new Error('Browser session ended');
      return decodeDocument(bytes, origin, fixture.sha256);
    } finally {
      jobs.delete(result);
    }
  }

  try {
    return await withNative(run, {load, revision});
  } finally {
    active = false;
    for (const child of jobs.values()) child?.kill('SIGKILL');
    await Promise.allSettled(jobs.keys());
  }
}
