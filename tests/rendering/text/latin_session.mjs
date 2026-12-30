// Optional provider tests are deliberately outside the default automation glob.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {withBrowser} from '../../../tools/automation/agent.mjs';

const options = {backend: 'native', textProfile: 'dejavu-sans-20'};
const font = readFileSync('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf');
const html = '<!doctype html><main style="font:20px/20px DejaVuSans;color:#23509a">' +
  '<div style="width:80px">Hello world</div><div>caf&eacute; off<!-- -->ice</div></main>';

function raw(mode, prefix, bytes, status = 0) {
  const {status: actual, stdout, error} = spawnSync('build/targets/latin/latin_document', [mode], {
    input: Buffer.concat([prefix, bytes]), env: {PATH: ''}, timeout: 10000, maxBuffer: 2**21,
  });
  if (error) throw error;
  assert.equal(actual, status);
  return stdout;
}

function frame(size, body = '') {
  const length = Buffer.alloc(4);
  length.writeUInt32BE(size);
  return Buffer.concat([length, Buffer.from(body)]);
}

test('capture retains one parsed document and matches the one-shot renderer', async () => {
  const expected = raw('png', font, Buffer.from(html));
  assert.ok(expected.length > 1000000);
  await withBrowser(options, async browser => {
    assert.equal(browser.textProfile, options.textProfile);
    assert.match(browser.fontSha256, /^[a-f0-9]{64}$/);
    const page = await browser.open(html);
    const [first, next] = await Promise.all([page.screenshot(), page.screenshot()]);
    const [, second] = (await page.queryAll('div')).nodes;
    assert.equal(await page.textContent(second.handle), 'café office');
    assert.ok(first.equals(expected) && next.equals(expected));
    await assert.rejects(page.replaceContent('a'.repeat(65537)), /65536/);
    await assert.rejects(page.replaceContent(''), /65536/);
    await assert.rejects(page.replaceContent('\ud800'), /well-formed/);
    assert.ok((await page.screenshot()).equals(expected));
    for (const id of ['html', '-//W3C//DTD XHTML 1.0 Transitional//EN']) {
      const legacy = html.replace('<!doctype html>', '<!doctype html PUBLIC "' + id + '">');
      assert.equal(raw('png', font, Buffer.from(legacy), 65).length, 0);
      await page.replaceContent(legacy);
      await assert.rejects(page.screenshot(), /Unsupported native layout/);
    }
    await page.replaceContent(html.replace('Hello world', 'Hello'));
    assert.ok(!(await page.screenshot()).equals(expected));
    await page.close();
  });
});

test('failed rendering preserves controls and document-local handles', async () => {
  await withBrowser(options, async ({open}) => {
    const page = await open('<input type=checkbox>');
    const {handle} = (await page.snapshot()).nodes[0];
    await assert.rejects(page.screenshot(), /Unsupported native layout/);
    await page.click(handle);
    assert.equal((await page.snapshot()).nodes[0].checked, 'true');
    await page.replaceContent('<input type=checkbox>');
    await assert.rejects(page.click(handle), /stale handle/);
    await page.replaceContent('<a href="https://example.org/">Home</a>');
    assert.equal((await page.links()).nodes[0].name, 'Home');
    await page.close();
  });
});

test('malformed document frames and incorrect font bytes fail before ready', () => {
  for (const request of [Buffer.alloc(2), frame(0), frame(2, 'Q'), frame(65537)]) {
    assert.equal(raw('session', font, request, 64).length, 0);
  }
  assert.equal(raw('session', Buffer.alloc(font.length), frame(1, 'X'), 66).length, 0);
  assert.deepEqual(raw('session', font, frame(1, 'P?'), 65), Buffer.alloc(5));
});

test('profile names are explicit', async () => {
  await assert.rejects(withBrowser({...options, textProfile: 'unknown'}, () => {}), /Unsupported text profile/);
});
