import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {subscribe, unsubscribe} from 'node:diagnostics_channel';
import {readFile} from 'node:fs/promises';
import {test} from 'node:test';
import {inflateSync} from 'node:zlib';
import {withBrowser} from './agent.mjs';

const backend = 'native';
const fixture = color => `<!doctype html><body style="background-color:${color}">`;

function firstPixel(png) {
  assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
  assert.equal(png.readUInt32BE(16), 800);
  assert.equal(png.readUInt32BE(20), 600);
  assert.equal(png.toString('ascii', 37, 41), 'IDAT');
  const rows = inflateSync(png.subarray(41, 41 + png.readUInt32BE(33)));
  assert.equal(rows.length, 2401 * 600);
  assert.equal(rows[0], 0);
  return rows.subarray(1, 4).toString('hex');
}

test('native backend renders separate fixtures and expires all pages', async () => {
  let retained, open;
  const result = await withBrowser({backend}, async browser => {
    const binary = await readFile(new URL('../../build/chromatic', import.meta.url));
    assert.equal(browser.backend, backend);
    assert.equal(browser.revision, 'sha256:' + createHash('sha256').update(binary).digest('hex'));
    open = browser.open;
    const red = await open(fixture('red'));
    retained = await open(fixture('navy'));
    const [a, b] = await Promise.all([red.screenshot(), retained.screenshot()]);
    assert.equal(firstPixel(a), 'ff0000');
    assert.equal(firstPixel(b), '000080');
    const pending = red.screenshot();
    const closing = red.close();
    assert.deepEqual(await pending, a);
    await closing;
    await assert.rejects(red.screenshot(), /Closed document/);
    assert.deepEqual(await retained.screenshot(), b);
    return 42;
  });
  assert.equal(result, 42);
  await assert.rejects(retained.screenshot(), /session ended/);
  await assert.rejects(open(''), /session ended/);
});

test('unsupported native content and input fail explicitly', async () => {
  await withBrowser({backend}, async ({open}) => {
    await assert.rejects(open({}), /HTML string/);
    await assert.rejects(open('雪'.repeat(350_000)), /exceeds/);
    const text = await open('<!doctype html><button>test</button>');
    await assert.rejects(text.screenshot(), /Unsupported native layout/);
    for (const operation of ['snapshot', 'press', 'click', 'insertText']) {
      await assert.rejects(text[operation](), /Unsupported native operation/);
    }
    await text.close();
    const large = await open('<!doctype html><!--' + 'a'.repeat(250_000) + '-->');
    assert.equal(firstPixel(await large.screenshot()), 'ffffff');
  });
});

test('exceptional callback cleans up queued native work', async () => {
  let pending, page;
  await assert.rejects(withBrowser({backend}, async ({open}) => {
    page = await open(fixture('red'));
    pending = page.screenshot();
    throw new Error('callback failed');
  }), /callback failed/);
  await assert.rejects(pending, /session ended/);
  await assert.rejects(page.screenshot(), /session ended/);
});

// Observe actual child lifetimes without exposing internals on the page.
test('one native process per document persists across captures and is reaped', async t => {
  const children = [];
  const record = message => children.push(message.process);
  subscribe('child_process', record);
  t.after(() => unsubscribe('child_process', record));
  const running = () => children.filter(p => p.exitCode === null && p.signalCode === null);
  await withBrowser({backend}, async ({open}) => {
    const a = await open(fixture('teal'));
    assert.equal(running().length, 1);
    const b = await open(fixture('red'));
    assert.equal(running().length, 2);
    const [one, two, three] = await Promise.all([a.screenshot(), a.screenshot(), b.screenshot()]);
    assert.deepEqual(one, two);
    assert.equal(firstPixel(three), 'ff0000');
    assert.equal(children.length, 2);
    assert.equal(running().length, 2);
    await b.close();
    assert.equal(children[1].exitCode, 0);
    assert.equal(running()[0], children[0]);
  });
  assert.equal(running().length, 0);
});

test('unexpected native process exit revokes the page without restarting it', async t => {
  const children = [];
  const record = message => children.push(message.process);
  subscribe('child_process', record);
  t.after(() => unsubscribe('child_process', record));
  await withBrowser({backend}, async ({open}) => {
    const page = await open(fixture('navy'));
    assert.equal(children.length, 1);
    assert.equal(children[0].spawnargs[1], 'session');
    children[0].kill();
    await assert.rejects(page.screenshot());
    await assert.rejects(page.screenshot());
    assert.equal(children.length, 1);
  });
});
