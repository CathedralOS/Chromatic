// The engine owns role, name, value and state computation. DOM indices
// stay private to the driver. Only random document-scoped handles escape.
import {randomUUID} from 'node:crypto';

const utf8 = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true});

export function controlSnapshots() {
  const scope = randomUUID();
  let previous = new Map();
  let live = new Map();
  function decode(bytes) {
    const current = new Map();
    const nodes = [];
    let focused = false;
    let start = 0;
    while (start < bytes.length) {
      if (bytes.length - start < 13) throw new Error('Truncated control record');
      const id = bytes.readUInt32BE(start);
      const flags = bytes[start + 4];
      const nameLength = bytes.readUInt32BE(start + 5);
      const valueLength = bytes.readUInt32BE(start + 9);
      start += 13;
      const end = start + nameLength + valueLength;
      const checkbox = Boolean(flags & 1);
      if (!id || current.has(id) || end > bytes.length || flags > 31 ||
          ((flags & 16) && (focused || flags & 4)) ||
          (checkbox && (valueLength || flags & 8)) || (!checkbox && flags & 2)) {
        throw new Error('Invalid control record');
      }
      const role = checkbox ? 'checkbox' : 'textbox';
      const old = previous.get(id);
      const handle = old?.role === role ? old.handle : randomUUID();
      const name = utf8.decode(bytes.subarray(start, start + nameLength));
      const node = {handle, role, name};
      if (flags & 4) node.disabled = true;
      if (flags & 16) {
        node.focused = true;
        focused = true;
      }
      if (checkbox) {
        node.checked = flags & 2 ? 'true' : 'false';
      } else {
        node.readonly = Boolean(flags & 8);
        if (valueLength) node.value = utf8.decode(bytes.subarray(start + nameLength, end));
      }
      nodes.push(node);
      current.set(id, {handle, role, disabled: Boolean(flags & 4)});
      start = end;
    }
    previous = current;
    live = new Map(Array.from(current, ([id, binding]) => [binding.handle, {id, ...binding}]));
    return {backend: 'native', projection: 'form-controls', scope, nodes};
  }
  function checkbox(handle) {
    const target = live.get(handle);
    if (!target) throw new Error('Unknown or stale handle');
    if (target.disabled) throw new Error('Disabled target');
    if (target.role !== 'checkbox') throw new Error('Expected a checkbox');
    return target.id;
  }
  return {decode, checkbox, clear() { previous.clear(); live.clear(); }};
}
