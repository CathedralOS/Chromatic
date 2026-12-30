// Ordered origin commands share the ordinary URL and document framing.
// Snapshot the entire bounded list before it enters the profile queue.
export function encodePages(urls, validText) {
  if (!Array.isArray(urls)) throw new TypeError('Expected an array of navigation URLs');
  const count = urls.length;
  if (!Number.isInteger(count) || count < 1 || count > 8) throw new RangeError('Expected 1 to 8 navigation URLs');
  const header = Buffer.alloc(8);
  header.writeUInt32BE(65534);
  header.writeUInt32BE(count, 4);
  const parts = [header];
  for (let pageIndex = 0; pageIndex < count; pageIndex++) {
    const url = urls[pageIndex];
    if (!validText(url, 4363)) throw new TypeError('Invalid navigation URL');
    const bytes = Buffer.from(url);
    const size = Buffer.alloc(4);
    size.writeUInt32BE(bytes.length);
    parts.push(size, bytes);
  }
  return {count, bytes: Buffer.concat(parts)};
}

const statuses = ['ok', 'refused', 'failed', 'invalid', 'skipped'];

export async function readPages(read, ids, decode) {
  const entries = [];
  for (const id of ids) {
    const header = await read(5);
    const size = header.readUInt32BE(1);
    const status = statuses[header[0]];
    if (!status) throw new Error('Unknown ordered response');
    if (status === 'ok') {
      if (size < 6 || size > 6 + 4363 + 65536) throw new Error('Invalid ordered document length');
      const result = decode(await read(size), id);
      if (result.navigation.redirects !== 0) throw new Error('Unexpected ordered redirect');
      entries.push({status, result});
    } else {
      if (size) throw new Error('Unexpected ordered response body');
      entries.push({status});
    }
  }
  return entries;
}
