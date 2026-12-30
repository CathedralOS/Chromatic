# Control projection and editing

Run these commands from the [project root](../README.md).

## Native control semantics

The [control projection](../source/subsystems/accessibility/semantics.omg)
walks a parsed tree in document order. It retains DOM IDs and spans into
the document for flat `aria-label` names and literal values. The session
owns the [input state table](../source/subsystems/dom/input_state.omg).
A successful projection initializes its rows. Input updates checkedness
there without modifying the parsed attributes. Layout and snapshots
read the same rows. The initial subset is limited to text and checkbox
inputs with simple wrappers.
Unsupported markup, other name sources and labels requiring ASCII
whitespace normalization reject the projection. Passing this check says
nothing about visibility, focus or actionability.

```sh
omega build --build-dir build/tests/accessibility --profile semantics tests/omega/build.omg </dev/null
build/tests/accessibility/semantics </dev/null
omega run --profile semantics tests/omega/build.omg </dev/null
```

The [single-line editor](../source/subsystems/input/edit.omg) validates UTF-8,
capacity and caret boundaries before writes. Home, End and insertion at
either end support multibyte text. Interior insertion, single-character
motion and deletion require printable ASCII in the existing value until
grapheme segmentation is available.

```sh
omega build --build-dir build/tests/edit --profile edit tests/omega/build.omg </dev/null
build/tests/edit/edit_tests </dev/null
omega run --profile edit tests/omega/build.omg </dev/null
```

## Agent workflows

The [offline agent examples](../tools/automation/README.md) select a backend
explicitly. Both take viewport screenshots, return scoped control handles,
edit text, activate checkboxes and compare snapshots within the supported
subsets. Build the native executable and
run `node --test tests/automation/*.test.mjs` to test both backends.
