import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, http3Source] = process.argv.slice(2);
const grant = {
  backend: 'native', origin, peer, caFile, http3Source,
  pageCache: true, stylesheets: true, credentials: 'same-origin',
};

async function verifyTheme(browser, page, color) {
  const expected = await browser.open('<!doctype html><style>body{background-color:navy}div{height:20px;background-color:'
    + color + '}</style><body><div></div>');
  const current = await page.navigation();
  assert.equal(current.stylesheets, 2);
  assert.equal(current.cacheStatus, 'network');
  assert.deepEqual(await page.screenshot(), await expected.screenshot());
  await expected.close();
}

await withOrigin(grant, async browser => {
  const page = await browser.openURL(origin + '/account/login');
  await verifyTheme(browser, page, 'red');
  await page.navigateURL(origin + '/account/page');
  await verifyTheme(browser, page, 'red');
  await page.reload();
  await verifyTheme(browser, page, 'red');
  for (const [path, color] of [
    ['rotate', 'blue'], ['logout', 'green'], ['page', 'green'],
    ['login', 'red'], ['switch', 'blue'], ['page', 'blue'],
  ]) {
    await page.navigateURL(origin + '/account/' + path);
    await verifyTheme(browser, page, color);
  }
  await page.close();
});

await withOrigin(grant, async browser => {
  const page = await browser.openURL(origin + '/account/page');
  await verifyTheme(browser, page, 'green');
  await page.close();
});
