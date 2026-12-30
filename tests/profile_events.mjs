import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, transport] = process.argv.slice(2);
const grant = {...(transport === 'h3' ? {http3Source: peer} : {}), backend: 'native', origin, peer, caFile, credentials: 'same-origin',
  profileEventSource: origin + '/private?channel=1'};
for (const change of [{profileEventSource: 'https://other.invalid/'}, {profileEventSource: origin + '/f#id'},
  {profileEventSource: origin + '/a/../b'}, {serverEvents: true}, {profileSocket: 'wss://other.invalid/'},
  {stylesheets: true}, {http3Source: peer, http3AlternativePort: 8443}]) {
  await assert.rejects(withOrigin({...grant, ...change}, () => assert.fail()), /grant/);
}
for (const credentials of ['same-origin', 'omit']) {
  await withOrigin({...grant, credentials}, async browser => {
    assert.equal(browser.eventSource, undefined);
    assert.equal(browser.withProfileSocket, undefined);
    assert.equal(browser.navigatePages, undefined);
    await assert.rejects(browser.withProfileEvents(() => assert.fail()), /Visit/);
    const page = await browser.openURL(origin + '/begin');
    let retained;
    await browser.withProfileEvents(async events => {
      retained = events;
      await assert.rejects(browser.openURL(origin + '/forbidden'), /active/);
      await assert.rejects(browser.withProfileEvents(() => assert.fail()), /active/);
      const pending = events.next();
      await assert.rejects(events.next(), /pending/);
      assert.deepEqual(await pending, {done: false, value: {
        origin, type: 'message', lastEventId: 'next', data: 'arrived',
      }});
      assert.deepEqual(await events.next(), {done: true});
    });
    await assert.rejects(retained.next(), /scope ended/);
    await page.navigateURL(origin + '/release');
    await page.close();
  });
}
for (const path of ['/early', '/moved']) {
  await withOrigin({...grant, profileEventSource: origin + path}, async browser => {
    const page = await browser.openURL(origin + '/begin');
    let first;
    await assert.rejects(browser.withProfileEvents(async events => {
      first = await events.next();
    }), /failed/);
    assert.equal(first?.value.data, path === '/early' ? 'open' : undefined);
    await assert.rejects(page.navigateURL(origin + '/forbidden'), /ended/);
    await page.close();
  });
}

// The peer leaves the H3 stream open after the first complete event.
// Cancellation must unblock a pending pull and retire this worker.
if (transport === 'h3') {
  const controller = new AbortController();
  await withOrigin({...grant, signal: controller.signal, profileEventSource: origin + '/pending'}, async browser => {
    const page = await browser.openURL(origin + '/begin');
    await assert.rejects(browser.withProfileEvents(async events => {
      const event = await events.next();
      assert.deepEqual(event.value, {origin, type: 'notice', lastEventId: 'π', data: '雪\nopen'});
      const refused = assert.rejects(events.next());
      controller.abort();
      await refused;
    }), /failed/);
    assert(controller.signal.aborted);
    await assert.rejects(page.navigateURL(origin + '/forbidden'), /ended/);
    await page.close();
  });
}
