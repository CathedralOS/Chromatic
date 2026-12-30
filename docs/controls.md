# Control projection and editing

Run these commands from the [project root](../README.md).

## Native control semantics

The [control projection](../source/subsystems/accessibility/semantics.omg)
walks a parsed tree in document order. It retains DOM IDs and spans into
the document for accessible names and literal values. The session
owns the [input state table](../source/subsystems/dom/input_state.omg).
A successful projection initializes its rows. Checkbox activation updates
checkedness in place. The editor owns the text and publishes whether the
last successful edit left an empty or nonempty value. A rejected edit
leaves that state intact. Layout and snapshots read the same rows. The initial subset is limited to text and checkbox
inputs with simple wrappers.
The projection resolves names after reading the entire input tag, so
attribute order cannot change the role or its name. Within this subset
a nonblank `aria-label` wins. Next comes an associated label, then a
nonblank `title`. Textboxes then try
`placeholder` followed by `aria-placeholder`, skipping empty strings.
Checkboxes ignore both. The HTML `name` attribute never supplies this
name. Editing the live value leaves the name and handle intact.

A [wrapping label](../source/subsystems/accessibility/control_labels.omg)
can contain one direct input and up to one text node before or after
it. For example, `<label> Name <input title="Fallback"></label>` gives
the field the name `Name`. Leading and trailing ASCII whitespace in
label text is removed. Even an empty label takes precedence over
title and placeholder. These snapshots keep the input handle. They
confer no new geometry or action support.

A label with `for` uses the first exact, nonempty ID match in active
document order. A label can come before or after the input. In
`<label for=q>Search</label><input id=q>` the input has the name
`Search`. A missing target or an earlier non-input with that ID
leaves the input unnamed by this label. Detached template content
does not participate. A label with `for` can also wrap its own target.

Each explicit association uses one [ID lookup](../source/subsystems/dom/identifiers.omg).
With many distinct labels this can visit the document once per label.
Keep the current projection limited to trusted fixtures. A reusable
ID index and names composed from multiple text spans remain open work.

The [control name formatter](../source/subsystems/accessibility/control_names.omg)
collapses each run of ASCII whitespace to one space, preserving a space at
each edge. A whitespace-only hint thus contributes two spaces. The HTML
placeholder drops CR and LF first, so a line-break-only placeholder yields
to an ARIA hint. The ARIA hint keeps line breaks for space collapse.
Blank labels and titles skip to the next source. This check includes
vertical tab for both, and some Unicode spaces for titles only. For
example, an em space alone suppresses a title but survives in an ARIA
label. These are observations from the pinned Chromium AX tree.
Snapshots format the selected name directly into the response. Attribute
reads retain the decoded attribute bytes. Text field values keep tabs
and spaces.

The [pinned AX comparison](../tests/automation/agent/controls.mjs)
checks 78 records across 24 documents. A separate [action test](../tests/automation/agent/names.mjs)
checks names after filling a field and activating a checkbox.
Multiple labels for one input, a label wrapping a different control
from its target, and unsupported markup reject the projection. Passing this
check says nothing about visibility, focus or actionability.

```sh
omega build --build-dir build/tests/accessibility --profile semantics tests/omega/build.omg </dev/null
build/tests/accessibility/semantics </dev/null
omega run --profile semantics tests/omega/build.omg </dev/null
```

The projection accepts `required` on text and checkbox inputs. Use
`:required` to query the attribute and `:invalid` to find missing
values. These are independent checks. A disabled required control can
match the first selector and never the second. The DOM retains the
original `value` and `checked` attributes for attribute queries.
The [session tests](../tests/automation/session/controls.py) cover prefilled values,
deletion, a rejected newline and an accepted space.

The [HTML value sanitizer](../source/subsystems/html/forms/single_line.omg)
removes CR and LF from an input’s initial text. Snapshots and the first
edit read the same sanitized value. A value containing only line breaks
is empty for validation and placeholder matching. The [editing comparison](../tests/automation/agent/text.mjs)
also checks the original attribute after an edit. The 4,096-byte editing
limit applies after removing line breaks. Larger values remain readable.

The [single-line editor](../source/subsystems/input/edit.omg) validates UTF-8,
capacity and caret boundaries before writes. Home, End and insertion at
either end support multibyte text. Interior insertion, single-character
motion and deletion require printable ASCII in the existing value in the default build.

```sh
omega build --build-dir build/tests/edit --profile edit tests/omega/build.omg </dev/null
build/tests/edit/edit_tests </dev/null
omega run --profile edit tests/omega/build.omg </dev/null
```

## Keyboard focus order

[Traversal](../source/subsystems/input/focus_order.omg) starts at the
requested control and walks the projected input chain in document order.
Layout must validate the entire unstyled line. Disabled controls
are skipped. Read-only fields participate and remain protected from edits.
Entering a checkbox gives it keyboard focus without toggling it.

The [input tab index parser](../source/subsystems/html/navigation/tab_index.omg)
accepts leading ASCII space, an optional sign and an initial decimal digit
sequence. Missing digits or signed 32-bit overflow give the default zero.
Positive indices come first in ascending order, then zero and omitted
indices. Document order breaks ties. A negative index excludes an input
from that sequence. From an explicitly focused negative input, search in
document order for the next eligible control. Neither operation reorders
the DOM or accessibility records.

The three-field fixture `<input id=a tabindex=2><input id=b tabindex=2147483647><input id=c>`
isolates a disagreement. Tab from `a` reaches `b` everywhere. Shift+Tab
from `c` reaches `a` on pinned Chromium and `b` on native and
[pinned Firefox](../tests/reference/focus.py). Native preserves
[HTML tab order](https://html.spec.whatwg.org/multipage/interaction.html#the-tabindex-attribute)
for the largest positive index. The test records both outcomes so a
change in Chromium prompts review. Run `python3 -m tests.reference.focus -v`
with the Firefox pin for this boundary and its two neighbors.

Entering a text input selects the full live value, including on a return
visit after editing. The same 4,096-byte limit applies. An unsupported
destination leaves the previous focus and selection intact. At either
edge the native session clears focus. It has no browser UI focus cycle.

The [wire test](../tests/automation/session/traversal.py) checks 750
requests over all 125 combinations of three inputs with five possible
states each (disabled, negative, zero, one or two). It compares a
separately sorted list with the one-pass native search. The
[shared test](../tests/automation/agent/traversal.mjs) checks both
directions, the first exit at each edge, focus selectors, accessibility
records and replacement text on both backends. On the pinned Linux build,
repeated targeted key presses at an edge can eventually return from
browser UI to the document. Re-entry is outside this comparison.

## Reading the selection

The [agent query](../tools/automation/README.md#read-selection-offsets)
reports UTF-16 offsets for a writable text input. The editor retains
UTF-8 byte positions. A read validates the prefix up to each endpoint,
counts two units for each supplementary scalar and one for every
other scalar, including combining marks. This count is independent
of grapheme segmentation. An untouched input returns `{start: 0, end: 0}`
without allocating a field slot. A whole selection starts at zero.
A collapsed selection starts and ends at the caret.

The [offset converter](../source/subsystems/input/text_offset.omg)
maps in both directions. Before the field accepts a new range, both offsets
must map to scalar boundaries and each interior endpoint must pass
the editor's segmentation policy. An invalid endpoint leaves the
previous range, focus and field contents intact. Explicit ranges are
forward or collapsed.

## Extending the selection

The [field](../source/subsystems/input/text_field.omg) keeps a fixed
anchor and a moving caret. With [Shift held](../tools/automation/README.md#extend-a-selection-with-the-keyboard),
moving the caret past the anchor reverses the selection. For example,
start at offset 3 in `abcdef`. Shift+Home selects offsets 0 through 3.
Shift+End then selects offsets 3 through 6.

The [selection operations](../source/subsystems/input/selection.omg)
order endpoints only for reads, plain movement and replacement.
The earlier endpoint wins for ArrowLeft and the later one for ArrowRight.
Typing, deletion and Space consume the entire range in either direction.
Shifted arrows use the active movement provider. Shift+Home and Shift+End
need no interior boundary lookup. Native movement follows logical order.

## Replacing a byte range

The [editor](../source/subsystems/input/edit.omg) accepts a half-open
byte range in `replace_range_with`. Insertion passes the caret twice.
Whole-value replacement passes zero and the active length. Partial
replacement checks each interior endpoint against both UTF-8 alignment
and the caller's boundary provider.

The editor checks capacity after accounting for removed bytes.
A longer replacement moves the suffix from right to left. A shorter
one moves it left and clears the vacated bytes. The caret ends
immediately after the inserted text. A failed request leaves the entire
buffer, length and caret unchanged. The editor stores no selection
direction or focus state.

## Replacing the live value

The [fill action](../tools/automation/README.md#replace-a-text-field)
takes a complete value. The editor validates it before writing, clears
any vacated bytes and sets the caret to the new byte length. It needs
no grapheme provider. A rejected operation leaves the published value,
validity and focus unchanged. The Chromium driver checks actionability
and verifies the selection before sending input. Page text never
becomes executable code.

## Unicode caret boundaries

Run `python3 tools/verify.py input-unicode` with the [pinned Strings
checkout](encoding.md). This optional [adapter](../targets/input/graphemes.omg)
returns the previous and next extended grapheme boundaries for a valid
UTF-8 byte position. Offsets inside a character or cluster are unsupported.
At either end, the missing neighbor is the same endpoint.

The [probe runner](../tests/automation/graphemes.py) verifies the
[Unicode 18 test file](https://www.unicode.org/Public/18.0.0/ucd/auxiliary/GraphemeBreakTest.txt)
against the [inventory](inventory.json) before use. Native and Psi each
passed all 853 rows. These include 2,400 legal caret positions and
3,763 interior byte positions. The probe also checks the empty string
and malformed input separately on native. This measures logical
boundaries only. The default session still uses the ASCII editor.

### Editing one cluster at a time

Use `edit::press_with` and `edit::insert_with` with the
[Strings adapter](../targets/input/graphemes.omg) to move left or right,
erase a whole cluster and insert at a logical boundary. The
[caret checks](../source/subsystems/input/caret.omg) also enforce byte
bounds, direction and UTF-8 alignment before an edit. Erasure shifts
the suffix once and clears vacated bytes. The standalone `press` and
`insert` entry points keep the printable ASCII provider.

The byte caret stays at the insertion end or deletion start. If an edit
joins two adjacent clusters across that offset, subsequent interior
edits are unsupported there. Home or End can move back to a boundary.
These operations do not implement selection, bidirectional visual
navigation or input method composition.

The `input-unicode` suite includes [native and Psi tests](../targets/input/tests/editor.omg)
for combining marks, Indic conjuncts, emoji sequences and rejected
positions. Run just the editor cases with

```sh
omega build --build-dir build/targets/editor --profile editor --compare-tests targets/input/build.omg </dev/null
```

### Unicode session behavior

The [optional session](../targets/input/session.omg) binds the same
offline application, renderer and action checks to two boundary
providers at build time. Strings supplies Unicode data without receiving
any process services. The [agent API](../tools/automation/README.md#unicode-input)
selects the binary and reports its fingerprint. Omitting the option keeps
the default dependency-free editor.

Arrow keys and Delete use grapheme boundaries. Backspace has its own
[backward deletion rule](../targets/input/backspace.omg). In pinned
Chromium on Linux, pressing Backspace after a decomposed `e` and acute
accent leaves the `e`. Moving left and pressing Delete instead removes
both. We observed the same distinction for Indic conjuncts and Hangul
Jamo. The optional session deletes one scalar in those backward cases.
It groups emoji suffixes using the preceding cluster. This is a partial
implementation of the behavior tested against
[Blink](https://github.com/chromium/chromium/blob/a21ce95c24ce3964416f09ae1862f53f319eb4d0/third_party/blink/renderer/core/editing/state_machines/backspace_state_machine.cc).
Malformed emoji sequences, extra combining characters around a joiner
and variation selectors with unusual bases can differ.

Run `python3 tools/verify.py input-unicode-reference` with the pinned
[Chromium setup](verification.md) and Strings. The [action sequences](../tests/automation/unicode/actions.mjs)
compare each field value with an explicit expectation and compare
native results with Chromium. Each of ten sequences exercises twelve
actions. They cover logical editing of single-line fixtures. They do
not measure the visual caret, selection, composition or event delivery.

## Agent workflows

The [offline agent examples](../tools/automation/README.md) select a backend
explicitly. Both take viewport screenshots, return scoped control handles,
edit text, activate checkboxes and compare snapshots within the supported
subsets. Build the native executable and
run `node --test tests/automation/*.test.mjs` to test both backends.
