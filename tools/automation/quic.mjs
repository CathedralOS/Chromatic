// Decode completed fixture-worker output only. Never accept a failed child's stdout.
const signature = Buffer.from('89504e470d0a1a0a', 'hex');
const end = Buffer.from('0000000049454e44ae426082', 'hex');
const streamSize = 15;

function requireField(valid) {
  if (!valid) throw new Error('Invalid HTTP/3 fixture timeline');
}

export function decodeQuicTimeline(bytes, sheetCount) {
  requireField(Buffer.isBuffer(bytes) && bytes.length >= 9 && bytes.length <= 4 * 1024 * 1024);
  requireField(Number.isInteger(sheetCount) && sheetCount >= 0 && sheetCount <= 8);
  const connections = sheetCount === 0 ? 1 : 2;
  requireField(bytes.subarray(0, 4).equals(Buffer.from('CHQ1')) &&
    bytes[4] === connections && bytes.readUInt32BE(5) === streamSize);
  let offset = 9;
  const timeline = [];
  for (let connectionIndex = 0; connectionIndex < connections; connectionIndex++) {
    const document = connectionIndex === 0;
    const count = document ? 1 : sheetCount;
    requireField(offset + 10 + count * streamSize <= bytes.length &&
      bytes[offset] === count && bytes[offset + 5] === connectionIndex + 1);
    const readyUs = bytes.readUInt32BE(offset + 1);
    const totalUs = bytes.readUInt32BE(offset + 6);
    offset += 10;
    const streams = [];
    for (let streamIndex = 0; streamIndex < count; streamIndex++) {
      const streamId = bytes[offset];
      const submittedUs = bytes.readUInt32BE(offset + 1);
      const phase = bytes[offset + 5];
      const headersUs = bytes.readUInt32BE(offset + 6);
      const resourceIndex = bytes[offset + 10];
      const completeUs = bytes.readUInt32BE(offset + 11);
      requireField(streamId === 4 * streamIndex && phase === 4 && resourceIndex === streamIndex &&
        readyUs <= submittedUs && submittedUs <= headersUs && headersUs <= completeUs && completeUs <= totalUs);
      streams.push(Object.freeze({streamId, phase, resourceIndex, submittedUs, headersUs, completeUs}));
      offset += streamSize;
    }
    timeline.push(Object.freeze({kind: document ? 'document' : 'stylesheets', readyUs, totalUs,
      streams: Object.freeze(streams)}));
  }
  const png = bytes.subarray(offset);
  requireField(png.length >= 45 && png.subarray(0, 8).equals(signature) && png.subarray(-12).equals(end) &&
    png.readUInt32BE(16) === 800 && png.readUInt32BE(20) === 600);
  return {png, timeline: Object.freeze(timeline)};
}
