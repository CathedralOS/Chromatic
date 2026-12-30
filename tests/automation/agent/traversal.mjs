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

export async function checkTabIndex(options) {
  await withBrowser(options, async browser => {
    // DOM order and keyboard order differ. Two controls tie for second
    // priority and one disabled control shares the first priority.
    const page = await browser.open(
      '<input aria-label="Default" value="abc">' +
      '<input aria-label="A" type=checkbox tabindex=" +02x">' +
      '<input aria-label="Negative" type=checkbox tabindex="-1">' +
      '<input aria-label="First" readonly tabindex="1">' +
      '<input aria-label="Skip" disabled type=checkbox tabindex="1">' +
      '<input aria-label="B" type=checkbox tabindex=2>' +
      '<input aria-label="Zero" type=checkbox tabindex="-0">' +
      '<input aria-label="Last" type=checkbox tabindex="2147483646">' +
      '<input aria-label="Overflow" type=checkbox tabindex="2147483648">');
    const before = await page.snapshot();
    const handles = new Map(before.nodes.filter(n => ['textbox', 'checkbox'].includes(n.role))
      .map(n => [n.name, n.handle]));
    const nodes = (await page.queryAll('input')).nodes;
    const names = ['Default', 'A', 'Negative', 'First', 'Skip', 'B', 'Zero', 'Last', 'Overflow'];
    assert.deepEqual([...handles.keys()], names);
    const expected = ['First', 'A', 'B', 'Last', 'Default', 'Zero', 'Overflow'];
    for (const [key, order] of [['Tab', expected], ['Shift+Tab', [...expected].reverse()]]) {
      for (let i = 1; i < order.length; i++) {
        await page.press(handles.get(order[i - 1]), key);
        assert.deepEqual(await page.query(':focus-visible'), nodes[names.indexOf(order[i])]);
      }
    }
    assert.deepEqual(await page.selection(handles.get('Default')), {start: 0, end: 3});
    // A negative index allows explicit focus. The next key then searches
    // in document order, including positive indices.
    await page.focus(handles.get('Negative'));
    assert.deepEqual(await page.query(':focus'), nodes[2]);
    await page.press(handles.get('Negative'), 'Tab');
    assert.deepEqual(await page.query(':focus'), nodes[3]);
    await page.press(handles.get('Negative'), 'Shift+Tab');
    assert.deepEqual(await page.query(':focus'), nodes[1]);
    await assert.rejects(page.press(handles.get('Skip'), 'Tab'), /Disabled/);
    const after = await page.snapshot();
    assert.deepEqual(after.nodes.map(n => n.handle), before.nodes.map(n => n.handle));
    assert.equal(find(after, 'checkbox', 'A').focused, true);
    assert.equal(find(after, 'checkbox', 'Negative').checked, 'false');
    assert.equal(await page.getAttribute(nodes[1].handle, 'tabindex'), ' +02x');

    // Reduced divergence. Both engines visit the largest positive index
    // forward. Pinned Chromium skips it when leaving the zero group in
    // reverse. Native follows HTML ordering and the Firefox 153 result.
    await page.replaceContent('<input id=a tabindex=2><input id=b tabindex=2147483647><input id=c>');
    const fields = (await page.snapshot()).nodes.filter(node => node.role === 'textbox');
    const [a, b] = (await page.queryAll('input')).nodes;
    await page.press(fields[0].handle, 'Tab');
    assert.deepEqual(await page.query(':focus'), b);
    await page.press(fields[2].handle, 'Shift+Tab');
    assert.deepEqual(await page.query(':focus'), options.backend === 'chromium' ? a : b);
  });
}
