import {randomUUID} from 'node:crypto';

const utf8 = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true});

export function linkRequest(base) {
  const size = Buffer.byteLength(base);
  if (size > 8192) throw new RangeError('Link base exceeds 8192 bytes');
  const request = Buffer.alloc(5 + size);
  request[0] = 74; // J
  request.writeUInt32BE(size, 1);
  request.write(base, 5);
  return request;
}

export function decodeLinks(bytes) {
  const rows = [];
  let offset = 0;
  while (offset < bytes.length) {
    if (bytes.length - offset < 12) throw new Error('Truncated link record');
    const id = bytes.readUInt32BE(offset);
    const size = bytes.readUInt32BE(offset + 4);
    const length = bytes.readUInt32BE(offset + 8);
    offset += 12;
    const end = offset + size + length;
    if (!size || !length || length > 8192 || end > bytes.length || rows.length >= 256) {
      throw new Error('Invalid link record');
    }
    const name = utf8.decode(bytes.subarray(offset, offset + size));
    const href = utf8.decode(bytes.subarray(offset + size, end));
    rows.push({id, name, href});
    offset = end;
  }
  return rows;
}

// CDP returns a flat array in breadth-first order. Follow child IDs,
// including ignored ancestors, to compare links in tree order.
export function accessibilityLinks(nodes) {
  const byId = new Map(nodes.map(node => [node.nodeId, node]));
  const pending = nodes.filter(node => !node.parentId).reverse();
  const rows = [];
  while (pending.length) {
    const node = pending.pop();
    if (!node || !byId.delete(node.nodeId)) throw new Error('Invalid AX tree');
    const children = node.childIds ?? [];
    for (let i = children.length - 1; i >= 0; i--) pending.push(byId.get(children[i]));
    if (node.ignored || node.role?.value !== 'link') continue;
    const href = node.properties?.find(field => field.name === 'url')?.value.value;
    rows.push({id: node.backendDOMNodeId, name: node.name?.value ?? '', href});
  }
  if (byId.size) throw new Error('Incomplete AX tree');
  return rows;
}

// Keep link handles separate from control and full AX handles. The
// returned records are copies, never the authority for a destination.
export function linkSnapshots(backend) {
  const scope = randomUUID();
  let previous = new Map();
  let live = new Map();
  function project(rows) {
    const current = new Map();
    const targets = new Map();
    const nodes = [];
    for (const {id, name, href} of rows) {
      if (!Number.isSafeInteger(id) || id <= 0 || current.has(id) || !name ||
          typeof href !== 'string' || !/^https?:\/\/[^/?#@]+(?:[/?#]|$)/.test(href) ||
          /[^!-~]/.test(href)) throw new Error('Unsupported link record');
      const old = previous.get(id);
      const handle = old?.href === href ? old.handle : randomUUID();
      current.set(id, {handle, href});
      targets.set(handle, href);
      nodes.push({handle, role: 'link', name, href});
    }
    previous = current;
    live = targets;
    return {backend, projection: 'static-links', scope, nodes};
  }
  function resolve(handle) {
    if (!live.has(handle)) throw new Error('Unknown or stale link handle');
    return live.get(handle);
  }
  return {project, resolve, clear() { previous.clear(); live.clear(); }};
}
