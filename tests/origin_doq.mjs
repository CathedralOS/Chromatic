import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, dnsFile, port, socket, family, silencePort] = process.argv.slice(2);
const doq = {peer, source: peer, caFile: dnsFile, port: Number(port), identity: 'resolver.test'};
const grant = {backend: 'native', origin, peer, caFile, http3Source: peer, credentials: 'same-origin', doq};

for (const change of [
  {doq: undefined}, {doq: {...doq, port: 65536}}, {doq: {...doq, peer: 'resolver.test'}},
  {doq: {...doq, source: '0'}}, {doq: {...doq, anchorFile: caFile}},
  {doq: {...doq, caFile: 'root.pem'}}, {doq: {...doq, identity: '127.0.0.1'}},
  {dnssec: {peer, port: 853, identity: 'resolver.test', caFile, anchorFile: caFile}},
  {cors: {url: 'https://api.example.test/series', peer, allowOptions: true, stream: true, revalidate: true}},
  {http3Source: undefined}, {http3AlternativePort: 8080}, {stylesheets: true}, {pageCache: true},
]) {
  await assert.rejects(withOrigin({...grant, ...change}, assert.fail), /grant/);
}

for (const change of [{caFile: dnsFile}, {doq: {...doq, caFile}}, {doq: {...doq, identity: 'wrong.test'}}]) {
  await withOrigin({...grant, ...change}, async browser => {
    await assert.rejects(browser.openURL(origin + '/denied'), /refused/);
  });
}

const controller = new AbortController();
const silent = {...doq, port: Number(silencePort)};
await withOrigin({...grant, signal: controller.signal, doq: silent}, async browser => {
  const pending = assert.rejects(browser.openURL(origin + '/timeout'), /transport failed/);
  // The test parent signals after the silent resolver receives a datagram.
  await new Promise(resolve => process.stdin.once('data', resolve));
  controller.abort();
  await pending;
  await assert.rejects(browser.openURL(origin + '/revoked'), /session ended/);
});

await withOrigin(grant, async browser => {
  assert.equal(browser.navigatePages, undefined);
  assert.equal(browser.withPagePool, undefined);
  doq.identity = 'changed.test';
  const page = await browser.openURL(origin + '/begin');
  const navigation = await page.navigateURL(origin + '/next');
  assert.equal(navigation.redirects, 1);
  assert.equal(navigation.version, 3);
  assert.equal(navigation.requestURL, origin + '/final');
  const image = await page.screenshot();
  const history = await page.history();

  // Change the address while the origin process is alive. The site
  // grant remains fixed. A later page must recheck the updated RRset.
  function control(...command) {
    execFileSync(process.env.KNOTC || 'knotc', ['-s', socket, ...command], {timeout: 3000});
  }
  control('zone-begin', 'example.test');
  control('zone-unset', 'example.test', 'page', family);
  control('zone-set', 'example.test', 'page', '60', family, family === 'A' ? '127.0.0.2' : '2001:db8::2');
  control('zone-commit', 'example.test');
  await assert.rejects(page.navigateURL(origin + '/after'), /refused/);
  assert.deepEqual(await page.history(), history);
  assert.deepEqual(await page.screenshot(), image);
  await page.close();
  process.stdout.write(image);
});
