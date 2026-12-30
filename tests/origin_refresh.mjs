import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile, api, local] = process.argv.slice(2);
const options = {backend: 'native', origin, peer: '127.0.0.1', caFile,
  credentials: 'same-origin', ...(local && {http3Source: local})};
const base = {url: api + '/dashboard/steady?exact', peer: '127.0.0.2', allowOptions: true, stream: true, revalidate: true};
for (const change of [{allowOptions: false}, {stream: false}, {requestedWith: ''}, {requestedWith: 'bad'},
  {revalidate: false}, {preflightCache: true}, {events: true}, {putLimit: 1}, {redirects: []}]) {
  await assert.rejects(withOrigin({...options, cors: {...base, ...change}}, assert.fail), /grant/);
}
const {stream, ...buffered} = base;
await assert.rejects(withOrigin({...options, cors: buffered}, assert.fail), /grant/);

for (const scenario of ['steady', 'replace', 'cancel', 'clear', 'page', 'redirect', 'private', 'never', 'hidden', 'changed',
  'missing', 'vary', 'no-store', 'revoked', 'denied', 'unsolicited']) {
  const url = api + '/dashboard/' + scenario + '?exact';
  const cors = {...base, url};
  await withOrigin({...options, cors}, async browser => {
    cors.url = api + '/leak';
    await assert.rejects(browser.withCorsStream(url, assert.fail), /Visit/);
    await assert.rejects(browser.clearCorsValidator(url), /Visit/);
    const page = await browser.openURL(origin + '/seed');
    let calls = 0;
    const display = await browser.open('<title>Active sessions</title>');
    let dashboard;
    let metric;
    async function update(expected) {
      const previous = dashboard;
      const candidate = await browser.withCorsStream(url, async ({status, headers, body}) => {
        calls++;
        await assert.rejects(browser.clearCorsValidator(url), /operation is active/);
        assert.equal(status, expected);
        assert.ok(headers.every(([name]) => ['etag', 'cache-control', 'content-type', 'content-length'].includes(name)));
        const tag = new Map(headers).get('etag');
        const chunks = [];
        for await (const span of body) chunks.push(span);
        if (status === 304) {
          assert.equal(chunks.length, 0);
          assert.equal(tag, previous.tag);
          return previous;
        }
        const data = JSON.parse(Buffer.concat(chunks).toString());
        assert.equal(tag, scenario === 'private' ? undefined : '"r' + data.version + '"');
        return {tag, data};
      });
      assert.equal(candidate === previous, expected === 304);
      // Re-render only on replacement. A valid 304 should leave
      // the existing handle live in the separate offline document.
      if (candidate !== previous) {
        assert.ok(Number.isSafeInteger(candidate.data.active));
        await display.replaceContent('<p>Active sessions: <output>' + candidate.data.active + '</output></p>');
        metric = await display.query('output');
      }
      assert.equal(await display.textContent(metric.handle), candidate.data.version === 1 ? '17' : '29');
      dashboard = candidate;
    }
    if (scenario !== 'unsolicited') {
      await update(200);
      assert.equal(dashboard.data.version, 1);
    }
    await assert.rejects(browser.withCorsStream(url + '2', assert.fail), /outside grant/);
    await assert.rejects(browser.clearCorsValidator(url + '2'), /outside grant/);
    if (scenario === 'clear' || scenario === 'page') {
      if (scenario === 'clear') {
        await browser.clearCorsValidator(url);
        await browser.clearCorsValidator(url);
      } else {
        await page.navigateURL(origin + '/check');
      }
      await update(200);
    } else if (scenario === 'steady' || scenario === 'replace') {
      await update(scenario === 'steady' ? 304 : 200);
      await update(304);
      assert.equal(dashboard.data.version, scenario === 'steady' ? 1 : 2);
    } else if (scenario === 'private' || scenario === 'never') {
      await update(200);
    } else if (scenario === 'cancel') {
      await browser.withCorsStream(url, ({status}) => assert.equal(status, 304));
      await update(200);
    } else {
      const before = calls;
      await assert.rejects(browser.withCorsStream(url, () => { calls++; }), {message: 'CORS request failed'});
      assert.equal(calls, before);
      if (scenario !== 'unsolicited') await update(200);
    }
    await display.close();
    await page.navigateURL(origin + '/check');
    await page.close();
  });
}
