// Compare the observable effect of newline normalization only. Explicit body
// tags keep leading whitespace, and no input needs tokenization or decoding.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const root = new URL('../../', import.meta.url);
const {upstream} = JSON.parse(readFileSync(new URL('docs/inventory.json', root)));

function run(command, args, input) {
  const result = spawnSync(command, args, {cwd: root, input, encoding: 'utf8', timeout: 90000});
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stderr);
  return result.stdout;
}

test('native and Psi newline preprocessing agree with pinned Blink body text', () => {
  const text = '雪'.repeat(1365) + '\r\nA\rB\r\r\n🌐\n\r';
  const snapshot = JSON.parse(run(process.execPath, ['tools/reference/chromium.mjs'],
    '<!doctype html><body>' + text + '</body>'));
  assert.equal(snapshot.backend, 'chromium');
  assert.equal(snapshot.revision, '@' + upstream.chromium.commit, 'Chromium revision drift');
  assert.equal(snapshot.version.split('/')[1], upstream.chromium.version);
  assert.equal(snapshot.bodyText, '雪'.repeat(1365) + '\nA\nB\n\n🌐\n\n');
  run('omega', ['build', 'build.omg'], '');
  assert.equal(run('./build/chromatic', ['preprocess'], text), snapshot.bodyText);
  assert.equal(run('omega', ['run', 'build.omg', '--', 'preprocess'], text), snapshot.bodyText);
});
