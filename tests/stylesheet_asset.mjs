import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, asset, caFile, integrity, http3Source] = process.argv.slice(2);
const peer = '127.0.0.1';
const stylesheetAsset = {url: asset + '/status.css', peer: '127.0.0.2', integrity};
const setup = {
  backend: 'native', origin, peer, caFile, http3Source, stylesheets: true, pageCache: true,
  stylesheetAsset,
};
for (const invalid of [
  {stylesheets: false}, {pageCache: false}, {credentials: 'same-origin'}, {stylesheetAsset: undefined},
  ...[{url: origin + '/status.css'}, {url: asset + '/a/../status.css'}, {url: asset + '/status.css#copy'},
    {peer: 'localhost'}, {integrity: 'sha256-abcd'}, {allowOptions: true}, {allowLocalSheets: 1}, {allowLocalSheets: undefined}].map(change =>
      ({stylesheetAsset: {...stylesheetAsset, ...change}})),
]) {
  await assert.rejects(withOrigin({...setup, ...invalid}, assert.fail), /grant/);
}

await withOrigin(setup, async browser => {
  const page = await browser.openURL(origin + '/status');
  const inline = await browser.open('<!doctype html><style>div{background-color:navy;height:23px}</style><body><div></div>');
  const expected = await inline.screenshot();
  await inline.close();
  assert.equal((await page.navigation()).stylesheets, 1);
  assert.deepEqual(await page.screenshot(), expected);
  await page.navigateURL(origin + '/status');
  const active = await page.navigation();
  await assert.rejects(page.navigateURL(stylesheetAsset.url), /refused/);
  assert.deepEqual(await page.navigation(), active);
  assert.deepEqual(await page.screenshot(), expected);
  for (const path of ['/wrong', '/other', '/query', '/mode', '/implicit', '/missing', '/duplicate', '/mixed', '/reverse']) {
    await assert.rejects(page.navigateURL(origin + path), /refused/);
    assert.deepEqual(await page.navigation(), active);
    assert.deepEqual(await page.screenshot(), expected);
  }
  assert.equal((await page.navigateURL(origin + '/inactive')).stylesheets, 0);
  assert.equal((await page.navigateURL(origin + '/local')).stylesheets, 1);
  assert.deepEqual(await page.screenshot(), expected);
  assert.equal((await page.navigateURL(origin + '/status')).stylesheets, 1);
  await page.reload();
  assert.deepEqual(await page.screenshot(), expected);
  await page.close();
});

// New invocations have no access to the previous profile's cached body.
await withOrigin(setup, async browser => {
  const page = await browser.openURL(origin + '/status');
  await page.close();
});
// Both navigations must request the stylesheet again despite max-age.
await withOrigin({...setup, stylesheetAsset: {...stylesheetAsset, url: asset + '/private.css'}}, async browser => {
  const page = await browser.openURL(origin + '/private');
  assert.equal((await page.navigateURL(origin + '/private')).stylesheets, 1);
  await page.close();
});
for (const name of ['replaced', 'wild', 'moved', 'absent']) {
  await withOrigin({...setup, stylesheetAsset: {...stylesheetAsset, url: asset + '/' + name + '.css'}},
    async browser => assert.rejects(browser.openURL(origin + '/' + name), /refused/));
}
const {stylesheetAsset: omitted, ...ordinary} = setup;
await withOrigin(ordinary, async browser => assert.rejects(browser.openURL(origin + '/status'), /refused/));

// Only the explicit grant may preflight a validator. The page and
// storage context survive a refusal, the candidate does not.
for (const name of ['conditional', 'stale', 'blocked', 'revoked', 'retagged', 'corrupt', 'default']) {
  const permission = {...stylesheetAsset, url: asset + '/' + name + '.css'};
  if (name !== 'default') permission.revalidate = true;
  await withOrigin({...setup, stylesheetAsset: permission}, async browser => {
    const target = origin + '/' + name;
    const page = await browser.openURL(target);
    const before = await page.navigation();
    const pixels = await page.screenshot();
    assert.equal(before.stylesheets, 1);
    if (name === 'conditional') {
      assert.equal((await page.navigateURL(target)).stylesheets, 1);
      await page.reload();
      assert.equal((await page.navigateURL(target)).stylesheets, 1);
    } else if (name === 'stale' || name === 'default') {
      assert.equal((await page.navigateURL(target)).stylesheets, 1);
    } else {
      await assert.rejects(page.navigateURL(target), /refused/);
      assert.deepEqual(await page.navigation(), before);
      assert.deepEqual(await page.screenshot(), pixels);
      assert.equal((await page.navigateURL(target)).stylesheets, 1);
    }
    assert.deepEqual(await page.screenshot(), pixels);
    await page.close();
  });
}

// A single explicit cross-origin sheet may now be placed before, after,
// or between local sheets. Later declarations must win in source order.
const mixed = {...stylesheetAsset, allowLocalSheets: true};
await withOrigin({...setup, stylesheetAsset: mixed}, async browser => {
  assert.equal(browser.withPagePool, undefined);
  const page = await browser.openURL(origin + '/middle');
  async function check(count, color, height) {
    const comparison = await browser.open(`<!doctype html><style>div{background-color:${color};height:${height}px}</style><body><div></div>`);
    assert.equal((await page.navigation()).stylesheets, count);
    assert.deepEqual(await page.screenshot(), await comparison.screenshot());
    await comparison.close();
  }
  await check(3, 'gold', 41);
  await page.navigateURL(origin + '/first');
  await check(2, 'red', 15);
  await page.navigateURL(origin + '/last');
  await check(3, 'navy', 23);
  await page.reload();
  await check(3, 'navy', 23);
  const previous = await page.navigation();
  await assert.rejects(page.navigateURL(origin + '/wrong-last'), /refused/);
  assert.deepEqual(await page.navigation(), previous);
  await check(3, 'navy', 23);
  for (const denied of ['duplicated', 'wrong', 'ungranted', 'oversize', 'mode', 'query']) {
    await assert.rejects(page.navigateURL(origin + '/' + denied + '-mixed'), /refused/);
    assert.deepEqual(await page.navigation(), previous);
  }
  await check(3, 'navy', 23);
  await page.close();
});

await withOrigin({...setup, stylesheetAsset: mixed}, async browser => {
  await assert.rejects(browser.openURL(origin + '/failure-mixed'), /refused/);
});
const changed = {...mixed, url: asset + '/replaced.css'};
await withOrigin({...setup, stylesheetAsset: changed}, async browser => {
  const page = await browser.openURL(origin + '/local');
  const previous = await page.navigation();
  const pixels = await page.screenshot();
  await assert.rejects(page.navigateURL(origin + '/altered-mixed'), /refused/);
  assert.deepEqual(await page.navigation(), previous);
  assert.deepEqual(await page.screenshot(), pixels);
  await page.close();
});
const refreshed = {...mixed, url: asset + '/conditional.css', revalidate: true};
await withOrigin({...setup, stylesheetAsset: refreshed}, async browser => {
  const page = await browser.openURL(origin + '/refresh-mixed');
  const expected = await page.screenshot();
  await page.reload();
  assert.deepEqual(await page.screenshot(), expected);
  await page.close();
});

// The first local read consumes most of the total. The TLS fixture
// observes the second socket close before a fresh header timeout.
if (!http3Source) {
  const delayed = {...mixed, url: asset + '/delayed.css'};
  await withOrigin({...setup, stylesheetAsset: delayed}, async browser => {
    await assert.rejects(browser.openURL(origin + '/one-budget'), /refused/);
  });
}
