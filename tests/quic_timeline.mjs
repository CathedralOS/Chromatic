import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {decodeQuicTimeline} from '../tools/automation/quic.mjs';

const bytes = readFileSync(0);
const count = Number(process.argv[2]);
const {png, timeline} = decodeQuicTimeline(bytes, count);
assert.ok(Object.isFrozen(timeline));
assert.throws(() => decodeQuicTimeline(bytes, count === 0 ? 1 : 0));
const prefix = bytes.length - png.length;
for (let size = 0; size <= prefix; size++) {
  assert.throws(() => decodeQuicTimeline(bytes.subarray(0, size), count));
}
function reject(offset, length = 1) {
  const damaged = Buffer.from(bytes);
  damaged.fill(255, offset, offset + length);
  assert.throws(() => decodeQuicTimeline(damaged, count), /Invalid HTTP/);
}
for (const offset of [0, 4, 8, 9, 14, 19, 24, 29, prefix, bytes.length - 1]) reject(offset);
for (const offset of [10, 20, 25, 30]) reject(offset, 4);
if (count) {
  for (const offset of [34, 39, prefix - 15, prefix - 10, prefix - 5]) reject(offset);
}
console.log(JSON.stringify({timeline, digest: createHash('sha256').update(png).digest('hex')}));
