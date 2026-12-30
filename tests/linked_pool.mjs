import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, mode] = process.argv.slice(2);
const controller = new AbortController();
const grant = {
  backend: 'native', origin, peer, caFile, signal: controller.signal,
  pageCache: true, stylesheets: true, credentials: 'same-origin',
};
if (mode === 'cancel' || mode === 'timeout') {
  await withOrigin(grant, async browser => {
    let page;
    const started = performance.now();
    const visit = assert.rejects(browser.withPagePool(async pool => {
      page = await pool.openURL(origin + '/bare');
      await page.navigateURL(origin + '/waiting-style');
    }), /transport failed/);
    if (mode === 'cancel') {
      await new Promise(resolve => process.stdin.once('data', resolve));
      controller.abort();
    }
    await visit;
    if (mode === 'timeout') assert.ok(performance.now() - started >= 4500);
    assert.equal((await page.navigation()).requestURL, origin + '/bare');
    await assert.rejects(browser.openURL(origin + '/never'), /ended/);
    await page.close();
  });
} else {
  await withOrigin(grant, async browser => {
    let saved;
    await browser.withPagePool(async pool => {
      const first = pool.openURL(origin + '/bare');
      await assert.rejects(pool.openURL(origin + '/never'), /active/);
      saved = await first;
      await saved.navigateURL(origin + '/layout');
      assert.equal((await saved.navigation()).stylesheets, 2);
      await saved.navigateURL(origin + '/bare');
    });
    await assert.rejects(saved.navigateURL(origin + '/never'), /ended/);
    await saved.close();
    const after = await browser.openURL(origin + '/layout');
    await after.close();
  });

  for (const target of ['/cross', '/tampered', '/css-type', '/sheet-away', '/away', '/large']) {
    await withOrigin(grant, async browser => {
      await assert.rejects(browser.withPagePool(async pool => pool.openURL(origin + target)), /transport failed/);
      await assert.rejects(browser.openURL(origin + '/never'), /ended/);
    });
  }

  await withOrigin(grant, async browser => {
    await assert.rejects(browser.withPagePool(async pool => {
      const first = await pool.openURL(origin + '/bare');
      await first.close();
      await pool.openURL('https://other.invalid/never');
    }), /transport failed/);
  });
}
