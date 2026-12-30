// A signed page and a separately validated, anonymous sensor feed.
import assert from 'node:assert/strict';
import {once} from 'node:events';
import {setTimeout as wait} from 'node:timers/promises';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, port, identity, resolverCA, anchorFile, mode, transport] = process.argv.slice(2);
const dnssec = {peer, port: Number(port), identity, caFile: resolverCA, anchorFile};
const controller = new AbortController();
const api = mode === 'short' ? 'short' : 'graph';
const url = origin.replace(/\/\/[a-z]+\./, '//' + api + '.') + '/temperature?hours=24';
const cors = {url, peer, allowOptions: true, stream: true, revalidate: true};
const options = {backend: 'native', origin, peer, caFile, credentials: 'same-origin', dnssec,
  signal: controller.signal, cors, ...(transport === 'quic' && {http3Source: peer})};

if (mode === 'read') {
  for (const alternative of [{requestedWith: 'chart'}, {allowOptions: false}, {preflightCache: true},
    {redirects: [{url: url + '0', peer, allowOptions: true}]}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...alternative}}, assert.fail), /grant/);
  }
}

await withOrigin(options, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const refresh = async (expected, temperature) => {
    return browser.withCorsStream(url, async ({status, headers, body}) => {
      assert.equal(status, expected);
      assert.equal(new Map(headers).get('etag'), '"sensor-' + temperature + '"');
      assert.ok(headers.every(([name]) => ['content-type', 'content-length', 'etag'].includes(name)));
      const chunks = [];
      for await (const span of body) chunks.push(span);
      if (expected === 304) {
        assert.equal(chunks.length, 0);
        return;
      }
      assert.deepEqual(JSON.parse(Buffer.concat(chunks).toString()), {temperature});
    });
  };
  await refresh(200, 12);
  await assert.rejects(browser.withCorsStream(url + '0', assert.fail), /outside grant/);
  await assert.rejects(browser.clearCorsValidator(url + '0'), /outside grant/);
  if (mode === 'read') {
    await refresh(304, 12);
    await browser.clearCorsValidator(url);
    await refresh(200, 12);
    await page.navigateURL(origin + '/check');
  } else if (mode === 'page') {
    await page.navigateURL(origin + '/check');
    await refresh(200, 12);
  } else if (mode === 'short') {
    await wait(2300);
    await refresh(200, 12);
  } else if (mode === 'expired') {
    await wait(2300);
    await assert.rejects(browser.withCorsStream(url, assert.fail), {message: 'CORS request failed'});
  } else if (mode === 'replacement') {
    await refresh(200, 19);
    await refresh(304, 19);
  } else if (mode === 'stop') {
    await browser.withCorsStream(url, ({status}) => assert.equal(status, 304));
    await refresh(200, 12);
  } else if (mode === 'abort' || mode === 'lookup') {
    const request = browser.withCorsStream(url, assert.fail);
    if (mode === 'lookup') await wait(300);
    else await once(process.stdin, 'data');
    controller.abort();
    await assert.rejects(request, /failed|ended/);
    await assert.rejects(browser.clearCorsValidator(url), /ended/);
  } else {
    await assert.rejects(browser.withCorsStream(url, assert.fail), {message: 'CORS request failed'});
    await refresh(200, 12);
  }
  await page.close();
});
