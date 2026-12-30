// Exercise the handle and transport boundaries without launching a browser.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {chromiumControls} from '../../../tools/automation/controls/chromium.mjs';
import {nativeControls} from '../../../tools/automation/controls/native.mjs';
import {nativeKey, virtualKey} from '../../../tools/automation/controls/keys.mjs';

test('each accepted key has a fixed native opcode and CDP key number', () => {
  for (const [code, opcode, number] of [
    ['Shift+ArrowLeft', '1', 37], ['Shift+ArrowRight', '2', 39],
    ['Shift+Home', '3', 36], ['Shift+End', '4', 35],
    ['Tab', 'j', 9], ['Shift+Tab', 'k', 9],
    ['Home', 'H', 36], ['End', 'E', 35], ['ArrowLeft', 'L', 37],
    ['ArrowRight', 'R', 39], ['Delete', 'D', 46], ['Backspace', 'A', 8], ['Space', 'K', 32],
  ]) {
    assert.equal(nativeKey(code), opcode);
    assert.equal(virtualKey(code), number);
  }
  for (const bad of ['Shift+Delete', 'Shift+Space', 'Q', 'constructor', 'Enter', 32, {code: 'Space'}]) {
    assert.throws(() => nativeKey(bad), /Unsupported key/);
    assert.throws(() => virtualKey(bad), /Unsupported key/);
  }
});

test('native control requests validate selection frames and revoke old handles', async () => {
  const field = Buffer.alloc(13);
  field.writeUInt32BE(42);
  const requests = [];
  let reply;
  const controls = nativeControls(task => task(), async request => {
    if (request === 'S') return field;
    requests.push(request);
    return reply;
  });
  const {snapshot, selectText, selection} = controls.actions;
  const [{handle}] = (await snapshot()).nodes;
  reply = Buffer.alloc(0);
  await selectText(handle, {start: 1, end: 5});
  assert.equal(requests.at(-1).toString('hex'), '750000002a0000000100000005');
  reply = Buffer.from('0000000100000005', 'hex');
  assert.deepEqual(await selection(handle), {start: 1, end: 5});
  assert.equal(requests.at(-1).toString('hex'), '720000002a');
  for (const invalid of [Buffer.alloc(7), Buffer.alloc(9), Buffer.from('0000000500000001', 'hex'),
    Buffer.from('0000000000001001', 'hex')]) {
    reply = invalid;
    await assert.rejects(selection(handle), /Invalid selection/);
  }
  const sent = requests.length;
  controls.clear();
  await assert.rejects(selection(handle), /stale/);
  assert.equal(requests.length, sent);
  assert.notEqual((await snapshot()).nodes[0].handle, handle);
});

test('Chromium control handles bind both AX and DOM identity and release on error', async () => {
  let backendDOMNodeId = 42;
  const calls = [];
  const controls = chromiumControls(async (method, params) => {
    calls.push(method);
    if (method === 'DOM.resolveNode') {
      assert.equal(params.backendNodeId, backendDOMNodeId);
      return {object: {objectId: 'resolved'}};
    }
    assert.equal(params.objectId, 'resolved');
    if (method === 'Runtime.callFunctionOn') return {result: {value: {error: 'Disabled target'}}};
    assert.equal(method, 'Runtime.releaseObject');
  }, async () => [{nodeId: 'field', backendDOMNodeId, role: {value: 'textbox'}}]);
  const {snapshot, selection} = controls.actions;
  const previous = (await snapshot()).nodes[0].handle;
  assert.equal((await snapshot()).nodes[0].handle, previous);
  backendDOMNodeId++;
  const current = (await snapshot()).nodes[0].handle;
  assert.notEqual(current, previous);
  await assert.rejects(selection(previous), /stale/);
  await assert.rejects(selection(current), /Disabled/);
  controls.clear();
  await assert.rejects(selection(current), /stale/);
  assert.deepEqual(calls, ['DOM.resolveNode', 'Runtime.callFunctionOn', 'Runtime.releaseObject']);
});
