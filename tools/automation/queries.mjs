// Read-only element identity stays separate from control and navigation
// bindings. Dispose of the entire map with its static document.
import {randomUUID} from 'node:crypto';

function validate(selector) {
  if (typeof selector !== 'string' || !selector.isWellFormed()) {
    throw new TypeError('Expected a well-formed selector string');
  }
  if (Buffer.byteLength(selector) > 1024) throw new RangeError('Selector exceeds 1024 bytes');
}

export function queryRequest(selector) {
  validate(selector);
  const length = Buffer.byteLength(selector);
  const request = Buffer.alloc(5 + length);
  request[0] = 70; // F
  request.writeUInt32BE(length, 1);
  request.write(selector, 5);
  return request;
}

export function decodeMatches(bytes) {
  if (bytes.length % 8 || bytes.length > 2048) throw new Error('Invalid query frame');
  const rows = [];
  for (let i = 0; i < bytes.length; i += 8) {
    rows.push({id: bytes.readUInt32BE(i), ordinal: bytes.readUInt32BE(i + 4)});
  }
  return rows;
}

export function querySnapshots(backend) {
  const scope = randomUUID();
  const handles = new Map();
  function project(rows) {
    if (rows.length > 256) throw new RangeError('Query exceeds 256 matches');
    const seen = new Set();
    let last = -1;
    for (const {id, ordinal} of rows) {
      if (!Number.isSafeInteger(id) || id <= 0 || seen.has(id) ||
          !Number.isSafeInteger(ordinal) || ordinal <= last) throw new Error('Invalid query result');
      seen.add(id);
      last = ordinal;
    }
    const nodes = rows.map(({id, ordinal}) => {
      if (!handles.has(id)) handles.set(id, randomUUID());
      return {handle: handles.get(id), ordinal};
    });
    return {backend, projection: 'document-elements', scope, nodes};
  }
  return {project, clear: () => handles.clear()};
}

// A fresh DOM.getDocument invalidates CDP frontend IDs. Acquire it once
// per static document and pass selectors as data to the DOM domain.
export function chromiumQueries(page) {
  const snapshots = querySnapshots('chromium');
  let nodeId;
  async function queryAll(selector) {
    validate(selector);
    nodeId ??= (await page('DOM.getDocument', {depth: 0})).root.nodeId;
    const {nodeIds} = await page('DOM.querySelectorAll', {nodeId, selector});
    if (nodeIds.length > 256) throw new RangeError('Query exceeds 256 matches');
    if (!nodeIds.length) return snapshots.project([]);
    const all = selector === '*' ? nodeIds :
      (await page('DOM.querySelectorAll', {nodeId, selector: '*'})).nodeIds;
    const order = new Map(all.map((id, ordinal) => [id, ordinal]));
    return snapshots.project(nodeIds.map(id => ({id, ordinal: order.get(id)})));
  }
  return {queryAll, clear: snapshots.clear};
}
