# Control projection and editing

Run these commands from the [project root](../README.md).

## Native control semantics

The [control projection](../source/subsystems/accessibility/semantics.omg)
walks a parsed tree in document order. It retains DOM IDs and spans into
the document for flat `aria-label` names and literal values. The session
owns the [input state table](../source/subsystems/dom/input_state.omg).
A successful projection initializes its rows. Checkbox activation updates
checkedness in place. The editor owns the text and publishes whether the
last successful edit left an empty or nonempty value. A rejected edit
leaves that state intact. Layout and snapshots read the same rows. The initial subset is limited to text and checkbox
inputs with simple wrappers.
Unsupported markup, other name sources and labels requiring ASCII
whitespace normalization reject the projection. Passing this check says
nothing about visibility, focus or actionability.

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
The [session tests](../tests/session.py) cover prefilled values,
deletion, a rejected newline and an accepted space.

The [single-line editor](../source/subsystems/input/edit.omg) validates UTF-8,
capacity and caret boundaries before writes. Home, End and insertion at
either end support multibyte text. Interior insertion, single-character
motion and deletion require printable ASCII in the existing value in the default build.

```sh
omega build --build-dir build/tests/edit --profile edit tests/omega/build.omg </dev/null
build/tests/edit/edit_tests </dev/null
omega run --profile edit tests/omega/build.omg </dev/null
```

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

## Agent workflows

The [offline agent examples](../tools/automation/README.md) select a backend
explicitly. Both take viewport screenshots, return scoped control handles,
edit text, activate checkboxes and compare snapshots within the supported
subsets. Build the native executable and
run `node --test tests/automation/*.test.mjs` to test both backends.
