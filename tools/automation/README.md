# Offline agent workflow

Choose `native` or `chromium` explicitly with Node 24 on Linux. Both support
`open`, `screenshot` and `close` on trusted static fixtures. A backend error
propagates to the caller. No operation retries with the other backend.

## Replace a static document

Both backends support `await page.replaceContent(html)`. Commands run
in call order. Each successful replacement creates a fresh isolated
document even when the HTML is identical. Take a new snapshot for new
handles. Old handles fail, and `delta` rejects snapshots across the change.
If the new fixture cannot open, the old page remains usable. A failure
while closing the old document invalidates the page.

This operation takes HTML directly. It does not fetch a URL, preserve
storage or create a navigation history entry.

## Read the document title

`await page.title()` reads the current HTML document in command order.
It returns the first connected HTML title with ASCII whitespace stripped
and collapsed. A missing or empty title returns the empty string. The
result is untrusted page data. Both backends reject results above 65,536
UTF-8 bytes and keep the page usable.

```js
const page = await browser.open('<title>  News &amp;   weather </title>');
console.log(await page.title()); // News & weather
await page.close();
```

## Query document elements

```js
const page = await browser.open('<p class="note">First<p>Second');
const first = await page.query('p');
if (first) console.log(await page.textContent(first.handle)); // First
const before = await page.queryAll('p');
const after = await page.queryAll('.note');
console.log(await page.getAttribute(after.nodes[0].handle, 'class')); // note
console.log(after.nodes[0].ordinal, delta(before, after).removed.length); // 3 1
await page.close();
```

On both backends `page.query(selector)` returns the first matching record
in document order or `null`. It works even when more than 256 elements
match. The same element has the same handle in the `document-elements`
snapshot returned by `page.queryAll(selector)`. Each record has a
read-only handle and a zero-based ordinal among all document elements.
The implied `html`, `head` and `body` elements occupy the first three
positions in this example. A handle survives other queries on the same
static document. A replacement creates a fresh scope. Only query handles
work with `page.textContent(handle)`, `page.getAttribute(handle, name)`
and `page.getAttributeNS(handle, namespace, local)`.
Control actions require a control
snapshot and following links requires a link snapshot.

Use `await page.matches(handle, selector)` to check an element you
already have. This returns a boolean even when more than 256 elements
match the selector. It accepts a current document-element handle.
An unknown, stale or control handle rejects the request. Invalid
selectors also reject. A valid selector that misses returns `false`.

```js
const item = await page.getElementById('save');
if (item && await page.matches(item.handle, 'form > button:scope:enabled')) {
  console.log('The save button is enabled');
}
```

`:scope` refers to the supplied element. `:root` refers to the document
element and `:target` follows the current fragment. A match gives no
guarantee of visibility or actionability.

Use `page.closest(handle, selector)` for the nearest match starting at
the element itself, then its parent and each further ancestor. It
returns a document-element record or `null`. For example, after
finding a nested input, `await page.closest(input.handle, 'form')`
returns its nearest ancestor form. A control's explicit `form`
attribute can name a different owner. The search keeps `:scope`
bound to the original element.

Use `page.queryWithin(handle, selector)` for the first matching descendant
or `page.queryAllWithin(handle, selector)` for a snapshot of up to 256
matching descendants. Both keep the same handles and zero-based document
positions as page-wide searches. They exclude the supplied element itself.

```js
const list = await page.query('ul');
if (list) {
  const items = await page.queryAllWithin(list.handle, ':scope > li');
  const firstLink = await page.queryWithin(list.handle, 'li a[href]');
  console.log(items.nodes.length, firstLink?.ordinal);
}
```

`:scope` is the supplied element. A selector may refer to an ancestor
outside the subtree. For example, `body li` also finds list items when
the search starts at the list. Missing or stale handles reject the
request without starting a document-wide search.

CSS queries can cross SVG and MathML boundaries in an HTML document.
Use the exact foreign name, for example
`await page.query('svg > linearGradient')`. Use `svg[viewBox]` to check
a case-sensitive attribute or `svg a[*|href]` to include XLink targets.
Language queries follow inherited declarations across namespace boundaries.
Use `svg a:any-link` for SVG anchors with either link attribute. A
query handle grants no permission to follow a link.
`foreignObject > input:checked` finds checked HTML inputs inside SVG.
An SVG element named `input` has no HTML control state.
See [document queries](../../docs/rendering.md#document-queries).

Use `page.getElementById(id)` to find a literal ID without CSS escaping.
It returns the first matching record in document order or `null`. The
handle is shared with selector results. IDs are case-sensitive even in
quirks mode. Empty IDs never match. Both backends accept well-formed
strings of up to 1,024 UTF-8 bytes. The native ID lookup also works
in documents containing SVG and MathML.

```js
const entry = await page.getElementById('price: tea & coffee');
if (entry) console.log(await page.textContent(entry.handle));
```

Use `page.getElementsByClassName('product on-sale')` to snapshot elements
with both classes. Separate names with ASCII whitespace. Extra spaces
and duplicate names have no effect. Empty lists return no matches.
A period or asterisk is a literal character. Only full quirks mode
ignores ASCII case. The same 1,024-byte input and 256-match limits
apply as for tag names.

Use `page.getElementsByTagName(name)` for a literal qualified name.
In HTML documents, `'A'` finds HTML anchors and `'a'` also finds SVG
anchors. The lookup folds ASCII case for HTML elements only. Spell SVG
names like `linearGradient` exactly. The wildcard `*` selects all attached
elements. The same snapshot limits apply to both tag lookups.

Use `page.getElementsByTagNameNS(namespace, local)` to inspect a mixed
HTML, SVG and MathML document. The result is a snapshot with the same
scope, ordinals and handles as `queryAll`. Both names are literal and
case-sensitive. Either argument can be the wildcard `*`. A null or
empty namespace selects elements without a namespace. Both strings
must be well-formed and fit in 1,024 UTF-8 bytes each. More than 256
matches rejects the request without returning a partial snapshot.

```js
const page = await browser.open('<svg><linearGradient id="blue"/></svg>');
const svg = 'http://www.w3.org/2000/svg';
const gradients = await page.getElementsByTagNameNS(svg, 'linearGradient');
console.log(await page.getAttribute(gradients.nodes[0].handle, 'id')); // blue
await page.close();
```

Text reads concatenate descendant text nodes in DOM order, preserving
whitespace after HTML parsing. They include hidden, script and style
text, skip comments and detached template contents, and add no breaks
for `br` or block elements. An input's live value belongs to the control
snapshot. Treat all page text as untrusted data. A result above 65,536
UTF-8 bytes rejects the entire read and leaves the page usable.

An attribute read returns the parsed string, `""` for a present empty
attribute or `null` for an absent one. Attribute names use ASCII
case folding on HTML elements. SVG and MathML require the exact
qualified spelling, including capitals in names such as `viewBox`.
A relative `href` remains relative. Use a link snapshot to navigate.
The name limit is 1,024 UTF-8 bytes and the value limit is 65,536 bytes.
Attribute values are also untrusted page data.

Use `getAttributeNS` to select by namespace URI and exact local name.
Both `null` and `''` mean no namespace. The local name is case-sensitive
even for HTML. Each field accepts up to 1,024 UTF-8 bytes. A namespace
URI is a literal identifier and never causes a network request.

```js
const icon = await page.getElementById('icon');
if (icon) {
  const xlink = 'http://www.w3.org/1999/xlink';
  console.log(await page.getAttributeNS(icon.handle, xlink, 'href'));
  console.log(await page.getAttributeNS(icon.handle, null, 'href'));
}
```

See [foreign attributes](../../docs/html.md#foreign-attributes) for the
namespaces assigned during HTML parsing.

Selectors accept at most 1,024 UTF-8 bytes. More than 256 matches
reject the whole `queryAll` request. The native backend supports
[HTML compound selectors, structural, link and form pseudo-classes, and combinators](../../docs/rendering.md#document-queries).
The Chromium backend uses CDP's `DOM.querySelector` and
`DOM.querySelectorAll`. It can still read the document's element IDs
to determine the matched element's ordinal.
Neither backend visits detached template contents in a document query.

### Select an offline fragment

`page.setFragment(text)` takes up to 1,024 UTF-8 bytes of well-formed
fragment text on a page from `browser.open(html)`. Supply the text without
a leading hash. A literal percent sign or hash is part of the value. Use
`''` to clear the target. The operation preserves document handles.

```js
const page = await browser.open('<main id="A B">Content</main>');
await page.setFragment('A B');
const match = await page.query(':target');
console.log(await page.textContent(match.handle));
await page.close();
```

The Chromium backend navigates within its blocked, offline `about:blank`
document. Native updates the [target element](../../docs/rendering.md#fragment-targets)
without scrolling, dispatching events or maintaining fragment history.
Origin and fixture loaders do not expose this command.

## Discover static links

```js
const page = await browser.open('<nav><a href="https://example.org/">Home</a></nav>');
const {nodes} = await page.links();
console.log(nodes[0].name, nodes[0].href);
await page.close();
```

Both backends expose a `static-links` projection with its own scope for
`delta`. Each record has a document-local opaque handle, role `link`, name
and serialized HTTP(S) href. Reading links never grants network access.
Offline documents need absolute URLs. Native fixtures loaded over HTTPS
resolve relative links against the final request URL. Treat names and
destinations as untrusted data.

Native support requires one text child per anchor and an already flat
name from `aria-label` or that child. Only `id` and `class` are accepted
alongside `href`, `aria-label` and a UTF-8 meta charset. Wrappers are
limited to the document structure, `main`, `nav`, `div`, `section`,
`span` and `p`. A single unsupported element rejects the whole query.
The Chromium backend reads non-ignored links from its accessibility tree
in tree order. It can cover richer documents. Neither projection provides
hit testing or click activation.

Both native projections accept UTF-8 metadata with any of the six
[web labels](../../docs/encoding.md) for UTF-8, including `utf8` and
`unicode-1-1-utf-8`. The input to `open` is already decoded. A different
or unrecognized charset makes the query unsupported. Metadata never
causes the driver to reinterpret bytes.

## Native screenshots

Build [Chromatic](../../README.md) first. Run from the repository root.

```sh
node --input-type=module <<'JS'
import {withBrowser} from './tools/automation/agent.mjs';
import {writeFile} from 'node:fs/promises';

await withBrowser({backend: 'native'}, async browser => {
  const page = await browser.open(
    '<!doctype html><main style="height:25px;background-color:teal">'
  );
  await writeFile('build/native.png', await page.screenshot());
  await page.close();
  console.log(browser.backend, browser.revision);
});
JS
node --test tests/automation/native.test.mjs
```

Each default native `open(html)` accepts up to 1 MiB of UTF-8 and starts one
`build/chromatic session` process with empty PATH. The revision identifies
the executable by SHA-256. The process [releases parser storage](../../docs/verification.md#native-session-storage)
before signalling readiness and retains one parsed DOM. Requests
run in order with a ten-second deadline per operation. Unexpected exits
fail subsequent captures. The driver never restarts a document.

Use the [native block subset](../../docs/rendering.md#native-block-geometry).
Unsupported layout fails at capture. Closing a document releases the process.
Ending the callback cancels remaining sessions and waits for process exit.
This transport has no sandbox for untrusted HTML.

## Latin screenshots

To capture the [controlled Latin subset](../../docs/latin.md), install the
pinned dependencies and run `python3 tools/verify.py latin` from the project
root. Select this profile explicitly. It loads a local, verified face.
Page markup must request that face at the supported size.

```sh
node --input-type=module <<'JS'
import {withBrowser} from './tools/automation/agent.mjs';
import {writeFile} from 'node:fs/promises';

const options = {backend: 'native', textProfile: 'dejavu-sans-20'};
await withBrowser(options, async browser => {
  const page = await browser.open(
    '<!doctype html><div style="font:20px/20px DejaVuSans;width:80px">Hello world</div>'
  );
  await writeFile('build/latin.png', await page.screenshot());
  await page.close();
});
JS
```

This profile accepts 1–65,536 UTF-8 bytes per document. The native target
allows up to 256 DOM rows including internal rows. Check `browser.revision`
and `browser.fontSha256` when recording results. The same profile name on
the Chromium backend installs the same face in each fresh document.
Chromium can render content outside the native subset and differs in glyph
rasterization. Unsupported native captures reject while leaving the page
open for other actions. Hosted fixtures use the default renderer.

## Native control snapshots

```sh
node --input-type=module <<'JS'
import {withBrowser, delta} from './tools/automation/agent.mjs';

await withBrowser({backend: 'native'}, async ({open}) => {
  const page = await open('<input aria-label="Task"><input type=checkbox checked>');
  const snapshot = await page.snapshot();
  const field = snapshot.nodes.find(node => node.role === 'textbox');
  const box = snapshot.nodes.find(node => node.role === 'checkbox');
  await page.insertText(field.handle, 'Review the document');
  await page.press(field.handle, 'Home');
  await page.insertText(field.handle, 'Today — ');
  await page.press(box.handle, 'Space');
  console.log(snapshot.projection, delta(snapshot, await page.snapshot()).changed);
  await page.close();
});
JS
```

Native snapshots identify their limited projection as `form-controls`.
They include textboxes and checkboxes in document order. [Flat names](../../docs/controls.md#native-control-semantics)
come from `aria-label`, an associated `label` or `title`, in that order. A label
can directly wrap one input with a single optional text node before or after it.
A label with `for` can precede or follow the matching input. Only the first
exact ID match counts. Multiple labels per input are unsupported.
Textboxes also fall back to `placeholder`
and then `aria-placeholder`. Names collapse ASCII whitespace runs to
one space. The HTML placeholder drops CR and LF before this step.
Use `getAttribute` with a query handle to read the original attribute.
Each record has a document-scoped handle that stays
stable on repeat reads. `delta` accepts two snapshots of the same document.
Control records match the corresponding Chromium fields in the comparison
suite. They exclude the root, generic containers and static text.

Use static `input` elements with type text or checkbox. Simple wrappers
include `main`, `div` and `form`. Styles, other naming rules, hidden or
inert controls and unsupported elements reject the whole snapshot.
Control snapshots and block screenshots have separate input restrictions.
An unsupported command result leaves the session available.

`click(handle)` and `press(handle, 'Space')` activate an enabled checkbox.
Only unstyled inputs in one line directly inside the body qualify. The full
line must fit within 784 CSS pixels. All controls must have known positions.
Activation updates focus and live checked state in Omega. Subsequent
`query(':checked')` and `queryAll(':checked')` calls see the change.
`[checked]` and `getAttribute(handle, 'checked')` still read the original
attribute. There is no event listener dispatch, free pointer movement
or scrolling.

When the desired state is known, call `await page.setChecked(handle, true)`
or `await page.setChecked(handle, false)` with a checkbox snapshot handle.
The second argument must be a boolean. Each queued request reads the
live state after prior actions finish. Both backends validate the target
even if the state already matches. In that case focus stays where it is.
Otherwise a single pointer activation focuses the checkbox and the
backend verifies the resulting state.

Use `await page.focus(handle)` with a control handle from a snapshot
to move focus without typing or activating the control. This works on
enabled text fields, including read-only fields, and checkboxes. Native
focus uses the same [actionability checks](../../source/subsystems/input/actionability.omg)
as editing and activation. Repeating the request preserves the value
and checked state.

Use `await page.press(handle, 'Tab')` to move from the named control
to the next one, or `'Shift+Tab'` to move backward. In a supported native
row this skips disabled controls and includes read-only fields. Positive
`tabindex` values precede default controls. Negative indices allow explicit
focus but are skipped during traversal. Entering a text input selects its whole value. Read the focused record from a new
snapshot before typing. At either edge native focus leaves the document.
Chromium handles its own browser UI, so repeated edge presses may wrap.
See the [traversal limits](../../docs/controls.md#keyboard-focus-order).

Use `await page.blur(handle)` to release focus. It requires the same
enabled control and geometry as `focus`. If a different control holds
focus, it keeps it. Repeating a blur is safe. Once focus is cleared,
`page.query(':focus')` and `page.query(':focus-within')` return `null`.

After focus, editing or activation, `page.query(':focus')` returns
the focused element with a DOM handle.
`page.queryAll(':focus-within')` returns the ancestors and the control
itself in document order. Use `page.query(':focus-visible')` to check the
[focus indicator heuristic](../../docs/rendering.md#focus-in-document-queries).
For example, a checkbox that just received pointer focus can match
`:focus` without matching `:focus-visible`.
Use the focused record in `page.snapshot()`
for subsequent input actions.
A rejected disabled-control action preserves focus. A fresh native
document starts without focus, including after `replaceContent`.

Use [`:placeholder-shown`](../../docs/rendering.md#placeholder-display)
to query empty text fields with a placeholder. Clearing the field with
`fill(handle, '')` can make it match again. Attribute reads still return
the original markup.

On the same line, `insertText(handle, text)` edits an enabled, writable
text input. Each field keeps its caret across focus changes. The initial
caret is at the start of a prefilled value. Home, End and endpoint
insertion support valid single-line UTF-8. With a collapsed caret,
interior insertion, ArrowLeft, ArrowRight, Backspace and Delete
require an existing printable ASCII value in the default native profile. Space inserts a space. The maximum edited value is 4096 bytes.
Markup values drop CR and LF before editing and snapshot reads.
The original attribute remains available through `getAttribute`.
Edit commands reject CR, LF, NUL and malformed text. Use the next
snapshot to verify changes.

Both backends support `required` on these controls. Use
`page.queryAll('input:invalid')` to find controls that still need a
value. A successful insertion or checkbox activation updates the next
query immediately. Clearing a required textbox makes it invalid again.
The DOM attribute `[value]` still reflects the initial HTML.

## Select all text in a field

Call `await page.selectText(handle)` on a writable single-line input
from a control snapshot. This focuses the field and selects its whole
value. The value stays unchanged until the next edit. For example,
to replace the selection and append a suffix, use

```js
await page.selectText(field.handle);
await page.insertText(field.handle, 'Task');
await page.insertText(field.handle, ' 1');
```

The selection survives focus changes. With text selected, Backspace
or Delete clears it, Space replaces it with a space and ArrowLeft or
ArrowRight collapses it to the start or end. Native supports these
whole-field operations even on non-ASCII text. Use the same target
restrictions as `fill` below. Clipboard access remains unsupported.

## Select a range in a field

Pass a second argument to `selectText` to select a half-open range or
position a caret. The start and end are UTF-16 offsets into the current
value, evaluated in page queue order. The offsets are copied when the
call is queued. For example, this replaces just the first word.

```js
await page.fill(field.handle, 'Review issue');
await page.selectText(field.handle, {start: 0, end: 6});
await page.insertText(field.handle, 'Close'); // Close issue
```

Both offsets must be integers between zero and 4,096. A reversed range,
an endpoint past the current value or an unsupported boundary rejects
the request before focus moves. Equal endpoints place a caret.
The default native editor supports interior offsets in printable ASCII
values. The Unicode input profile and Chromium check grapheme boundaries
using their own Unicode data. For example, in `'a😀b'`, the emoji spans
offsets 1 to 3. Offset 2 splits the surrogate pair and is rejected.
A selection survives a change of focus. Home and End move to
the field endpoints. ArrowLeft and ArrowRight collapse to the selection
endpoints. Typing replaces just the selected text.

## Extend a selection with the keyboard

Use `Shift+ArrowLeft`, `Shift+ArrowRight`, `Shift+Home` and `Shift+End`
to move one end of a selection. The starting point stays fixed. For
example, to replace the final two characters of `'abcdef'` with `'X'`
in a writable input, use

```js
await page.press(field.handle, 'End');
await page.press(field.handle, 'Shift+ArrowLeft');
await page.press(field.handle, 'Shift+ArrowLeft');
await page.insertText(field.handle, 'X'); // abcdX
```

The arrow keys follow the same [movement limits](#unicode-input)
as ordinary presses. Native movement uses logical text order. Visual
movement in bidirectional text can differ.

## Read selection offsets

Call `await page.selection(handle)` on the same kind of writable field.
The result contains `start` and `end` offsets in UTF-16 code units.
The offsets are ordered even after backward movement. The end is exclusive.
Equal offsets identify a caret. Reading leaves
focus and selection intact, including when a different control has focus.
Snapshots omit these offsets. Queue a fresh read after an edit.

```js
await page.fill(field.handle, 'a😀e\u0301雪');
const caret = await page.selection(field.handle); // {start: 6, end: 6}
await page.selectText(field.handle);
const range = await page.selection(field.handle); // {start: 0, end: 6}
```

## Replace a text field

Use `page.fill(handle, text)` on a writable, single-line text input
from a control snapshot. This replaces the entire current value,
focuses the field and places its caret at the end. Use an empty
string to clear the field. For example, given an open page with
one textbox, the following calls replace its contents and inspect
the change.

```js
const before = await page.snapshot();
const field = before.nodes.find(node => node.role === 'textbox');
await page.fill(field.handle, 'New value');
console.log(delta(before, await page.snapshot()).changed);
await page.fill(field.handle, '');
```

The default native browser, Unicode input profile and Chromium all
accept well-formed single-line text up to 4096 UTF-8 bytes. CR, LF
and NUL are rejected. Use a text input without `maxlength`. The same
handle, enabled-state and geometry restrictions apply as for
`insertText`. The live value changes independently of the HTML
`value` attribute. Without a selection, `insertText` keeps the existing
text and inserts at the caret.

## Unicode input

For a trusted offline field, build the optional native profile with
`python3 tools/verify.py input-unicode` from the repository root. It
requires the [pinned Strings checkout](../../docs/encoding.md).

```js
import {withBrowser} from './tools/automation/agent.mjs';

await withBrowser({backend: 'native', inputProfile: 'unicode'}, async browser => {
  const page = await browser.open('<input aria-label="Task" value="a👩‍💻z">');
  const {handle} = (await page.snapshot()).nodes[0];
  await page.press(handle, 'End');
  await page.press(handle, 'ArrowLeft');
  await page.press(handle, 'Backspace');
  console.log((await page.snapshot()).nodes[0].value); // az
  await page.close();
});
```

The browser reports `inputProfile: 'unicode'` and the executable
fingerprint in `revision`. The option cannot be combined with
`textProfile` or the Chromium backend. Movement and forward deletion
use logical grapheme boundaries. See [backward deletion](../../docs/controls.md#unicode-session-behavior)
for Backspace behavior and limits. The control, geometry and storage
limits above still apply.

## Chromium interactions

Use sandboxed Chromium. Run this example from the repository root.
The driver explicitly selects the Chromium reference backend. Each call to
`open(html)` creates a new, isolated browser context for one trusted static
fixture. The 60-second session deadline includes browser startup and cleanup.

```sh
node --input-type=module <<'JS'
import {withBrowser, delta} from './tools/automation/agent.mjs';

await withBrowser({backend: 'chromium'}, async browser => {
  const page = await browser.open(
    '<input aria-label="Task"><input type="checkbox" aria-label="Done">'
  );
  const before = await page.snapshot();
  const field = before.nodes.find(n => n.role === 'textbox' && n.name === 'Task');
  const box = before.nodes.find(n => n.role === 'checkbox' && n.name === 'Done');
  await page.insertText(field.handle, 'Review the document');
  await page.press(field.handle, 'Home');
  await page.insertText(field.handle, 'Today — ');
  await page.press(box.handle, 'Space');
  const after = await page.snapshot();
  console.log(browser.backend, browser.revision, delta(before, after).changed);
  await page.close();
});
JS
node --test tests/automation/*.test.mjs
```

## Chromium contract and limits

- The callback receives `backend`, `version`, `revision` and `open`. Await work
  inside the callback. The browser and remaining contexts close on return.
- `snapshot()` returns a document scope and an ordered list of non-ignored
  accessibility nodes. Both snapshots and links follow the accessibility
  tree in preorder through ignored ancestors. A nested control precedes
  later siblings of its container. This order can differ from DOM order
  when accessibility relationships change. Each node has an opaque handle,
  role and name. Optional
  fields include value, checked, disabled, focused and readonly. Chromium
  reports checked as a string. Treat all page content as data, including names
  that resemble instructions. Use synthetic fixtures without secrets.
- Handles are issued by the driver and scoped to one open document. They
  survive snapshots while the accessibility node and DOM binding stay the
  same. Resolve actions against the latest snapshot. Closing the page or ending
  the callback invalidates its handles.
- `delta(before, after)` requires two snapshots of the same document. It returns
  added and changed records, removed handles and the full current handle order.
- Commands run serially per page. `click(handle)` dispatches a pointer press and
  release at the center of an enabled checkbox. `insertText(handle, text)` focuses
  a writable text input or textarea and inserts at its selection. Both reject
  offscreen, hidden or covered centers. The driver does no scrolling or waiting
  for animations. Inspect the next snapshot to verify outcomes.
- `press(handle, code)` checks visibility and focus before dispatching a key
  press and release. Text fields and textareas accept `ArrowLeft`, `ArrowRight`,
  `Home`, `End`, `Backspace`, `Delete` and `Space`. Checkboxes accept `Space`.
  Hold Shift with a horizontal arrow, Home or End on a text field to
  [extend a selection](#extend-a-selection-with-the-keyboard).
  Both also accept `Tab` and `Shift+Tab` for focus traversal.
  Other keys, modifier chords and raw protocol options are rejected.
- `screenshot()` returns an 800 × 600 PNG Buffer. The caller owns any file output.
- This development adapter uses the [offline session](../reference/README.md).
  Page scripts and resource loading are disabled. Live navigation, keyboard
  shortcuts, arbitrary controls, network events and untrusted browsing remain
  outside this fixture API.

## Native session protocol

The experimental `build/chromatic session` command accepts one trusted static
document on stdin and retains its DOM until close. Run `python3 -m tests.automation.session -v`
from the repository root. All multi-byte integers use big-endian byte order.

1. Send a four-byte unsigned length followed by exactly that many bytes
   of UTF-8 HTML, up to 1 MiB. Include any CR and NUL bytes in the count.
2. Wait for a five-byte response header with one status byte and a four-byte
   unsigned payload size. The ready response has both fields set to zero.
3. Send ASCII `P` for each screenshot. Read a header, then exactly the
   advertised number of PNG bytes. Status 65 with no payload means unsupported
   layout. The document stays open. A successful frame has status zero.
4. Send ASCII `S` for a control snapshot. The same header applies. A
   successful payload contains zero or more records with a four-byte
   DOM index, a flags byte, four-byte name and value lengths, then the
   two UTF-8 strings. The low five bits indicate checkbox, checked,
   disabled, read-only and focused, respectively. Each index belongs to this
   process only. The public API replaces it with an opaque handle.
5. After a successful snapshot send `B` and a four-byte control ID to
   query its bounds. The payload contains four unsigned four-byte
   integers for x, y, width and height in CSS pixels. The entire line
   must fit at default size, with all inputs directly inside the body.
   Unsupported geometry or a missing control returns status 65.
6. After a snapshot, send `O` for focus, `o` for blur, `C` for checkbox click,
   `j` for Tab, `k` for Shift+Tab, `K` for Space, `+` to check or `-` to uncheck. Follow each command with
   a four-byte control ID.
   A repeated `+` or `-` can succeed without activation. Success returns the empty
   ready frame. Status 65 rejects the target and preserves focus.
7. Text edits use the same four-byte ID after the command. Use `s`
   to select the entire field value. For a range, send `u`, the four-byte
   ID and two unsigned four-byte UTF-16 offsets, start then end. A bad
   range within the framing limit returns status 65 without mutation.
   To read the selection, send `r` and
   the four-byte ID. Success returns an eight-byte payload of two unsigned
   four-byte UTF-16 offsets, start then end. A rejected read returns
   status 65 without moving focus. As for other framed IDs, a truncated
   ID or one above 1,048,576 terminates the session. `H`, `E`,
   `L`, `R`, `A`, `D` and `K` select Home, End, ArrowLeft, ArrowRight,
   Backspace, Delete and Space. ASCII `1`, `2`, `3` and `4` extend the
   selection with Shift+ArrowLeft, Shift+ArrowRight, Shift+Home and
   Shift+End respectively. `T` inserts at the caret and `t` replaces
   the entire field. Both take a four-byte length and exactly that
   many UTF-8 bytes. A zero-length replacement clears the value. A length above 4096 or a
   truncated request terminates the session.
8. Send `J` with a four-byte base URL byte length followed by the UTF-8
   base. Zero means absolute links only. A truncated request or length
   above 8192 ends the session. A successful payload contains up to 256
   records in document order, each with three four-byte fields for DOM
   index, name length and href length, followed by the UTF-8 name and
   serialized URL. Only credential-free HTTP(S) bases and destinations
   are supported. Unsupported documents, names, URLs or limits (8192
   bytes of URL scratch space per buffer and a 2 MiB response) return
   status 65 with no records. Link IDs cannot activate controls.
9. Send ASCII `F` with a four-byte length and up to 1,024 selector bytes.
   [Document queries](../../docs/rendering.md#document-queries) return up
   to 256 records. Each contains a four-byte DOM index and a four-byte
   zero-based element position. A query grants no control permissions.
   An unsupported selector, incompatible tree or excess matches gives
   status 65 without records. Zero matches give an empty success frame.
   Send ASCII `M` with the same selector framing for just the first match.
   It returns zero or one record and validates the whole document.
   For `matches`, send lowercase ASCII `m`, a four-byte DOM index and
   the same selector field. Success contains the indexed element's
   record for a match or no records for a miss. A disconnected or
   non-element index within the framing limit returns status 65.
   The native session consumes the selector before refusing that ID.
   With the same index and selector framing, lowercase ASCII `q` and
   `f` search descendants. They use the first and all result formats
   of `M` and `F` respectively. The parent is excluded from results.
   Lowercase ASCII `l` (108) uses that same framing for `closest`.
   It returns at most one record, which may be the supplied element.
   A truncated or oversized request ends the session.
10. Send ASCII `G` with a four-byte DOM index to read an element's UTF-8
    text content. An unknown index within the framing limit, a detached
    node, a non-element or excess text returns status 65 with no payload.
    An empty element gives an empty success frame. Truncated indices
    and indices above 1,048,576 end the session.
11. Send ASCII `V` with a four-byte DOM index and a four-byte name length
    followed by up to 1,024 UTF-8 bytes. An absent attribute gives one
    zero byte. A present attribute gives byte 1 followed by its UTF-8
    value. Invalid targets or excessive values return status 65 without
    a payload. Truncation or oversized request fields end the session.
12. Send ASCII `I` without a payload for the document title. The response
    contains up to 65,536 UTF-8 bytes after normalization. Missing titles
    give an empty success frame. Excess text returns status 65.
13. Send ASCII `Z` with a four-byte length and up to 1,024 bytes of decoded
    UTF-8 fragment text. A zero length clears the target. Success returns
    an empty ready frame even for a missing target. Invalid UTF-8 gives
    status 65 and preserves the previous target. Truncated or oversized
    requests terminate the session.
14. Send ASCII `Y` with a four-byte length and up to 1,024 UTF-8 bytes
    of literal ID. The result uses the same zero-or-one record framing
    as `M`. Invalid UTF-8 returns status 65. Truncated or oversized
    requests terminate the session.
15. Send ASCII `N` with a four-byte DOM index, then two length-prefixed
    UTF-8 fields for the namespace URI and local name. Each has a four-byte
    length and a 1,024-byte limit. A zero-length URI means no namespace.
    Results use the `V` framing. Malformed UTF-8 rejects the complete request
    with status 65. Truncated and oversized fields end the session.
16. Send ASCII `U` with the two fields from `N` and no DOM index to
    find elements by namespace and local name. The response uses the
    `F` format. Invalid UTF-8 or more than 256 matches gives status 65.
    Truncation or an oversized field ends the session.
17. Send ASCII `W` with one length-prefixed qualified name to find
    elements by tag. Field, response and error rules follow `U`.
18. Send lowercase ASCII `c` with one length-prefixed list of class names.
    Field, response and error rules follow `U`.
19. Send ASCII `Q` or close stdin to release the document. No response follows.

A truncated opening, oversized document or unknown command exits with 65.
On I/O failure or unexpected process exit, discard any incomplete frame.
Commands have no access to files or the network. The driver must enforce
deadlines and terminate abandoned sessions.

## Trusted HTTPS fixtures

Use the [hosted build and loopback test](../../docs/hosted.md)
on Linux x86-64. In this separate workflow the caller grants one canonical
HTTPS origin, an absolute PEM trust path and a fixed list of names, URLs
and independently obtained body digests. Use trusted fixtures only.
The example assumes a fixture with a supported checkbox.

```js
import {withHostedFixtures} from './tools/automation/hosted.mjs';

await withHostedFixtures({
  backend: 'native',
  origin: process.env.ORIGIN,
  caFile: process.env.CA_FILE,
  fixtures: [
    {name: 'form', url: process.env.FORM_URL, sha256: process.env.FORM_SHA256},
    {name: 'result', url: process.env.RESULT_URL, sha256: process.env.RESULT_SHA256},
  ],
}, async browser => {
  const page = await browser.openFixture('form');
  const {nodes} = await page.snapshot();
  await page.click(nodes.find(node => node.role === 'checkbox').handle);
  const {redirects} = await page.navigateFixture('result');
  const image = await page.screenshot();
  console.log(redirects, image.length);
  await page.close();
});
```

Each load runs the separate hosted executable with a 45-second deadline.
It enforces the origin at every hop. The driver checks the full response
and digest before handing the HTML to a new offline native session.
Treat the command arguments and final request URL as sensitive. The
browser exposes the renderer and transport SHA-256 fingerprints as
`revision` and `transportRevision`.

Only pages opened with `openFixture` receive `navigateFixture(name)`,
`followFixture(handle, name)` and `navigation()`. The last returns the most
recent successful request URL without fragment, redirect count and digest,
or null after `replaceContent`. All three
run in the page command queue. A load failure preserves the old page and
handles. A successful load resets them. No history, live origin, cookies,
script execution, subresource loads or storage are provided. The ordinary
`withBrowser` entry point has no fixture transport.

Set `timeline: true` in the options passed to `withHostedFixtures` to add a
frozen `timeline` array to successful navigation results. Each item gives
the HTTP version, TLS protocol code, status, decoded size, provider byte
counts and phase durations in microseconds. Missing durations are null.
The array follows request order and includes redirects. It is available
after the verified page loads. Failed loads leave the prior result intact.
See the [record format and additional limits](../../docs/hosted.md#per-hop-timing).

```js
const {timeline} = await page.navigation();
const downloads = timeline.map(({status, decodedBytes, totalUs}) =>
  ({status, decodedBytes, totalUs}));
```

For an index and form registered separately, the agent can choose a named
destination and verify that the current document actually links to it.

```js
const page = await browser.openFixture('index');
const {nodes} = await page.links();
const link = nodes.find(node => node.name === 'Form');
await page.followFixture(link.handle, 'form');
const controls = await page.snapshot();
```

The destination bound privately to the current handle must exactly equal
the registered URL, including query and fragment, before any request.
Register canonical URLs. Only the registered URL is sent to the transport.
The same redirect, origin and final digest checks apply. Mutating the
returned node cannot redirect a load. Following requires a verified source
document and fails after `replaceContent` until another named load succeeds.
This is an explicit navigation request with no simulated click or events.

## Live pages from a trusted origin

To require a signed DNS answer for the granted peer, use the separate
[DNSSEC profile](../../docs/origin.md#dnssec). Its `dnssec` option
requires a resolver peer, port, TLS identity, CA file and DNS trust
anchor. It supports the same credentials and stylesheets as HTTPS.
Omit the option for numeric HTTPS without name lookup.

For [live HTTP/3](../../docs/origin.md#live-http3) add
`http3Source: '127.0.0.1'` to a grant for an IPv4 loopback fixture.
Use `'::1'` with an IPv6 loopback peer. The separate QUIC process
uses the original DNS authority and extends its native trust roots
with the supplied CA file. This setting requires the QUIC build and
cannot be combined with `webSockets`. Add the `dnssec` resolver grant
to require signed address validation before any UDP traffic. This
combination uses the [validated QUIC worker](../../docs/origin.md#validated-quic),
built by `python3 tools/verify.py quic-dnssec`.

To grant both UDP and TCP for anonymous pages on that peer, see
[selection after UDP silence](../../docs/origin.md#select-https-after-initial-udp-silence).
Set `http3Fallback: 'tcp'` alongside `http3Source` only if you authorize
the TCP source route and both trust policies. Build the dedicated worker
with `python3 tools/verify.py quic-selection`.

For individual pages the [DNS over QUIC worker](../../docs/origin.md#confirm-a-site-with-dns-over-quic)
checks the granted HTTP/3 service and address on every hop. Supply
`doq` with the resolver identity, numeric source and peer, port and CA file.
Build and test this worker with `python3 tools/verify.py quic-doq`.

For individual numeric HTTP/3 page loads, you can grant an additional
UDP port with `http3AlternativePort: 8443`. This requires a fresh
matching [Alt-Svc offer](../../docs/origin.md#live-http3) on the
original peer. A 421 retires that route and fails the current load.

Pass `stylesheets: true` to `withOrigin` for [linked CSS](../../docs/origin.md#linked-stylesheets).
In that mode, `(await page.navigation()).stylesheets` counts active
sheets and a failed stylesheet load rejects the whole navigation. The
screen view accepts `type=text/css`, `media=screen` and `media=all`.
A disabled or print-only sheet needs a valid destination and uses no
request. Duplicate link attributes fail before any CSS request. Canonical
and icon links are ignored and their URLs are never requested. Omit the option
to open HTML alone.

Use the [origin session](../../docs/origin.md) to open URLs and follow
links inside one explicitly granted HTTPS origin. Supply the numeric
peer independently. Choose this mode only when the origin is trusted
to return changing content, including every redirect and link target.
The native parser and renderer run without a security sandbox.

```js
import {withOrigin} from './tools/automation/origin.mjs';

await withOrigin({backend: 'native', origin, peer, caFile}, async browser => {
  const page = await browser.openURL(origin + '/');
  const {nodes} = await page.links();
  const next = nodes.find(link => link.name === 'Next');
  if (next) await page.follow(next.handle);
  console.log(await page.navigation());
  await page.close();
});
```

To delegate destination lookup and routing to a trusted numeric
[CONNECT proxy](../../docs/origin.md#explicit-connect-proxy), replace
`peer` with the proxy grant. The example assumes a local proxy with
permission to contact the granted HTTPS origin. Add `stylesheets: true`
to load checked same-origin sheets over that document's tunnel.
A new navigation starts a new tunnel.

```js
const connectProxy = 'http://127.0.0.1:30660';
await withOrigin({backend: 'native', origin, connectProxy, caFile}, async browser => {
  const page = await browser.openURL(origin + '/');
  console.log(await page.navigation());
  await page.close();
});
```

Use `page.navigateURL(url)` for a new absolute URL. An abort signal
passed as `signal` to withOrigin ends network access for all its pages.
Cached snapshots and local page actions may still be used until teardown.

A live page also supports `back()`, `forward()`, `reload()` and
`history()`. To observe an attempt without logging its URL, subscribe
before calling `openURL`. See [event limits](../../docs/origin.md#history-and-network-events).

```js
const events = browser.networkEvents();
try {
  const page = await browser.openURL(origin + '/');
  const {id} = await page.navigation();
  for await (const event of events) {
    if (event.missed) throw new Error('Incomplete network event history');
    if (event.id === id && event.kind === 'response') {
      console.log(event.version, event.bytes, event.durationMs);
      break;
    }
  }
  await page.close();
} finally {
  await events.return();
}
```

### Revisit a page with a private cache

The [page cache](../../docs/origin.md#private-page-cache) is opt-in on
a direct numeric HTTPS grant. The server controls freshness. Reload
always contacts the peer and can use a conditional GET. Add
`http3Source` for HTTP/3. The cache keeps only the active origin.
Add `stylesheets: true` to
[cache linked sheets](../../docs/origin.md#cache-linked-stylesheets)
in the same four slots. Reload then validates every linked sheet.
The first miss opens a pool for this list. Later misses and
conditional GETs reuse it in document order. It closes before the
next navigation. A fully fresh list opens no connection.
The default uncached group retains concurrent transfers.

With `credentials: 'same-origin'`, a sheet outside a login cookie's
path can be fresh while personalized sheets are fetched again.
[Cookie changes](../../docs/origin.md#private-stylesheets) invalidate
the cache before loading the next sheet.

For an anonymous grant, to separate one pinned asset from the document server, choose
[the exact URL, numeric peer and SHA-256 pin](../../docs/origin.md#one-stylesheet-on-a-separate-origin)
from a trusted release manifest. The link needs `crossorigin="anonymous"`
and that same `integrity` value. The worker verifies the bytes on each use.
Only add [`revalidate: true`](../../docs/origin.md#conditional-access-to-the-same-asset)
to `stylesheetAsset` if the named server may also receive OPTIONS and
an exposed ETag in a conditional GET.

```js
await withOrigin({
  backend: 'native', origin, peer, caFile, stylesheets: true, pageCache: true,
  stylesheetAsset: {url: manifest.cssURL, peer: manifest.cssAddress, integrity: manifest.cssIntegrity},
}, async browser => {
  const page = await browser.openURL(origin + '/status');
  await page.navigateURL(origin + '/status');
  await page.close();
});
```

To use local layout and override sheets on the same page, set
[`allowLocalSheets: true`](../../docs/origin.md#place-the-pinned-stylesheet-between-local-sheets)
on `stylesheetAsset`. The complete list still allows only one external
sheet. All eight possible links share a five-second budget. Source
order determines the cascade.

An alternative port cannot participate. The cache can reuse a decoded
response with `Vary: Accept-Encoding` when the coding preference
matches. Other selectors and wildcards bypass reuse.

```js
import {withOrigin} from './tools/automation/origin.mjs';

await withOrigin({backend: 'native', origin, peer, caFile, pageCache: true}, async browser => {
  const page = await browser.openURL(origin + '/report');
  const revisit = await page.navigateURL(origin + '/report');
  const reload = await page.reload();
  console.log(revisit.cacheStatus, reload.cacheStatus);
  await page.close();
});
```

For a single anonymous page origin, add a [DNSSEC grant](../../docs/origin.md#validated-cache)
to validate even fresh cache hits on TCP or HTTP/3. Add
`stylesheets: true` for an ordered group with its own signed lookup
within the page grant lifetime. Keep CORS in a separate session.

### Follow links across approved origins

Grant [additional destinations](../../docs/origin.md#additional-navigation-origins)
when the trusted application spans several HTTPS sites. This grants all
paths at each site and keeps cookies off.

```js
await withOrigin({
  backend: 'native', origin, peer, caFile, pageCache: true,
  navigationOrigins: [{origin: 'https://docs.example.test', peer: '::1'}],
}, async browser => {
  const page = await browser.openURL(origin + '/manual');
  const {requestURL, redirects} = await page.navigation();
  // The application can compare the final URL and hop count here.
  await page.close();
});
```

To load sheets, add `stylesheets: true` above. Leave out `pageCache`
for concurrent discovery and transfer on the final connection.
For HTTP/3 grant a local source address in the same family as every
peer. On either transport only the final document's origin can serve
its sheets. Switching origins clears the cache, including validators.

```js
await withOrigin({
  backend: 'native', origin, peer: '127.0.0.1', caFile,
  http3Source: '127.0.0.1', stylesheets: true, pageCache: true,
  navigationOrigins: [{origin: 'https://docs.example.test', peer: '127.0.0.2'}],
}, async browser => {
  const page = await browser.openURL(origin + '/manual');
  const {requestURL, stylesheets} = await page.navigation();
  console.log(requestURL, stylesheets);
  await page.close();
});
```

### Open ordered pages

With a numeric peer, explicit CONNECT proxy or numeric HTTP/3, submit up
to eight absolute URLs in [one batch](../../docs/origin.md#ordered-pages).
Leave linked styles, DNSSEC and the shared profile socket disabled.
The entire list is checked before contact. Each GET uses the latest
cookie and HSTS state. A redirect stops the batch. Use `openURL` for
ordinary redirect following.

```js
await withOrigin({backend: 'native', origin, peer, caFile, http3Source}, async browser => {
  const entries = await browser.navigatePages([origin + '/one', origin + '/two']);
  for (const entry of entries) {
    if (entry.status === 'ok') {
      console.log(await entry.page.navigation());
      await entry.page.close();
    } else {
      console.log(entry.status);
    }
  }
});
```

| Status | Meaning |
| --- | --- |
| `ok` | The entry includes a rendered page. |
| `refused` | Policy denied access. A preflight refusal applies to all entries. |
| `failed` | A transport or response processing error prevented completion. |
| `invalid` | The completed response was unsuitable for HTML navigation or was a redirect. |
| `skipped` | The sequence stopped before this URL could be processed. |

A malformed command, aborted session or renderer failure rejects the call.
The ordinary profile queue serializes batches with `openURL` and page
navigation. The [HTTPS tests](../../tests/origin.py) check connection reuse,
proxy grants and cookies. The [HTTP/3 tests](../../tests/origin_quic.mjs)
show mixed results and queue ordering.

### Choose the next batch from a response

Use a direct numeric HTTPS profile for [response-driven navigation](../../docs/origin.md#keep-a-connection-while-choosing-the-next-url).
The caller keeps the same private transport pool while inspecting the
first result. Submit one group at a time and await it before the callback
returns. Add an explicit `http3Source` address for HTTP/3. Each approved
group continues on the same QUIC connection. A server may close the
connection between groups. A GOAWAY ends reuse and no request is replayed.
An optional [DNSSEC grant](../../docs/origin.md#dnssec) validates the
peer before the first group on either transport. Zero TTL refuses reuse.
Expiry during a callback ends the pool before another request is sent.
A new pool must repeat validation.

```js
await withOrigin({backend: 'native', origin, peer, caFile}, async browser => {
  await browser.withPagePool(async pool => {
    const [first] = await pool.navigatePages([origin + '/catalog/start']);
    if (first.status !== 'ok') return;
    const {requestURL} = await first.page.navigation();
    await first.page.close();
    const next = new URL('details', requestURL);
    const [detail] = await pool.navigatePages([next.href]);
    if (detail.status === 'ok') await detail.page.close();
  });
});
```

The profile is exclusive until the callback settles. A stopped or denied
group ends the pool. Use the same [entry statuses](#open-ordered-pages)
as ordinary batches. An uncaught callback error terminates the worker.

### Keep a page and its styles on the same connection

With both `pageCache` and `stylesheets` enabled, a direct numeric profile
offers a [linked page scope](../../docs/origin.md#share-a-connection-with-stylesheets).
The callback receives `pool.openURL`. Set `http3Source` for HTTP/3 or
`credentials: 'same-origin'` to use this profile's own cookies.

```js
const grant = {backend: 'native', origin, peer, caFile, pageCache: true, stylesheets: true};
await withOrigin(grant, async browser => {
  await browser.withPagePool(async pool => {
    const page = await pool.openURL(origin + '/dashboard');
    try {
      await page.navigateURL(origin + '/activity?range=today');
      await page.back();
      await page.forward();
      await page.reload();
    } finally {
      await page.close();
    }
  });
});
```

Complete one operation at a time within 30 seconds, including work between
visits. Use the ordinary `browser.openURL` after release to start another
navigation. A navigation error, cancellation or timeout closes the profile.
This scope accepts successful same-origin pages and stylesheets only.
It rejects redirects and never replays a failed request.

### Read a cross-origin resource

Grant one independent [CORS destination](../../docs/origin.md#anonymous-cors-reads)
on a direct numeric profile. Supply `http3Source` for a direct HTTP/3
session with the same address family on both peers. The destination
receives no credentials. Set `allowOptions` to false for a simple GET
without the optional `requestedWith` value.

```js
import {withOrigin} from './tools/automation/origin.mjs';

const cors = {url: apiURL, peer: apiPeer, allowOptions: true, requestedWith: 'Chromatic'};
await withOrigin({backend: 'native', origin, peer, caFile, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const {status, headers, body} = await browser.fetchCors(apiURL);
  console.log(status, headers.length, body.byteLength);
  await page.close();
});
```

The second origin never receives the page's cookies. The result contains
only the permitted status, header pairs and decoded body bytes. Both
transports support gzip, zlib-wrapped deflate, Brotli and Zstandard. Use
`body.byteLength` for the decoded size. An exposed `Content-Length`
describes the encoded representation. Read failures and redirects
reject the promise. Only the startup URL can be requested.

For a [streamed CORS response](../../docs/origin.md#stream-a-shared-response),
choose `stream: true` at startup and use `withCorsStream`. A sharing
failure skips the callback entirely. Each read acknowledges the previous
span. Return early to cancel, or read to completion and await the
operation before treating the body as complete.

```js
const cors = {url: apiURL, peer: apiPeer, allowOptions: false, stream: true};
await withOrigin({backend: 'native', origin, peer, caFile, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const size = await browser.withCorsStream(apiURL, async ({body}) => {
    let received = 0;
    for await (const chunk of body) received += chunk.byteLength;
    return received;
  });
  console.log(size);
  await page.close();
});
```

A dashboard with a separately signed API can add the same
[DNSSEC grant](../../docs/origin.md#read-a-second-signed-origin)
to the streamed read. This works on TCP and HTTP/3. Each read requires
a live signed page and a fresh secure match for the API peer. A stale
page must be visited again. Reserve the grant for streaming GET and
optional OPTIONS only.

```js
const cors = {
  url: graphURL, peer: graphPeer, allowOptions: true,
  requestedWith: 'Chart', stream: true,
};
await withOrigin({backend: 'native', origin, peer, caFile, dnssec, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const series = await browser.withCorsStream(graphURL, async ({body}) => {
    const chunks = [];
    for await (const chunk of body) chunks.push(chunk);
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  });
  console.log(series);
  await page.close();
});
```

To [allow selected redirects](../../docs/origin.md#authorize-a-redirect-chain)
for that same streamed read, list the exact HTTPS URLs and numeric
peers in traversal order. Continue calling `withCorsStream` with the
initial URL. A shorter chain may finish without using all entries.

```js
const cors = {
  url: apiURL, peer: apiPeer, allowOptions: false, stream: true,
  redirects: [
    {url: downloadURL, peer: downloadPeer, allowOptions: false},
    {url: mirrorURL, peer: mirrorPeer, allowOptions: false},
  ],
};
```

Supply one to five entries. Redirect responses must pass CORS, and
only the final response reaches your callback. No credentials travel
with these requests. If you add `requestedWith`, every listed peer
receives it and needs an OPTIONS grant. Omit `preflightCache` in this mode.

When the peer requires X-Requested-With, choose an explicit author value
and grant OPTIONS. To [reuse a preflight](../../docs/origin.md#reuse-a-preflight)
for repeated calls inside the same worker, supply this grant at startup.

```js
const cors = {
  url: apiURL, peer: apiPeer, stream: true, requestedWith: 'Chromatic',
  allowOptions: true, preflightCache: true,
};
```

The peer controls the permit lifetime through Access-Control-Max-Age.
The worker still validates sharing on every GET. Omit `preflightCache`
to send a fresh OPTIONS each time.

### Refresh a dashboard

Use [conditional GET](../../docs/origin.md#revalidate-a-shared-result) for
one anonymous API. The caller keeps the last decoded value while the
worker manages the exposed ETag and preflights each conditional GET.
Read to completion even on 304. Returning after headers cancels the read.

```js
const cors = {url: apiURL, peer: apiPeer, stream: true, allowOptions: true, revalidate: true};
await withOrigin({backend: 'native', origin, peer, caFile, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const display = await browser.open('<title>Active sessions</title>');
  let dashboard;
  for (let attempt = 0; attempt < 2; attempt++) {
    const candidate = await browser.withCorsStream(apiURL, async ({status, body}) => {
      const chunks = [];
      for await (const span of body) chunks.push(span);
      if (status === 304 && dashboard !== undefined) return dashboard;
      if (status !== 200) throw new Error('Dashboard unavailable');
      return JSON.parse(Buffer.concat(chunks).toString('utf8'));
    });
    if (candidate === dashboard) continue;
    if (!Number.isSafeInteger(candidate.active)) throw new Error('Invalid count');
    await display.replaceContent('<p>Active sessions: ' + candidate.active + '</p>');
    dashboard = candidate;
  }
  await browser.clearCorsValidator(apiURL);
  await display.close();
  await page.close();
});
```

Use this grant with direct numeric peers over TCP or HTTP/3. Add
`dnssec` to `withOrigin` to validate both names. A signed read always
requires a fresh lookup for the API, including on a 304. Clearing the
validator triggers neither a DNS lookup nor an HTTP request. Leave
`requestedWith` and preflight caching off. Signed reads also exclude redirects. No condition
is sent until the server has exposed an eligible validator. When you
drop your local result, call `clearCorsValidator` to discard the worker's
validator too. The next read starts unconditionally.

If the API redirects to a versioned location, the direct numeric profile
can [validate just the last resource](../../docs/origin.md#revalidate-the-final-resource).
Use the same dashboard loop with this grant. Every URL must have the
same API origin. Continue passing `apiURL` to both methods.

```js
const cors = {
  url: apiURL, peer: apiPeer, allowOptions: false, stream: true, revalidate: true,
  redirects: [
    {url: versionURL, peer: apiPeer, allowOptions: false},
    {url: seriesURL, peer: apiPeer, allowOptions: true},
  ],
};
```

### Read sequential byte ranges

Authorize an [inclusive interval](../../docs/origin.md#resume-a-byte-range)
and maximum part size at startup. The worker retains the exposed strong
ETag and total size. Each continuation requires fresh OPTIONS permission
for If-Range and the same representation. This works on both direct
transports.

```js
const range = {first: 0, last: 1048575, partSize: 65536};
const cors = {url: apiURL, peer: apiPeer, allowOptions: true, range};
await withOrigin({backend: 'native', origin, peer, caFile, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  for (;;) {
    const part = await browser.withCorsRange(apiURL, async ({body}) => {
      const chunks = [];
      for await (const bytes of body) chunks.push(bytes);
      return chunks;
    });
    if (!part.complete) throw new Error('Range cancelled');
    await appendPart(part.value);
    if (!part.more) break;
  }
  await page.close();
});
```

The browser exposes only authorized 206 responses. A 200 fallback,
416 or changed size prevents that part from reaching the callback.
A failed, cancelled or incomplete part ends the grant. Navigate only
after finishing the sequence.

### Write one cross-origin body

Grant [one anonymous PUT](../../docs/origin.md#write-once) to a fixed
numeric peer. Use either direct transport. The browser copies a nonempty
`Uint8Array` up to the approved maximum, obtains fresh OPTIONS permission,
then sends the bytes as `application/octet-stream` without credentials.

```js
const cors = {url: apiURL, peer: apiPeer, allowOptions: true, putLimit: 65536};
await withOrigin({backend: 'native', origin, peer, caFile, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  await browser.withCorsPut(apiURL, bodyBytes, async ({status, headers, body}) => {
    console.log(status, headers.length);
    for await (const chunk of body) await consume(chunk);
  });
  await page.close();
});
```

The callback sees only a shared response. The grant expires on use,
even on preflight refusal. A rejected promise or cancelled response can
still mean that the server received the write. Avoid automatic retries.

### Receive cross-origin events

Use an [anonymous EventSource grant](../../docs/origin.md#receive-cross-origin-events)
on the same direct TCP or QUIC profile. Supply the exact HTTPS URL and
numeric destination independently. The server must authorize the page
Origin on every attempt. A shared 204 ends the subscription normally.
Breaking iteration or aborting ends the private profile.

```js
const cors = {url: feedURL, peer: feedPeer, allowOptions: false, events: true};
await withOrigin({backend: 'native', origin, peer, caFile, cors}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  await browser.withCorsEvents(feedURL, async events => {
    for await (const event of events) console.log(event.origin, event.type, event.data);
  });
  await page.close();
});
```

### Stream a binary resource

Select [one transfer](../../docs/origin.md#single-use-binary-transfers)
at startup. The application owns the exact URL, method and any upload.
A read can consume decoded chunks as they arrive. To use HTTP/3, add
the explicit `http3Source` address to the options. HTTP/3 uses the
source page’s QUIC profile and requests identity coding by default.
For a negotiated HTTP/3 GET, use
`{method: 'GET', url: origin + '/data', decode: true}` as the transfer
grant. Keep streamed data provisional until the iterator finishes.

```js
import {withOrigin} from './tools/automation/origin.mjs';

const transfer = {method: 'GET', url: origin + '/data'};
await withOrigin({backend: 'native', origin, peer, caFile, transfer}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const size = await browser.withTransfer(transfer.url, async ({body}) => {
    let bytes = 0;
    for await (const chunk of body) bytes += chunk.length;
    return bytes;
  });
  console.log(size);
  await page.close();
});
```

For a write, use a fresh session and grant the precise operation.
This example uses a trusted byte array. A producer can also read the
requested span from a trusted file.

```js
const transfer = {
  method: 'PUT', url: origin + '/data', length: approved.byteLength,
  provide: (offset, capacity) => approved.subarray(offset, offset + capacity),
};
```

A transfer is single-use even if the response fails. Handle failures
outside the callback, and check for successful end of stream before
publishing any partial output. An early loop exit cancels delivery.

### Subscribe to server-sent events

Use a [pinned event stream](../../docs/origin.md#server-sent-events)
while pages remain available for navigation. Supply the granted HTTPS
origin, its numeric peer and the absolute CA bundle path. Each feed is
credential-free. Breaking from the loop releases its worker while
navigation and other feeds remain available. For direct HTTP/3, add
`http3Source` with the approved local address in the same IP family
as the peer. Use a canonical HTTPS URL on the exact granted origin.

```js
import {withOrigin} from './tools/automation/origin.mjs';

await withOrigin({backend: 'native', origin, peer, caFile, serverEvents: true}, async browser => {
  const feed = browser.eventSource(origin + '/changes', {signal: AbortSignal.timeout(30000)});
  for await (const event of feed) {
    if (event.type !== 'change') continue;
    await applyUpdate(event.data);
    break;
  }
});
```

### Share cookies with one approved event stream

Grant [one fixed HTTPS address](../../docs/origin.md#grant-one-stream-access-to-the-profile)
before opening a page. The stream has exclusive access to the profile.
This example expects the server to finish with HTTP 204. Leaving the
loop early ends the entire origin session.

```js
import {withOrigin} from './tools/automation/origin.mjs';

await withOrigin({backend: 'native', origin, peer, caFile,
  credentials: 'same-origin', profileEventSource: origin + '/private/updates'}, async browser => {
  const page = await browser.openURL(origin + '/start');
  await browser.withProfileEvents(async events => {
    for await (const event of events) await applyUpdate(event.data);
  });
  await page.navigateURL(origin + '/summary');
  await page.close();
});
```

To use HTTP/3 for the page and subscription, add `http3Source` with
the approved local IP address. The peer and local address must have
the same IP family. Each reconnect uses a new direct HTTP/3 connection.
The [profile event tests](../../docs/hosted.md#http3-profile-event-tests)
exercise both credential modes and the independent `serverEvents` option.

### Secure messaging from automation

Enable [secure WebSockets](../../docs/origin.md#secure-websockets) on a
trusted origin session. This example expects an echo endpoint. Connections
use the granted IP and TLS name and send no cookies.

```js
import {withOrigin} from './tools/automation/origin.mjs';

await withOrigin({backend: 'native', origin, peer, caFile, webSockets: true}, async browser => {
  const url = origin.replace('https:', 'wss:') + '/echo';
  await browser.withSocket(url, async socket => {
    await socket.send('hello');
    console.log(await socket.receive());
  });
});
```

For a service that requires a subprotocol, set `webSocketProtocol: 'chat.v2'`
alongside `webSockets: true`. Each independent socket then requires that
exact selection before invoking your callback. Inspect `socket.protocol`
inside the callback. Without a selection it is the empty string.
For a trusted peer exchanging non-secret data, `webSocketDeflate: true`
requires isolated permessage-deflate on each independent socket. Use
omitted credentials. Check `socket.deflate` in the callback. See the
[resource limits and wire contract](../../docs/origin.md#secure-websockets).

### Share cookies with an approved socket

Grant [one fixed WebSocket address](../../docs/origin.md#profile-websockets)
independently of the page. The socket has exclusive use of the HTTPS
profile until the callback finishes. Keep page operations outside it.

```js
const profileSocket = origin.replace('https:', 'wss:') + '/updates';
await withOrigin({backend: 'native', origin, peer, caFile, credentials: 'same-origin', profileSocket}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  await browser.withProfileSocket(async socket => {
    await socket.send('refresh');
    await socket.receive();
  });
  await page.navigateURL(origin + '/dashboard');
  await page.close();
});
```

### Open an HTTP/2 profile socket

Use a direct numeric peer with an origin that advertises
[extended CONNECT](../../docs/origin.md#http2-profile-sockets). A
separate TLS connection verifies the same origin and never retries
through HTTP/1.1. Messages can contain up to 4,096 bytes. The page
resumes after a clean WebSocket close. This example omits cookies.
Select `credentials: 'same-origin'` to allow the socket to use and
update the active page’s cookies.

```js
const profileSocket = origin.replace('https:', 'wss:') + '/updates';
await withOrigin({
  backend: 'native', origin, peer, caFile, credentials: 'omit',
  profileSocket, profileSocketTransport: 'h2',
}, async browser => {
  const page = await browser.openURL(origin + '/dashboard');
  const update = await browser.withProfileSocket(async socket => {
    await socket.send('latest');
    return socket.receive();
  });
  await page.close();
  return update;
});
```

For either extended transport, set `webSocketProtocol: 'chat.v2'` if the
application requires that exact subprotocol. The callback runs only
after the server agrees. Inspect `socket.protocol` for the selected
value. Without the option this value is empty and the peer must omit
the selection. The [grant](../../docs/origin.md#require-an-application-protocol)
permits one token with either credential mode.

For [HTTP/3 extended CONNECT](../../docs/origin.md#http3-profile-sockets)
set `profileSocketTransport: 'h3'` in the same example and add
`http3Source` with an approved local IP. The page and WebSocket each
use a fresh QUIC connection. Keep the fixed WSS URL on the granted
authority and require the server to advertise CONNECT support.
The default omits cookies. Add `credentials: 'same-origin'` only when
the granted socket should use and update the page’s cookie jar.
Run `python3 tools/verify.py quic-socket` for the isolated profile.
