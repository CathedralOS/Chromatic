// Bounded automation of trusted, offline fixtures. The callback never gets
// a debugger connection or an interface for executing page-provided code.
import {accessibilityOrder} from './accessibility.mjs';
import {chromiumQueries} from './queries.mjs';
import {accessibilityLinks, linkSnapshots} from './links.mjs';
import {openPage} from './page.mjs';
import {randomUUID} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {checkDocument, installChromiumFace, loadTextProfile} from './text.mjs';
import {withNative, withUnicodeInput} from './native.mjs';
import {withChromium} from '../reference/session.mjs';

export async function withBrowser({backend, textProfile, inputProfile}, run) {
  if (inputProfile !== undefined) {
    if (inputProfile !== 'unicode' || backend !== 'native' || textProfile !== undefined) {
      throw new TypeError('Expected native Unicode input without a text profile');
    }
    return withUnicodeInput(run);
  }
  const profile = textProfile === undefined ? undefined : await loadTextProfile(textProfile);
  if (backend === 'native') return withNative(run, undefined, profile);
  if (backend !== 'chromium') throw new Error('Select native or chromium explicitly');
  return withChromium(async ({version, revision, createPage}) => {
    let active = true;
    const assertActive = () => {
      if (!active) throw new Error('Browser session ended');
    };
    async function create(html) {
      assertActive();
      if (typeof html !== 'string') throw new TypeError('Expected a static HTML string');
      if (profile) checkDocument(html);
      const session = await createPage(html);
      try {
        if (profile) await installChromiumFace(session, profile);
        return documentSession(session);
      } catch (error) {
        await session.close();
        throw error;
      }
    }
    try {
      return await run({
        ...(profile && {textProfile: profile.name, fontSha256: profile.digest}),
        backend, version, revision, open: html => openPage(create, assertActive, html),
      });
    } finally {
      active = false;
    }
  }, {timeoutMs: 60000});
}

// CDP expects a DOM code, key value and virtual key code. Keep the
// accepted set local so callers cannot pass arbitrary protocol fields.
const keys = new Map([
  ['ArrowLeft', 37], ['ArrowRight', 39], ['Home', 36], ['End', 35],
  ['Backspace', 8], ['Delete', 46], ['Space', 32],
]);

async function pressKey(page, code) {
  const key = code === 'Space' ? ' ' : code;
  const event = {key, code, windowsVirtualKeyCode: keys.get(code)};
  const down = code === 'Space' ? {type: 'keyDown', text: key} : {type: 'rawKeyDown'};
  await page('Input.dispatchKeyEvent', {...event, ...down});
  await page('Input.dispatchKeyEvent', {...event, type: 'keyUp'});
}

function documentSession({page, close}) {
  const queries = chromiumQueries(page);
  const links = linkSnapshots('chromium');
  const scope = randomUUID();
  let previous;
  let live = new Map();

  let enabled = false;
  async function tree() {
    if (!enabled) {
      await page('Accessibility.enable');
      enabled = true;
    }
    const {nodes} = await page('Accessibility.getFullAXTree');
    return nodes;
  }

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

  return {
    title: queries.title,
    async setFragment(text) {
      // Keep the sealed URL independent of the page's base and links.
      // DOM.getDocument would invalidate the frontend IDs in query handles.
      const frame = async () => (await page('Page.getFrameTree')).frameTree.frame;
      const before = await frame();
      const result = await page('Page.navigate', {url: 'about:blank#' + encodeURIComponent(text)});
      const after = await frame();
      if (result.errorText || result.loaderId || before.id !== after.id ||
          !before.loaderId || before.loaderId !== after.loaderId) {
        await close();
        throw new Error('Fragment did not preserve the offline document');
      }
    },
    getElementsByClassName: queries.getElementsByClassName,
    getElementsByTagName: queries.getElementsByTagName,
    getElementsByTagNameNS: queries.getElementsByTagNameNS,
    getElementById: queries.getElementById,
    query: queries.query,
    queryAll: queries.queryAll,
    queryWithin: queries.queryWithin,
    queryAllWithin: queries.queryAllWithin,
    matches: queries.matches,
    closest: queries.closest,
    textContent: queries.textContent,
    getAttribute: queries.getAttribute,
    getAttributeNS: queries.getAttributeNS,
    links: async () => links.project(accessibilityLinks(await tree())),
    snapshot,
    selection: handle => act(handle, 'selection'),
    selectText: (handle, range) => act(handle, 'selectText', range),
    focus: handle => act(handle, 'focus'),
    blur: handle => act(handle, 'blur'),
    click: handle => act(handle, 'click'),
    setChecked: (handle, checked) => act(handle, 'setChecked', checked),
    press(handle, code) {
      if (!keys.has(code)) throw new TypeError('Unsupported key');
      return act(handle, 'press', code);
    },
    fill: (handle, text) => act(handle, 'fill', text),
    insertText(handle, text) {
      if (typeof text !== 'string') throw new TypeError('Expected text');
      return act(handle, 'insertText', text);
    },
    async screenshot() {
      const {data} = await page('Page.captureScreenshot', {format: 'png'});
      return Buffer.from(data, 'base64');
    },
    async close() {
      live.clear();
      links.clear();
      queries.clear();
      previous = undefined;
      await close();
    },
  };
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
  const focusAction = operation === 'focus' || operation === 'blur';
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

export function delta(before, after) {
  if (!before.scope || before.scope !== after.scope || before.backend !== after.backend) {
    throw new Error('Snapshots must share a document scope');
  }
  const old = new Map(before.nodes.map(node => [node.handle, node]));
  const added = [];
  const changed = [];
  const order = [];
  for (const node of after.nodes) {
    order.push(node.handle);
    if (!old.has(node.handle)) added.push(node);
    else if (!isDeepStrictEqual(node, old.get(node.handle))) changed.push(node);
    old.delete(node.handle);
  }
  return {added, changed, removed: [...old.keys()], order};
}
