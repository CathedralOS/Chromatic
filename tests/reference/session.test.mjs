import assert from 'node:assert/strict';
import {mkdtemp, readdir, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';
import {withChromium} from '../../tools/reference/session.mjs';

test('two simultaneous fixtures have separate cookies and lifetimes', async () => {
  const title = await withChromium(async ({version, revision, createPage}) => {
    assert.match(version, /^(Chrome|Chromium)\//);
    assert.match(revision, /^@[a-f0-9]{40}$/);
    const [first, second] = await Promise.all([
      createPage('<title>First</title>'),
      createPage('<title>Second</title><script>document.title = "changed"</script>'),
    ]);

    // Cookie commands operate on Chromium's storage without navigating.
    const url = 'https://fixture.invalid/';
    await first.page('Network.setCookie', {url, name: 'fixture', value: 'first'});
    const cookies = async ({page}) => (await page('Network.getCookies', {urls: [url]})).cookies;
    assert.deepEqual((await cookies(first)).map(c => c.value), ['first']);
    assert.deepEqual(await cookies(second), []);

    await Promise.all([first.close(), first.close()]);
    await assert.rejects(first.page('Page.getFrameTree'), /closed/);
    const {result} = await second.page('Runtime.evaluate', {
      expression: '[document.title, navigator.onLine]', returnByValue: true,
    });
    assert.equal(result.value[1], false);
    return result.value[0];
  }, {timeoutMs: 60000});
  assert.equal(title, 'Second');
});

async function isolateProfiles(t) {
  const previous = process.env.TMPDIR;
  const dir = await mkdtemp(join(tmpdir(), 'chromatic-session-'));
  t.after(async () => {
    if (previous === undefined) delete process.env.TMPDIR;
    else process.env.TMPDIR = previous;
    await rm(dir, {recursive: true, force: true});
  });
  process.env.TMPDIR = dir;
  return dir;
}

test('a failed callback leaves no profile or usable page', async t => {
  const dir = await isolateProfiles(t);
  const failure = new Error('fixture failure');
  let opened;
  await assert.rejects(withChromium(async ({createPage}) => {
    opened = await createPage('<p>Example');
    throw failure;
  }), error => error === failure);
  await assert.rejects(opened.page('Page.getFrameTree'));
  assert.deepEqual(await readdir(dir), []);
});

test('deadline covers stalled callbacks and cleans up the profile', async t => {
  const dir = await isolateProfiles(t);
  let started = false;
  await assert.rejects(withChromium(() => {
    started = true;
    return new Promise(() => {});
  }, {timeoutMs: 3000}), /session timed out/);
  assert.equal(started, true);
  assert.deepEqual(await readdir(dir), []);
});

test('session timeout is a bounded positive integer', async () => {
  for (const timeoutMs of [0, -1, 1.5, Infinity, 60001]) {
    await assert.rejects(withChromium(() => {}, {timeoutMs}), RangeError);
  }
});
