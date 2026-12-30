// A live local peer for the cache comparison. The regular HTML fixture
// runner stays offline. Share only the CDP pipe transport with it.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {connect} from '../tools/reference/pipe.mjs';

const [profile, port, digest, scenario] = process.argv.slice(2);
assert.ok(scenario === undefined || scenario === 'sheets');
const sheets = scenario === 'sheets';
const host = sheets ? 'status.fixture.test' : '127.0.0.1';
const rules = sheets
  ? 'MAP status.fixture.test 127.0.0.1, MAP static.fixture.test 127.0.0.2, MAP * ~NOTFOUND'
  : 'MAP * ~NOTFOUND, EXCLUDE 127.0.0.1';
assert.match(port, /^[1-9][0-9]{0,4}$/);
assert.ok(Number(port) < 65536);
assert.match(digest, /^[A-Za-z0-9+/]{43}=$/);
const browser = spawn('chromium', [
  '--headless', '--remote-debugging-pipe', '--user-data-dir=' + profile,
  '--no-first-run', '--no-default-browser-check', '--disable-extensions',
  '--disable-background-networking', '--no-proxy-server',
  '--host-resolver-rules=' + rules,
  '--ignore-certificate-errors-spki-list=' + digest, 'about:blank',
], {
  stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'],
  env: {...process.env, TMPDIR: profile},
});
const send = connect(browser);
const closed = once(browser, 'close');
const watchdog = setTimeout(() => browser.kill('SIGKILL'), 20000);
try {
  const {product, revision} = await send('Browser.getVersion');
  const {targetId} = await send('Target.createTarget', {url: 'about:blank'});
  const {sessionId} = await send('Target.attachToTarget', {targetId, flatten: true});
  const navigate = await send('Page.navigate', {url: 'https://' + host + ':' + port + '/compare'}, sessionId);
  assert.equal(navigate.errorText, undefined);
  for (let attempt = 0; attempt < 200; attempt++) {
    const {result} = await send('Runtime.evaluate', {expression: 'document.querySelector("output")?.textContent'}, sessionId);
    if (result.value) {
      assert.deepEqual(JSON.parse(result.value), sheets ? [15, 41, 23, 15] : [30, 70, 30, 70]);
      console.log(product, revision);
      break;
    }
    if (attempt === 199) assert.fail('Visits did not complete');
    await new Promise(resolve => setTimeout(resolve, 50));
  }
} finally {
  await send('Browser.close').catch(() => browser.kill());
  const [status] = await closed;
  clearTimeout(watchdog);
  assert.equal(status, 0);
}
