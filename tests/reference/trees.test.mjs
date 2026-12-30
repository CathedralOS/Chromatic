import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {test} from 'node:test';

const cli = new URL('../../tools/reference/trees.mjs', import.meta.url);

test('tree capture uses disabled scripting, separate documents and WPT field ordering', () => {
  const input = JSON.stringify([
    '<body><noscript><b>yes</b></noscript>',
    '<!DOCTYPE html><template><svg viewBox="x"></svg></template>'
      + '<body><!--y--><div z=1 a=2>text</div>',
  ]);
  const result = spawnSync(process.execPath, [fileURLToPath(cli)], {input, encoding: 'utf8', timeout: 20000});
  assert.equal(result.status, 0, result.stderr);
  const snapshot = JSON.parse(result.stdout);
  assert.equal(snapshot.backend, 'chromium');
  assert.deepEqual(snapshot.trees, [
    ['| <html>', '|   <head>', '|   <body>', '|     <noscript>', '|       <b>', '|         "yes"'].join('\n'),
    [
      '| <!DOCTYPE html>',
      '| <html>',
      '|   <head>',
      '|     <template>',
      '|       content',
      '|         <svg svg>',
      '|           viewBox="x"',
      '|   <body>',
      '|     <!-- y -->',
      '|     <div>',
      '|       a="2"',
      '|       z="1"',
      '|       "text"',
    ].join('\n'),
  ]);
});
