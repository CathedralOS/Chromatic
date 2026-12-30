# Chromatic

Chromatic is a browser engine in Omega with headless automation and desktop browsing as its target workflows. The native pipeline parses trusted HTML fixtures, resolves a subset of inline and embedded CSS, lays out blocks and renders solid backgrounds to PNG. Interactive browsing remains in development.

## Linux x86-64 quick start

Use the [pinned Omega revision](docs/inventory.json) and its matching bundled library. With Omega checked out beside Chromatic, build the compiler using Rustup and the toolchain specified in Omega.

```sh
(cd ../Omega && cargo build --locked --release -p omega)
export PATH="$PWD/../Omega/target/release:$PATH"
export OMEGA_LIBRARY_ROOT="$PWD/../Omega/source/library"
omega build build.omg </dev/null
printf 'one\r\ntwo\r' | build/chromatic preprocess
python3 tests/input.py -v
```

The `preprocess` command reads UTF-8 on stdin and writes normalized bytes to stdout. Each CRLF or lone CR becomes LF, including across reads. The 4096-byte buffer limits working space only. Empty input succeeds. Reported I/O failures return exit status 74. Decoding, BOM removal, character references and tokenizer-specific NUL handling belong to other stages.

The test command uses Python 3.10+'s standard library, rebuilds the executable and compares five cases against expected bytes in native and Psi modes. It also runs all 363 nonempty sequences of up to five CR, LF and ordinary bytes and a 16 MiB stream through the native path.

See [package boundaries](docs/architecture.md), the [development plan](docs/plan.md) and [dependency and test inventory](docs/inventory.json).

## Verification on Linux

Run one profile at a time in a clean checkout.
Use the pinned compiler with its matching library, Python 3.10+ and Node 24.
The first corpus run fetches pinned test data and verifies its checksums.
The `reference` and `all` profiles also require sandboxed Chromium at the
[inventory pin](docs/inventory.json) and Pillow (tested with 13.0.0).

```sh
python3 tools/verify.py all --list
python3 tools/verify.py native
python3 tools/verify.py icu
python3 tools/verify.py reference
python3 tools/verify.py all
```

The native profile includes Psi checks and native agent tests without a
Chromium dependency. The reference profile runs comparisons and shared
automation tests. The optional `icu` profile builds separate Linux x86-64
native tests against the system ICU 76.1 library with matching data
(tested with Debian `libicu76` 76.1-4). The combined profile runs all
three. Only the separate [hosted profile](#opt-in-https-fixture-rendering)
runs the network-enabled HTTPS fixture target. The [encoding profile](docs/encoding.md)
decodes labelled HTML with the optional Strings package. The separate
[shaping profile](docs/shaping.md) exercises a Linux x86-64 native
HarfBuzz boundary with pinned DejaVu Sans. Run `python3 tools/verify.py shaping`
with the documented system libraries. Add the pinned Chromium installation
and use `python3 tools/verify.py shaping-reference` to compare text widths
and glyph counts. The [outline profile](docs/outlines.md) compares
every unhinted glyph in the pinned font with fontTools 4.61.1.
Run `python3 tools/verify.py outlines` for that optional comparison.
Run `python3 tools/verify.py latin-reference` for [document layout](docs/latin.md)
with the same verified face, or `python3 tools/verify.py latin` without Chromium.
Use `python3 tools/verify.py latin-pixels-reference` for [Latin PNG output](docs/latin.md#painting)
and the measured differences from Chromium. The `latin-pixels` profile
checks the same native images against the Python renderer offline.
The [coverage profile](docs/coverage.md) tests individual glyph masks
against polygon and quadratic references with `python3 tools/verify.py coverage`.
The pure decoders run under `native` and `all`. The catalogue checks all declared test commands, implementation paths and dependency edges
before execution. Each run creates a private directory under `build/` with
individual logs and a `report.json` updated after each command. A failed
build stops execution to avoid stale binaries. Other failures are recorded
and the runner continues. Any failed or unrun command fails the run.

Report totals count commands. Read the logs for case counts, known
reference differences and unsupported inputs. Matching a recorded
baseline can include known failures, such as the six Chromium tree cases.
The [100-command run at 8565195](docs/verification-8565195.md) covers
Ahem layout, ICU and a separate hosted HTTPS profile.
The [84-command run at 5ed1e80](docs/verification-5ed1e80.md) records
the first complete inventory run with the pure URL constructors. See also
the [57-command run at 966be24](docs/verification-966be24.md) and the
[first full inventory run](docs/verification-e05713d.md). Each report
covers only the listed revision and links to raw screenshot measurements
where available.

## Native URL components

```sh
omega build --build-dir build/tests/opaque --profile opaque tests/omega/build.omg </dev/null
build/tests/opaque/opaque_tests </dev/null
omega run --profile opaque tests/omega/build.omg </dev/null
omega build --build-dir build/tests/params --profile params tests/omega/build.omg </dev/null
build/tests/params/params_tests </dev/null
omega run --profile params tests/omega/build.omg </dev/null
omega build --build-dir build/tests/ipv6 --profile ipv6 tests/omega/build.omg </dev/null
build/tests/ipv6/ipv6_tests </dev/null
omega run --profile ipv6 tests/omega/build.omg </dev/null
omega build --build-dir build/tests/ipv4 --profile ipv4 tests/omega/build.omg </dev/null
build/tests/ipv4/ipv4_tests </dev/null
omega run --profile ipv4 tests/omega/build.omg </dev/null
omega build --build-dir build/tests/authority --profile authority tests/omega/build.omg </dev/null
build/tests/authority/authority_tests </dev/null
omega run --profile authority tests/omega/build.omg </dev/null
omega build --build-dir build/tests/components --profile component tests/omega/build.omg </dev/null
build/tests/components/component_tests </dev/null
omega run --profile component tests/omega/build.omg </dev/null
```

The [authority parser](source/subsystems/url/authority.omg) uses a caller
buffer at least as large as the UTF-8 input. It parses absolute HTTP(S), WS(S)
and FTP URLs with ASCII domains, IPv4, bracketed IPv6 and decimal ports. A numeric final label
selects the IPv4 parser, including short forms and hexadecimal or octal
numbers. The URL serializer writes four decimal octets. The parser decodes
host escapes after finding the port and path. The [IPv6 parser](source/subsystems/url/ipv6.omg)
serializes the first longest run of at least two zero pieces as `::`.
ASCII hosts include `xn--` labels. Invalid decoded UTF-8 and U+FFFD
fail parsing. A non-ASCII domain returns `NeedsIdna`. Use its decoded
host span only to request whole-domain ToASCII. Pass a successful
result separately to `absolute::mapped_domain` with the unchanged
scratch buffer. The pure constructor reports `Unsupported` without a
provider.
For non-special schemes such as `sc:`, opaque hosts retain ASCII case
and literal percent escapes. A host may be empty when neither credentials
nor a port separator is present. Only `Ready` yields usable URL components.

The [serializer](source/subsystems/url/components.omg) accepts a
preprocessed suffix after the authority or a hostless slash-led path.
Use `serialize` for special network URLs, `hierarchy` for non-special
hierarchical paths and `file` for absolute file paths. Drive-letter parsing
works on Linux too. Constructing a file URL never opens a file. The three returned offsets separate path,
query and fragment, preserving empty delimiters. Discard output on failure.

The [form serializer](source/subsystems/url/params.omg) consumes the query
without its leading `?`. It returns the byte length, including zero for
an empty result. Discard partial writes on capacity failure. All URL
components run without network authority.

The [absolute URL record](source/subsystems/url/absolute.omg) indexes
the canonical URL in an output buffer. The href may contain credentials.
Use [origin serialization](source/subsystems/url/origin.omg) with that
record and its matching buffer to serialize only
the scheme, host and optional port for network URLs. For supported non-special URLs
such as `data:text/plain,x` and `sc://Host` the serialized origin is `null`. Never use
that string as an identity or permission. For offline `blob:` URLs,
the serializer uses a second pair of scratch buffers to parse the
payload once. There is no live blob registry. Parsing credentials grants no
permission to transmit them. The diagnostic accepts length-prefixed
UTF-8 inputs. A null base selects absolute parsing. An explicit empty
base fails even with an absolute input. A supported base enables
relative resolution, including scheme-relative URLs and query or fragment
replacement. The diagnostic limits each input, base and intermediate
resolved URL to 4,096 bytes and reads batches smaller than 32 KiB.
Exceeding capacity fails the test. Unsupported rows count as unrun.

```sh
omega build --build-dir build/targets/url targets/url/build.omg </dev/null
python3 tests/url_runner.py -v
python3 tests/urls.py --backend native --check-baseline
python3 tests/urls.py --backend psi --check-baseline
```

## URL constructor comparison

Run `python3 tests/file_urls.py` after the URL build to compare 10,440
file URL inputs against Node. It exercises drive replacement, dot
segments, host inheritance and mixed separators without opening paths.

```sh
python3 tests/urls.py --backend node
python3 tests/urls.py --backend chromium --check-baseline
```

Both runs compare URL constructor results independently with the pinned
WPT data. These are reference backends. Only input and optional base
strings reach the constructor. The harness never requests the URLs.
The Node run records its Ada, Unicode and ICU versions. The Chromium run
checks the installed browser revision and uses the offline CDP session.

Omit `--check-baseline` to fail on any disagreement. Case numbers start
at one and exclude comment strings. The [plan](docs/plan.md#url-parsing)
records differences and the scope of the comparison.

### Internationalized domain names

After the URL build, run the [IDNA comparison](tests/idna.py) separately.
The constructor receives each input as a host in `https://…/x`. The
[results](docs/plan.md#internationalized-domain-names) include known
reference differences, unsupported native cases and one upstream skip.
Omit `--check-baseline` for a strict check of runnable cases.

```sh
python3 tests/idna.py --backend native --check-baseline
python3 tests/idna.py --backend psi --check-baseline
python3 tests/idna.py --backend node --check-baseline
python3 tests/idna.py --backend chromium --check-baseline
```

The separate [native ICU constructor](targets/url/international.omg)
uses the same offline fixtures and reporting. Select it explicitly on
Linux x86-64 with ICU 76.1 and Unicode 16.0. The full `icu` profile above
runs the provider checks and these commands. Without `--check-baseline`
the IDNA comparison reports ten failures and exits unsuccessfully.

```sh
omega build --build-dir build/targets/url-icu --profile url_icu targets/url/build.omg </dev/null
python3 tests/international.py -v
python3 tests/urls.py --backend icu --check-baseline
python3 tests/idna.py --backend icu --check-baseline
```

## Agent screenshot measurements

Build Chromatic first, then run the [probe](tests/measure.py) on Linux
x86-64. The paired run uses the pinned Chromium and Pillow. Native-only
runs need Node and the Python standard library.

```sh
python3 tests/measure.py --backend native --repeats 1
python3 tests/measure.py --repeats 3 >build/agent-measurements.json
```

Each trial starts a fresh Node worker and explicitly selects a backend.
Both documents contain the same 256 two-pixel stripes. One sheet has two
matching rules and the other has 64. Each element matches one rule. The
probe checks every capture against independently constructed RGB bytes.

The JSON separates browser setup, page open through first PNG and two
repeat captures on the same page. Timings include transport and encoding.
They exclude Node startup, validation and teardown. The RSS sample sums
live worker descendants after capture, excluding Node. It double-counts
shared pages and can miss short-lived allocations. A missing measurement
has a null value and reason. Use dedicated hardware for comparisons.

## Tokenizer diagnostics

```sh
printf '<P>hello</p>' | build/chromatic tokens | od -tc
python3 tests/tokens.py -v
python3 tests/html5lib.py
```

Exit 64 indicates invalid arguments. Use `tokens cdata` or `tokens plaintext` to start directly in the CDATA section or PLAINTEXT state. A CDATA terminator returns to Data.

Use `tokens rcdata textarea`, `tokens rawtext style` or `tokens script script` to model text elements. Each accepts an optional last start tag of one to eight ASCII letters, covering all HTML elements that use these states. Without a last start tag, every end tag stays literal. RCDATA decodes character references. RAWTEXT and Script data preserve them. A matching end tag returns the tokenizer to Data except in double escaped Script data. The tokenizer never executes JavaScript.

The default `tokens` command starts in HTML Data state and handles text, start and end tags, ASCII case folding, attributes, self-closing tags, named and numeric character references in text and attribute values, comments, bogus comments, DOCTYPE names and identifiers, processing instructions and selected parse errors. Its binary trace consists of opcode and payload byte pairs. See [the decoder](tests/html5lib.py) for tag assembly and error names. Tag names and attributes are provisional until the commit record. This trace is a diagnostic interface and may change.

The tokenizer streams values and stores folded attribute names for duplicate detection. The first value wins. The system page allocator grows the name buffer on demand. Its capacity is reused across tags and released when the stream ends. Exit 71 indicates a name storage failure. The exact duplicate check scans previous names and may take quadratic time on tags with many distinct names. Address this before accepting untrusted input. Discard the entire trace on any nonzero exit. Use the separate `tree` command for automatic text state changes.

The html5lib runner verifies the SHA-256 digest of each of the 13 HTML tokenizer suites in the [inventory](docs/inventory.json) and caches them under `build/`. Each fixture runs once per initial state. The runner compares tokens and ordered parse error codes, excluding source locations, and checks the fixture, initial-state and unsupported counts per suite.

The pinned corpus contains 6,820 fixtures and 7,046 initial-state cases. All 7,042 cases with UTF-8 inputs must pass. Four inputs in `unicodeCharsProblematic.test` contain unpaired surrogates, which cannot be encoded on the diagnostic interface. The runner counts those separately without replacing them. The optional `xmlViolation.test` suite checks XML infoset coercion and remains outside the HTML tokenizer totals.

The [named reference generator](tools/entities/README.md) produces the checked-in Omega data from a pinned WHATWG snapshot. Keep the [upstream notice](tools/entities/NOTICE.txt) with binary distributions. Building the engine does not require Python or network access to WHATWG.

## Committed tags

```sh
printf '<a href="x&amp;y" HREF=ignored>text</a>' | build/chromatic tags | od -tc
python3 tests/tags.py -v
python3 tests/tags.py --corpus
```

The `tags` command feeds tokenizer events to an Omega tag assembler. It starts in Data and emits only completed tags, without tree construction or automatic text state changes. Each record starts with `s` for a start tag, `v` for a self-closing start tag, or `e` for an end tag. NUL-terminated UTF-8 fields follow in order, starting with the tag name and then accepted attribute name and value pairs. An empty name ends the list. End tags have no attributes.

One reusable buffer holds the current tag, including attribute values. Storage grows with the largest tag seen. Exit 71 reports an allocation failure. As with `tokens`, discard the diagnostic stream on any nonzero exit.

The corpus check compares tag records against all 6,700 representable Data-state cases. Of these, 447 cases expect 453 tags in total. The rest must emit no records. The four unpaired-surrogate cases remain unsupported.

## Native document trees

After building, try a trusted UTF-8 document and run the regression checks.

```sh
printf '<title>A &amp; B</title><p>One<p>Two' | build/chromatic tree
printf '<b>one<p>two</b>' | build/chromatic tree div
printf '<lineargradient/><path/>' | build/chromatic tree 'svg path'
omega build --build-dir build/tests/stack --profile default tests/omega/build.omg </dev/null
./build/tests/stack/stack_tests </dev/null
omega run --profile default tests/omega/build.omg </dev/null
python3 tests/dom.py -v
python3 tests/tree_runner.py -v
python3 tests/trees.py --backend native --check-baseline
```

The stack tests exercise growth, lookup and removal of an open element while retaining its DOM descendants. They also check sibling links, insertion before an existing node, text coalescing on either side of a table and reparenting with cycle rejection. Formatting checks cover marker boundaries and the limit of three equivalent entries, including reordered attributes. The parser stores stable node indices and stack positions separately. Stack positions can change at every tag.

The Omega parser consumes tokenizer events directly, inserts implied html, head and body elements, selects text states and coalesces text across reads. It runs offline with scripting disabled. In HTML, a start tag spelled `image` produces a void `img` element. The tokenizer and `tags` command retain the original tag name. The diagnostic prints a WPT-style tree with a final LF. Attributes retain input order in storage and sort by name in the dump. Discard output on any nonzero exit.

Run `python3 tests/trees.py --backend native` for strict conformance. Any mismatch or unrun fixture returns a nonzero status. Use `--suite ruby.dat` to select one file. The optional `--check-baseline` regression check reports every mismatch and requires the exact per-file counts, failure indices and digest of failing trees in the [inventory](docs/inventory.json). A crash or timeout always fails this check. Review each changed tree before updating a baseline.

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
| **Total** | **532** | **532** | **0** | **526** | **0** |

Both backends run 344 whole documents and 188 fragments with scripting disabled. Pass one context argument to `tree` for the child nodes of a detached element in standards mode. The [inventory](docs/inventory.json) lists the 34 supported contexts. For example, `printf '<td>cell' | build/chromatic tree table` inserts a row group and row around the cell. An empty fragment yields a single LF. Other context arguments are rejected. The comparison checks tree structure and content. Parse error positions and counts remain untested.

Five pinned Chromium failures involve NUL handling in `plain-text-unsafe.dat`. The sixth is an `input` tag in a detached `select` in `tests_innerHTML_1.dat`. See the [case analysis](docs/plan.md#nul-handling) for the independent checks and applicable HTML rules. Strict Chromium runs return nonzero while these differences persist.

This is an experimental parser for trusted fixtures. Table structure includes implied column groups, row groups and rows. The parser buffers text in table modes until the next token or EOF. Whitespace alone stays inside the table. A run containing other characters moves before the nearest table, along with any leading whitespace. Frameset documents support nested frames, raw text in noframes and replacement of an eligible implicit body. The removed subtree stays allocated until document release. The parser reconstructs active inline formatting after implied ends. Misnested HTML formatting across blocks uses the adoption agency algorithm. Elements carry an HTML, SVG or MathML namespace. The parser adjusts SVG and MathML names, switches to HTML at integration points and recognizes CDATA in foreign elements. Qualified attribute namespaces and template contents remain incomplete. The tree retains the DOCTYPE name and both identifiers, including the distinction between absent and empty values. Quirks mode selection remains open. Sorting attributes for the dump takes quadratic time on wide tags and indentation grows with depth.

## CSS color values

The first CSS module parses single values independently of the DOM. It accepts
the 148 named colors, 3, 4, 6 and 8 digit hex colors, `transparent`,
`currentColor`, `inherit`, `initial` and `unset`. Keywords use ASCII case
folding. Comments and whitespace can surround a token.

Comma-separated `rgb()` and `rgba()` accept three decimal numbers or three
percentages, plus optional alpha as a number or percentage. The parser
clamps each channel, then rounds to the nearest byte with ties upward.
Modern space-separated syntax, exponents, escapes, system colors and other
functions remain open.

```sh
omega build --build-dir build/tests/rgb --profile rgb tests/omega/build.omg </dev/null
build/tests/rgb/rgb_tests </dev/null
omega run --profile rgb tests/omega/build.omg </dev/null
```

The separate color and declaration suite uses the following commands.

```sh
omega build --build-dir build/tests/colors --profile color tests/omega/build.omg </dev/null
python3 tests/colors.py
```

The [runner](tests/colors.py) reads 685 data rows from five pinned CSS Color
WPT files without executing their scripts. It checks validity and sRGB bytes
on native and Psi. The computed-value examples use the same red parent color
as the fixtures. Each executable also runs 37 local color checks, 40 declaration
checks and 17 sizing checks.
The declaration tests exercise inline `color` and `background-color` values,
source order, `!important`, inheritance and recovery after invalid syntax.
A flag reports rejected declarations. Recovery stops beyond 64 nested blocks.
### Inline dimensions

Computed rows retain `width` and `height` as `auto` or a nonnegative length
in units of 1/64 CSS pixel. Supported inputs include decimal `px`, unitless
zero, `inherit`, `initial` and `unset`. Nonzero negative sizes, percentages,
exponents and other units are rejected. Values above 33,554,428px saturate.
The `style` command still prints only colors and declaration status.

### Compound selectors

The [selector matcher](source/subsystems/css/selectors.omg) takes a lowercase
HTML element name and accepted DOM attributes. It checks every member of a
comma-separated list, including nonmatching members. Each compound can
combine a type or `*` with class and ID selectors. HTML type names ignore
ASCII case. IDs and class tokens use exact case. Unescaped ASCII identifiers
and comments between complete tokens are supported. Combinators, namespaces,
escapes and pseudo-classes remain open.

```sh
omega build --build-dir build/tests/selectors --profile selector tests/omega/build.omg </dev/null
build/tests/selectors/selector_tests </dev/null
omega run --profile selector tests/omega/build.omg </dev/null
```

### Embedded stylesheets

```sh
printf '<!doctype html><style>.sky{height:40px;background-color:teal}</style><div class=sky>' | build/chromatic png >build/sky.png
python3 tests/sheets.py -v
python3 tests/sheet_blink.py -v
```

Use trusted, modern HTML documents with attribute-free `<style>` elements
and up to 1,024 flat rules in total. The supported properties are `color`,
`background-color`, single-color `background`, `width`, `height` and
`display` with `none` or `block`. Each property is selected by
importance, inline priority, selector specificity and document order.
Later sheets can style earlier elements. Unsupported selectors, at-rules,
nesting, unsupported declarations in a sheet and mixing rules with foreign
elements give exit 65 before `style`, `boxes` or `png` writes any output.

### Document colors

```sh
printf '<div style="color:teal"><p style="background-color:currentColor">Hi' | build/chromatic style
python3 tests/styles.py -v
python3 tests/style_blink.py -v
```

The `style` diagnostic parses a trusted document in Omega and emits one row
per attached element in document order. Each row contains foreground and
background in `#rrggbbaa` form, an inline declaration status and the local
element name. A row marked `partial` had at least one invalid or unsupported
declaration. An `ok` row can have no inline style. The status covers only
that element's style attribute.

The initial foreground is black and the initial background is transparent.
The diagnostic ignores external sheets, user agent rules and
presentation attributes. CSSOM serialization remains pending.
The Blink comparisons use a separate script-disabled Chromium process under
a light color scheme. They check computed values on selected fixtures,
including reparented nodes and 256 alpha levels.

## Native block geometry

```sh
printf '<!doctype html><div style="width:50.5px;height:20px"></div>' | build/chromatic boxes
python3 tests/boxes.py -v
python3 tests/box_blink.py -v
```

Each line gives `x y width height name` in document order. All four numbers
are integers in 1/64 CSS pixel units. Compare with Chromium at 800×600,
device scale one, without scrollbars. The body has an 8px default margin.
Children can overflow fixed heights. The diagnostic handles `html`, `body`,
`div`, `main`, `section`, `header`, `footer`, `nav`, `article` and `aside`.

A `display:none` element generates no boxes for itself or its descendants.
A hidden `html` produces zero rows and a white page. A hidden `body` cannot
supply the canvas background. Explicit `display:block` is supported on the
listed block elements.

Use trusted fixtures with a modern HTML doctype. Missing or non-HTML
doctypes, visible text, unsupported inline declarations, unsupported links,
`hidden` and `dir` on rendered blocks give exit 65. Legacy doctype IDs,
other browser defaults, presentational attributes and quirks mode are
outside the comparison scope.

## Controlled text layout and paint

The CSS fixture shorthand recognizes `font:20px/20px Ahem` and
`font:20px/20px DejaVuSans` as separate faces. The second name is a
single controlled family identifier. Neither enables automatic font loading.
The style computation follows importance, specificity and declaration
order. A child specifying its own face overrides an inherited one.
Ordinary and Ahem rendering reject visible blocks selecting DejaVuSans.

For static font tests, select `boxes-ahem` or `png-ahem` and specify
`font:20px/20px Ahem` in the document. The computed face inherits. These
modes use metrics and rectangles verified against WPT Ahem 1.50. They
load no system or page fonts. This fixture path is separate from ordinary
screenshots, agent sessions and hosted navigation.

```sh
printf '<!doctype html><div style="width:99px;font:20px/20px Ahem;color:navy">AB CD' | build/chromatic boxes-ahem
printf '<!doctype html><div style="width:99px;font:20px/20px Ahem;color:navy">AB CD' | build/chromatic png-ahem >build/words.png
python3 tests/ahem_font.py
python3 tests/text.py -v
python3 tests/ahem.py --backend native
python3 tests/ahem.py --backend chromium
```

Visible text must be left-to-right leaf content with opaque color and
an integral line origin. Use ASCII letters, digits, ampersands and
collapsible spaces, tabs or line breaks. The document can contain at
most 4,096 ink glyphs. A word can overflow its containing block.
The [comparison](docs/plan.md#native-rendering) uses an 800×600 content
viewport with scrollbars hidden. Use `--platform-scrollbars` with the
Chromium command to reproduce two known differences.

## Native screenshots

```sh
printf '<!doctype html><body style="background-color:navy"><div style="height:40px;background-color:gold">' | build/chromatic png >build/example.png
python3 tests/paint.py -v
python3 tests/paint_blink.py -v
```

The `png` command takes the same trusted inputs as `boxes` and writes
one 800×600 opaque RGB8 image on stdout. It paints inline and embedded
`background-color` in normal flow, clips at the viewport and propagates
the root or body background over white. It runs offline without Chromium.
Discard output on any nonzero exit. Ordinary screenshots do not support
visible text, scrollbars, image loading or script execution yet.

The first test runs the native executable with an empty PATH and a fresh
working directory. The separate differential suite needs pinned Chromium,
Node 24 and Pillow (tested with 13.0.0). It compares all RGB pixels in 29
documents at scale one, including five sweeps of all 256 alpha values.

To test the rasterizer directly with both native and Psi, run the following
from the repository root. The 3×2 fixture exercises overlapping translucent
fills, clipping and paint order independent of node IDs. Separate checks
reject invalid dimensions, inconsistent buffers and malformed traversal links.

```sh
omega build --build-dir build/tests/raster --profile raster tests/omega/build.omg </dev/null
build/tests/raster/raster_tests </dev/null
omega run --profile raster tests/omega/build.omg </dev/null
```

## WPT rendering pairs

```sh
python3 tests/reftests.py -v
python3 tests/reftests.py --compare-chromium -v
```

The first command renders the pinned HTML files unchanged with the native
binary. The second also requires an exact RGB match with Chromium for **each
file**, including references. Only the test-to-reference check applies WPT
fuzzy metadata. The runner accepts one relative `rel=match` reference
and optional reference-specific numerical ranges. It checks the observed
maximum channel difference and count of differing pixels against the
inventory. Three infrastructure pairs test the comparison rules themselves. One CSS
Color pair tests clamping in a translucent legacy RGB background. Three
CSS Backgrounds pairs check canvas propagation under `display:none`.

Layout ignores links whose `rel` is exactly `match`, `mismatch`, `author` or
`help`. The engine never fetches an `href`. The test runner downloads only
inventory entries and checks their SHA-256 digests.

## PNG encoder

```sh
omega build --build-dir build/tests/png --profile png tests/omega/build.omg </dev/null
python3 tests/encoder.py -v
```

The [encoder](source/subsystems/graphics/png.omg) takes tightly packed,
top-down RGB8 data. Each dimension must be between 1 and 4096. Call
`required` for the exact output size. Invalid dimensions return zero.
The encoder uses uncompressed DEFLATE blocks and takes 1,443,663 bytes
for 800×600. The test harness validates the PNG chunks and scanlines
with Python's standard library and compares native and Psi bytes.

## Headless reference

Run the [Chromium adapter](tools/reference/README.md) explicitly on a trusted static fixture. This Node 24 tool is separate from the native engine. The comparison suite requires the exact Chromium version and CDP revision recorded in the inventory.

```sh
printf '<title>Example</title><button>Next</button>' | node tools/reference/chromium.mjs
node --test tools/reference/*.test.mjs tests/reference.mjs
python3 tests/blink.py -v
python3 tests/trees.py --backend chromium --check-baseline
```

The differential test compares plain text in an explicit HTML body with the same text passed through the Omega preprocessor. The markup checks compare ordered attributes, DOCTYPE fields, processing instructions and 1,029 comment tokens against Blink DOM data in static fixtures. A browser upgrade fails the pin check until the reference is reviewed.

Processing instructions such as `<?pi>` emit a target and data. Invalid and reserved targets become comments. A known difference between stages is visible with `<?a x\0y>`, where `\0` denotes a NUL byte. The [HTML processing instruction data state](https://html.spec.whatwg.org/multipage/parsing.html#processing-instruction-data-state) appends that byte to the token. Pinned Blink exposes U+FFFD in its DOM. The comparison checks both stages, including the same replacement at the native DOM boundary.

## Native control semantics

The [control projection](source/subsystems/accessibility/semantics.omg)
walks a parsed tree in document order. It retains DOM IDs and spans into
the document for flat `aria-label` names and literal values. The initial
subset is limited to text and checkbox inputs with simple wrappers.
Unsupported markup, other name sources and labels requiring ASCII
whitespace normalization reject the projection. Passing this check says
nothing about visibility, focus or actionability.

```sh
omega build --build-dir build/tests/accessibility --profile semantics tests/omega/build.omg </dev/null
build/tests/accessibility/semantics </dev/null
omega run --profile semantics tests/omega/build.omg </dev/null
```

The [single-line editor](source/subsystems/input/edit.omg) validates UTF-8,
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

The [offline agent examples](tools/automation/README.md) select a backend
explicitly. Both take viewport screenshots, return scoped control handles,
edit text, activate checkboxes and compare snapshots within the supported
subsets. Build the native executable and
run `node --test tools/automation/*.test.mjs` to test both backends.

## Opt-in HTTPS fixture rendering

The separate [hosted target](targets/hosted/build.omg) exercises real HTTPS navigation
for **trusted test fixtures** on Linux x86-64. The default application still
has no network dependency. This target gives native libraries process
privileges, including filesystem and network access. Only use trusted local
libraries, resolver configuration, URLs and peers. These tests do not
establish safety for arbitrary web content.

Check out [Network](https://github.com/CathedralOS/Network/commit/c43552368b46f3154a64c63c4f693c993e9a3f3e)
and [Cryptography](https://github.com/CathedralOS/Cryptography/commit/29a81b9b08873f3cffd2b248bd214ca0c8f909b9159553acaca92db656656f07)
beside Chromatic. Install libsoup 3.6, glib-networking, libidn2, libpsl, libbrotli1
and OpenSSL 3. The hosted tests also require Python h2 4.2 (Debian
`python3-h2`) for an independent HTTP/2 peer.
Run `python3 tools/verify.py hosted` for the recorded profile. It checks
that both siblings are clean Git checkouts at the exact revisions before
building and running the following commands. This check detects revision
drift. Use trusted worktrees and trusted system libraries.

```sh
omega build build.omg </dev/null
omega build --build-dir build/targets/hosted targets/hosted/build.omg </dev/null
python3 tests/hosted.py -v
```

The suite needs Node 24 for the [named-fixture agent test](tools/automation/README.md#trusted-https-fixtures).
It creates an ephemeral certificate and loopback HTTPS server. It
checks the actual requested paths, including fragment removal and relative
redirects, and compares the final PNG byte for byte against offline output.
It also checks refusal without a PNG for an unrelated trust anchor,
failed HTTP status, wrong content type or digest, malformed UTF-8 and a
response one byte above the decoded body limit.

For a known fixture, supply the canonical permitted HTTPS origin without
a trailing slash, initial URL, absolute PEM trust bundle path and lowercase
SHA-256 of the expected decoded document. Obtain that digest independently
from the trusted fixture before navigation.

```sh
timeout 45 build/targets/hosted/chromatic_hosted "$ORIGIN" "$URL" "$CA_FILE" "$SHA256" >page.png
```

For an offline consumer, append `document` as the final argument to
obtain the verified HTML before newline normalization. The binary
response consists of the following fields, in order.

| Bytes | Field |
| --- | --- |
| 4 | ASCII `CHD1` |
| 1 | Number of redirects, 0 through 5 |
| 4 | Final request URL byte length, unsigned big-endian, 1 through 8,192 |
| variable | Canonical final request URL, without fragment |
| 1 | Reserved zero |
| 4 | Body byte length, unsigned big-endian, at most 262,144 |
| variable | Exact pinned body bytes |

Require a successful process exit and one complete frame with no
trailing bytes. Discard the entire output on failure. Request URLs
can contain sensitive query data. Protect the arguments and output.
The response carries no network authority. Passing the bytes to the
offline session creates a fresh static document with no live origin or
subresource loading.

Only same-origin HTTPS is permitted, with at most five redirects and no
userinfo. A successful document must be UTF-8, exactly text/html, status
200, at most 256 KiB after decoding and match the supplied digest. The pin
protects the renderer input. It does not restrict IP ranges or replace
certificate verification. The host provider has a five-second socket
timeout. Supervise total time externally. The default PNG and document
modes have no cookie jar, subresource fetching or script execution.

### Linked stylesheet fixture

Use this separate PNG mode for a trusted page that links one to eight stylesheets.
Supply the document SHA-256 digest followed by the mode and one SHA-256
digest per stylesheet, in DOM order. Each digest covers the decoded UTF-8
bytes of one resource. Repeat a digest for repeated links.

```sh
timeout 75 build/targets/hosted/chromatic_hosted "$ORIGIN" "$URL" "$CA_FILE" "$SHA256" stylesheet "$CSS_SHA256" "$SECOND_CSS_SHA256" >styled.png
```

This mode uses Network's strict URL and IDNA handling and one fresh private
navigation session per invocation. The grant covers the entire origin.
Each resource is limited to 64 KiB and five same-origin HTTPS redirects.
Cookies can flow between permitted requests, including redirects. Session
state is discarded at process exit. Use only a dedicated fixture origin.

The document pin must match before parsing and link discovery. Use
`<!doctype html>` and attached `<link rel="stylesheet" href="…">` elements.
An optional `integrity` attribute may accompany these two attributes in
any order. Before sending any stylesheet request, check all metadata,
check the link count against the digest count and
resolve every href against the final document URL. Reject any forbidden
origin at this stage. The `stylesheet` mode loads sheets serially. Each must have status 200,
exactly text/css and its own matching digest. A failed check stops further
requests. Each verified sheet joins the cascade at its link's position.
CSS bytes never pass through the HTML tokenizer. A caller should bound the
whole run as shown above, including all redirects.

Use `parallel` in place of `stylesheet` to authorize concurrent GETs to the
same origin. All initial requests can reach the peer before any stylesheet
pin is checked. Choose this only when the resources are independent and
you permit that disclosure. Requests share one cookie snapshot. Apply
response cookie changes in document order. Follow allowed redirects
individually after the batch, checking the grant again at each hop.
These requests bypass the resource cache. A failed check produces no PNG.
The profile allows up to 128 KiB encoded and 64 KiB decoded per sheet.
The initial group and each redirected fetch have a ten-second deadline.
Set an external deadline for the entire render.

With HTTP/2 the provider can multiplex the initial requests. The hosted
test waits for both stylesheet requests on one connection before sending
gzip responses in reverse order. It checks pixels against inline CSS and
checks that a failed caller pin withholds the entire image. HTTP/1.1
connections are also allowed.

For a link with `integrity="sha384-…"`, supply the standard padded
base64 digest of the decoded stylesheet. Generate it locally with
`openssl dgst -sha384 -binary style.css | openssl base64 -A`. This strict
profile accepts one to eight ASCII whitespace-separated sha256, sha384
or sha512 tokens in up to 1024 bytes. Reject unknown algorithms, malformed
base64, missing padding and options before contacting any stylesheet
endpoint. One digest at the strongest listed algorithm must match. A
weaker match cannot override it. The caller's SHA-256 pin is always
checked independently. The profile supports same-origin responses only.

The fixture rejects base elements, other links, media conditions, foreign
elements and nested imports. These restrictions leave the offline renderer
and the named-fixture document format unchanged.

Exit 64 indicates usage, 77 indicates an origin or URL refusal, 69 indicates
fetch failure (including certificate validation and response limits), and
65 indicates a rejected response, redirect or document. Renderer errors
propagate to the caller.
