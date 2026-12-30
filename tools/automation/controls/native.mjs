import {nativeKey} from './keys.mjs';
import {controlSnapshots} from './snapshots.mjs';

// Framing, timeouts and worker lifetime belong to the session. Interpret
// only control payloads here, with a private handle table per document.
export function nativeControls(timed, exchange) {
  const snapshots = controlSnapshots();

  async function act(handle, command, value) {
    const target = snapshots.resolve(handle);
    const focusAction = command === 'O' || command === 'o' || command === 'j' || command === 'k';
    const checkbox = command === 'C' || command === '+' || command === '-';
    if (checkbox && target.role !== 'checkbox') throw new Error('Expected a checkbox');
    if (target.role === 'checkbox' && !checkbox && command !== 'K' && !focusAction) {
      throw new Error('Expected a text field');
    }
    if (target.readonly && !focusAction) throw new Error('Read-only target');
    const payload = command === 'T' || command === 't';
    const size = payload ? Buffer.byteLength(value) : 0;
    if (size > 4096) throw new RangeError('Text exceeds 4096 bytes');
    const request = Buffer.alloc(payload ? 9 + size : command === 'u' ? 13 : 5);
    request[0] = command.charCodeAt(0);
    request.writeUInt32BE(target.id, 1);
    if (command === 'u') {
      request.writeUInt32BE(value.start, 5);
      request.writeUInt32BE(value.end, 9);
    } else if (payload) {
      request.writeUInt32BE(size, 5);
      request.write(value, 9);
    }
    const response = await exchange(request);
    if (!response) throw new Error('Unsupported native control geometry or edit');
    if (command === 'r') {
      if (response.length !== 8) throw new Error('Invalid selection response');
      const start = response.readUInt32BE(0);
      const end = response.readUInt32BE(4);
      if (start > end || end > 4096) throw new Error('Invalid selection range');
      return {start, end};
    }
    if (response.length) throw new Error('Unexpected input response');
  }

  const actions = {
    snapshot: () => timed(async () => {
      const payload = await exchange('S');
      if (!payload) throw new Error('Unsupported native control projection');
      return snapshots.decode(payload);
    }),
    selection: handle => timed(() => act(handle, 'r')),
    selectText: (handle, range) => timed(() => act(handle, range ? 'u' : 's', range)),
    focus: handle => timed(() => act(handle, 'O')),
    blur: handle => timed(() => act(handle, 'o')),
    click: handle => timed(() => act(handle, 'C')),
    setChecked: (handle, checked) => timed(() => act(handle, checked ? '+' : '-')),
    press: (handle, code) => timed(() => act(handle, nativeKey(code))),
    fill: (handle, text) => timed(() => act(handle, 't', text)),
    insertText: (handle, text) => timed(() => {
      if (typeof text !== 'string' || !text.isWellFormed()) throw new TypeError('Expected well-formed text');
      return act(handle, 'T', text);
    }),
  };
  return {actions, clear: snapshots.clear};
}
