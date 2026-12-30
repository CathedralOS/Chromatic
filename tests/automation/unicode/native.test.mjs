import {checkTabIndex, checkTraversal} from '../agent/traversal.mjs';
import {checkExtension, checkRanges, checkSelection} from '../agent/selection.mjs';
import {checkFill} from '../agent/fill.mjs';
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser, delta} from '../../../tools/automation/agent.mjs';
import {edits} from './actions.mjs';

const options = {backend: 'native', inputProfile: 'unicode'};

test('explicit Unicode profile handles logical movement and deletion', async () => {
  await edits(options);
});

test('unsupported profile combinations cannot fall back', async () => {
  for (const overrides of [{backend: 'chromium'}, {backend: undefined}, {inputProfile: 'auto'},
                            {inputProfile: null}, {textProfile: 'latin'}]) {
    await assert.rejects(withBrowser({...options, ...overrides}, () => assert.fail()), /Unicode input/);
  }
});

test('editing preserves constraints and document-scoped control handles', async () => {
  await withBrowser(options, async browser => {
    assert.match(browser.revision, /^sha256:[a-f0-9]{64}$/);
    const page = await browser.open('<input required value="👩‍💻"><input readonly value="雪">');
    const before = await page.snapshot();
    const [{handle}, locked] = before.nodes;
    await assert.rejects(page.press(locked.handle, 'Delete'), /Read-only/);
    await page.press(handle, 'Delete');
    const after = await page.snapshot();
    assert.equal(after.nodes[0].value, undefined);
    assert.deepEqual(delta(before, after).changed, [after.nodes[0]]);
    assert.equal((await page.queryAll('input:invalid')).nodes.length, 1);
    await page.insertText(handle, 'e\u0301');
    assert.equal((await page.queryAll('input:invalid')).nodes.length, 0);
    const edited = await page.snapshot();
    await assert.rejects(page.insertText(handle, '\n'), /Unsupported/);
    assert.deepEqual(await page.snapshot(), edited);
    await page.replaceContent('<input>');
    await page.snapshot();
    await assert.rejects(page.press(handle, 'Delete'), /stale handle/);
    await page.close();
  });
});

test('fill replaces and clears Unicode fields', () => checkFill(options));

test('Shift keys extend Unicode selections', () => checkExtension(options));
test('selectText preserves and replaces Unicode fields', () => checkSelection(options));
test('selectText validates and replaces Unicode ranges', () => checkRanges(options));

test('Tab and Shift+Tab traverse unicode controls', () => checkTraversal(options));
test('tabindex orders unicode controls without changing DOM order', () => checkTabIndex(options));
