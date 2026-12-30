import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {withBrowser} from '../../../tools/automation/agent.mjs';

const {upstream} = JSON.parse(readFileSync('docs/inventory.json'));
const inputs = ['Hello world', 'office AV'].map(text =>
  '<!doctype html><main style="font:20px/20px DejaVuSans;color:#23509a">' +
  '<div style="width:80px">' + text + '</div></main>');

test('the reference session loads the verified face for each new document', async () => {
  // The reference runner checks the actual platform glyph provider for each div.
  const {cases} = JSON.parse(execFileSync(process.execPath, ['tools/reference/latin.mjs'], {
    input: JSON.stringify({inputs, pixels: true}), timeout: 75000,
  }));
  await withBrowser({backend: 'chromium', textProfile: 'dejavu-sans-20'}, async browser => {
    assert.equal(browser.revision, '@' + upstream.chromium.commit);
    assert.equal(browser.fontSha256, upstream.latin_shaping.sha256['DejaVuSans.ttf']);
    const page = await browser.open(inputs[0]);
    for (const [i, source] of inputs.entries()) {
      if (i) await page.replaceContent(source);
      assert.ok((await page.screenshot()).equals(Buffer.from(cases[i].png, 'base64')));
    }
    await page.close();
  });
});
