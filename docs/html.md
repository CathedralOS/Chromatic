# HTML input and tree construction

Run these commands from the [project root](../README.md).

## UTF-8 input

```sh
printf 'one\r\ntwo\r' | build/chromatic preprocess
python3 -m tests.html.stream -v
```

The `preprocess` command reads UTF-8 on stdin and writes normalized bytes to stdout. Each CRLF or lone CR becomes LF, including across reads. The 4096-byte buffer limits working space only. Empty input succeeds. Reported I/O failures return exit status 74. Decoding, BOM removal, character references and tokenizer-specific NUL handling belong to other stages.

The command `python3 -m tests.html.stream -v` uses Python 3.10+'s standard library, rebuilds the executable and compares five cases against expected bytes in native and Psi modes. It also runs all 363 nonempty sequences of up to five CR, LF and ordinary bytes and a 16 MiB stream through the native path.

## Tokenizer diagnostics

```sh
printf '<P>hello</p>' | build/chromatic tokens | od -tc
python3 -m tests.html.tokens -v
python3 -m tests.html.html5lib
```

Exit 64 indicates invalid arguments. Use `tokens cdata` or `tokens plaintext` to start directly in the CDATA section or PLAINTEXT state. A CDATA terminator returns to Data.

Use `tokens rcdata textarea`, `tokens rawtext style` or `tokens script script` to model text elements. Each accepts an optional last start tag of one to eight ASCII letters, covering all HTML elements that use these states. Without a last start tag, every end tag stays literal. RCDATA decodes character references. RAWTEXT and Script data preserve them. A matching end tag returns the tokenizer to Data except in double escaped Script data. The tokenizer never executes JavaScript.

The default `tokens` command starts in HTML Data state and handles text, start and end tags, ASCII case folding, attributes, self-closing tags, named and numeric character references in text and attribute values, comments, bogus comments, DOCTYPE names and identifiers, processing instructions and selected parse errors. Its binary trace consists of opcode and payload byte pairs. See [the decoder](../tests/html/html5lib.py) for tag assembly and error names. Tag names and attributes are provisional until the commit record. This trace is a diagnostic interface and may change.

The tokenizer streams values and stores folded attribute names for duplicate detection. The first value wins. The [name set](../source/subsystems/html/tokenizer/names.omg) reuses its buffers across tags and releases them when the stream ends. Exit 71 indicates a name storage failure. Discard the entire trace on any nonzero exit. Use the separate `tree` command for automatic text state changes.

The html5lib runner verifies the SHA-256 digest of each of the 13 HTML tokenizer suites in the [inventory](inventory.json) and caches them under `build/`. Each fixture runs once per initial state. The runner compares tokens and ordered parse error codes, excluding source locations, and checks the fixture, initial-state and unsupported counts per suite.

The pinned corpus contains 6,820 fixtures and 7,046 initial-state cases. All 7,042 cases with UTF-8 inputs must pass. Four inputs in `unicodeCharsProblematic.test` contain unpaired surrogates, which cannot be encoded on the diagnostic interface. The runner counts those separately without replacing them. The optional `xmlViolation.test` suite checks XML infoset coercion and remains outside the HTML tokenizer totals.

The [named reference generator](../tools/entities/README.md) produces the checked-in Omega data from a pinned WHATWG snapshot. Keep the [upstream notice](../tools/entities/NOTICE.txt) with binary distributions. Building the engine does not require Python or network access to WHATWG.

## Committed tags

```sh
printf '<a href="x&amp;y" HREF=ignored>text</a>' | build/chromatic tags | od -tc
python3 -m tests.html.tags -v
python3 -m tests.html.tags --corpus
```

The `tags` command feeds tokenizer events to an Omega tag assembler. It starts in Data and emits only completed tags, without tree construction or automatic text state changes. Each record starts with `s` for a start tag, `v` for a self-closing start tag, or `e` for an end tag. NUL-terminated UTF-8 fields follow in order, starting with the tag name and then accepted attribute name and value pairs. An empty name ends the list. End tags have no attributes.

One reusable buffer holds the current tag, including attribute values. Storage grows with the largest tag seen. Exit 71 reports an allocation failure. As with `tokens`, discard the diagnostic stream on any nonzero exit.

The corpus check compares tag records against all 6,700 representable Data-state cases. Of these, 447 cases expect 453 tags in total. The rest must emit no records. The four unpaired-surrogate cases remain unsupported.

### Duplicate attribute cost

A [compressed trie](../source/subsystems/html/tokenizer/radix.omg) indexes
terminated, folded names starting at the second attribute. An edge labels
a range of stored bytes. Each sibling starts with a distinct byte, so at
most 256 edge visits precede each advance. Including the terminator keeps
proper prefixes distinct. Lookup work scales with the bytes in the candidate.
A tag with N distinct names (N ≥ 1) needs at most 2N − 1 four-word edges.
Rejected keys release their byte range for reuse. Their values still
produce parse errors.

To compare two Linux x86-64 builds, build revision `5469817` in a separate
worktree, then pass its binary and the new binary to the [benchmark](../tests/benchmarks/attributes.py).
Omit `--mappings` to run without strace.

```sh
python3 tests/benchmarks/attributes.py --mappings build/before/build/chromatic build/chromatic
```

These local medians cover three new `tags` processes per input on a single
Xeon Platinum 8573C logical CPU with the pinned Omega compiler. Each run
checks every output byte. Separate traces count concurrent mapped bytes,
including overlapping buffers during growth. This excludes the initial
process image and stack and does not measure resident memory.

| Names | Previous ms | Indexed ms | Previous peak KiB | Indexed peak KiB |
| --- | ---: | ---: | ---: | ---: |
| 8,192 distinct short | 522.85 | 10.82 | 320 | 1,024 |
| 4,096 sharing 32 bytes | 463.74 | 12.38 | 640 | 896 |
| 8,192 sharing 32 bytes | 1,903.07 | 31.58 | 1,280 | 1,792 |
| 8,192 cycling through 20 | 5.46 | 8.95 | 8 | 12 |

The additional index costs memory and can slow duplicate-heavy inputs.
These observations cover synthetic tags only. Document resource limits still need work.

## Embedding HTML

Import [stream.omg](../source/subsystems/html/parser/stream.omg) and
[storage.omg](../source/subsystems/html/parser/storage.omg) from
`{chromatic_engine}/subsystems/html/parser/`. Grant the engine
`OsPageMemory`. The parser does no process I/O. The command line owns
diagnostics and translates a failed parse to status 71.

* Allocate fresh document storage for each parse. For a complete decoded
  UTF-8 document call `|stream|::parse(bytes, store)`. The caller supplies
  mutable bytes because the parser normalizes newlines in place.
* For streaming, start with a fresh `|stream|::State` and allocate scratch
  using `|stream|::allocate()`. Call `begin` once, `feed` for each chunk
  and `finish` once at EOF. An empty chunk has no effect. Reuse or release
  the input bytes after each call. Release scratch on success and failure.
* Stop on the first failure and discard the partial document. The caller
  owns the storage on both outcomes. On success, its DOM remains readable
  after scratch release. Call `|storage|::release` to dispose of the storage
  or `|storage|::finish` to take ownership of the DOM separately.

The [stream test](../tests/omega/html/stream.omg) runs in the stack profile
below. It parses across chunk boundaries without process streams and checks
the surviving attributes and text.

## Native document trees

After building, try a trusted UTF-8 document and run the regression checks.

```sh
printf '<title>A &amp; B</title><p>One<p>Two' | build/chromatic tree
printf '<b>one<p>two</b>' | build/chromatic tree div
printf '<lineargradient/><path/>' | build/chromatic tree 'svg path'
omega build --build-dir build/tests/stack --profile default tests/omega/build.omg </dev/null
./build/tests/stack/stack_tests </dev/null
omega run --profile default tests/omega/build.omg </dev/null
python3 -m tests.html.dom -v
python3 -m tests.html.tree_runner -v
python3 -m tests.html.trees --backend native --check-baseline
```

The stack tests exercise growth, lookup and removal of an open element while retaining its DOM descendants. They also check sibling links, insertion before an existing node, text coalescing on either side of a table and reparenting with cycle rejection. Formatting checks cover marker boundaries and the limit of three equivalent entries, including reordered attributes. The parser stores stable node indices and stack positions separately. Stack positions can change at every tag.

The DOM owns each HTML template's detached fragment in the same arena as
its host. Reciprocal indices survive buffer growth. Reparenting follows
the host link for cycle checks. Ordinary traversal skips the fragment.
Only parser diagnostics use the inclusive traversal that emits a
`content` record and then resumes at the host's next sibling.
[DOM tests](../tests/omega/dom/contents.omg) check both paths across
nested fragments, including moves into and out of a fragment.


The Omega parser consumes tokenizer events directly, inserts implied html, head and body elements, selects text states and coalesces text across reads. It runs offline with scripting disabled. In HTML, a start tag spelled `image` produces a void `img` element. The tokenizer and `tags` command retain the original tag name. The diagnostic prints a WPT-style tree with a final LF. Attributes retain input order in storage and sort by name in the dump. Discard output on any nonzero exit.

Run `python3 -m tests.html.trees --backend native` for strict conformance. Any mismatch or unrun fixture returns a nonzero status. Use `--suite ruby.dat` to select one file. The optional `--check-baseline` regression check reports every mismatch and requires the exact per-file counts, failure indices and digest of failing trees in the [inventory](inventory.json). A crash or timeout always fails this check. Review each changed tree before updating a baseline.

| Pinned WPT file | Total | Native passes | Native failures | Chromium passes | Unrun on each |
| --- | ---: | ---: | ---: | ---: | ---: |
| tests1.dat | 112 | 112 | 0 | 112 | 0 |
| adoption01.dat | 18 | 18 | 0 | 18 | 0 |
| adoption02.dat | 4 | 4 | 0 | 4 | 0 |
| tables01.dat | 19 | 19 | 0 | 19 | 0 |
| ruby.dat | 21 | 21 | 0 | 21 | 0 |
| inbody01.dat | 4 | 4 | 0 | 4 | 0 |
| blocks.dat | 48 | 48 | 0 | 48 | 0 |
| namespace-sensitivity.dat | 1 | 1 | 0 | 1 | 0 |
| plain-text-unsafe.dat | 53 | 53 | 0 | 48 | 0 |
| foreign-fragment.dat | 66 | 66 | 0 | 66 | 0 |
| svg.dat | 8 | 8 | 0 | 8 | 0 |
| math.dat | 8 | 8 | 0 | 8 | 0 |
| tests_innerHTML_1.dat | 81 | 81 | 0 | 80 | 0 |
| tests6.dat | 52 | 52 | 0 | 52 | 0 |
| doctype01.dat | 37 | 37 | 0 | 37 | 0 |
| tests9.dat | 27 | 27 | 0 | 27 | 0 |
| tests10.dat | 54 | 54 | 0 | 54 | 0 |
| template.dat | 127 | 127 | 0 | 125 | 0 |
| tests18.dat | 36 | 36 | 0 | 36 | 0 |
| noscript01.dat | 18 | 18 | 0 | 17 | 0 |
| processing-instructions.dat | 124 | 124 | 0 | 124 | 0 |
| **Total** | **918** | **918** | **0** | **909** | **0** |

Both backends run 726 whole documents and 192 fragments with scripting disabled. Pass one context argument to `tree` for the child nodes of a detached element in standards mode. The [inventory](inventory.json) lists the 35 supported contexts. For example, `printf '<td>cell' | build/chromatic tree table` inserts a row group and row around the cell. An empty fragment yields a single LF. Other context arguments are rejected. The comparison checks tree structure and content. Parse error positions and counts remain untested.

Five pinned Chromium failures involve NUL handling in `plain-text-unsafe.dat`. The sixth is an `input` tag in a detached `select` in `tests_innerHTML_1.dat`. Two more involve [form handling in detached template contexts](plan.md#template-contents). The ninth is a [repeated head tag inside noscript](plan.md#head-noscript-recovery). See the [case analysis](plan.md#nul-handling) for the independent checks and applicable HTML rules. Strict Chromium runs return nonzero while these differences persist.

This is an experimental parser for trusted fixtures. Table structure includes implied column groups, row groups and rows. The parser buffers text in table modes until the next token or EOF. Whitespace alone stays inside the table. A run containing other characters moves before the nearest table, along with any leading whitespace. Frameset documents support nested frames, raw text in noframes and replacement of an eligible implicit body. The removed subtree stays allocated until document release. The parser reconstructs active inline formatting after implied ends. Misnested HTML formatting across blocks uses the adoption agency algorithm. Elements carry an HTML, SVG or MathML namespace. The parser adjusts SVG and MathML names, switches to HTML at integration points and recognizes CDATA in foreign elements. The tree retains the DOCTYPE name and both identifiers, including the distinction between absent and empty values. The parser selects the document mode from the first eligible declaration. Indentation grows with depth.

The [pinned file format](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/html/syntax/parsing/resources/README.md)
specifies a single final LF. The pinned `processing-instructions.dat`
has one extra blank line after the final body element in case 124.
The inventory declares this exception. After checking the original
file digest the runner consumes exactly that extra LF. It preserves
blank lines in inputs and expected node data.

### Repeated document tags

Later `html` and `body` start tags can supply missing attributes on the
existing element. The first value wins, including empty values. This
also applies to a root created implicitly. Tags inside open templates
cannot modify the enclosing wrappers.

The [parser](../source/subsystems/html/parser/root_attributes.omg) seeds
a name index from each original element only when a later tag brings
attributes. A one-byte prefix separates html and body keys. The index
reuses the tokenizer's compressed trie. The DOM grows the element span
with the same relocation strategy as coalesced text. The regression
suite alternates 1,024 updates to each wrapper with character tokens.

### Scripting disabled

In the head, `noscript` accepts whitespace, comments, processing
instructions and selected metadata. Its end tag returns to the head.
Other content such as a paragraph closes the element and the parser
processes the same token again. In the body, `noscript` uses ordinary
HTML content rules. This implements the [scripting-disabled insertion
mode](https://html.spec.whatwg.org/multipage/parsing.html#parsing-main-inheadnoscript).

The tree runner requires each explicit `#script-off` directive to match
the case numbers recorded in the inventory. It rejects `#script-on`.
For example, case 5 in `tests18.dat` checks the transition to plaintext
from a head `noscript`.

### Template contents

The [template parser](../source/subsystems/html/parser/templates.omg) saves
the enclosing mode and host ID for each open HTML template and adds a
formatting marker. A nested template can select its own table mode. Fostered text
stays inside the nearest fragment when the enclosing table is outside it.
Closing the template restores the previous mode and clears formatting
through the most recent marker. If that marker belongs to an unclosed
object, earlier formatting can be reconstructed outside the template.
A detached `template` context starts in template mode with no host on the
stack. It returns only the fragment's children.

```sh
printf '<template><tr><td>one</template><p>two' | build/chromatic tree
printf '<tr><td>cell' | build/chromatic tree template
python3 -m tests.html.trees --backend native --suite template.dat
python3 -m tests.html.trees --backend chromium --suite template.dat --check-baseline
```

This covers static tree construction. Separate owner documents, cloning,
adoption across documents, declarative shadow roots and script activation
after insertion remain open.

### Sorting tree diagnostics

The [dump](../source/application/dump.omg) walks attributes once to collect
key and value offsets. It reuses one buffer across elements. A heap sort
orders N keys in O(N log N) comparisons, retaining the original DOM order.
Long common prefixes still cost bytes per comparison. The writer checks
strictly increasing keys and rejects malformed records with status 70.
Allocation failures return 71.

Use the [attribute benchmark](../tests/benchmarks/attributes.py) with
`--tree` to reverse each input and verify the complete sorted div fragment.
The following comparison uses `5b85738` as the previous build.

```sh
python3 tests/benchmarks/attributes.py --tree --mappings build/before/build/chromatic build/chromatic
```

| Names | Previous ms | Heap sort ms | Previous peak KiB | Heap sort peak KiB |
| --- | ---: | ---: | ---: | ---: |
| 8,192 distinct short | 11,275 | 97 | 1,036 | 1,272 |
| 4,096 sharing 32 bytes | 2,999 | 67 | 940 | 1,128 |
| 8,192 sharing 32 bytes | 9,439 | 221 | 1,868 | 2,248 |
| 8,192 cycling through 20 | 18 | 24 | 24 | 28 |

These three-run medians include parsing and output. They use the same
mapping method as the tag measurements above. Other builds shared the
machine, so treat timings as exploratory. The 20-key case pays extra
storage and showed no speedup.

## Foreign attributes

HTML parsing uses a [fixed adjustment table](https://html.spec.whatwg.org/multipage/parsing.html#adjust-foreign-attributes)
on SVG and MathML elements. The [DOM resolver](../source/subsystems/dom/qualified.omg)
returns the namespace and local-name offset for a stored attribute key.
It leaves the tokenizer spelling, value and source order intact. The
[diagnostic sorter](../source/application/attribute_order.omg) compares the
WPT names in UTF-16 order. Try the same input with `tags` to see the raw keys.

```sh
printf '%s' '<svg href="a" xlink:href="b" xmlns="urn:example"><foreignObject><div xlink:href="c">' | build/chromatic tree
python3 -m tests.html.dom -v -k qualified
python3 -m tests.html.blink -v -k qualified
```

The SVG element has separate `href` and `xlink href` attributes. The
unprefixed declaration prints as `xmlns xmlns`. The HTML child keeps
`xlink:href` in the null namespace. An unknown prefix, an unlisted name
such as `xml:base`, or a declaration with an unexpected value cannot
change these bindings. The resolver only describes immutable parser
output. Script-created attributes will need explicit namespace metadata.

The [DOM attribute reader](../source/subsystems/dom/attributes.omg)
shares this resolver for `get_ns`. For the SVG element above, a null
namespace with local name `href` yields `a`, while the XLink namespace
with the same local name yields `b`. For the HTML child, use a null
namespace with the entire local name `xlink:href` to get `c`. The
[agent API](../tools/automation/README.md) exposes this as `getAttributeNS`.

## Document compatibility mode

```sh
printf '%s' '<!doctype html>' | build/chromatic mode
printf '%s' '<!doctype html PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN" "example.dtd">' |
  build/chromatic mode
python3 -m tests.html.document_modes -v
```

The diagnostic prints `no-quirks`, `limited-quirks` or `quirks` followed by
a newline. The examples print the first two values respectively. An ordinary
document without a DOCTYPE uses quirks mode. A late DOCTYPE cannot change
the mode, even if an ignored end tag left the tree empty. The parser does
not fetch a DTD. Detached fragments use a standards-mode owner document.

The [initial insertion mode](https://html.spec.whatwg.org/multipage/parsing.html#the-initial-insertion-mode)
uses the name, force-quirks flag and ASCII case-insensitive comparisons of
the identifier strings. An HTML 4.01 Transitional or Frameset public
identifier with an empty or missing system identifier selects quirks mode.
A nonempty system identifier normally selects limited quirks. The six
pinned WPT support documents exercise these combinations directly as
input bytes. This check does not execute the original iframe harness.

One [focused comparison](../tests/html/blink.py) starts with NUL followed by
`<!doctype html><p>x<table>`. NUL is outside the initial whitespace set.
Chromatic and Python html5lib 1.1 enter quirks mode, so the DOCTYPE arrives
too late and the table is a child of the paragraph. Pinned Chromium drops
the NUL early enough to honor the DOCTYPE and makes the table a sibling.
This separate probe is outside the 918-case WPT tree inventory.

The in-body table rule closes an open paragraph in both standards modes.
In quirks mode the paragraph stays open. [Stylesheets and block layout](rendering.md#embedded-stylesheets)
only support no-quirks documents. Iframe
srcdoc documents and dynamic changes to the document are outside this test.
