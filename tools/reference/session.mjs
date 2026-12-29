// Offline CDP sessions for trusted static fixtures. No debugging TCP listener.
import {spawn} from 'node:child_process';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

function connect(browser) {
  // CDP pipe uses NUL-terminated UTF-8 JSON on descriptors 3 and 4.
  const [, , , input, output] = browser.stdio;
  const pending = new Map();
  let serial = 0;
  let buffer = '';
  let failure;
  function fail(error) {
    failure = error;
    for (const {reject} of pending.values()) reject(error);
    pending.clear();
  }
  browser.on('error', fail);
  input.on('error', fail);
  output.on('error', fail);
  output.on('end', () => fail(new Error('Chromium closed CDP pipe')));
  output.setEncoding('utf8');
  output.on('data', chunk => {
    buffer += chunk;
    let end;
    while ((end = buffer.indexOf('\0')) !== -1) {
      let reply;
      try {
        reply = JSON.parse(buffer.slice(0, end));
      } catch (error) {
        return fail(error);
      }
      const {id, result, error} = reply;
      buffer = buffer.slice(end + 1);
      const request = pending.get(id);
      if (request) {
        pending.delete(id);
        if (error) request.reject(new Error(request.method + ': ' + error.message));
        else request.resolve(result);
      }
    }
  });
  return (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    if (failure) return reject(failure);
    const id = ++serial;
    pending.set(id, {method, resolve, reject});
    input.write(JSON.stringify({id, method, params, sessionId}) + '\0');
  });
}

async function createPage(send, html) {
  if (typeof html !== 'string') throw new TypeError('Expected an HTML string');
  const {browserContextId} = await send('Target.createBrowserContext', {disposeOnDetach: true});
  let closing;
  const close = () => closing ??= send('Target.disposeBrowserContext', {browserContextId});
  try {
    const {targetId} = await send('Target.createTarget', {url: 'about:blank', browserContextId});
    const {sessionId} = await send('Target.attachToTarget', {targetId, flatten: true});
    const page = async (method, params) => {
      if (closing) throw new Error('Page is closed');
      return send(method, params, sessionId);
    };
    await page('Emulation.setDeviceMetricsOverride', {
      width: 800, height: 600, deviceScaleFactor: 1, mobile: false,
    });
    await page('Network.enable');
    await page('Network.setBlockedURLs', {urls: ['*']});
    await page('Network.emulateNetworkConditions', {
      offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0,
    });
    await page('Emulation.setScriptExecutionDisabled', {value: true});
    const {frameTree} = await page('Page.getFrameTree');
    await page('Page.setDocumentContent', {frameId: frameTree.frame.id, html});
    return {page, close};
  } catch (error) {
    await close().catch(() => {});
    throw error;
  }
}

async function runSession(profile, action, timeoutMs) {
  const browser = spawn('chromium', [
    '--headless', '--remote-debugging-pipe', '--user-data-dir=' + profile,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND',
    'about:blank',
  ], {
    stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe'],
    // Keep temporary Chromium files under the same cleanup boundary.
    env: {...process.env, TMPDIR: profile},
  });
  let diagnostics = '';
  browser.stderr.setEncoding('utf8').on('data', chunk => {
    diagnostics = (diagnostics + chunk).slice(-4096);
  });
  const closed = new Promise(resolve => browser.once('close', resolve));
  const send = connect(browser);
  async function run() {
    const {product: version, revision} = await send('Browser.getVersion');
    const result = await action({version, revision, createPage: html => createPage(send, html)});
    await send('Browser.close');
    if (await closed !== 0) throw new Error('Chromium ended abnormally');
    return result;
  }

  // Also cover callbacks that stall between protocol requests.
  let deadline;
  const expired = new Promise((_, reject) => {
    deadline = setTimeout(() => reject(new Error('Chromium session timed out')), timeoutMs);
  });
  try {
    return await Promise.race([run(), expired]);
  } catch (error) {
    // Ask for an orderly shutdown even if a callback failed before closing
    // its pages. Bound cleanup if the pipe itself is unresponsive.
    send('Browser.close').catch(() => browser.kill());
    const force = setTimeout(() => browser.kill('SIGKILL'), 1000);
    await closed;
    clearTimeout(force);
    if (diagnostics && error?.message === 'Chromium closed CDP pipe') process.stderr.write(diagnostics);
    throw error;
  } finally {
    clearTimeout(deadline);
  }
}

// One browser process per callback and one incognito context per page.
// Page handles must stay inside the callback. Closing the process frees all
// remaining contexts, including any the callback did not close explicitly.
export async function withChromium(action, {timeoutMs = 15000} = {}) {
  if (!Number.isInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60000) {
    throw new RangeError('timeoutMs must be an integer between 1 and 60000');
  }
  const profile = await mkdtemp(join(tmpdir(), 'chromatic-'));
  try {
    return await runSession(profile, action, timeoutMs);
  } finally {
    await rm(profile, {recursive: true, force: true, maxRetries: 3});
  }
}
