import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync, readFileSync, readdirSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {test} from 'node:test';

const cli = join(import.meta.dirname, '../../tools/reference/chromium.mjs');

test('Chromium captures a static, non-scripted fixture and removes its profile', t => {
  const dir = mkdtempSync(join(tmpdir(), 'chromatic-test-'));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  const input = '<title>Fixture</title><script>document.title = "changed"</script>'
    + '<button>Å &amp; 永</button>\r\nDone';
  const png = join(dir, 'viewport.png');
  const result = spawnSync(process.execPath, [cli, '--screenshot', png], {
    input, encoding: 'utf8', env: {...process.env, TMPDIR: dir}, timeout: 20000,
  });
  assert.equal(result.status, 0, result.stderr);
  const snapshot = JSON.parse(result.stdout);
  assert.equal(snapshot.backend, 'chromium');
  assert.match(snapshot.version, /^(Chrome|Chromium)\//);
  assert.match(snapshot.revision, /^@[a-f0-9]{40}$/);
  assert.equal(snapshot.title, 'Fixture');
  assert.equal(snapshot.bodyText, 'Å & 永\nDone');
  assert.ok(snapshot.accessibility.some(node => node.role === 'button' && node.name === 'Å & 永'));
  const bytes = readFileSync(png);
  assert.equal(bytes.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
  assert.equal(bytes.readUInt32BE(16), 800);
  assert.equal(bytes.readUInt32BE(20), 600);
  assert.deepEqual(readdirSync(dir), ['viewport.png']);
});

test('invalid UTF-8 cannot produce a reference snapshot', () => {
  const result = spawnSync(process.execPath, [cli], {input: Buffer.from([0xff])});
  assert.equal(result.status, 1);
  assert.match(result.stderr.toString(), /ERR_ENCODING_INVALID_ENCODED_DATA/);
  assert.equal(result.stdout.length, 0);
});

test('a missing reference browser fails without a fallback or abandoned profile', t => {
  const dir = mkdtempSync(join(tmpdir(), 'chromatic-missing-'));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  const result = spawnSync(process.execPath, [cli], {
    input: '<p>fixture', encoding: 'utf8', env: {...process.env, TMPDIR: dir, PATH: dir},
    timeout: 20000,
  });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /spawn chromium ENOENT/);
  assert.equal(result.stdout, '');
  assert.deepEqual(readdirSync(dir), []);
});
