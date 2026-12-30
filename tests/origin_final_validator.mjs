import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, caFile, api, relay, local] = process.argv.slice(2);
const options = {backend: 'native', origin, peer: '127.0.0.1', caFile, credentials: 'same-origin',
  ...(local && {http3Source: local})};
const peer = '127.0.0.2';
for (const mode of ['current', 'redirect', 'early', 'skip', 'hidden', 'changed', 'spoof']) {
  const url = api + '/current/' + mode;
  const next = {url: api + '/version/' + mode, peer, allowOptions: false};
  const endpoint = mode === 'redirect' ? 'redirect' : 'steady';
  const last = {url: api + '/dashboard/' + endpoint + '?exact', peer, allowOptions: true};
  const cors = {url, peer, allowOptions: false, stream: true, revalidate: true, redirects: [next, last]};
  if (mode === 'current') {
    const alternate = {url: relay + '/leak', peer: '127.0.0.3', allowOptions: true};
    for (const redirects of [[next, {...last, allowOptions: false}], [next, alternate], [alternate, last]]) {
      await assert.rejects(withOrigin({...options, cors: {...cors, redirects}}, assert.fail), /grant/);
    }
  }
  await withOrigin({...options, cors}, async browser => {
    const page = await browser.openURL(origin + '/seed');
    await assert.rejects(browser.clearCorsValidator(last.url), /outside grant/);
    await assert.rejects(browser.withCorsStream(last.url, assert.fail), /outside grant/);
    last.url = relay + '/leak';
    const update = expected => browser.withCorsStream(url, async ({status, headers, body}) => {
      assert.equal(status, expected);
      assert.equal(new Map(headers).get('etag'), '"r1"');
      const chunks = [];
      for await (const span of body) chunks.push(span);
      if (expected === 304) assert.equal(chunks.length, 0);
      else assert.deepEqual(JSON.parse(Buffer.concat(chunks).toString()), {version: 1, active: 17});
    });
    if (mode === 'current' || mode === 'redirect') await update(200);
    if (mode === 'current') {
      await update(304);
      await browser.clearCorsValidator(url);
      await update(200);
    } else {
      await assert.rejects(browser.withCorsStream(url, assert.fail), {message: 'CORS request failed'});
    }
    await page.navigateURL(origin + '/check');
    await page.close();
  });
}
