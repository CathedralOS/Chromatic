import assert from 'node:assert/strict';
import {withBrowser} from '../../../tools/automation/agent.mjs';
import {find} from '../agent/roles.mjs';

// Observe movement through a subsequent edit. A snapshot of the value alone
// cannot distinguish a successful move from a key ignored by the browser.
export async function edits(options) {
  return withBrowser(options, async browser => {
    assert.equal(browser.backend, options.backend);
    assert.equal(browser.inputProfile, options.inputProfile);
    const records = [];
    // Backspace can preserve the prefix of a grapheme. Forward
    // deletion and both arrow keys use a full cluster in these cases.
    const cases = [
      ['e\u0301', 'e'], ['雪', ''], ['🇪🇸', ''], ['👋🏼', ''], ['👩‍💻', ''], ['क्ष', 'क्'],
      ['e\u0308\u0301', 'e\u0308'], ['\u1100\u1161', '\u1100'], ['❤️', ''], ['👨‍👩‍👦', ''],
    ];
    for (const [cluster, remainder] of cases) {
      const page = await browser.open('<input aria-label="Task" required>');
      const field = async () => find(await page.snapshot(), 'textbox', 'Task');
      const {handle} = await field();
      const actions = [
        ['insertText', 'az', 'az'],
        ['press', 'ArrowLeft', 'az'],
        ['insertText', cluster, 'a' + cluster + 'z'],
        ['press', 'ArrowLeft', 'a' + cluster + 'z'],
        ['press', 'Delete', 'az'],
        ['insertText', cluster, 'a' + cluster + 'z'],
        ['press', 'Home', 'a' + cluster + 'z'],
        ['press', 'ArrowRight', 'a' + cluster + 'z'],
        ['press', 'ArrowRight', 'a' + cluster + 'z'],
        ['insertText', '!', 'a' + cluster + '!z'],
        ['press', 'ArrowLeft', 'a' + cluster + '!z'],
        ['press', 'Backspace', 'a' + remainder + '!z'],
      ];
      for (const [operation, argument, expected] of actions) {
        await page[operation](handle, argument);
        const current = await field();
        assert.equal(current.handle, handle);
        assert.equal(current.value, expected, JSON.stringify({cluster, operation, argument, current}));
        records.push(current.value);
      }
      await page.close();
    }
    assert.equal(records.length, 120);
    return records;
  });
}
