# Chromium fixture capture

Run from the repository root on Linux with Node 24 and sandboxed `chromium` on PATH.

```sh
printf '<title>Example</title><button>Next</button>' |
  node tools/reference/chromium.mjs --screenshot /tmp/viewport.png
node --test tests/reference/chromium.test.mjs tests/reference/session.test.mjs tests/reference/trees.test.mjs
```

This reference adapter accepts one trusted, static UTF-8 HTML fixture on stdin.
Each invocation launches a fresh profile, communicates over a private CDP pipe,
and sets the content of an offline blank page with scripts and resource loads
disabled. It never attaches to an existing browser. Use the optional screenshot
flag for a PNG of the 800 × 600 CSS pixel viewport at scale 1.

Stdout contains one JSON object with the browser version and revision, document
title, body text content, document type, comments and processing instructions in
separate lists, and a flat list of non-ignored accessibility roles and names.
The `elements` list follows DOM tree order and includes implied elements. Each
entry contains the local `name` and ordered `attributes` pairs of the form
`[name, value]`. Body text includes hidden descendants and can differ from visible text.
This captures Chromium behavior after parsing, without testing transport, HTML
encoding sniffing, external resources or asynchronous page readiness. Record
the reported revision with each comparison. Font availability can affect pixels.


The internal [session module](session.mjs) shares one browser process across a
bounded callback. Each call to `createPage(html)` puts a trusted fixture in a new
incognito context. The caller can dispose a context early with `await close()`.
Remaining contexts and temporary files are cleaned up on return, error or timeout.
The default deadline is 15 seconds and the maximum is 60 seconds. The callback
runs trusted test code with direct CDP access. Keep the protocol connection
private and never forward page content as commands.

## WPT document trees

Run `python3 -m tests.html.trees --backend chromium --check-baseline` to compare
ten pinned WPT files with Blink. Use `--suite tests1.dat` to select a file.
The runner fetches each file once, verifies its digest on each run and checks
the browser revision and version against the [inventory](../../docs/inventory.json).

The [tree adapter](trees.mjs) reads a JSON array. Supply a trusted HTML string for a
document or `{"context":"div","html":"<b>x"}` for a fragment. It sets
`innerHTML` on a detached element in a fresh standards-mode document. The
`fragment_contexts` inventory lists the supported HTML, SVG and MathML contexts. CDP passes
the markup as an argument to a fixed function.
Each fixture gets an isolated page with scripts disabled. It returns DOM
dumps in input order using the WPT tree construction format, including
implied elements, UTF-16 attribute sorting and literal newlines in text.
The comparison covers documents and detached fragments with scripting disabled.
Parse error counts and script-enabled cases remain outside this comparison.
Strict mode without `--check-baseline` exits nonzero on any unrun case or mismatch.

## Computed colors and document queries

The [style adapter](styles.mjs) reads a nonempty JSON array of trusted
HTML strings. It requests a light color scheme and captures foreground and
background colors from `getComputedStyle` on each attached element in
document order. Each result is a triple of local name, foreground and
background. Colors use straight sRGB bytes in `#rrggbbaa` form. Unsupported
serializations fail the batch. Run `python3 -m tests.css.style_blink -v` to
compare the native `style` diagnostic to the pinned browser.

With `--queries` the adapter reads an array of objects with an HTML string
in `html` and a nonempty string array in `selectors`. It passes the selectors
as CDP data and records each `querySelectorAll` result as zero-based positions
among all document elements. Empty match lists are preserved.
Run `python3 -m tests.css.query_blink -v` for the local query comparisons.

The [block adapter](boxes.mjs) takes the same JSON input and reads
`getBoundingClientRect()` in document order, excluding subtrees with
`display:none`. It fails on bounds outside the 1/64 CSS pixel grid.
Run `python3 -m tests.rendering.box_blink -v` to compare against native layout.

The [pixel adapter](pixels.mjs) accepts the same batch input and returns
base64 PNGs for the viewport at device scale one. It uses a fresh offline
context per fixture. Run `python3 -m tests.rendering.paint_blink -v` with Pillow
13.0.0 to compare every decoded RGB sample with the Omega output.

## Script syntax

The [Script adapter](scripts.mjs) reads a JSON array of up to 10,000
trusted source strings and at most 32 MiB of serialized input. It uses
`Runtime.compileScript` with persistence disabled on an empty offline
page. No expression is evaluated. CDP exception handles are released
after reading the error class. Output preserves input order and records
the Chromium version and revision. A null entry means compilation
succeeded. Exclude modules before using this adapter. See the
[Test262 runner](../../docs/verification.md#test262-script-parsing).
