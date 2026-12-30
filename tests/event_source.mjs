import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, transport] = process.argv.slice(2);
const http3Source = transport === 'h3' ? peer : undefined;
const grant = {backend: 'native', origin, peer, caFile, http3Source, credentials: 'same-origin'};
await withOrigin(grant, async browser => assert.equal(browser.eventSource, undefined));
for (const extra of [{serverEvents: 'yes'}, {serverEvents: true, http3Source: peer, http3AlternativePort: 8443}]) {
  await assert.rejects(withOrigin({...grant, ...extra}, () => assert.fail()), /grant/);
}

let retained;
await withOrigin({...grant, serverEvents: true}, async browser => {
  for (const url of ['https://other.invalid/feed', origin + '/x#fragment', origin + '/x\n']) {
    assert.throws(() => browser.eventSource(url), /Invalid event URL/);
  }
  const stopped = AbortSignal.abort();
  assert.throws(() => browser.eventSource(origin + '/never', {signal: stopped}), {name: 'AbortError'});
  if (http3Source) assert.throws(() => browser.eventSource(origin + '/a/../never'), /Invalid event URL/);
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
  if (http3Source) {
    const feeds = [];
    for (let feedIndex = 0; feedIndex < 4; feedIndex++) {
      const source = browser.eventSource(origin + '/parallel?feed=' + feedIndex);
      feeds.push(source);
      assert.equal((await source.next()).value.data, String(feedIndex));
    }
    assert.throws(() => browser.eventSource(origin + '/fifth'), /limit/);
    await Promise.all(feeds.map(source => source.return()));
    await page.navigateURL(origin + '/alive');
  }
  await page.close();
  retained = browser.eventSource;
});
assert.throws(() => retained(origin + '/after'), /ended/);

if (http3Source) {
  let lingering;
  await withOrigin({...grant, credentials: 'omit', serverEvents: true}, async browser => {
    const page = await browser.openURL(origin + '/begin');
    lingering = browser.eventSource(origin + '/waiting');
    assert.equal((await lingering.next()).value.data, 'open');
    await page.navigateURL(origin + '/alive');
    await page.close();
  });
  await assert.rejects(lingering.next(), /aborted/);
}
