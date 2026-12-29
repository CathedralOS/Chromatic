# Chromium fixture capture

Run from the repository root on Linux with Node 24 and sandboxed `chromium` on PATH.

```sh
printf '<title>Example</title><button>Next</button>' |
  node tools/reference/chromium.mjs --screenshot /tmp/viewport.png
node --test tools/reference/chromium.test.mjs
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
