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
    await assert.rejects(page.selectText(input.handle), /stale/);
    await assert.rejects(page.selectText(box.handle), /text field/);
    await assert.rejects(page.selectText(find(before, 'textbox', 'Locked').handle), /Read-only/);
    await assert.rejects(page.selectText(find(before, 'textbox', 'Off').handle), /Disabled/);
    assert.deepEqual(await page.snapshot(), before);

    await page.selectText(handle);
    assert.deepEqual(task(await page.snapshot()), {...task(before), focused: true});
    await Promise.all([
      page.selectText(handle), page.blur(handle), page.focus(box.handle),
      page.insertText(handle, '雪'), page.insertText(handle, '!'),
    ]);
    assert.equal(task(await page.snapshot()).value, '雪!');
    assert.equal(await page.getAttribute(input.handle, 'value'), 'abc');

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
    await page.close();
  });
}
