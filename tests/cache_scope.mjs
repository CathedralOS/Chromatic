// The independent nginx log checks each request, validator and cookie.
// Each refusal gets its own profile because a failed submission is terminal.
import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, version] = process.argv.slice(2);
const grant = {
  backend: 'native', origin, peer, caFile, stylesheets: true, pageCache: true,
  credentials: 'same-origin', ...(version === '3' && {http3Source: peer}),
};
await withOrigin(grant, async browser => {
  await browser.withPagePool(async pool => {
    const page = await pool.openURL(origin + '/login');
    assert.equal((await page.navigation()).stylesheets, 1);
    await page.navigateURL(origin + '/switch');
    await page.navigateURL(origin + '/logout');
    await page.navigateURL(origin + '/visitor');
    await page.close();
  });
  const page = await browser.openURL(origin + '/after');
  await page.close();
});

for (const path of ['/wrong-type', '/unapproved', '/redirect']) {
  await withOrigin(grant, async browser => {
    await assert.rejects(browser.withPagePool(pool => pool.openURL(origin + path)), /transport failed/);
    await assert.rejects(browser.openURL(origin + '/never'), /ended/);
  });
}
await withOrigin(grant, async browser => {
  await assert.rejects(browser.withPagePool(async pool => {
    const page = await pool.openURL(origin + '/login');
    await page.close();
    await pool.openURL('https://other.invalid/never');
  }), /transport failed/);
});
await withOrigin(grant, async browser => {
  const started = performance.now();
  await assert.rejects(browser.withPagePool(pool => pool.openURL(origin + '/delay')), /transport failed/);
  assert.ok(performance.now() - started >= 4500);
  await assert.rejects(browser.openURL(origin + '/never'), /ended/);
});
