import assert from 'node:assert/strict';
import {test} from 'node:test';
import {accessibilityOrder} from '../../../tools/automation/accessibility.mjs';
import {decodeLinks, linkRequest, linkSnapshots} from '../../../tools/automation/links.mjs';
import {delta, withBrowser} from '../../../tools/automation/agent.mjs';

const backend = 'native';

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
  const {networkJournal} = await import('../../../tools/automation/events.mjs');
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
  const {openPage} = await import('../../../tools/automation/page.mjs');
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
  const {decodeMatches, querySnapshots, queryRequest} = await import('../../../tools/automation/queries.mjs');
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
    await assert.rejects(page.queryAll('p, ['), /Unsupported native/);
    await assert.rejects(page.query('p, ['), /Unsupported native/);
    const paragraph = await page.query('p');
    assert.equal(paragraph.ordinal, 3);
    assert.deepEqual((await page.queryAll('p')).nodes, [paragraph]);
    assert.equal((await page.query('p > svg')).ordinal, 4);
    await page.close();
  });
});

test('element text bindings and frame decoding fail closed', async () => {
  const {textRequest, decodeText, querySnapshots} = await import('../../../tools/automation/queries.mjs');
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
  const {decodeAttribute, attributeRequest, attributeNSRequest} = await import('../../../tools/automation/queries.mjs');
  assert.deepEqual([...attributeRequest(257, 'é')], [86, 0, 0, 1, 1, 0, 0, 0, 2, 195, 169]);
  assert.deepEqual([...attributeNSRequest(257, 'a', 'é')],
    [78, 0, 0, 1, 1, 0, 0, 0, 1, 97, 0, 0, 0, 2, 195, 169]);
  assert.equal(decodeAttribute(Buffer.of(0)), null);
  assert.equal(decodeAttribute(Buffer.of(1)), '');
  assert.throws(() => decodeAttribute(Buffer.of(1, 0xff)), TypeError);
  for (const invalid of [[], [2], [0, 0]]) {
    assert.throws(() => decodeAttribute(Buffer.from(invalid)), /frame/);
  }
});

test('element namespace frames have two UTF-8 fields without a handle', async () => {
  const {tagNSRequest} = await import('../../../tools/automation/queries.mjs');
  assert.deepEqual([...tagNSRequest(null, '*')], [85, 0, 0, 0, 0, 0, 0, 0, 1, 42]);
  assert.deepEqual([...tagNSRequest('*', 'é')], [85, 0, 0, 0, 1, 42, 0, 0, 0, 2, 195, 169]);
  assert.throws(() => tagNSRequest('*', 'é'.repeat(513)), RangeError);
});

test('AX child order crosses ignored ancestors and rejects malformed trees', () => {
  const root = {nodeId: 'r', childIds: ['a', 'b']};
  const a = {nodeId: 'a', parentId: 'r', ignored: true, childIds: ['c']};
  const b = {nodeId: 'b', parentId: 'r'};
  const c = {nodeId: 'c', parentId: 'a'};
  assert.deepEqual(accessibilityOrder([root, a, b, c]), [root, a, c, b]);
  assert.deepEqual(accessibilityOrder([b, a, root, c]), [root, a, c, b]);
  for (const malformed of [
    [], [root, a, b], [root, a, b, c, c], [root, a, b, {...c, parentId: 'b'}],
    [root, a, b, c, {nodeId: 'd'}], [root, a, b, c, {nodeId: 'd', parentId: 'c'}],
    [root, {...a, childIds: ['c', 'c']}, b, c], [root, a, b, {...c, childIds: ['a']}],
    [root, {...a, childIds: 'c'}, b, c],
  ]) assert.throws(() => accessibilityOrder(malformed), /AX/);
});
