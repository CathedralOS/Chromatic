// One offline document in a fresh Chromium process. No debugging TCP listener.
import {spawn} from 'node:child_process';
import {mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {parseArgs} from 'node:util';

const {values: {screenshot}} = parseArgs({
  options: {screenshot: {type: 'string'}},
});
const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const html = new TextDecoder('utf-8', {fatal: true}).decode(Buffer.concat(chunks));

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

async function capture(send) {
  const {product: version, revision} = await send('Browser.getVersion');
  const {targetId} = await send('Target.createTarget', {url: 'about:blank'});
  const {sessionId} = await send('Target.attachToTarget', {targetId, flatten: true});
  const page = (method, params) => send(method, params, sessionId);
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
  const {result, exceptionDetails} = await page('Runtime.evaluate', {
    expression: `(() => {
      const comments = [];
      const instructions = [];
      const elements = [];
      const walker = document.createTreeWalker(document,
        NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_COMMENT | NodeFilter.SHOW_PROCESSING_INSTRUCTION);
      while (walker.nextNode()) {
        const node = walker.currentNode;
        if (node.nodeType === Node.ELEMENT_NODE) {
          elements.push({
            name: node.localName,
            attributes: Array.from(node.attributes, attr => [attr.name, attr.value]),
          });
        } else if (node.nodeType === Node.COMMENT_NODE) {
          comments.push(node.data);
        } else {
          instructions.push({target: node.target, data: node.data});
        }
      }
      const type = document.doctype;
      const doctype = type && {name: type.name, publicId: type.publicId, systemId: type.systemId};
      return {title: document.title, bodyText: document.body?.textContent ?? null,
              comments, instructions, doctype, elements};
    })()`,
    returnByValue: true,
  });
  if (exceptionDetails) throw new Error(exceptionDetails.text);
  const {nodes} = await page('Accessibility.getFullAXTree');
  const accessibility = nodes.filter(node => !node.ignored).map(node => ({
    role: node.role?.value,
    name: node.name?.value,
  }));
  if (screenshot) {
    const {data} = await page('Page.captureScreenshot', {format: 'png'});
    await writeFile(screenshot, Buffer.from(data, 'base64'));
  }
  return {backend: 'chromium', version, revision, ...result.value, accessibility};
}

const profile = await mkdtemp(join(tmpdir(), 'chromatic-'));
try {
  const browser = spawn('chromium', [
    '--headless', '--remote-debugging-pipe', '--user-data-dir=' + profile,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND',
    'about:blank',
  ], {stdio: ['ignore', 'ignore', 'pipe', 'pipe', 'pipe']});
  let diagnostics = '';
  browser.stderr.setEncoding('utf8').on('data', chunk => {
    diagnostics = (diagnostics + chunk).slice(-4096);
  });
  const closed = new Promise(resolve => browser.once('close', resolve));
  const send = connect(browser);
  const deadline = setTimeout(() => browser.kill('SIGKILL'), 15000);
  try {
    const snapshot = await capture(send);
    await send('Browser.close');
    if (await closed !== 0) throw new Error('Chromium ended abnormally');
    console.log(JSON.stringify(snapshot));
  } catch (error) {
    browser.kill();
    await closed;
    if (diagnostics) process.stderr.write(diagnostics);
    throw error;
  } finally {
    clearTimeout(deadline);
  }
} finally {
  await rm(profile, {recursive: true, force: true, maxRetries: 3});
}
