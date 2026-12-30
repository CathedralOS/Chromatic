import {randomUUID} from 'node:crypto';
import {accessibilityOrder} from '../accessibility.mjs';
import {virtualKey} from './keys.mjs';

async function pressKey(page, name) {
  const number = virtualKey(name);
  const shifted = name.startsWith('Shift+');
  const code = shifted ? name.slice(6) : name;
  const key = code === 'Space' ? ' ' : code;
  const event = {key, code, windowsVirtualKeyCode: number};
  if (shifted) event.modifiers = 8;
  const down = code === 'Space' ? {type: 'keyDown', text: key} : {type: 'rawKeyDown'};
  await page('Input.dispatchKeyEvent', {...event, ...down});
  await page('Input.dispatchKeyEvent', {...event, type: 'keyUp'});
}

// The session owns the CDP connection and enables AX once for both
// links and controls. Only the current document can resolve these handles.
export function chromiumControls(page, tree) {
  const scope = randomUUID();
  let previous;
  let live = new Map();

  async function snapshot() {
    const nodes = accessibilityOrder(await tree());
    const current = new Map();
    const records = [];
    for (const node of nodes) {
      if (node.ignored) continue;
      // AX node IDs are stable while the domain stays enabled. Only reuse
      // a handle if the DOM binding is also unchanged.
      const old = previous?.get(node.nodeId);
      const binding = node.backendDOMNodeId;
      const handle = old && old.binding === binding ? old.handle : randomUUID();
      const record = {handle, role: node.role?.value, name: node.name?.value ?? ''};
      if (node.value) record.value = node.value.value;
      for (const {name, value} of node.properties ?? []) {
        if (['checked', 'disabled', 'focused', 'readonly'].includes(name)) {
          record[name] = value.value;
        }
      }
      current.set(node.nodeId, {binding, handle});
      records.push(record);
    }
    previous = current;
    live = new Map(Array.from(current.values(), ({handle, binding}) => [handle, binding]));
    return {backend: 'chromium', scope, nodes: records};
  }

  async function act(handle, operation, value) {
    const backendNodeId = live.get(handle);
    if (!live.has(handle)) throw new Error('Unknown or stale handle');
    if (!backendNodeId) throw new Error('No DOM binding');
    const range = operation === 'selectText' && value ? value : null;
    const {object} = await page('DOM.resolveNode', {backendNodeId});
    try {
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: object.objectId, functionDeclaration: inspectTarget.toString(),
        arguments: [{value: operation}, {value: operation === 'press' && value === 'Space'}, {value: range}],
        returnByValue: true,
      });
      if (exceptionDetails) throw new Error('Could not inspect target');
      const {error, x, y, checked} = result.value;
      if (error) throw new Error(error);
      if (operation === 'selection') return result.value.selection;
      if (operation === 'blur') {
        const blurred = await page('Runtime.callFunctionOn', {
          objectId: object.objectId, functionDeclaration: blurControl.toString(), returnByValue: true,
        });
        if (blurred.result.value !== true) throw new Error('Target did not release focus');
        return;
      }
      if (operation === 'setChecked' && checked === value) return;
      if (operation !== 'click' && operation !== 'setChecked') {
        await page('DOM.focus', {backendNodeId});
        const focused = await page('Runtime.callFunctionOn', {
          objectId: object.objectId,
          functionDeclaration: 'function () { return document.activeElement === this; }',
          returnByValue: true,
        });
        if (focused.result.value !== true) throw new Error('Target did not receive focus');
        if (operation === 'focus') return;
        if (operation === 'fill' || operation === 'selectText') {
          const selection = await page('Runtime.callFunctionOn', {
            objectId: object.objectId, functionDeclaration: selectField.toString(),
            arguments: [{value: range}], returnByValue: true,
          });
          if (selection.result.value !== true) throw new Error('Target did not select the requested range');
          if (operation === 'selectText') return;
          if (value.length === 0) await pressKey(page, 'Backspace');
          else await page('Input.insertText', {text: value});
        } else if (operation === 'insertText') await page('Input.insertText', {text: value});
        else await pressKey(page, value);
      } else {
        const pointer = {x, y, button: 'left', clickCount: 1};
        await page('Input.dispatchMouseEvent', {...pointer, type: 'mousePressed', buttons: 1});
        await page('Input.dispatchMouseEvent', {...pointer, type: 'mouseReleased', buttons: 0});
        if (operation === 'setChecked') {
          const after = await page('Runtime.callFunctionOn', {
            objectId: object.objectId, returnByValue: true,
            functionDeclaration: 'function () { return this.isConnected && this.ownerDocument === document ? this.checked : null; }',
          });
          if (after.result.value !== value) throw new Error('Checkbox did not reach the requested state');
        }
      }
    } finally {
      await page('Runtime.releaseObject', {objectId: object.objectId});
    }
  }

  const actions = {
    snapshot,
    selection: handle => act(handle, 'selection'),
    selectText: (handle, range) => act(handle, 'selectText', range),
    focus: handle => act(handle, 'focus'),
    blur: handle => act(handle, 'blur'),
    click: handle => act(handle, 'click'),
    setChecked: (handle, checked) => act(handle, 'setChecked', checked),
    press(handle, code) {
      virtualKey(code);
      const traversal = code === 'Tab' || code === 'Shift+Tab';
      return act(handle, traversal ? 'traverse' : 'press', code);
    },
    fill: (handle, text) => act(handle, 'fill', text),
    insertText(handle, text) {
      if (typeof text !== 'string') throw new TypeError('Expected text');
      return act(handle, 'insertText', text);
    },
  };
  function clear() {
    live.clear();
    previous = undefined;
  }
  return {actions, clear};
}

// Fixed function sent to CDP. Page strings never become JavaScript source.
function selectField(range) {
  if (document.activeElement !== this) return false;
  if (range) this.setSelectionRange(range.start, range.end);
  else this.select();
  return document.activeElement === this && this.selectionStart === (range?.start ?? 0) &&
    this.selectionEnd === (range?.end ?? this.value.length);
}

function blurControl() {
  const previous = document.activeElement;
  this.blur();
  return previous === this ? document.activeElement !== this : document.activeElement === previous;
}

function inspectTarget(operation, space, range) {
  if (!(this instanceof HTMLElement) || !this.isConnected || this.ownerDocument !== document) {
    return {error: 'Invalid target'};
  }
  if (this.matches(':disabled') || this.closest('[inert],[aria-disabled="true" i]')) {
    return {error: 'Disabled target'};
  }
  const checkbox = this instanceof HTMLInputElement && this.type === 'checkbox';
  const focusAction = operation === 'focus' || operation === 'blur' || operation === 'traverse';
  const pointer = operation === 'click' || operation === 'setChecked';
  if (pointer && !checkbox) return {error: 'Expected a checkbox'};
  if (!pointer && !(checkbox && (space || focusAction))) {
    if (!(this instanceof HTMLTextAreaElement ||
          (this instanceof HTMLInputElement && this.type === 'text'))) {
      return {error: 'Expected a text field'};
    }
    if (['fill', 'selectText', 'selection'].includes(operation) &&
        (!(this instanceof HTMLInputElement) || this.maxLength >= 0)) {
      return {error: 'Expected a single-line text field without maxlength'};
    }
    if (!focusAction && (this.readOnly || this.matches('[aria-readonly="true" i]'))) {
      return {error: 'Read-only target'};
    }
  }
  if (range) {
    // Check both endpoints before moving focus. A browser would clamp
    // an out-of-bounds request or allow a cut inside a grapheme.
    const value = this.value;
    const parts = new Intl.Segmenter(undefined, {granularity: 'grapheme'}).segment(value);
    const boundary = n => n === value.length || parts.containing(n)?.index === n;
    if (!boundary(range.start) || !boundary(range.end)) return {error: 'Unsupported selection range'};
  }
  const rect = this.getBoundingClientRect();
  const x = rect.left + rect.width / 2;
  const y = rect.top + rect.height / 2;
  if (!this.checkVisibility({opacityProperty: true, visibilityProperty: true}) ||
      document.elementFromPoint(x, y) !== this) return {error: 'Target hidden or covered'};
  if (operation === 'selection') return {selection: {start: this.selectionStart, end: this.selectionEnd}};
  return {x, y, checked: checkbox && this.checked};
}
