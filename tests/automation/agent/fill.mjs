import assert from 'node:assert/strict';
import {delta, withBrowser} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

export async function checkFill(options) {
  await withBrowser(options, async browser => {
    const source = '<input aria-label="Task" required value="previous"><input aria-label="Locked" readonly>' +
      '<input aria-label="Disabled" disabled><input type="checkbox" aria-label="Done">';
    const page = await browser.open(source);
    const before = await page.snapshot();
    const task = snapshot => find(snapshot, 'textbox', 'Task');
    const {handle} = task(before);
    for (const bad of [undefined, null, 1, '\ud800', 'a\rb', 'a\nb', '\0', '雪'.repeat(1366)]) {
      await assert.rejects(page.fill(handle, bad), /text|4096/);
    }
    for (const [role, name, message] of [
      ['textbox', 'Disabled', /Disabled/],
      ['textbox', 'Locked', /Read-only/],
      ['checkbox', 'Done', /text field/],
    ]) {
      await assert.rejects(page.fill(find(before, role, name).handle, 'x'), message);
    }
    assert.deepEqual(await page.snapshot(), before);
    const text = '雪 <input> 👋 "quoted"';
    await page.fill(handle, text);
    const after = await page.snapshot();
    assert.equal(task(after).handle, handle);
    assert.equal(task(after).value, text);
    assert.equal(task(after).focused, true);
    assert.ok(delta(before, after).changed.includes(task(after)));
    const input = (await page.query('input')).handle;
    assert.equal(await page.getAttribute(input, 'value'), 'previous');

    await page.press(handle, 'Home');
    await Promise.all([page.fill(handle, 'new'), page.insertText(handle, '!')]);
    assert.equal(task(await page.snapshot()).value, 'new!');
    const full = '雪'.repeat(1365) + '!';
    await page.fill(handle, full);
    assert.equal(task(await page.snapshot()).value, full);
    await page.fill(handle, '');
    assert.equal(task(await page.snapshot()).value ?? '', '');
    assert.equal((await page.queryAll('input:invalid')).nodes.length, 1);
    await page.fill(handle, '');
    await page.insertText(handle, 'again');
    assert.equal(task(await page.snapshot()).value, 'again');
    assert.equal((await page.queryAll('input:invalid')).nodes.length, 0);
    await page.replaceContent(source);
    await page.snapshot();
    await assert.rejects(page.fill(handle, 'stale'), /stale handle/);
    await page.close();
    await assert.rejects(page.fill(handle, 'closed'), /Closed document/);
  });
}
