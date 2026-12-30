// Run only under tests/hosted.py against its ephemeral loopback TLS peer.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {decodeDocument, withHostedFixtures} from '../tools/automation/hosted.mjs';
import {withBrowser} from '../tools/automation/agent.mjs';

const [origin, caFile, documentPin, controlsPin] = process.argv.slice(2);
assert.match(origin, /^https:\/\/127\.0\.0\.1:\d+$/);
// Validate framing independently of transport exit status.
{
  const url = Buffer.from(origin + '/index');
  const body = Buffer.from('A雪');
  const digest = createHash('sha256').update(body).digest('hex');
  const frame = Buffer.concat([Buffer.from('CHD1'), Buffer.alloc(5), url, Buffer.alloc(5), body]);
  frame.writeUInt32BE(url.length, 5);
  frame.writeUInt32BE(body.length, 10 + url.length);
  const decode = bytes => decodeDocument(bytes, origin, digest);
  assert.equal(decode(frame).html, 'A雪');
  for (let n = 0; n < frame.length; n++) assert.throws(() => decode(frame.subarray(0, n)));
  assert.throws(() => decode(Buffer.concat([frame, Buffer.from([0])])));
  for (const index of [0, 4, 5, 9, 9 + url.length, 10 + url.length, frame.length - 1]) {
    const changed = Buffer.from(frame);
    changed[index] ^= 255;
    assert.throws(() => decode(changed));
  }
}

const fixtures = [
  {name: 'controls', url: origin + '/controls', sha256: controlsPin},
  {name: 'paint', url: origin + '/from/start', sha256: documentPin},
  {name: 'away', url: origin + '/away', sha256: documentPin},
  {name: 'wrong', url: origin + '/page', sha256: '0'.repeat(64)},
];
const config = {backend: 'native', origin, caFile, fixtures};
await assert.rejects(withHostedFixtures({...config, backend: 'chromium'}, assert.fail), /native/);
await assert.rejects(withHostedFixtures({...config, fixtures: [...fixtures, fixtures[0]]}, assert.fail), /duplicate/);
await withBrowser({backend: 'native'}, async browser => {
  assert.equal(browser.openFixture, undefined);
  const offline = await browser.open('');
  assert.equal(offline.navigateFixture, undefined);
  await offline.close();
});

let retained;
await withHostedFixtures(config, async browser => {
  retained = browser;
  assert.match(browser.transportRevision, /^sha256:[0-9a-f]{64}$/);
  fixtures[0].url = origin + '/changed';
  const page = await browser.openFixture('controls');
  const first = await page.navigation();
  assert.deepEqual(first, {requestURL: origin + '/controls', redirects: 0, sha256: controlsPin});
  assert.ok(Object.isFrozen(first));
  const [{handle}] = (await page.snapshot()).nodes;
  await page.click(handle);
  await assert.rejects(page.navigateFixture(origin + '/controls'), /Unknown fixture/);
  await assert.rejects(page.navigateFixture('away'), /fixture load failed/);
  await assert.rejects(page.navigateFixture('wrong'), /fixture load failed/);
  const [current] = (await page.snapshot()).nodes;
  assert.equal(current.checked, 'true');
  assert.equal(current.handle, handle);
  assert.equal(await page.navigation(), first);

  const [next, image] = await Promise.all([page.navigateFixture('paint'), page.screenshot()]);
  assert.deepEqual(next, {requestURL: origin + '/page?q=1', redirects: 1, sha256: documentPin});
  assert.equal(await page.navigation(), next);
  await page.navigateFixture('controls');
  await assert.rejects(page.click(handle), /stale handle/);
  const [fresh] = (await page.snapshot()).nodes;
  assert.notEqual(fresh.handle, handle);
  assert.equal(fresh.checked, 'false');
  await page.replaceContent('');
  assert.equal(await page.navigation(), null);
  await page.close();
  await assert.rejects(page.navigateFixture('paint'), /Closed document/);
  process.stdout.write(image);
});
await assert.rejects(retained.openFixture('paint'), /session ended/);
