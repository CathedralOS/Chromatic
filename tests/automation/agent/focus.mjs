import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser, delta} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

test('focus queries follow committed input and reset on document replacement', async () => {
  const source = '<!doctype html><input aria-label="Task"><input type="checkbox" aria-label="Done">' +
    '<input aria-label="Locked" disabled>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const body = await page.query('body');
      const [task, done] = (await page.queryAll('input')).nodes;
      const before = await page.snapshot();
      const field = find(before, 'textbox', 'Task');
      const checkbox = find(before, 'checkbox', 'Done');
      const disabled = find(before, 'textbox', 'Locked');
      assert.equal(await page.query(':focus'), null);
      await page.fill(field.handle, 'first');
      assert.deepEqual(await page.query(':FOCUS'), task);
      const root = await page.query('html');
      assert.deepEqual((await page.queryAll(':focus-within')).nodes, [root, body, task]);
      assert.deepEqual(await page.closest(task.handle, ':focus-within:not(:focus)'), body);
      assert.deepEqual(await page.query('html:has(> body:focus-within)'), root);
      assert.deepEqual(await page.queryWithin(body.handle, ':scope:FOCUS-WITHIN > :focus-within'), task);
      assert.deepEqual((await page.queryAllWithin(body.handle, ':scope > :focus')).nodes, [task]);
      assert.equal(await page.matches(task.handle, ':scope:is(:focus)'), true);
      assert.deepEqual(await page.closest(task.handle, 'body:has(> :scope:focus)'), body);
      assert.deepEqual(await page.query(':focus + input'), done);
      await assert.rejects(page.fill(disabled.handle, 'no'), /Disabled/);
      assert.deepEqual(await page.query(':focus'), task);
      assert.equal(find(await page.snapshot(), 'textbox', 'Task').focused, true);

      await page.click(checkbox.handle);
      assert.equal(await page.matches(task.handle, 'input:not(:focus)'), true);
      assert.deepEqual(await page.queryWithin(body.handle, ':checked:focus'), done);
      assert.deepEqual((await page.queryAll(':focus')).nodes, [done]);
      assert.deepEqual((await page.queryAll(':focus-within')).nodes, [root, body, done]);
      assert.equal(await page.matches(task.handle, ':focus-within'), false);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').focused, true);
      await page.press(field.handle, 'Home');
      assert.deepEqual(await page.query(':focus'), task);
      await page.replaceContent(source);
      assert.equal(await page.query(':focus'), null);
      assert.equal(await page.query(':focus-within'), null);
      await assert.rejects(page.matches(task.handle, ':focus'), /stale|Unknown/);
      await page.close();
    });
  }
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

test('focus-visible follows keyboard use and pointer focus transfers', async () => {
  const source = '<!doctype html><input aria-label="Task" value="abc">' +
    '<input type="checkbox" aria-label="Box"><input type="checkbox" aria-label="Other">' +
    '<input readonly aria-label="Note">';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const before = await page.snapshot();
      const field = find(before, 'textbox', 'Task').handle;
      const box = find(before, 'checkbox', 'Box').handle;
      const other = find(before, 'checkbox', 'Other').handle;
      const note = find(before, 'textbox', 'Note').handle;
      const [taskNode, boxNode, otherNode, noteNode] = (await page.queryAll('input')).nodes;
      const visible = () => page.query(':focus-visible');
      assert.equal(await visible(), null);
      await page.focus(box);
      assert.deepEqual(await visible(), boxNode);
      await page.click(box);
      assert.deepEqual(await visible(), boxNode);
      await page.click(other);
      assert.equal(await visible(), null);
      assert.deepEqual(await page.query(':focus:not(:focus-visible)'), otherNode);
      await page.focus(box);
      assert.equal(await visible(), null);
      await page.focus(note);
      assert.deepEqual(await visible(), noteNode);
      await assert.rejects(page.press(note, 'Home'), /Read-only/);
      await page.focus(box);
      assert.equal(await visible(), null);

      const [, byKey, , byPointer] = await Promise.all([
        page.press(box, 'Space'), visible(), page.setChecked(other, false), visible(),
      ]);
      assert.deepEqual(byKey, boxNode);
      assert.equal(byPointer, null);
      await page.selectText(field);
      assert.deepEqual(await visible(), taskNode);
      await page.insertText(field, 'x');
      await page.focus(box);
      assert.equal(await visible(), null);
      await page.fill(field, '');
      await page.focus(other);
      assert.equal(await page.matches(otherNode.handle, ':scope:FOCUS-VISIBLE'), true);
      assert.deepEqual(await page.query('body:has(> :focus-visible)'), await page.query('body'));
      await page.click(box);
      assert.equal(await visible(), null);
      await page.press(field, 'Home');
      await page.focus(other);
      assert.deepEqual(await visible(), otherNode);
      await page.blur(other);
      assert.equal(await visible(), null);
      await page.replaceContent(source);
      assert.equal(await visible(), null);
      await page.close();
    });
  }
});
