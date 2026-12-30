import assert from 'node:assert/strict';
import {withBrowser} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

export async function checkControlNames(backend) {
  await withBrowser({backend}, async browser => {
    const page = await browser.open(
      '<input placeholder="Search &amp; find" aria-placeholder="Fallback" title=" ">' +
      '<input title="Include 雪" placeholder="Ignored" type=checkbox aria-label="">');
    const before = await page.snapshot();
    const field = find(before, 'textbox', 'Search & find');
    const box = find(before, 'checkbox', 'Include 雪');
    await page.fill(field.handle, 'changed');
    await page.click(box.handle);
    const after = await page.snapshot();
    const edited = find(after, 'textbox', 'Search & find');
    const checked = find(after, 'checkbox', 'Include 雪');
    assert.equal(edited.handle, field.handle);
    assert.equal(checked.handle, box.handle);
    assert.equal(edited.value, 'changed');
    assert.equal(checked.checked, 'true');
    await page.close();
  });
}
