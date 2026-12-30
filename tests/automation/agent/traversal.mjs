import assert from 'node:assert/strict';
import {withBrowser} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

export async function checkTraversal(options) {
  await withBrowser(options, async browser => {
    const source = '<!doctype html><input aria-label="Start" value="start">' +
      '<input disabled aria-label="Off"><!-- gap --> <input readonly aria-label="Read" value="keep">' +
      '<input type="checkbox" aria-label="Box"><input aria-label="End" value="x😀">';
    const page = await browser.open(source);
    const snapshot = await page.snapshot();
    const [start, off, read, box, end] = ['Start', 'Off', 'Read', 'Box', 'End'].map(name =>
      find(snapshot, name === 'Box' ? 'checkbox' : 'textbox', name).handle);
    const [first, , locked, checkbox, last] = (await page.queryAll('input')).nodes;

    async function focused(node, handle) {
      assert.deepEqual(await page.query(':focus'), node);
      assert.deepEqual(await page.query(':focus-visible'), node);
      const current = await page.snapshot();
      const active = current.nodes.filter(item => item.focused && ['textbox', 'checkbox'].includes(item.role));
      assert.deepEqual(active.map(item => item.handle), handle ? [handle] : []);
    }

    await page.click(box);
    assert.equal(await page.query(':focus-visible'), null);
    await assert.rejects(page.press(off, 'Tab'), /Disabled/);
    await assert.rejects(page.press(first.handle, 'Shift+Tab'), /stale/);
    assert.deepEqual(await page.query(':focus'), checkbox);
    // Target the first field even though the pointer left focus on Box.
    await page.press(start, 'Tab');
    await focused(locked, read);
    await assert.rejects(page.press(read, 'Space'), /Read-only/);
    await page.press(read, 'Tab');
    await focused(checkbox, box);
    assert.equal(find(await page.snapshot(), 'checkbox', 'Box').checked, 'true');
    const [, selected] = await Promise.all([page.press(box, 'Tab'), page.selection(end)]);
    await focused(last, end);
    assert.deepEqual(selected, {start: 0, end: 3});
    await page.insertText(end, 'updated');
    await page.press(end, 'Shift+Tab');
    await focused(checkbox, box);
    await page.press(box, 'Tab');
    assert.deepEqual(await page.selection(end), {start: 0, end: 7});
    await page.press(box, 'Shift+Tab');
    await focused(locked, read);
    await page.press(read, 'Shift+Tab');
    await focused(first, start);
    assert.deepEqual(await page.selection(start), {start: 0, end: 5});
    assert.deepEqual(await page.selection(end), {start: 0, end: 7});
    await page.press(start, 'Shift+Tab');
    await focused(null);
    await page.replaceContent(source);
    await assert.rejects(page.press(end, 'Tab'), /stale/);
    const next = find(await page.snapshot(), 'textbox', 'End');
    await page.press(next.handle, 'Tab');
    await focused(null);
  });
}
