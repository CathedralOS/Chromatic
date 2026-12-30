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

export function decodeText(payload, label = 'Element text') {
  if (!payload || payload.length > textLimit) throw new RangeError(`${label} exceeds 65536 UTF-8 bytes`);
  return new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(payload);
}

function validateName(name, label = 'Attribute name') {
  if (typeof name !== 'string' || !name.isWellFormed()) {
    throw new TypeError(`${label} must be a well-formed string`);
  }
  if (Buffer.byteLength(name) > 1024) throw new RangeError(`${label} exceeds 1024 bytes`);
}

function namespaceValue(namespace) {
  if (namespace === null) return '';
  if (typeof namespace !== 'string' || !namespace.isWellFormed()) {
    throw new TypeError('Expected a well-formed namespace URI or null');
  }
  if (Buffer.byteLength(namespace) > 1024) throw new RangeError('Namespace exceeds 1024 bytes');
  return namespace;
}

export function attributeRequest(id, name) {
  validateName(name);
  return fieldsRequest(86, id, [name]); // V
}

export function attributeNSRequest(id, namespace, local) {
  validateName(local);
  return fieldsRequest(78, id, [namespaceValue(namespace), local]); // N
}

export function classRequest(names) {
  validateName(names, 'Class names');
  return fieldsRequest(99, null, [names]); // c
}

export function tagRequest(name) {
  validateName(name, 'Tag name');
  return fieldsRequest(87, null, [name]); // W
}

export function tagNSRequest(namespace, local) {
  validateName(local, 'Local name');
  return fieldsRequest(85, null, [namespaceValue(namespace), local]); // U
}

function fieldsRequest(command, id, fields) {
  const request = Buffer.alloc(fields.reduce((size, value) => size + 4 + Buffer.byteLength(value), id === null ? 1 : 5));
  request[0] = command;
  let offset = id === null ? 1 : request.writeUInt32BE(id, 1);
  for (const value of fields) {
    offset = request.writeUInt32BE(Buffer.byteLength(value), offset);
    offset += request.write(value, offset);
  }
  return request;
}

export function decodeAttribute(payload) {
  if (!payload) throw new RangeError('Unsupported attribute or value exceeds 65536 UTF-8 bytes');
  if (payload[0] === 0 && payload.length === 1) return null;
  if (payload[0] !== 1) throw new Error('Invalid attribute frame');
  return decodeText(payload.subarray(1));
}

function validate(selector) {
  if (typeof selector !== 'string' || !selector.isWellFormed()) {
    throw new TypeError('Expected a well-formed selector string');
  }
  if (Buffer.byteLength(selector) > 1024) throw new RangeError('Selector exceeds 1024 bytes');
}

export function queryRequest(selector, first = false) {
  validate(selector);
  return field(first ? 77 : 70, selector); // M for the first match, F for all
}

export function withinRequest(id, selector, first) {
  validate(selector);
  return fieldsRequest(first ? 113 : 102, id, [selector]); // q or f
}

export function closestRequest(id, selector) {
  validate(selector);
  return fieldsRequest(108, id, [selector]); // l
}

export function matchRequest(id, selector) {
  validate(selector);
  return fieldsRequest(109, id, [selector]); // m
}

export function idRequest(key) {
  return field(89, key); // Y
}

function field(command, value) {
  const length = Buffer.byteLength(value);
  const request = Buffer.alloc(5 + length);
  request[0] = command;
  request.writeUInt32BE(length, 1);
  request.write(value, 5);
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
  function first(rows) {
    if (rows.length > 1) throw new Error('Invalid first match frame');
    return rows.length ? project(rows).nodes[0] : null;
  }
  function resolve(handle) {
    if (!ids.has(handle)) throw new Error('Unknown or stale element handle');
    return ids.get(handle);
  }
  return {project, first, resolve, clear() { handles.clear(); ids.clear(); }};
}

// A fresh DOM.getDocument invalidates CDP frontend IDs. Acquire it once
// per static document and pass selectors as data to the DOM domain.
export function chromiumQueries(page) {
  const snapshots = querySnapshots('chromium');
  let nodeId;
  async function title() {
    // Read the DOM getter directly. CDP target metadata can contain a URL
    // fallback and named document properties can shadow the title.
    const {result, exceptionDetails} = await page('Runtime.evaluate', {
      expression: `(() => {
        const value = Object.getOwnPropertyDescriptor(Document.prototype, 'title').get.call(document);
        return value.length > ${textLimit} ? false : value;
      })()`,
      returnByValue: true,
    });
    if (exceptionDetails) throw new Error('Could not read document title');
    if (result.value === false ||
        (typeof result.value === 'string' && Buffer.byteLength(result.value) > textLimit)) {
      throw new RangeError('Document title exceeds 65536 UTF-8 bytes');
    }
    if (typeof result.value !== 'string') throw new Error('Invalid document title');
    return result.value;
  }
  async function first(id) {
    const all = await page('DOM.querySelectorAll', {nodeId, selector: '*'});
    return snapshots.first([{id, ordinal: all.nodeIds.indexOf(id)}]);
  }
  async function getElementById(key) {
    nodeId ??= (await page('DOM.getDocument', {depth: 0})).root.nodeId;
    return lookup(nodeId, 'function (id) { return Document.prototype.getElementById.call(this, id); }',
      key, 'Could not read document ID');
  }
  async function closest(handle, selector) {
    validate(selector);
    return lookup(snapshots.resolve(handle),
      'function (selector) { return Element.prototype.closest.call(this, selector); }',
      selector, 'Could not match selector');
  }
  // Both operations may return a node other than the receiver. Hold
  // both remote objects only until the frontend node ID is available.
  async function lookup(receiver, functionDeclaration, key, error) {
    const objectGroup = randomUUID();
    try {
      const {object} = await page('DOM.resolveNode', {nodeId: receiver, objectGroup});
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: object.objectId, objectGroup, functionDeclaration,
        arguments: [{value: key}],
      });
      if (exceptionDetails) throw new Error(error);
      if (result.subtype === 'null') return null;
      if (!result.objectId) throw new Error('Invalid element lookup result');
      const {nodeId: id} = await page('DOM.requestNode', {objectId: result.objectId});
      return first(id);
    } finally {
      await page('Runtime.releaseObjectGroup', {objectGroup});
    }
  }
  async function getElementsByClassName(names) {
    validateName(names, 'Class names');
    return collect('classes', names);
  }
  async function getElementsByTagName(name) {
    validateName(name, 'Tag name');
    return collect('tag', name);
  }
  async function getElementsByTagNameNS(namespace, local) {
    validateName(local, 'Local name');
    return collect('expanded', local, namespaceValue(namespace));
  }
  // DOM collections are live. Take the ordinal snapshot inside one call
  // and bind the selected elements to the same CDP IDs as CSS queries.
  async function collect(kind, key, uri = null) {
    nodeId ??= (await page('DOM.getDocument', {depth: 0})).root.nodeId;
    const objectGroup = randomUUID();
    try {
      const {object} = await page('DOM.resolveNode', {nodeId, objectGroup});
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: object.objectId, objectGroup, returnByValue: true,
        functionDeclaration: `function (kind, key, uri) {
          let matches;
          switch (kind) {
            case 'classes': matches = Document.prototype.getElementsByClassName.call(this, key); break;
            case 'tag': matches = Document.prototype.getElementsByTagName.call(this, key); break;
            case 'expanded': matches = Document.prototype.getElementsByTagNameNS.call(this, uri, key); break;
            default: throw new Error('Unknown collection');
          }
          if (matches.length > 256) return null;
          if (!matches.length) return [];
          const all = Document.prototype.querySelectorAll.call(this, '*');
          const ordinals = [];
          for (let i = 0; i < all.length && ordinals.length < matches.length; i++) {
            if (all[i] === matches[ordinals.length]) ordinals.push(i);
          }
          if (ordinals.length !== matches.length) throw new Error('Inconsistent document order');
          return ordinals;
        }`,
        arguments: [{value: kind}, {value: key}, {value: uri}],
      });
      if (exceptionDetails) throw new Error('Could not read document collection');
      if (result.value === null) throw new RangeError('Query exceeds 256 matches');
      if (!Array.isArray(result.value)) throw new Error('Invalid element ordinals');
      if (!result.value.length) return snapshots.project([]);
      const {nodeIds} = await page('DOM.querySelectorAll', {nodeId, selector: '*'});
      return snapshots.project(result.value.map(ordinal => ({id: nodeIds[ordinal], ordinal})));
    } finally {
      await page('Runtime.releaseObjectGroup', {objectGroup});
    }
  }
  async function query(selector, parent = null) {
    validate(selector);
    nodeId ??= (await page('DOM.getDocument', {depth: 0})).root.nodeId;
    const {nodeId: id} = await page('DOM.querySelector', {nodeId: parent ?? nodeId, selector});
    if (id === 0) return null;
    return parent === null && selector === '*' ? snapshots.first([{id, ordinal: 0}]) : first(id);
  }
  async function queryAll(selector, parent = null) {
    validate(selector);
    nodeId ??= (await page('DOM.getDocument', {depth: 0})).root.nodeId;
    const {nodeIds} = await page('DOM.querySelectorAll', {nodeId: parent ?? nodeId, selector});
    if (nodeIds.length > 256) throw new RangeError('Query exceeds 256 matches');
    if (!nodeIds.length) return snapshots.project([]);
    const all = parent === null && selector === '*' ? nodeIds :
      (await page('DOM.querySelectorAll', {nodeId, selector: '*'})).nodeIds;
    const order = new Map(all.map((id, ordinal) => [id, ordinal]));
    return snapshots.project(nodeIds.map(id => ({id, ordinal: order.get(id)})));
  }
  async function matches(handle, selector) {
    validate(selector);
    const {object} = await page('DOM.resolveNode', {nodeId: snapshots.resolve(handle)});
    try {
      // An input named "matches" can shadow the method on a form.
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: object.objectId,
        functionDeclaration: 'function (selector) { return Element.prototype.matches.call(this, selector); }',
        arguments: [{value: selector}], returnByValue: true,
      });
      if (exceptionDetails || typeof result.value !== 'boolean') throw new Error('Could not match selector');
      return result.value;
    } finally {
      await page('Runtime.releaseObject', {objectId: object.objectId});
    }
  }
  async function read(handle, attribute, namespace = null) {
    const {object} = await page('DOM.resolveNode', {nodeId: snapshots.resolve(handle)});
    try {
      // Named controls can shadow both inherited properties on a form.
      // Invoke the built-ins directly and pass attribute names as data.
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: object.objectId,
        functionDeclaration: `function (limit, attribute, namespace) {
          let text;
          if (attribute === null) {
            text = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent').get.call(this);
          } else if (namespace === null) {
            text = Element.prototype.getAttribute.call(this, attribute);
          } else {
            text = Element.prototype.getAttributeNS.call(this, namespace, attribute);
          }
          return text !== null && text.length > limit ? false : text;
        }`,
        arguments: [{value: textLimit}, {value: attribute}, {value: namespace}], returnByValue: true,
      });
      if (exceptionDetails) throw new Error('Could not read element');
      if (result.value === null && attribute !== null) return null;
      if (result.value === false ||
          (typeof result.value === 'string' && Buffer.byteLength(result.value) > textLimit)) {
        throw new RangeError('Element value exceeds 65536 UTF-8 bytes');
      }
      if (typeof result.value !== 'string') throw new Error('Invalid element value');
      return result.value;
    } finally {
      await page('Runtime.releaseObject', {objectId: object.objectId});
    }
  }
  function getAttribute(handle, name) {
    validateName(name);
    return read(handle, name);
  }
  function getAttributeNS(handle, namespace, local) {
    validateName(local);
    return read(handle, local, namespaceValue(namespace));
  }
  return {
    title, getElementById, getElementsByClassName, getElementsByTagName, getElementsByTagNameNS, query, queryAll, matches, closest,
    queryWithin: (handle, selector) => query(selector, snapshots.resolve(handle)),
    queryAllWithin: (handle, selector) => queryAll(selector, snapshots.resolve(handle)),
    textContent: handle => read(handle, null),
    getAttribute, getAttributeNS, clear: snapshots.clear,
  };
}
