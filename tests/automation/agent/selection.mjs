import assert from 'node:assert/strict';
import {withBrowser} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

export async function checkSelection(options) {
  await withBrowser(options, async browser => {
    const source = '<!doctype html><input aria-label="Task" required value="abc">' +
      '<input aria-label="Locked" readonly><input aria-label="Off" disabled>' +
      '<input type="checkbox" aria-label="Done">';
    const page = await browser.open(source);
    const before = await page.snapshot();
    const task = snapshot => find(snapshot, 'textbox', 'Task');
    const {handle} = task(before);
    const box = find(before, 'checkbox', 'Done');
    const input = await page.query('input');
    await assert.rejects(page.selection(input.handle), /stale/);
    await assert.rejects(page.selection(box.handle), /text field/);
    await assert.rejects(page.selection(find(before, 'textbox', 'Locked').handle), /Read-only/);
    await assert.rejects(page.selection(find(before, 'textbox', 'Off').handle), /Disabled/);
    assert.deepEqual(await page.selection(handle), {start: 0, end: 0});
    await assert.rejects(page.selectText(input.handle), /stale/);
    await assert.rejects(page.selectText(box.handle), /text field/);
    await assert.rejects(page.selectText(find(before, 'textbox', 'Locked').handle), /Read-only/);
    await assert.rejects(page.selectText(find(before, 'textbox', 'Off').handle), /Disabled/);
    assert.deepEqual(await page.snapshot(), before);

    await page.selectText(handle);
    assert.deepEqual(await page.selection(handle), {start: 0, end: 3});
    assert.deepEqual(task(await page.snapshot()), {...task(before), focused: true});
    await Promise.all([
      page.selectText(handle), page.blur(handle), page.focus(box.handle),
      page.insertText(handle, '雪'), page.insertText(handle, '!'),
    ]);
    assert.equal(task(await page.snapshot()).value, '雪!');
    assert.equal(await page.getAttribute(input.handle, 'value'), 'abc');

    // UTF-16 counts a supplementary scalar twice and a combining mark
    // separately. A read after focus moved must leave it on the checkbox.
    const text = 'a😀e\u0301雪';
    const [, caret, , , selected] = await Promise.all([
      page.fill(handle, text), page.selection(handle), page.selectText(handle),
      page.focus(box.handle), page.selection(handle),
    ]);
    assert.deepEqual(caret, {start: 6, end: 6});
    assert.deepEqual(selected, {start: 0, end: 6});
    const after = await page.snapshot();
    assert.equal(find(after, 'checkbox', 'Done').focused, true);
    assert.equal(task(after).value, text);
    await page.insertText(handle, 'abc');
    await page.press(handle, 'ArrowLeft');
    assert.deepEqual(await page.selection(handle), {start: 2, end: 2});
    assert.equal(task(await page.snapshot()).value, 'abc');

    for (const [key, expected] of [
      ['ArrowLeft', 'X😀β'], ['ArrowRight', '😀βX'], ['Home', 'X😀β'], ['End', '😀βX'],
      ['Backspace', 'X'], ['Delete', 'X'], ['Space', ' X'],
    ]) {
      await page.fill(handle, '😀β');
      await page.selectText(handle);
      await page.press(handle, key);
      await page.insertText(handle, 'X');
      assert.equal(task(await page.snapshot()).value, expected, key);
    }
    await page.selectText(handle);
    await page.insertText(handle, '');
    assert.deepEqual(await page.query('input:invalid'), input);
    await page.selectText(handle);
    await page.insertText(handle, 'ok');
    assert.equal(task(await page.snapshot()).value, 'ok');
    await page.selectText(handle);
    await page.fill(handle, 'next');
    await page.insertText(handle, '!');
    assert.equal(task(await page.snapshot()).value, 'next!');
    await page.replaceContent(source);
    await assert.rejects(page.selectText(handle), /stale/);
    await assert.rejects(page.selection(handle), /stale/);
    await page.close();
    await assert.rejects(page.selection(handle), /Closed document/);
  });
}

export async function checkRanges(options) {
  await withBrowser(options, async browser => {
    const html = '<!doctype html><input aria-label="Task" value="abcdef"><input type="checkbox" aria-label="Done">';
    const page = await browser.open(html);
    const snapshot = await page.snapshot();
    const {handle} = find(snapshot, 'textbox', 'Task');
    const box = find(snapshot, 'checkbox', 'Done');
    const read = () => page.selection(handle);
    const value = async () => find(await page.snapshot(), 'textbox', 'Task').value;
    const select = (start, end) => page.selectText(handle, {start, end});
    await assert.rejects(page.selectText(box.handle, {start: 0, end: 0}), /text field/);
    for (const bad of [null, {}, {start: -1, end: 2}, {start: 2, end: 1}, {start: 1.5, end: 2},
      {start: 0, end: 4097}, {start: '1', end: 2}]) {
      await assert.rejects(page.selectText(handle, bad), RangeError);
    }
    await assert.rejects(select(0, 7), /Unsupported/);
    assert.deepEqual(await page.snapshot(), snapshot);

    // Capture offsets at enqueue time and keep the selected range on blur.
    const range = {start: 1, end: 4};
    const queued = page.selectText(handle, range);
    range.end = 5;
    await queued;
    assert.deepEqual(await read(), {start: 1, end: 4});
    await page.focus(box.handle);
    await assert.rejects(select(0, 8), /Unsupported/);
    assert.equal(find(await page.snapshot(), 'checkbox', 'Done').focused, true);
    assert.deepEqual(await read(), {start: 1, end: 4});
    await page.insertText(handle, 'XYZ!');
    assert.equal(await value(), 'aXYZ!ef');
    assert.deepEqual(await read(), {start: 5, end: 5});

    for (const [key, result, caret] of [
      ['ArrowLeft', 'abcdef', 1], ['ArrowRight', 'abcdef', 4],
      ['Home', 'abcdef', 0], ['End', 'abcdef', 6],
      ['Backspace', 'aef', 1], ['Delete', 'aef', 1], ['Space', 'a ef', 2],
    ]) {
      await page.fill(handle, 'abcdef');
      await select(1, 4);
      await page.press(handle, key);
      assert.equal(await value(), result, key);
      assert.deepEqual(await read(), {start: caret, end: caret}, key);
    }
    await select(2, 2);
    await page.insertText(handle, 'x');
    assert.equal(await value(), 'a xef');

    await page.fill(handle, 'a😀e\u0301z');
    await page.focus(box.handle);
    for (const [start, end] of [[1, 2], [2, 3], [3, 4], [4, 5]]) {
      await assert.rejects(select(start, end), /Unsupported/);
    }
    assert.equal(find(await page.snapshot(), 'checkbox', 'Done').focused, true);
    if (options.inputProfile === 'unicode' || options.backend === 'chromium') {
      await select(1, 5);
      assert.deepEqual(await read(), {start: 1, end: 5});
      await page.insertText(handle, '雪');
      assert.equal(await value(), 'a雪z');
      assert.deepEqual(await read(), {start: 2, end: 2});
    } else {
      await assert.rejects(select(1, 5), /Unsupported/);
      assert.equal(await value(), 'a😀e\u0301z');
    }
    await page.replaceContent(html);
    await assert.rejects(select(0, 1), /stale/);
    await page.close();
  });
}

export async function checkExtension(options) {
  await withBrowser(options, async browser => {
    const html = '<!doctype html><input aria-label="Task" value="abcdef">' +
      '<input type="checkbox" aria-label="Done"><input readonly aria-label="Locked">';
    const page = await browser.open(html);
    const snapshot = await page.snapshot();
    const {handle} = find(snapshot, 'textbox', 'Task');
    const box = find(snapshot, 'checkbox', 'Done').handle;
    const locked = find(snapshot, 'textbox', 'Locked').handle;
    const select = (start, end = start) => page.selectText(handle, {start, end});
    const press = key => page.press(handle, key);
    const range = async (start, end = start) =>
      assert.deepEqual(await page.selection(handle), {start, end});
    const value = async () => find(await page.snapshot(), 'textbox', 'Task').value;
    await assert.rejects(page.press(box, 'Shift+End'), /text field/);
    await assert.rejects(page.press(locked, 'Shift+Home'), /Read-only/);
    await assert.rejects(press('Shift+Delete'), /Unsupported key/);
    assert.deepEqual(await page.snapshot(), snapshot);

    // Keep the anchor at 3 when crossing it in either direction.
    await select(3);
    for (const [key, start, end] of [
      ['Shift+ArrowLeft', 2, 3], ['Shift+ArrowRight', 3, 3],
      ['Shift+ArrowRight', 3, 4], ['Shift+Home', 0, 3], ['Shift+ArrowLeft', 0, 3],
      ['Shift+End', 3, 6], ['Shift+ArrowRight', 3, 6], ['Shift+ArrowLeft', 3, 5],
    ]) {
      await press(key);
      await range(start, end);
    }
    await select(1, 4);
    await press('Shift+ArrowLeft');
    await range(1, 3);
    for (const [key, result, caret] of [
      ['ArrowLeft', 'abcdef', 2], ['ArrowRight', 'abcdef', 4],
      ['Home', 'abcdef', 0], ['End', 'abcdef', 6],
      ['Backspace', 'abef', 2], ['Delete', 'abef', 2], ['Space', 'ab ef', 3],
    ]) {
      await page.fill(handle, 'abcdef');
      await select(4);
      await Promise.all([press('Shift+ArrowLeft'), press('Shift+ArrowLeft')]);
      await range(2, 4);
      await press(key);
      assert.equal(await value(), result, key);
      await range(caret);
    }

    await page.fill(handle, 'a😀e\u0301');
    await press('Shift+Home');
    await range(0, 5);
    if (options.inputProfile === 'unicode' || options.backend === 'chromium') {
      await press('Shift+ArrowRight');
      await range(1, 5);
      await press('Shift+ArrowRight');
      await range(3, 5);
      await page.insertText(handle, 'X');
      assert.equal(await value(), 'a😀X');
    } else {
      await page.focus(box);
      await assert.rejects(press('Shift+ArrowRight'), /Unsupported/);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').focused, true);
      await range(0, 5);
      await page.insertText(handle, 'X');
      assert.equal(await value(), 'X');
    }
    await page.replaceContent(html);
    await assert.rejects(press('Shift+Home'), /stale/);
    await page.close();
  });
}
