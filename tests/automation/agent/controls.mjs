import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {withBrowser, delta} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

const inventory = JSON.parse(readFileSync(new URL('../../../docs/inventory.json', import.meta.url)));
const backend = 'chromium';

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
    await assert.rejects(page.fill(note, 'blocked'), /single-line/);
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
    '<input aria-label=A placeholder=P title=T><input title=T aria-label=A type=checkbox>' +
      '<input title=T placeholder=P aria-label=" "><input aria-label="" title="" placeholder=P>' +
      '<input aria-placeholder=H placeholder=P value=filled><input aria-placeholder=H placeholder="">' +
      '<input aria-placeholder=H type=checkbox><input placeholder=P type=checkbox title=T>' +
      '<input type=checkbox placeholder=P><input title="A &amp; B" title=other>' +
      '<input title=T placeholder="two  words"><input placeholder=雪>',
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
  assert.equal(expected.flat().length, 28);
  assert.deepEqual(expected.find(records => records.length === 12).map(record => record.name),
    ['A', 'A', 'T', 'P', 'P', 'H', '', 'T', '', 'A & B', 'T', '雪']);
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

test('required inputs reflect typing, clearing and checkbox actions on the same handles', async () => {
  const html = '<!doctype html><input aria-label="Task" required>' +
    '<input aria-label="Done" type=checkbox required>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async ({open}) => {
      const page = await open(html);
      const input = await page.query('input');
      const box = await page.query('input[type=checkbox]');
      assert.deepEqual((await page.queryAll(':invalid')).nodes, [input, box]);
      const before = await page.snapshot();
      const text = find(before, 'textbox', 'Task').handle;
      const toggle = find(before, 'checkbox', 'Done').handle;
      await page.insertText(text, 'A');
      assert.equal(await page.matches(input.handle, ':valid:required'), true);
      assert.deepEqual(await page.query(':invalid'), box);
      await page.click(toggle);
      assert.equal(await page.query(':invalid'), null);
      assert.deepEqual(await page.query(':valid:checked'), box);
      const filled = await page.snapshot();
      assert.equal(find(filled, 'textbox', 'Task').value, 'A');
      assert.equal(find(filled, 'checkbox', 'Done').checked, 'true');
      await page.press(text, 'End');
      await page.press(text, 'Backspace');
      assert.deepEqual(await page.closest(input.handle, ':invalid'), input);
      await page.press(toggle, 'Space');
      assert.deepEqual((await page.queryAll(':invalid')).nodes, [input, box]);
      assert.equal(await page.query('[value], [checked]'), null);
      await page.close();
    });
  }
});

test('fill does not silently truncate a field with maxlength', async () => {
  await withBrowser({backend}, async ({open}) => {
    const page = await open('<input aria-label="Limit" maxlength=2 value="ok">');
    const before = await page.snapshot();
    const {handle} = find(before, 'textbox', 'Limit');
    await assert.rejects(page.fill(handle, 'too long'), /maxlength/);
    assert.deepEqual(await page.snapshot(), before);
    await page.close();
  });
});

test('explicit focus transfers without editing or activating a control', async () => {
  const html = '<!doctype html><input aria-label="Task" value="abc">' +
    '<input aria-label="Done" type="checkbox" checked>' +
    '<input aria-label="Note" readonly value="note"><input aria-label="Off" disabled>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const other = await browser.open(html);
      const before = await page.snapshot();
      const task = find(before, 'textbox', 'Task');
      const box = find(before, 'checkbox', 'Done');
      const note = find(before, 'textbox', 'Note');
      const off = find(before, 'textbox', 'Off');
      const [field, check, locked] = (await page.queryAll('input')).nodes;
      await other.snapshot();
      await assert.rejects(other.focus(box.handle), /stale/);
      await assert.rejects(page.focus(field.handle), /stale/);
      assert.equal(await other.query(':focus'), null);
      const [, selected, after] = await Promise.all([
        page.focus(box.handle), page.query(':focus'), page.snapshot(),
      ]);
      assert.deepEqual(selected, check);
      assert.deepEqual(delta(before, after).changed, [{...box, focused: true}]);
      await page.focus(box.handle);
      assert.deepEqual(await page.snapshot(), after);
      await page.focus(note.handle);
      assert.deepEqual(await page.query(':focus'), locked);
      await assert.rejects(page.fill(note.handle, 'x'), /Read-only/);
      await assert.rejects(page.focus(off.handle), /Disabled/);
      assert.deepEqual(find(await page.snapshot(), 'textbox', 'Note'), {...note, focused: true});
      await page.focus(task.handle);
      assert.deepEqual(await page.query(':focus'), field);
      assert.deepEqual(delta(before, await page.snapshot()).changed, [{...task, focused: true}]);
      await page.replaceContent(html);
      await assert.rejects(page.focus(task.handle), /stale/);
      assert.equal(await page.query(':focus'), null);
      await other.close();
      await page.close();
    });
  }
});

test('setChecked observes queued state and preserves focus on retries', async () => {
  const html = '<!doctype html><input aria-label="Task"><input aria-label="Done" type="checkbox">' +
    '<input aria-label="Locked" type="checkbox" disabled checked>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const before = await page.snapshot();
      const task = find(before, 'textbox', 'Task');
      const box = find(before, 'checkbox', 'Done');
      const locked = find(before, 'checkbox', 'Locked');
      const element = await page.query('input[type=checkbox]');
      await assert.rejects(page.setChecked(box.handle, 'false'), /boolean/);
      await assert.rejects(page.setChecked(task.handle, false), /Expected a checkbox/);
      await assert.rejects(page.setChecked(locked.handle, true), /Disabled/);
      await assert.rejects(page.setChecked(element.handle, true), /stale/);
      await page.setChecked(box.handle, false);
      assert.deepEqual(await page.snapshot(), before);
      const [, , selected, , , after] = await Promise.all([
        page.setChecked(box.handle, true), page.setChecked(box.handle, true),
        page.query(':checked:focus'), page.focus(task.handle),
        page.setChecked(box.handle, true), page.snapshot(),
      ]);
      assert.deepEqual(selected, element);
      assert.deepEqual(find(after, 'checkbox', 'Done'), {...box, checked: 'true'});
      assert.equal(find(after, 'textbox', 'Task').focused, true);
      assert.equal(await page.getAttribute(element.handle, 'checked'), null);
      await page.setChecked(box.handle, false);
      assert.deepEqual(find(await page.snapshot(), 'checkbox', 'Done'), {...box, focused: true});
      await page.replaceContent(html);
      await assert.rejects(page.setChecked(box.handle, true), /stale/);
      await page.close();
    });
  }
});

test('blur clears only the requested focus and preserves control state', async () => {
  const html = '<!doctype html><input aria-label="Task" value="abc">' +
    '<input aria-label="Done" type="checkbox" checked>' +
    '<input aria-label="Note" readonly value="note"><input aria-label="Off" disabled>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const before = await page.snapshot();
      const task = find(before, 'textbox', 'Task');
      const box = find(before, 'checkbox', 'Done');
      const note = find(before, 'textbox', 'Note');
      const off = find(before, 'textbox', 'Off');
      const field = await page.query('input');
      await page.focus(task.handle);
      await page.blur(box.handle);
      await assert.rejects(page.blur(off.handle), /Disabled/);
      await assert.rejects(page.blur(field.handle), /stale/);
      assert.deepEqual(await page.query(':focus'), field);
      const [, selected, , after] = await Promise.all([
        page.blur(task.handle), page.query(':focus-within'), page.blur(task.handle), page.snapshot(),
      ]);
      assert.equal(selected, null);
      assert.deepEqual(after, before);
      for (const target of [box, note]) {
        await page.focus(target.handle);
        await page.blur(target.handle);
        assert.equal(await page.query(':focus'), null);
        assert.deepEqual(await page.snapshot(), before);
      }
      await page.replaceContent(html);
      await assert.rejects(page.blur(task.handle), /stale/);
      await page.close();
    });
  }
});
