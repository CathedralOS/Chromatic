import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {withBrowser, delta} from './agent.mjs';

const inventory = JSON.parse(readFileSync(new URL('../../docs/inventory.json', import.meta.url)));
const backend = 'chromium';

function find(snapshot, role, name) {
  const matches = snapshot.nodes.filter(node => node.role === role && node.name === name);
  assert.equal(matches.length, 1, JSON.stringify(snapshot));
  return matches[0];
}

test('backend selection is mandatory and never falls back', async () => {
  for (const backend of [undefined, null, '', 'auto', 'bogus']) {
    await assert.rejects(withBrowser({backend}, () => assert.fail()), /explicitly/);
  }
});

test('AX handles survive edits, stay scoped and expire on close', async () => {
  const html = '<input aria-label="Task"><input type=checkbox aria-label="Done">';
  let retained;
  await withBrowser({backend}, async browser => {
    const pin = inventory.upstream.chromium;
    assert.equal(browser.backend, backend);
    assert.equal(browser.version.split('/')[1], pin.version);
    assert.equal(browser.revision, '@' + pin.commit);
    const first = await browser.open(html);
    const second = await browser.open(html);
    retained = second;
    const before = await first.snapshot();
    const other = await second.snapshot();
    const field = find(before, 'textbox', 'Task');
    const box = find(before, 'checkbox', 'Done');
    assert.equal(before.backend, backend);
    assert.throws(() => delta(before, other), /document scope/);
    assert.equal(box.checked, 'false');
    assert.notEqual(find(other, 'checkbox', 'Done').handle, box.handle);
    await assert.rejects(second.click(box.handle), /stale handle/);
    await assert.rejects(first.click('Done'), /stale handle/);

    const text = '雪 🌍 <button>stay text</button>';
    await first.insertText(field.handle, text);
    await first.click(box.handle);
    const after = await first.snapshot();
    const changes = delta(before, after);
    const edited = find(after, 'textbox', 'Task');
    const toggled = find(after, 'checkbox', 'Done');
    assert.equal(edited.handle, field.handle);
    assert.equal(edited.value, text);
    assert.equal(toggled.handle, box.handle);
    assert.equal(toggled.checked, 'true');
    assert.ok(changes.changed.includes(edited));
    assert.ok(changes.changed.includes(toggled));
    assert.deepEqual(changes.order, after.nodes.map(node => node.handle));
    assert.deepEqual(await second.snapshot(), other);
    const png = await first.screenshot();
    assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
    assert.equal(png.readUInt32BE(16), 800);
    assert.equal(png.readUInt32BE(20), 600);

    await first.close();
    await assert.rejects(first.click(box.handle), /Closed document/);
    await assert.rejects(first.snapshot(), /Closed document/);
    await second.click(find(other, 'checkbox', 'Done').handle);
    assert.equal(find(await second.snapshot(), 'checkbox', 'Done').checked, 'true');
  });
  await assert.rejects(retained.snapshot(), /session ended/);
});

test('only enabled, visible, uncovered controls accept supported input', async () => {
  await withBrowser({backend}, async ({open}) => {
    const page = await open(`
      <input type=checkbox aria-label="Locked" disabled>
      <input readonly aria-label="Read">
      <input type=checkbox aria-label="Covered" style="position:fixed;top:105px;left:5px">
      <div style="position:fixed;top:100px;left:0;width:100px;height:100px"></div>
      <input type=checkbox aria-label="Invisible" style="opacity:0">
      <button aria-label="Other"></button>
      <textarea aria-label="Note"></textarea>`);
    const snap = await page.snapshot();
    const handle = (role, name) => find(snap, role, name).handle;
    await assert.rejects(page.click(handle('checkbox', 'Locked')), /Disabled/);
    await assert.rejects(page.insertText(handle('textbox', 'Read'), 'ignored'), /Read-only/);
    await assert.rejects(page.click(handle('checkbox', 'Covered')), /hidden or covered/);
    await assert.rejects(page.press(handle('checkbox', 'Covered'), 'Space'), /hidden or covered/);
    await assert.rejects(page.press(handle('checkbox', 'Locked'), 'Space'), /Disabled/);
    await assert.rejects(page.click(handle('checkbox', 'Invisible')), /hidden or covered/);
    await assert.rejects(page.click(handle('button', 'Other')), /Expected a checkbox/);
    const note = handle('textbox', 'Note');
    await assert.rejects(page.insertText(note, 3), /Expected text/);
    await Promise.all([page.insertText(note, 'A'), page.insertText(note, 'B')]);
    const after = await page.snapshot();
    assert.equal(find(after, 'textbox', 'Note').value, 'AB');
    for (const name of ['Locked', 'Invisible', 'Covered']) {
      assert.equal(find(after, 'checkbox', name).checked, 'false');
    }
  });
});

test('deltas identify additions, removals, edits and ordering', () => {
  const a = {handle: 'a', name: 'a'};
  const b = {handle: 'b', name: 'b'};
  const c = {handle: 'c', name: 'c'};
  const edit = {...a, name: 'edited'};
  assert.deepEqual(delta({scope: 's', nodes: [a, b]}, {scope: 's', nodes: [c, edit]}), {
    added: [c], changed: [edit], removed: ['b'], order: ['c', 'a'],
  });
});

test('keyboard editing uses the focused handle, preserves ordering and releases Space', async () => {
  await withBrowser({backend}, async ({open}) => {
    const html = '<input aria-label="A"><textarea aria-label="B"></textarea>' +
      '<input type=checkbox aria-label="Done"><input aria-label="Read" readonly>' +
      '<input aria-label="Hidden" style="opacity:0"><input aria-label="Locked" disabled>';
    const page = await open(html);
    const other = await open(html);
    const before = await page.snapshot();
    const a = find(before, 'textbox', 'A').handle;
    const b = find(before, 'textbox', 'B').handle;
    const box = find(before, 'checkbox', 'Done').handle;
    await assert.rejects(other.press(a, 'Space'), /stale handle/);
    await page.insertText(a, 'A🌍C');
    await Promise.all([
      page.press(a, 'ArrowLeft'), page.press(a, 'Backspace'), page.press(a, 'Space'),
    ]);
    assert.equal(find(await page.snapshot(), 'textbox', 'A').value, 'A C');
    await Promise.all([
      page.press(a, 'Home'), page.press(a, 'ArrowRight'), page.press(a, 'Delete'),
      page.press(a, 'End'), page.insertText(a, '!'),
    ]);
    await page.insertText(b, 'Other');
    await page.press(b, 'Backspace');
    await page.press(box, 'Space');
    const after = await page.snapshot();
    assert.equal(find(after, 'textbox', 'A').value, 'AC!');
    assert.equal(find(after, 'textbox', 'B').value, 'Othe');
    assert.equal(find(after, 'checkbox', 'Done').checked, 'true');
    assert.equal(find(after, 'checkbox', 'Done').focused, true);
    await page.press(box, 'Space');
    assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'false');
    for (const code of ['Tab', 'Enter', 'F5', '__proto__', null, {code: 'Home'}]) {
      await assert.rejects(page.press(a, code), /Unsupported key/);
    }
    await assert.rejects(page.press(box, 'Delete'), /Expected a text field/);
    for (const [name, error] of [['Read', /Read-only/], ['Hidden', /hidden or covered/], ['Locked', /Disabled/]]) {
      await assert.rejects(page.press(find(before, 'textbox', name).handle, 'Backspace'), error);
    }
    assert.equal(find(await page.snapshot(), 'textbox', 'A').value, 'AC!');
    await page.close();
    await assert.rejects(page.press(box, 'Space'), /Closed document/);
  });
});

test('both backends support the same offline screenshot lifecycle', async () => {
  for (const backend of ['native', 'chromium']) {
    const page = await withBrowser({backend}, async browser => {
      assert.equal(browser.backend, backend);
      const page = await browser.open('<!doctype html><main style="height:25px;background-color:teal">');
      const png = await page.screenshot();
      assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
      assert.equal(png.readUInt32BE(16), 800);
      assert.equal(png.readUInt32BE(20), 600);
      await page.close();
      await assert.rejects(page.screenshot(), /Closed document/);
      return page;
    });
    await assert.rejects(page.screenshot(), /session ended/);
  }
});

test('native control records match the textbox and checkbox subset of pinned AX', async () => {
  const inputs = [
    '<input aria-label="Task"><input type="checkbox" aria-label="Done">',
    '<input value="  two words  " readonly><input type=checkbox checked disabled>',
    '<input type=TeXT name=comment aria-label="A &amp; B" value="雪 🌍">',
    '<input disabled readonly value="z"><input aria-label="y" value="">',
    '<form><input type=checkbox value=yes checked=false><input type=text disabled></form>',
    '<!doctype html><meta charset="utf-8"><title>Title</title><main><div><input></div></main>',
    '<meta charset=" uTF8 "><input aria-label="雪" value="茶">',
    '<input aria-label=first aria-label=second value=one value=two>',
    '<input aria-label="Duplicated"><input aria-label="Duplicated">',
    '<input aria-label="Shown"><template><input aria-label="Hidden"></template>' +
      '<input type=checkbox aria-label="After">',
  ];
  async function project(backend) {
    return withBrowser({backend}, async browser => {
      if (backend === 'chromium') assert.equal(browser.revision, '@' + inventory.upstream.chromium.commit);
      const documents = [];
      for (const source of inputs) {
        const page = await browser.open(source);
        const {nodes} = await page.snapshot();
        const controls = backend === 'native' ? nodes :
          nodes.filter(n => n.role === 'checkbox' || n.role === 'textbox');
        documents.push(controls.map(({handle, ...record}) => record));
        await page.close();
      }
      return documents;
    });
  }
  const expected = await project('chromium');
  assert.equal(expected.flat().length, 16);
  assert.deepEqual(await project('native'), expected);
});

test('native and Chromium checkbox focus, checked state and deltas agree', async () => {
  async function replay(backend) {
    return withBrowser({backend}, async ({open}) => {
      const html = '<!doctype html><input aria-label="Task">' +
        '<input type=checkbox aria-label="One"> <input type=checkbox checked aria-label="Two">';
      const page = await open(html);
      const separate = await open(html);
      const untouched = await separate.snapshot();
      let before = await page.snapshot();
      const one = find(before, 'checkbox', 'One').handle;
      const two = find(before, 'checkbox', 'Two').handle;
      const observations = [];
      for (const [id, key] of [[one, false], [two, true], [two, true], [one, true], [one, false]]) {
        const action = key ? page.press(id, 'Space') : page.click(id);
        const pending = page.snapshot();
        await action;
        const after = await pending;
        assert.equal(find(after, 'checkbox', 'One').handle, one);
        assert.equal(find(after, 'checkbox', 'Two').handle, two);
        const changes = delta(before, after);
        const fields = ({name, checked, focused}) => [name, checked, Boolean(focused)];
        observations.push({
          changed: changes.changed.filter(n => n.role === 'checkbox').map(fields),
          controls: after.nodes.filter(n => n.role === 'checkbox').map(fields),
        });
        before = after;
      }
      assert.deepEqual(await separate.snapshot(), untouched);
      return observations;
    });
  }
  const expected = await replay('chromium');
  assert.deepEqual(expected[0].changed, [['One', 'true', true]]);
  assert.deepEqual(expected[1].changed, [['One', 'true', false], ['Two', 'false', true]]);
  assert.deepEqual(await replay('native'), expected);
});

test('native and Chromium text edits preserve each caret and transfer focus', async () => {
  const actions = [
    ['x', 'insert', 'a'], ['x', 'ArrowRight'], ['y', 'insert', 'c'], ['b', 'Space'],
    ['x', 'insert', 'd'], ['x', 'Home'], ['x', 'Delete'], ['x', 'End'],
    ['x', 'Backspace'], ['x', 'ArrowLeft'], ['x', 'Space'], ['y', 'insert', 'X'],
    ['y', 'Home'], ['y', 'insert', '雪 🌍 '], ['y', 'End'], ['y', 'insert', 'é'], ['b', 'click'],
  ];
  async function replay(backend) {
    return withBrowser({backend}, async ({open}) => {
      const page = await open('<input value=hello aria-label=x><input value=two aria-label=y>' +
        '<input type=checkbox aria-label=b>');
      let before = await page.snapshot();
      const roles = new Set(['textbox', 'checkbox']);
      const controls = snap => snap.nodes.filter(n => roles.has(n.role));
      const handles = Object.fromEntries(controls(before).map(n => [n.name, n.handle]));
      const records = [];
      for (const [name, key, text] of actions) {
        if (key === 'insert') await page.insertText(handles[name], text);
        else if (key === 'click') await page.click(handles[name]);
        else await page.press(handles[name], key);
        const after = await page.snapshot();
        for (const node of controls(after)) assert.equal(node.handle, handles[node.name]);
        records.push({
          nodes: controls(after).map(({handle, ...node}) => node),
          changed: delta(before, after).changed.filter(n => roles.has(n.role)).map(n => n.name),
        });
        before = after;
      }
      return records;
    });
  }
  const expected = await replay('chromium');
  assert.equal(expected[4].nodes[0].value, 'ahdello');
  assert.equal(expected.at(-1).nodes[1].value, '雪 🌍 cXtwoé');
  assert.deepEqual(await replay('native'), expected);
});

for (const backend of ['native', 'chromium']) {
  test(backend + ' replaces static content in order and revokes the old scope', async () => {
    let retained;
    await withBrowser({backend}, async ({open}) => {
      const html = '<input aria-label=Task><input type=checkbox aria-label=Done>';
      const page = await open(html);
      retained = page;
      const initial = await page.snapshot();
      const text = find(initial, 'textbox', 'Task');
      const box = find(initial, 'checkbox', 'Done');
      await page.insertText(text.handle, 'old');
      await assert.rejects(page.replaceContent({}), /HTML string/);
      assert.equal(find(await page.snapshot(), 'textbox', 'Task').value, 'old');

      const clicked = page.click(box.handle);
      const last = page.snapshot();
      const replacing = page.replaceContent(html);
      const next = page.snapshot();
      const expired = assert.rejects(page.click(box.handle), /stale handle/);
      await Promise.all([clicked, replacing, expired]);
      assert.equal(find(await last, 'checkbox', 'Done').checked, 'true');
      const fresh = await next;
      assert.throws(() => delta(initial, fresh), /document scope/);
      const second = find(fresh, 'checkbox', 'Done');
      assert.notEqual(second.handle, box.handle);
      assert.equal(second.checked, 'false');
      assert.equal(find(fresh, 'textbox', 'Task').value ?? '', '');
      await assert.rejects(page.insertText(text.handle, 'leaked'), /stale handle/);
      await page.press(second.handle, 'Space');
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'true');

      await page.replaceContent('<!doctype html><body style="background-color:teal">');
      assert.equal((await page.screenshot()).readUInt32BE(16), 800);
      await assert.rejects(page.press(second.handle, 'Space'), /stale handle/);
      await page.close();
      await assert.rejects(page.replaceContent(html), /Closed document/);
    });
    await assert.rejects(retained.replaceContent(''), /session ended/);
  });
}

test('link names and canonical destinations match AX in tree order', async () => {
  const fixtures = [
    '<nav><p><a href="HTTPS://H:443/./x">A &amp; B</a></p></nav>' +
      '<a href="http://0x7f.1:80/#frag">After</a>',
    '<!doctype html><meta charset="UTF-8"><main><p>Prefix</p>' +
      '<a aria-label="Read 雪" href="https://example.org/a b?x=1&amp;y=2">Label</a>' +
      '<a href="https://example.org/雪">雪</a></main>',
    '<section><a href="https://[::1]/">Same</a><a href="https://[::1]/">Same</a></section>',
    '<title>None</title><div>None</div>',
    '<meta charset="x-unicode20utf8"><a href="https://h/雪">雪</a>' +
      '<a href="https://h/tea">茶</a>',
    '<a href="https://h/first">First</a><template><template>' +
      '<a href="https://h/hidden">Hidden</a></template></template><a href="https://h/last">Last</a>',
  ];
  await withBrowser({backend}, async reference => {
    await withBrowser({backend: 'native'}, async native => {
      for (const [index, html] of fixtures.entries()) {
        async function inspect(browser) {
          const page = await browser.open(html);
          const first = await page.links();
          assert.equal(first.backend, browser.backend);
          assert.equal(first.projection, 'static-links');
          assert.equal(first.nodes.length, index === 3 ? 0 : 2);
          assert.equal(new Set(first.nodes.map(n => n.handle)).size, first.nodes.length);
          assert.deepEqual(await page.links(), first);
          if (browser === reference) {
            const full = await page.snapshot();
            assert.throws(() => delta(first, full), /scope/);
            assert.deepEqual(await page.links(), first);
          }
          await page.close();
          return first.nodes.map(({handle, ...record}) => record);
        }
        assert.deepEqual(await inspect(native), await inspect(reference), html);
      }
    });
  });
});

test('document title follows the active document on both backends', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<title>First</title><title>Later</title>');
      const [first, , second] = await Promise.all([
        page.title(), page.replaceContent('<title> Second &amp;  final </title>'), page.title(),
      ]);
      assert.deepEqual([first, second], ['First', 'Second & final']);
      for (const [source, expected] of [
        ['<p>untitled', ''],
        ['<title></title><title>Later</title>', ''],
        ['<template><title>Detached</title></template><title>Live</title>', 'Live'],
        ['<svg><title>Vector</title></svg><title>HTML</title>', 'HTML'],
        ['<title>\t A\r\n B&#12;C&#13;D&nbsp;E \n </title>', 'A B C D\u00a0E'],
        ['<title>\ufeff雪 &lt;b&gt; 🌊</title><form name=title></form>', '\ufeff雪 <b> 🌊'],
        ['<title>raw <i>text</i> &amp; end', 'raw <i>text</i> & end'],
      ]) {
        await page.replaceContent(source);
        assert.equal(await page.title(), expected, backend + ' ' + source);
      }
      await page.close();
      await assert.rejects(page.title(), /Closed/);
    });
  }
});

test('document title limit counts UTF-8 bytes after whitespace collapse', async () => {
  const limit = 'é'.repeat(32768);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<title>  ' + limit + '  </title>');
      assert.equal(await page.title(), limit);
      await page.replaceContent('<title>' + limit + 'x</title><p>');
      await assert.rejects(page.title(), /65536/);
      assert.equal((await page.queryAll('p')).nodes.length, 1);
      await page.close();
    });
  }
});

test('offline fragment changes preserve query handles and obey document order', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<!doctype html><base href="https://example.invalid/">' +
        '<a name=x></a><template><p id=x></p></template><main id=x><i></i></main>' +
        '<p id=x></p><a name=Legend></a><p id="A B"></p><p id="雪"></p><p id="%E9%9B%AA"></p>');
      const main = await page.query('main');
      assert.equal(await page.query(':target'), null);
      const [, first, all] = await Promise.all([
        page.setFragment('x'), page.query(':target'), page.queryAll(':TARGET'),
      ]);
      assert.deepEqual(first, main);
      assert.deepEqual(all.nodes, [main]);
      assert.deepEqual(await page.query(':target > i'), await page.query('i'));
      assert.equal(await page.query('main:not(:target)'), null);
      await assert.rejects(page.setFragment(null), /fragment/);
      await assert.rejects(page.setFragment('\ud800'), /fragment/);
      await assert.rejects(page.setFragment('é'.repeat(513)), /1024/);
      assert.deepEqual(await page.query(':target'), main);
      for (const [text, selector] of [
        ['legend', null], ['Legend', 'a[name=Legend]'], ['A B', '[id="A B"]'],
        ['雪', '[id="%E9%9B%AA"]'], ['%E9%9B%AA', '[id="%E9%9B%AA"]'],
        ['https://example.invalid/#x', null], ['é'.repeat(512), null], ['x', 'main'], ['', null],
      ]) {
        await page.setFragment(text);
        const expected = selector ? await page.query(selector) : null;
        if (selector) assert.ok(expected);
        assert.deepEqual(await page.query(':target'), expected, backend + ' ' + text);
      }
      assert.equal(await page.getAttribute(main.handle, 'id'), 'x');
      await page.setFragment('x');
      await page.replaceContent('<main id=x></main><a name=Legend></a>');
      assert.equal(await page.query(':target'), null);
      await page.setFragment('legend');
      assert.deepEqual(await page.query(':target'), await page.query('a'));
      await page.close();
      await assert.rejects(page.setFragment('x'), /Closed/);
    });
  }
});

test('checked queries observe live input without rewriting HTML', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<input type=checkbox aria-label="Done">');
      assert.equal(await page.query(':checked'), null);
      const input = await page.query('input');
      const box = find(await page.snapshot(), 'checkbox', 'Done');
      await page.click(box.handle);
      assert.deepEqual(await page.query(':checked'), input);
      assert.deepEqual((await page.queryAll('input:checked')).nodes, [input]);
      assert.equal(await page.getAttribute(input.handle, 'checked'), null);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'true');
      await page.press(box.handle, 'Space');
      assert.equal(await page.query(':checked'), null);
      assert.deepEqual(await page.query('input:not(:checked)'), input);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'false');
      await page.close();
    });
  }
});

test('first match shares query identity above the snapshot limit', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const html = '<table><div id=x>First</div></table>' + '<br>'.repeat(257);
      const page = await browser.open(html);
      const node = await page.query('table, div');
      assert.equal(node.ordinal, 3);
      assert.equal(await page.textContent(node.handle), 'First');
      assert.deepEqual(node, (await page.queryAll('#x')).nodes[0]);
      assert.equal(await page.query('#missing'), null);
      assert.equal((await page.query('*')).ordinal, 0);
      await assert.rejects(page.queryAll('br'));
      assert.equal((await page.query('br')).ordinal, 5);
      await assert.rejects(page.query('div, ['));
      await assert.rejects(page.query('\ud800'), /selector/);
      await assert.rejects(page.query('雪'.repeat(342)), /1024/);
      const [before, , after] = await Promise.all([
        page.query('#x'), page.replaceContent('<p id=x>Second'), page.query('#x'),
      ]);
      assert.deepEqual(before, node);
      assert.notEqual(after.handle, node.handle);
      await assert.rejects(page.textContent(node.handle), /stale/);
      assert.equal(await page.textContent(after.handle), 'Second');
      await page.close();
      await assert.rejects(page.query('p'), /Closed document/);
    });
  }
});

test('document query handles are read-only, stable and scoped on both backends', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const html = '<table><div id=A></div><td><template><div></div></template></table><p>';
      const page = await browser.open(html);
      const first = await page.queryAll('td, #a, div');
      assert.equal(first.backend, backend);
      assert.equal(first.projection, 'document-elements');
      assert.deepEqual(first.nodes.map(n => n.ordinal), [3, 7]);
      const one = await page.queryAll('div');
      assert.deepEqual(delta(first, one), {added: [], changed: [],
        removed: [first.nodes[1].handle], order: [first.nodes[0].handle]});
      assert.deepEqual((await page.queryAll('#absent')).nodes, []);
      assert.deepEqual(await page.queryAll('div, td'), first);
      assert.deepEqual(await page.queryAll(':scope > body > div:first-child'), one);
      assert.deepEqual(await page.queryAll('div:first-child, :root tr > td:only-child'), first);
      await assert.rejects(page.queryAll('div, :first-child()'));
      await assert.rejects(page.queryAll(null), /selector/);
      await assert.rejects(page.queryAll('\ud800'), /selector/);
      await assert.rejects(page.queryAll('雪'.repeat(342)), /1024/);
      await assert.rejects(page.queryAll('['));
      const [before, , after] = await Promise.all([
        page.queryAll('div'), page.replaceContent(html), page.queryAll('div'),
      ]);
      assert.deepEqual(before, one);
      assert.notEqual(before.nodes[0].handle, after.nodes[0].handle);
      assert.throws(() => delta(before, after), /scope/);
      await page.replaceContent('<!doctype html><input type=checkbox id=A>');
      assert.deepEqual((await page.queryAll('#a')).nodes, []);
      const checkbox = await page.queryAll('input');
      const controls = await page.snapshot();
      assert.throws(() => delta(checkbox, controls), /scope/);
      await assert.rejects(page.click(checkbox.nodes[0].handle), /stale|Unknown/);
      assert.deepEqual(await page.queryAll('#A'), checkbox);
      await page.replaceContent('<br>'.repeat(256));
      await assert.rejects(page.queryAll('*'));
      assert.equal((await page.queryAll('br')).nodes.length, 256);
      await page.close();
      await assert.rejects(page.queryAll('br'), /Closed document/);
    });
  }
});

test('element text follows the static DOM and respects document and handle scopes', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const html = '<div>\uFEFF a&amp;\r\n<span hidden>雪</span><!--skip--><br>' +
        '<template>inert</template><script>1<2</script><style>.a{}</style> end </div>' +
        '<form>next<input name=textContent value=initial></form>';
      const page = await browser.open(html);
      const [div, template, form, input] = (await page.queryAll('div, template, form, input')).nodes;
      assert.equal(await page.textContent(div.handle), '\uFEFF a&\n雪1<2.a{} end ');
      assert.equal(await page.textContent(template.handle), '');
      assert.equal(await page.textContent(form.handle), 'next');
      assert.equal(await page.textContent(input.handle), '');
      const other = await browser.open(html);
      await other.queryAll('div');
      await assert.rejects(other.textContent(div.handle), /stale/);
      await other.close();
      await assert.rejects(page.textContent(4), /stale/);
      const [last] = await Promise.all([page.textContent(form.handle), page.replaceContent('<input>')]);
      assert.equal(last, 'next');
      await page.queryAll('input');
      await assert.rejects(page.textContent(input.handle), /stale/);
      const controls = await page.snapshot();
      await assert.rejects(page.textContent(controls.nodes[0].handle), /stale/);
      await page.close();
      await assert.rejects(page.textContent(div.handle), /Closed document/);
    });
  }
});

test('element text rejects whole oversized UTF-8 replies and keeps the document usable', async () => {
  const full = 'é'.repeat(32768);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<div><span>' + full + '</span>!</div><p>ok');
      const [div, span, p] = (await page.queryAll('div, span, p')).nodes;
      await assert.rejects(page.textContent(div.handle), /65536/);
      assert.equal(await page.textContent(span.handle), full);
      assert.equal(await page.textContent(p.handle), 'ok');
      await page.close();
    });
  }
});

test('attribute reads preserve absent, empty and decoded values on both backends', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<form DATA-q="\uFEFF雪&amp;Q" data-Q=second id=f novalidate data-Ä=X>' +
        '<input name=getAttribute><a href="../p?q=1&amp;r">link</a></form>');
      const [form, anchor] = (await page.queryAll('form,a')).nodes;
      assert.equal(await page.getAttribute(form.handle, 'daTA-Q'), '\uFEFF雪&Q');
      assert.equal(await page.getAttribute(form.handle, 'noValidate'), '');
      assert.equal(await page.getAttribute(form.handle, 'data-Ä'), 'X');
      assert.equal(await page.getAttribute(form.handle, 'data-ä'), null);
      assert.equal(await page.getAttribute(form.handle, ''), null);
      assert.equal(await page.getAttribute(form.handle, 'id\0Q'), null);
      assert.equal(await page.getAttribute(form.handle, "';throw 0;//"), null);
      assert.equal(await page.getAttribute(anchor.handle, 'HREF'), '../p?q=1&r');
      assert.deepEqual((await page.queryAll('a[HREF]')).nodes, [anchor]);
      await assert.rejects(page.getAttribute(form.handle, null), /name/);
      await assert.rejects(page.getAttribute(form.handle, '\ud800'), /name/);
      await assert.rejects(page.getAttribute(form.handle, 'é'.repeat(513)), /1024/);
      assert.equal(await page.getAttribute(form.handle, 'é'.repeat(512)), null);
      assert.equal(await page.textContent(form.handle), 'link');
      await page.replaceContent('<form id=new>');
      await page.queryAll('form');
      await assert.rejects(page.getAttribute(form.handle, 'id'), /stale/);
      await page.close();
    });
  }
});

test('attribute reads enforce the UTF-8 limit before publishing a value', async () => {
  const value = 'é'.repeat(32768);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(`<div title="${value}" data-over="${value}!">`);
      const [{handle}] = (await page.queryAll('div')).nodes;
      await assert.rejects(page.getAttribute(handle, 'data-over'), /65536/);
      assert.equal(await page.getAttribute(handle, 'title'), value);
      await page.close();
    });
  }
});
