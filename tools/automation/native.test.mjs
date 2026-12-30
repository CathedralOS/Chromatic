import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {subscribe, unsubscribe} from 'node:diagnostics_channel';
import {readFile} from 'node:fs/promises';
import {test} from 'node:test';
import {inflateSync} from 'node:zlib';
import {controlSnapshots} from './controls.mjs';
import {decodeLinks, linkRequest, linkSnapshots} from './links.mjs';
import {delta, withBrowser} from './agent.mjs';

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
    await assert.rejects(text.snapshot(), /Unsupported native control projection/);
    await assert.rejects(text.press('invalid', 'Enter'), /Unsupported key/);
    await assert.rejects(text.click('invalid'), /stale handle/);
    await assert.rejects(text.insertText('invalid', 'x'), /stale handle/);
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

test('native control handles are stable, opaque and scoped to a single open page', async () => {
  const html = `<input aria-label="A &amp; B" value="雪" readonly>
                <input type="CHECKBOX" checked="false" aria-label="Done" disabled>`;
  let retained;
  await withBrowser({backend}, async ({open}) => {
    const a = await open(html);
    retained = await open(html);
    const before = await a.snapshot();
    assert.equal(before.backend, 'native');
    assert.equal(before.projection, 'form-controls');
    assert.deepEqual(before.nodes.map(({handle, ...node}) => node), [
      {role: 'textbox', name: 'A & B', value: '雪', readonly: true},
      {role: 'checkbox', name: 'Done', disabled: true, checked: 'true'},
    ]);
    const order = before.nodes.map(node => node.handle);
    assert.equal(new Set(order).size, 2);
    const other = await retained.snapshot();
    assert.throws(() => delta(before, other), /document scope/);
    for (const node of other.nodes) assert.ok(!order.includes(node.handle));
    await assert.rejects(a.screenshot(), /Unsupported native layout/);
    const after = await a.snapshot();
    assert.deepEqual(delta(before, after), {added: [], removed: [], changed: [], order});
    before.nodes[0].handle = 'spoofed';
    assert.deepEqual(await a.snapshot(), after);
    await a.close();
    await assert.rejects(a.snapshot(), /Closed document/);
    assert.deepEqual(await retained.snapshot(), other);
  });
  await assert.rejects(retained.snapshot(), /session ended/);
});

test('length-prefixed control data cannot issue commands or forge records', async () => {
  await withBrowser({backend}, async ({open}) => {
    const value = 'PSQ\t{"role":"checkbox"}'.repeat(5000);
    const page = await open(`<input value='${value}' aria-label='PSQ'>`);
    const snap = await page.snapshot();
    assert.equal(snap.nodes.length, 1);
    assert.equal(snap.nodes[0].value, value);
    assert.deepEqual(await page.snapshot(), snap);
    const empty = await open('<!doctype html>');
    assert.deepEqual((await empty.snapshot()).nodes, []);
    assert.equal(firstPixel(await empty.screenshot()), 'ffffff');
  });
});

test('decoder rejects malformed control records without changing prior handles', () => {
  const {decode} = controlSnapshots();
  const valid = Buffer.alloc(13);
  valid.writeUInt32BE(1);
  const snap = decode(valid);
  for (const flags of [2, 9, 20, 32]) {
    const data = Buffer.from(valid);
    data[4] = flags;
    assert.throws(() => decode(data), /Invalid control/);
  }
  const badLength = Buffer.from(valid);
  badLength.writeUInt32BE(2, 5);
  assert.throws(() => decode(badLength), /Invalid control/);
  assert.throws(() => decode(Buffer.concat([badLength, Buffer.from([0xff, 0xff])])), TypeError);
  assert.throws(() => decode(Buffer.alloc(13)), /Invalid control/);
  assert.throws(() => decode(Buffer.concat([valid, valid])), /Invalid control/);
  assert.throws(() => decode(valid.subarray(0, 12)), /Truncated/);
  assert.deepEqual(decode(valid), snap);
});

test('activation rejects out-of-scope, disabled, wrapped and unsupported controls', async () => {
  const checkbox = '<input type=checkbox>';
  await withBrowser({backend}, async ({open}) => {
    const other = await open(checkbox);
    const page = await open('<input><input type=checkbox disabled>' + checkbox);
    const before = await page.snapshot();
    const [text, disabled, enabled] = before.nodes;
    await assert.rejects(page.click(text.handle), /Expected a checkbox/);
    await assert.rejects(page.click(disabled.handle), /Disabled/);
    disabled.disabled = false;
    await assert.rejects(page.press(disabled.handle, 'Space'), /Disabled/);
    await assert.rejects(page.press(enabled.handle, 'Enter'), /Unsupported key/);
    await assert.rejects(other.click(enabled.handle), /stale handle/);
    await assert.rejects(page.click('4'), /stale handle/);
    const stable = await page.snapshot();
    assert.ok(stable.nodes[1].disabled);
    assert.ok(stable.nodes.every(node => !node.focused && node.checked !== 'true'));
    for (const html of [checkbox.repeat(40), '<div>' + checkbox + '</div>']) {
      const unsupported = await open(html);
      const original = await unsupported.snapshot();
      const handle = original.nodes[0].handle;
      await assert.rejects(unsupported.click(handle), /Unsupported native control geometry/);
      await assert.rejects(unsupported.press(handle, 'Space'), /Unsupported native control geometry/);
      assert.deepEqual(await unsupported.snapshot(), original);
    }
    await page.close();
    await assert.rejects(page.click(enabled.handle), /Closed document/);
  });
});

test('native editing is bounded and rejected operations leave snapshots unchanged', async () => {
  await withBrowser({backend}, async ({open}) => {
    const page = await open('<input readonly><input disabled><input type=checkbox><input>');
    const before = await page.snapshot();
    const [locked, disabled, box, field] = before.nodes.map(n => n.handle);
    await assert.rejects(page.insertText(locked, 'x'), /Read-only/);
    await assert.rejects(page.press(locked, 'End'), /Read-only/);
    await assert.rejects(page.insertText(disabled, 'x'), /Disabled/);
    await assert.rejects(page.insertText(box, 'x'), /Expected a text/);
    await assert.rejects(page.press(box, 'Backspace'), /Expected a text/);
    await assert.rejects(page.insertText(field, null), /well-formed/);
    await assert.rejects(page.insertText(field, '\ud800'), /well-formed/);
    await assert.rejects(page.insertText(field, 'abc\r\nQ'), /Unsupported/);
    await assert.rejects(page.insertText(field, 'Q\0S'), /Unsupported/);
    await assert.rejects(page.insertText(field, '雪'.repeat(1366)), /4096/);
    assert.deepEqual(await page.snapshot(), before);
    const value = 'x'.repeat(4096);
    await page.insertText(field, value);
    await assert.rejects(page.insertText(field, 'a'), /Unsupported/);
    assert.equal((await page.snapshot()).nodes[3].value, value);
    await page.press(field, 'Backspace');
    await page.insertText(field, 'b');
    assert.equal((await page.snapshot()).nodes[3].value, value.slice(1) + 'b');
    const other = await open('<input value="é🌍">');
    const initial = await other.snapshot();
    for (const key of ['ArrowRight', 'ArrowLeft', 'Delete', 'Backspace']) {
      await assert.rejects(other.press(initial.nodes[0].handle, key), /Unsupported/);
    }
    assert.deepEqual(await other.snapshot(), initial);
  });
});

test('native replacement retires its process and leaves no state on the next document', async t => {
  const children = [];
  const record = message => children.push(message.process);
  subscribe('child_process', record);
  t.after(() => unsubscribe('child_process', record));
  await withBrowser({backend}, async ({open}) => {
    const page = await open(fixture('navy'));
    await assert.rejects(page.replaceContent('x'.repeat(1024 * 1024 + 1)), /exceeds/);
    assert.equal(firstPixel(await page.screenshot()), '000080');
    assert.equal(children.length, 1);
    await page.replaceContent(fixture('red'));
    assert.equal(firstPixel(await page.screenshot()), 'ff0000');
    assert.equal(children.length, 2);
    assert.equal(children[0].exitCode, 0);
    assert.equal(children[1].exitCode, null);
  });
  assert.ok(children[1].signalCode || children[1].exitCode === 0);
});

test('static links are private to each document and never authorize control input', async () => {
  await withBrowser({backend}, async ({open}) => {
    const html = '<nav><a href="https://H:443/a/../#x">Open &amp; Read</a></nav>';
    const page = await open(html);
    assert.equal(page.followFixture, undefined);
    const first = await page.links();
    const {handle, ...link} = first.nodes[0];
    assert.deepEqual(link, {role: 'link', name: 'Open & Read', href: 'https://h/#x'});
    await assert.rejects(page.click(handle), /stale handle/);
    await assert.rejects(page.snapshot(), /control projection/);
    assert.deepEqual(delta(first, await page.links()), {
      added: [], changed: [], removed: [], order: [handle],
    });
    first.nodes[0].href = 'https://spoof.invalid/';
    assert.equal((await page.links()).nodes[0].href, link.href);
    const [before, , after] = await Promise.all([page.links(), page.replaceContent(html), page.links()]);
    assert.equal(before.nodes[0].handle, handle);
    assert.notEqual(after.nodes[0].handle, handle);
    assert.throws(() => delta(before, after), /scope/);
    for (const href of ['../path', 'javascript:void(0)', 'https://u@h/']) {
      await page.replaceContent(`<a href="${href}">Name</a>`);
      await assert.rejects(page.links(), /link projection/);
    }
    await page.replaceContent('<div></div>');
    assert.deepEqual((await page.links()).nodes, []);
    await page.close();
    await assert.rejects(page.links(), /Closed document/);
  });
});

test('malformed link data cannot change a live private destination', () => {
  const links = linkSnapshots('native');
  const href = 'https://h/';
  const row = {id: 7, name: 'X', href};
  const data = Buffer.concat([Buffer.alloc(12), Buffer.from('X' + href)]);
  data.writeUInt32BE(7);
  data.writeUInt32BE(1, 4);
  data.writeUInt32BE(href.length, 8);
  assert.deepEqual(decodeLinks(data), [row]);
  for (let n = 1; n < data.length; n++) assert.throws(() => decodeLinks(data.subarray(0, n)));
  const [{handle}] = links.project([row]).nodes;
  assert.throws(() => links.project([row, row]));
  for (const invalid of ['https://u:p@h/', 'file:///p', 'https://h/\n', '']) {
    assert.throws(() => links.project([{...row, href: invalid}]));
  }
  assert.throws(() => linkRequest('雪'.repeat(2731)));
  assert.equal(links.resolve(handle), href);
  const [other] = links.project([{...row, href: href + 'new'}]).nodes;
  assert.throws(() => links.resolve(handle), /stale/);
  assert.equal(links.resolve(other.handle), href + 'new');
  links.clear();
  assert.throws(() => links.resolve(other.handle), /stale/);
});

test('network events expose loss, single-reader pressure and session closure', async () => {
  const {networkJournal} = await import('./events.mjs');
  const log = networkJournal();
  const reader = log.subscribe();
  assert.throws(log.subscribe, /already/);
  for (let id = 1; id <= 200; id++) log.emit({kind: 'start', id});
  const first = await reader.next();
  assert.deepEqual(first.value, {kind: 'start', id: 73, missed: 72});
  assert.ok(Object.isFrozen(first.value));
  assert.equal((await reader.next()).value.missed, 0);
  await reader.return();
  const live = log.subscribe();
  const read = live.next();
  await assert.rejects(live.next(), /pending/);
  log.emit({kind: 'response', id: 201});
  assert.equal((await read).value.id, 201);
  const last = live.next();
  log.close();
  assert.deepEqual(await last, {done: true});
  assert.throws(log.subscribe, /ended/);
});

test('live history evicts old URLs, preserves position after rejection and clears on replacement', async () => {
  const {openPage} = await import('./page.mjs');
  const make = async html => {
    if (html === 'bad') throw new Error('Document rejected');
    return {close: async () => {}};
  };
  const load = async url => ({html: url, navigation: {requestURL: url}});
  const page = await openPage(make, () => {}, '', load, {requestURL: '0'}, true);
  for (let i = 1; i < 80; i++) await page.navigateURL(String(i));
  const history = await page.history();
  assert.equal(history.index, 63);
  assert.equal(history.urls[0], '16');
  assert.ok(Object.isFrozen(history.urls));
  await assert.rejects(page.navigateURL('bad'), /rejected/);
  assert.deepEqual(await page.history(), history);
  await page.back();
  await page.replaceContent('');
  assert.deepEqual(await page.history(), {index: -1, urls: []});
  await page.close();
});

test('query frames reject malformed records and recover after valid refusals', async () => {
  const {decodeMatches, querySnapshots, queryRequest} = await import('./queries.mjs');
  assert.deepEqual([...queryRequest('#Q')], [70, 0, 0, 0, 2, 35, 81]);
  assert.deepEqual([...queryRequest('#Q', true)], [77, 0, 0, 0, 2, 35, 81]);
  assert.throws(() => decodeMatches(Buffer.alloc(7)), /frame/);
  assert.throws(() => decodeMatches(Buffer.alloc(2056)), /frame/);
  const bindings = querySnapshots(backend);
  assert.throws(() => bindings.first([{id: 1, ordinal: 0}, {id: 2, ordinal: 1}]), /frame/);
  for (const rows of [
    [{id: 0, ordinal: 1}], [{id: 1, ordinal: -1}],
    [{id: 1, ordinal: 1}, {id: 1, ordinal: 2}],
    [{id: 2, ordinal: 2}, {id: 1, ordinal: 1}],
  ]) assert.throws(() => bindings.project(rows), /Invalid query/);

  await withBrowser({backend}, async browser => {
    const page = await browser.open('<div><span>');
    assert.deepEqual(await page.queryAll('div span'), await page.queryAll('div > span'));
    assert.deepEqual((await page.queryAll('div + span')).nodes, []);
    await assert.rejects(page.queryAll('div || span'), /Unsupported native/);
    assert.deepEqual((await page.queryAll('span')).nodes.map(n => n.ordinal), [4]);
    await page.replaceContent('<p><svg/>');
    await assert.rejects(page.queryAll('p'), /Unsupported native/);
    await assert.rejects(page.query('p'), /Unsupported native/);
    await page.close();
  });
});

test('element text bindings and frame decoding fail closed', async () => {
  const {textRequest, decodeText, querySnapshots} = await import('./queries.mjs');
  const map = querySnapshots('native');
  const [{handle}] = map.project([{id: 258, ordinal: 0}]).nodes;
  assert.deepEqual([...textRequest(map.resolve(handle))], [71, 0, 0, 1, 2]);
  assert.equal(decodeText(Buffer.alloc(0)), '');
  assert.equal(decodeText(Buffer.from('\uFEFF')), '\uFEFF');
  assert.throws(() => decodeText(Buffer.of(0xff)), TypeError);
  assert.throws(() => decodeText(Buffer.alloc(65537)), RangeError);
  map.clear();
  assert.throws(() => map.resolve(handle), /stale/);
});

test('attribute frames distinguish absence from truncation and empty values', async () => {
  const {decodeAttribute, attributeRequest} = await import('./queries.mjs');
  assert.deepEqual([...attributeRequest(257, 'é')], [86, 0, 0, 1, 1, 0, 0, 0, 2, 195, 169]);
  assert.equal(decodeAttribute(Buffer.of(0)), null);
  assert.equal(decodeAttribute(Buffer.of(1)), '');
  assert.throws(() => decodeAttribute(Buffer.of(1, 0xff)), TypeError);
  for (const invalid of [[], [2], [0, 0]]) {
    assert.throws(() => decodeAttribute(Buffer.from(invalid)), /frame/);
  }
});
