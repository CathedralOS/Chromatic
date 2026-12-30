import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser, delta} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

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

test('text controls strip markup line breaks and preserve their DOM attributes', async () => {
  const html = '<input aria-label="Task" value="  A&#13;B\r\n雪\t C  ">' +
    '<input aria-label="Empty" value="&#13;\n" placeholder="Hint" required>' +
    '<input type=checkbox checked value="x&#10;y">';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async ({open}) => {
      const page = await open(html);
      const first = await page.query('[aria-label=Task]');
      const second = await page.query('[aria-label=Empty]');
      const before = await page.snapshot();
      const field = find(before, 'textbox', 'Task');
      const empty = find(before, 'textbox', 'Empty');
      assert.equal(field.value, '  AB雪\t C  ');
      assert.equal(empty.value ?? '', '');
      assert.equal(await page.matches(second.handle, ':invalid:placeholder-shown'), true);
      await page.press(field.handle, 'End');
      await page.insertText(field.handle, '!');
      await page.insertText(empty.handle, 'new');
      const after = await page.snapshot();
      const edited = find(after, 'textbox', 'Task');
      assert.equal(edited.handle, field.handle);
      assert.equal(edited.value, '  AB雪\t C  !');
      assert.equal(find(after, 'textbox', 'Empty').value, 'new');
      assert.equal(await page.matches(second.handle, ':valid:not(:placeholder-shown)'), true);
      assert.equal(await page.getAttribute(first.handle, 'value'), '  A\rB\n雪\t C  ');
      assert.equal(await page.getAttribute(second.handle, 'value'), '\r\n');
      await page.close();
    });
  }
});
