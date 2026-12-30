import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile, api, relay, mode, local] = process.argv.slice(2);
const controller = new AbortController();
const middle = {url: relay + '/middle/' + mode, peer: '127.0.0.3', allowOptions: true};
const final = {url: relay + '/final', peer: middle.peer, allowOptions: true};
const url = api + '/jump/' + mode;
const cors = {url, peer: '127.0.0.2', allowOptions: true, requestedWith: 'Chromatic',
  stream: true, redirects: [middle, final]};
const options = {backend: 'native', origin, peer: '127.0.0.1', caFile, credentials: 'same-origin',
  signal: controller.signal, cors, ...(local && {http3Source: local})};
if (mode === 'shared') {
  for (const redirects of [null, [], [middle, middle], [{...middle, url}], [{...middle, url: origin + '/check'}],
    [{...middle, url: middle.url + '#fragment'}], [{...middle, allowOptions: false}],
    [{...middle, peer: 'localhost'}], [{...middle, marker: 'extra'}], ...(local ? [[{...middle, peer: '::1'}]] : []),
    Array.from({length: 6}, (_, position) => ({...middle, url: middle.url + position}))]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, redirects}}, assert.fail), /grant/);
  }
  for (const change of [{preflightCache: true}, {events: true}, {putLimit: 1}, {allowOptions: false}]) {
    await assert.rejects(withOrigin({...options, cors: {...cors, ...change}}, assert.fail), /grant/);
  }
  const {stream, ...buffered} = cors;
  await assert.rejects(withOrigin({...options, cors: buffered}, assert.fail), /grant/);
}

await withOrigin(options, async browser => {
  middle.url = relay + '/mutated';
  const page = await browser.openURL(origin + '/seed');
  await assert.rejects(browser.withCorsStream(final.url, assert.fail), /outside grant/);
  let calls = 0;
  const reading = browser.withCorsStream(url, async ({status, headers, body}) => {
    calls++;
    assert.equal(status, 200);
    assert.deepEqual(headers.filter(([name]) => name === 'x-share'), [['x-share', 'final']]);
    assert.ok(headers.every(([name]) => ['content-type', 'content-length', 'x-share'].includes(name)));
    const chunks = [];
    for await (const part of body) chunks.push(part);
    return Buffer.concat(chunks);
  });
  if (mode === 'abort') {
    process.stdin.once('data', () => controller.abort());
    await assert.rejects(reading, /failed|ended/);
    assert.equal(calls, 0);
    await assert.rejects(browser.withCorsStream(url, assert.fail), /ended/);
  } else {
    if (mode === 'shared') {
      assert.deepEqual(await reading, Buffer.from('shared payload'));
      assert.equal(calls, 1);
    } else {
      await assert.rejects(reading, {message: 'CORS request failed'});
      assert.equal(calls, 0);
    }
    await page.navigateURL(origin + '/check');
  }
  await page.close();
});
