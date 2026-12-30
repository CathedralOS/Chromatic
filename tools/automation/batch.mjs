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

// Keep the command stream exclusive until the worker acknowledges release.
// A terminal group already closed its connection and needs no release word.
export async function pagePool(validText, submit, read, write, render, callback) {
  let started = false;
  let ended = false;
  let pending = false;
  let closed = false;

  async function navigatePages(urls) {
    if (closed || ended) throw new Error('Page pool ended');
    if (pending) throw new Error('Page submission is active');
    pending = true;
    try {
      const command = encodePages(urls, validText);
      if (started) command.bytes = command.bytes.subarray(4);
      else command.bytes.writeUInt32BE(65531);
      started = true;
      const entries = await submit(command);
      const marker = (await read(1))[0];
      if (marker > 1 || closed) throw new Error('Invalid page pool marker');
      ended = marker === 0;
      return await render(entries);
    } finally {
      pending = false;
    }
  }

  try {
    const result = await callback(Object.freeze({navigatePages}));
    if (pending) throw new Error('Page submission still active');
    if (started && !ended) {
      ended = true;
      write(Buffer.alloc(4));
      if ((await read(1))[0] !== 0) throw new Error('Invalid page pool release');
    }
    return result;
  } finally {
    closed = true;
  }
}

// CHC2 scopes accept one document at a time. The worker chooses and
// validates every child before replying with the complete linked frame.
export async function linkedPool(validText, observe, read, write, render, callback) {
  const expires = performance.now() + 30000;
  let started = false;
  let pending = false;
  let closed = false;

  async function visit(url, _destination, reload = false, initial = false) {
    if (closed || performance.now() >= expires) throw new Error('Page pool ended');
    if (pending) throw new Error('Page submission is active');
    if (!validText(url, 4363)) throw new TypeError('Invalid navigation URL');
    pending = true;
    try {
      if (!started) {
        const marker = Buffer.alloc(4);
        marker.writeUInt32BE(65529);
        write(marker);
        started = true;
      }
      const result = await observe(url, reload);
      if (closed || performance.now() >= expires) throw new Error('Page pool ended');
      return initial ? await render(result, visit) : result;
    } catch (error) {
      closed = true;
      throw error;
    } finally {
      pending = false;
    }
  }

  try {
    const openURL = url => visit(url, undefined, false, true);
    const result = await callback(Object.freeze({openURL}));
    if (pending || closed || performance.now() >= expires) throw new Error('Incomplete page pool');
    closed = true;
    if (started) {
      write(Buffer.alloc(4));
      if ((await read(1))[0] !== 0) throw new Error('Invalid page pool release');
    }
    return result;
  } finally {
    closed = true;
  }
}
