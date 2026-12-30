import assert from 'node:assert/strict';
import {test} from 'node:test';
import {edits} from './actions.mjs';

test('Unicode input values agree after each action in native and pinned Chromium', async () => {
  const native = await edits({backend: 'native', inputProfile: 'unicode'});
  const chromium = await edits({backend: 'chromium'});
  assert.deepEqual(native, chromium);
});
