import assert from 'node:assert/strict';
import {once} from 'node:events';
import {setTimeout as wait} from 'node:timers/promises';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, port, identity, resolverCA, anchorFile, mode, transport] = process.argv.slice(2);
const dnssec = {peer, port: Number(port), identity, caFile: resolverCA, anchorFile};
const controller = new AbortController();
const api = ['other', 'bogus', 'zero'].includes(mode) ? mode : mode === 'short-api' ? 'short' : 'graph';
const url = origin.replace(/\/\/[a-z]+\./, '//' + api + '.') + '/series?hours=24';
const cors = {url, peer, allowOptions: true, requestedWith: 'Chart', stream: true};
const grant = {backend: 'native', origin, peer, caFile, credentials: 'same-origin', dnssec,
  signal: controller.signal, cors};
if (transport === 'quic') grant.http3Source = peer;

if (mode === 'read') {
  const {stream, ...buffered} = cors;
  for (const incompatible of [buffered, {...cors, allowOptions: false}, {...cors, preflightCache: true},
    {...cors, redirects: [{url: url + '0', peer, allowOptions: true}]},
    {url, peer, allowOptions: true, putLimit: 8}, {url, peer, allowOptions: false, events: true}]) {
    await assert.rejects(withOrigin({...grant, cors: incompatible}, assert.fail), /Incompatible CORS/);
  }
}

await withOrigin(grant, async browser => {
  await assert.rejects(browser.withCorsStream(url, assert.fail), /Visit a page/);
  const page = await browser.openURL(origin + '/dashboard');
  const read = () => browser.withCorsStream(url, async ({status, headers, body}) => {
    assert.equal(status, 200);
    assert.ok(headers.every(([name]) => ['content-type', 'content-length', 'x-sensor'].includes(name)));
    assert.deepEqual(headers.filter(([name]) => name === 'x-sensor'), [['x-sensor', 'outside']]);
    const bytes = [];
    for await (const span of body) bytes.push(span);
    return JSON.parse(Buffer.concat(bytes).toString('utf8'));
  });
  if (mode === 'abort' || mode === 'lookup') {
    const request = browser.withCorsStream(url, assert.fail);
    if (mode === 'lookup') await wait(250);
    else await once(process.stdin, 'data');
    controller.abort();
    await assert.rejects(request, /failed|ended/);
    await assert.rejects(read(), /ended/);
  } else if (mode === 'read') {
    assert.deepEqual(await read(), [12, 19, 14]);
    assert.deepEqual(await read(), [12, 19, 14]);
    await page.navigateURL(origin + '/check');
  } else {
    if (mode === 'expired') await wait(2300);
    const started = performance.now();
    await assert.rejects(browser.withCorsStream(url, assert.fail), {message: 'CORS request failed'});
    if (mode === 'short-api') assert.ok(performance.now() - started < 3500);
  }
  await page.close();
});
