// tests/hosted.py checks every request received by the loopback peer.
import assert from 'node:assert/strict';
import {withHostedFixtures} from '../tools/automation/hosted.mjs';

const [origin, caFile, links, controls] = process.argv.slice(2);
assert.match(origin, /^https:\/\/127\.0\.0\.1:\d+$/);
const fixtures = [
  {name: 'navigation', url: origin + '/sub/start', sha256: links},
  {name: 'form', url: origin + '/controls', sha256: controls},
  {name: 'wrong', url: origin + '/page', sha256: '0'.repeat(64)},
];

await withHostedFixtures({backend: 'native', origin, caFile, fixtures}, async browser => {
  const offline = await browser.open('');
  assert.equal(offline.followFixture, undefined);
  await offline.close();

  const page = await browser.openFixture('navigation');
  const other = await browser.openFixture('navigation');
  const before = await page.navigation();
  assert.equal(before.requestURL, origin + '/index');
  assert.equal(before.redirects, 1);
  const {nodes} = await page.links();
  const [form, bad, extra, away, fragment] = nodes;
  assert.equal(form.href, origin + '/controls');
  assert.equal(form.name, 'Form');
  await assert.rejects(other.followFixture(form.handle, 'form'), /stale link/);
  await assert.rejects(page.followFixture(form.handle, form.href), /Unknown fixture/);
  await assert.rejects(page.followFixture(form.handle, 'wrong'), /does not match/);
  for (const target of [extra, away, fragment]) {
    target.href = form.href;
    await assert.rejects(page.followFixture(target.handle, 'form'), /does not match/);
  }
  await assert.rejects(page.followFixture(bad.handle, 'wrong'), /fixture load failed/);
  assert.equal(await page.navigation(), before);
  assert.deepEqual((await page.links()).nodes[0], form);

  form.href = bad.href;
  const [next, snapshot] = await Promise.all([page.followFixture(form.handle, 'form'), page.snapshot()]);
  assert.equal(next.requestURL, origin + '/controls');
  assert.equal(next.sha256, controls);
  assert.equal(snapshot.nodes[0].name, 'Done');
  await assert.rejects(page.followFixture(form.handle, 'form'), /stale link/);
  await assert.rejects(page.followFixture(snapshot.nodes[0].handle, 'form'), /stale link/);
  await page.click(snapshot.nodes[0].handle);
  assert.equal((await page.snapshot()).nodes[0].checked, 'true');

  await other.replaceContent(`<a href="${origin}/controls">Form</a>`);
  const [{handle}] = (await other.links()).nodes;
  await assert.rejects(other.followFixture(handle, 'form'), /verified fixture/);
  await other.close();
  await page.close();
  await assert.rejects(page.followFixture(form.handle, 'form'), /Closed document/);
});
