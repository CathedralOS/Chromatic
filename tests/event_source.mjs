import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile] = process.argv.slice(2);
const grant = {backend: 'native', origin, peer, caFile, credentials: 'same-origin'};
await withOrigin(grant, async browser => assert.equal(browser.eventSource, undefined));
for (const extra of [{serverEvents: 'yes'}, {serverEvents: true, http3Source: peer}]) {
  await assert.rejects(withOrigin({...grant, ...extra}, () => assert.fail()), /grant/);
}

let retained;
await withOrigin({...grant, serverEvents: true}, async browser => {
  for (const url of ['https://other.invalid/feed', origin + '/x#fragment', origin + '/x\n']) {
    assert.throws(() => browser.eventSource(url), /Invalid event URL/);
  }
  const page = await browser.openURL(origin + '/begin');
  const feed = browser.eventSource(origin + '/feed');
  const first = feed.next();
  await assert.rejects(feed.next(), /pending/);
  assert.deepEqual(await first, {done: false, value: {
    origin, lastEventId: 'one', type: 'change', data: '雪\ntwo',
  }});

  // The server cannot finish the event response until navigation releases it.
  await page.navigateURL(origin + '/release');
  assert.deepEqual(await feed.next(), {done: false, value: {
    origin, lastEventId: 'two', type: 'message', data: 'resumed',
  }});
  assert.deepEqual(await feed.next(), {done: true});
  assert.deepEqual(await feed.next(), {done: true});

  for (const path of ['/wrong', '/moved']) {
    await assert.rejects(browser.eventSource(origin + path).next(), /failed|aborted/);
  }
  const cancel = new AbortController();
  const waiting = browser.eventSource(origin + '/waiting', {signal: cancel.signal});
  assert.equal((await waiting.next()).value.data, 'open');
  const pending = waiting.next();
  cancel.abort();
  await assert.rejects(pending, /failed|aborted/);
  for await (const event of browser.eventSource(origin + '/early')) {
    assert.equal(event.data, 'open');
    break;
  }
  await page.close();
  retained = browser.eventSource;
});
assert.throws(() => retained(origin + '/after'), /ended/);
