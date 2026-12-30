// Read-only element identity stays separate from control and navigation
// bindings. Dispose of the entire map with its static document.
import {randomUUID} from 'node:crypto';

const textLimit = 65536;

export function textRequest(id) {
  const request = Buffer.alloc(5);
  request[0] = 71; // G
  request.writeUInt32BE(id, 1);
  return request;
}

export function decodeText(payload) {
  if (!payload || payload.length > textLimit) throw new RangeError('Element text exceeds 65536 UTF-8 bytes');
  return new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(payload);
}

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
  const ids = new Map();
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
      if (!handles.has(id)) {
        const handle = randomUUID();
        handles.set(id, handle);
        ids.set(handle, id);
      }
      return {handle: handles.get(id), ordinal};
    });
    return {backend, projection: 'document-elements', scope, nodes};
  }
  function resolve(handle) {
    if (!ids.has(handle)) throw new Error('Unknown or stale element handle');
    return ids.get(handle);
  }
  return {project, resolve, clear() { handles.clear(); ids.clear(); }};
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
  async function textContent(handle) {
    const {object} = await page('DOM.resolveNode', {nodeId: snapshots.resolve(handle)});
    try {
      // Use the DOM getter directly. A form control named textContent
      // can shadow the inherited property on its form.
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: object.objectId,
        functionDeclaration: `function (limit) {
          const text = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent').get.call(this);
          return text.length > limit ? null : text;
        }`,
        arguments: [{value: textLimit}], returnByValue: true,
      });
      if (exceptionDetails || (result.value !== null && typeof result.value !== 'string')) {
        throw new Error('Could not read element text');
      }
      if (result.value === null || Buffer.byteLength(result.value) > textLimit) {
        throw new RangeError('Element text exceeds 65536 UTF-8 bytes');
      }
      return result.value;
    } finally {
      await page('Runtime.releaseObject', {objectId: object.objectId});
    }
  }
  return {queryAll, textContent, clear: snapshots.clear};
}
