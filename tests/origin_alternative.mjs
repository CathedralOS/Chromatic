import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, port] = process.argv.slice(2);
const grant = {backend: 'native', origin, peer, caFile, http3Source: peer, credentials: 'same-origin'};
const http3AlternativePort = Number(port);

for (const invalid of [port, -1, 0, 65536, 90.5, Number(new URL(origin).port)]) {
  await assert.rejects(withOrigin({...grant, http3AlternativePort: invalid}, assert.fail), /alternative grant/);
}
for (const invalid of [{http3Source: undefined}, {stylesheets: true}]) {
  await assert.rejects(withOrigin({...grant, http3AlternativePort, ...invalid}, assert.fail), /alternative grant/);
}

await withOrigin(grant, async browser => {
  const page = await browser.openURL(origin + '/seed');
  await page.navigateURL(origin + '/page');
  await page.close();
});
await withOrigin({...grant, http3AlternativePort}, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  const page = await browser.openURL(origin + '/age');
  for (const path of ['/page', '/seed', '/clear', '/page', '/seed']) {
    await page.navigateURL(origin + path);
    assert.equal((await page.navigation()).requestURL, origin + path);
  }
  const prior = await page.navigation();
  await assert.rejects(page.navigateURL(origin + '/wrong'), /refused/);
  assert.equal(await page.navigation(), prior);
  await page.navigateURL(origin + '/page');
  assert.equal((await page.navigation()).requestURL, origin + '/page');
  await page.close();
});
