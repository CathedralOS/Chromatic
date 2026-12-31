# Chromatic development plan

## First vertical slices

1. Normalize decoded HTML newlines across arbitrary reads in Omega. Keep the transformation free of I/O authority. Compare native and Psi output with independent fixtures.
2. Run a separate headless Chromium reference process for local HTML. Record the binary revision, document text, accessibility information and screenshot. Compare the same text fixture across both paths.
3. Implement tokenizer states and tree construction against a pinned HTML corpus. Preserve state across chunks, test recovery at EOF and distinguish unsupported input from successful parsing. Produce a document tree with stable node identity and observable text.
4. Compute style, layout and paint for a documented subset. Produce PNGs in a clean environment without Chromium. Compare geometry before comparing pixels under controlled fonts, viewport and device scale.
5. Add interactive contexts, navigation, networking, storage, script and WebAssembly, accessibility, media, graphics, compositing and platform integration. Maintain a replacement plan for temporary engine bridges. Keep audited security libraries behind narrow interfaces.

In parallel, build agent workflows around explicit backend selection. Exercise navigation, scoped handles, semantic snapshots and deltas, actionability, keyboard and pointer input, screenshots and network events. Replay pinned Playwright/CDP and WebDriver BiDi workflows. Invalidate stale handles on navigation and test context and origin boundaries. Keep untrusted page content separate from privileged commands.

## Next parser steps

The diagnostic command accepts Data, CDATA section, PLAINTEXT, RCDATA, RAWTEXT and Script data initial states.
The [inventory](inventory.json) counts each fixture once per specified initial state.

The native tag assembler now supplies complete tag names and ordered attributes.
It ignores text and discards incomplete tags. The `tags` diagnostic tests this
contract separately from the provisional `tokens` trace.

The `tree` command feeds tags and character data directly into an Omega document
store. Node indices are internal to one document. Text states, decoded references
and failed end tag prefixes are covered in [DOM tests](../tests/html/dom.py).
The [tree runner](../tests/html/trees.py) compares native and pinned Chromium results
separately against WPT. Review each changed mismatch before updating the inventory.

The parser now uses a form element pointer and removes an open form without
closing unrelated descendants. Form ownership of controls remains open.

Table foster parenting uses a pending text buffer and insertion before an
existing sibling. The DOM has bidirectional sibling links.

Active formatting reconstruction now covers nested select closure in
`tests1.dat` cases 30 and 100. Reconstructed elements share immutable name
and attribute bytes with the originals and have fresh node identities.

The HTML adoption agency implementation moves existing nodes, rejects cycles,
wraps block children and updates both parser lists. All 112 documents in
`tests1.dat` pass.

Namespace-aware insertion and scope checks resolve the remaining SVG
cases. The [fragment configuration](../source/subsystems/html/parser/fragment.omg)
selects the tokenizer and initial insertion mode. Only the synthetic html
root goes on the open stack. A detached table, row group or row guides
insertion without becoming a target for end tags. The html context
admits implied head and body elements. Frameset contexts keep the root
when closing a nested frameset. A detached select ignores input tokens.
Foreign fragments use the detached context as the adjusted current node when
only the synthetic root is on the stack.

### NUL handling

Native passes all 918 selected WPT cases with scripts disabled. Pinned
Chromium passes 909. Five failures are in `plain-text-unsafe.dat`.
The [runner](../tests/html/trees.py) checks both the indices and the digest of
the failing trees. The [Blink tests](../tests/html/blink.py) also check minimized
CDATA and RCDATA examples.

| Case | HTML rule and native result | Pinned Chromium | Python html5lib 1.1 |
| --- | --- | --- | --- |
| 24 | In [foreign content](https://html.spec.whatwg.org/multipage/parsing.html#parsing-main-inforeign), NUL leaves frameset eligibility unchanged. The following U+FFFD reference blocks replacement. | Replaces the body with a frameset | Keeps the body |
| 25 | [Tag open](https://html.spec.whatwg.org/multipage/parsing.html#tag-open-state) emits a literal less-than sign and reconsumes NUL in Data. In-body processing ignores NUL. | Inserts U+FFFD | Ignores NUL |
| 26 | The [dispatcher](https://html.spec.whatwg.org/multipage/parsing.html#tree-construction) sends CDATA character tokens at the SVG foreignObject integration point to HTML rules. In-body processing ignores NUL. | Inserts U+FFFD | Inserts U+FFFD |
| 47, 48 | [RCDATA](https://html.spec.whatwg.org/multipage/parsing.html#rcdata-state) emits U+FFFD for NUL in detached textarea and title contexts. | Ignores NUL | Inserts U+FFFD |

For the independent check use `html5lib.parse(source)` for whole documents
and `html5lib.parseFragment(source, container=context)` for the fragments.
The Python implementation is an optional cross-check outside the native build.

### Input inside a detached select

In `tests_innerHTML_1.dat` case 76, the fragment is `<input><option>`.
The [in-body rule for input](https://html.spec.whatwg.org/multipage/parsing.html#parsing-main-inbody)
ignores the start tag when the fragment context is a select element.
Chromatic and WPT have one option. Pinned Chromium includes the input.
The [regression test](../tests/html/blink.py) also checks the token under a
div inside the same context. In a full document the input rule can pop
an open select and insert the input outside it.

### Template contents

[Native template parsing](html.md#template-contents) passes all 127 cases
in `template.dat`, including four detached fragments. Pinned Chromium
passes 125. The HTML [definition of parsing template contents](https://html.spec.whatwg.org/multipage/parsing.html#parsing-template-contents)
includes a detached template context. Under the [in body rules](https://html.spec.whatwg.org/multipage/parsing.html#parsing-main-inbody)
form start tags in that context leave the document form pointer alone.
A form end tag pops through the scoped form.

| WPT case | Minimized fragment | Native and WPT | Pinned Chromium and parse5 8.0.0 |
| --- | --- | --- | --- |
| 120 | `<form><form>` | Nested forms | One form |
| 124 | `<form><div></form>x` | Text follows the form | Text stays in the div |

The [Blink regressions](../tests/html/blink.py) check each output separately.
The independent check used parse5 8.0.0 with
`defaultTreeAdapter.createElement('template', html.NS.HTML, [])` as the
first argument to `parseFragment`, the fragment as the second and
`{scriptingEnabled: false}` as the third. This is an optional diagnostic.

### Head noscript recovery

[In head noscript](https://html.spec.whatwg.org/multipage/parsing.html#parsing-main-inheadnoscript),
a second `head` start tag is ignored. In `noscript01.dat` case 13 the
following comment therefore belongs under `noscript`. Pinned Chromium
places it directly under `head`. The [Blink regression](../tests/html/blink.py)
checks both results for `<noscript><head><!--x-->`. With
`{scriptingEnabled: false}`, parse5 8.0.0 agrees with WPT and Chromatic.
An `html` start tag takes a different path in case 2. It adds missing
attributes to the root without closing `noscript`.

### Next work

The parser now selects [document mode](html.md#document-compatibility-mode)
once for style and layout. The DOM resolves [foreign attributes](html.md#foreign-attributes)
on demand for parsed elements. The next independent steps are

1. Keep template owners and cloning explicit when introducing multiple
   documents. Check adoption across document boundaries.
2. Apply the mode-aware selector matcher to embedded styles after checking
   quirks-specific declaration parsing and layout against Chromium.
3. Preserve explicit namespace, prefix and local name on future DOM
   attribute mutations. The parser's spelling rules apply only to static
   HTML parsing.
4. Before exposing DOM node handles, verify that a discarded document's
   handles cannot address a new tree.

The tokenizer [indexes attribute names](html.md#duplicate-attribute-cost).
[Tree diagnostics](html.md#sorting-tree-diagnostics) sort temporary offsets.
Before exposing this path to untrusted pages, bound document and tag storage,
measure duplicate-heavy inputs on real pages and bound diagnostic output
for deeply nested trees.

## Document encoding

The [encoding fixture target](encoding.md) uses the Strings registry for
222 of 228 web labels across 39 encodings. GBK and gb18030 share the
web decoder. The other six labels name the replacement sentinel. Keep it
out of the explicit decoder interface. Track the eight
[Chromium differences](encoding.md#chromium-differences) during reference
upgrades.
The [HTML prescan](encoding.md#html-byte-prescan) returns candidate spans
within the first 1,024 bytes. The optional target resolves these against
Strings and tests signature, transport, declaration and fallback precedence.
The [in-memory restart](encoding.md#confirming-the-encoding) corrects all
seven late declarations in the html5lib fixtures. The [trusted live
worker](origin.md#grant-and-lifetime) accepts an optional transport
charset for HTML and CSS using the engine's six UTF-8 labels. It rejects
other declared encodings. A future opt-in decoder can integrate selection
for non-UTF-8 responses. Never repeat a request for a restart. Keep the
authenticated digest over the original response body.

## First style steps

The [color module](../source/subsystems/css/color.omg) resolves straight
sRGB values with separate rules for foreground and background. Its named
color table uses the RGB facts from the W3C CSS Color 4 snapshot pinned in
the inventory. The test binary and WPT rows run independently of the browser.

The inline declaration parser tracks priority separately for foreground and
background. It resolves foreground first for `currentColor` and flags any
unsupported or invalid declarations. Full CSS tokenization, property grammars,
general shorthand expansion, custom properties, cascade layers and external sheets remain open.

The [selector tests](../tests/omega/css/selectors.omg) exercise 94 groups on native
and Psi. The matcher reserves zero for unsupported or malformed lists and
one for valid lists with no match. Subtract two from a match to obtain the
greatest matching specificity, packed as three bytes for IDs, classes plus attributes, and
types. The matcher rejects counts that exceed a byte.

[Document queries](rendering.md#document-queries) use the parsed mode to
match class and ID selectors. The native engine agrees with pinned Chromium
on 234/234 selector lists over 39 local documents. A separate seeded
comparison matched 400/400 generated lists over two trees in quirks and
standards modes. Four more selector patterns exercise all 64 three-link
combinations each, with 256/256 matches. Attribute equality agrees on
204/204 queries across 51 names in two modes with and without the ASCII
case-insensitive flag. All six attribute operators agree on 120/120
queries spanning ten operands and both flag settings. Quoted escapes and
line continuations agree on 20/20 queries. Escaped type, class and ID
names agree on 48/48 queries across two document modes. Typed sibling
comparisons agree on 18/18 lists over all 81 four-element sequences of
three tag names interleaved with text and comments. The form state
comparison matched 16/16 ordered lists over all 64 combinations of six
boolean attributes in one document. The comparison checks
the ordered element positions, including empty attributes, duplicate IDs,
foster parenting, inert templates and retired bodies. Mixed HTML, SVG and MathML
trees match Firefox 153.0 on 74/74 queries across standards and quirks
modes. Pinned Chromium agrees on 50/74. The 24 [type name case
differences](rendering.md#document-queries) are checked individually.
A further 37 mixed attribute queries agree with Firefox on 37/37 and
Chromium on 32/37. Each difference has pinned expected results.
Language inheritance matches both browsers on 32/32 mixed queries,
including an empty XML language and an HTML child inside SVG.
Mixed link queries match Chromium on 22/22 lists and Firefox on 17/22.
The [five differences](rendering.md#document-queries) concern MathML
links. Revisit the MathML anchor when the next Core snapshot appears.
Mixed form queries agree with both browsers on 64/64 cases, including
radio group ownership and the first legend of a disabled fieldset.
For `:required` and `:optional`, native agrees with Firefox on 48/48
and with Chromium on 38/48. The [ten differences](rendering.md#document-queries)
involve controls to which the required attribute does not apply.
The [constraint validation fixtures](rendering.md#document-queries)
agree with Chromium on 166/168 queries and Firefox on 164/168.
The [radio group cases](rendering.md#radio-group-validity) agree with
Chromium on 192/192 and Firefox on 187/192. Full constraint validation
and user validity remain open.

The [WPT selector matrix](rendering.md#static-wpt-selector-cases) counts
193 static HTML document queries and five additional setup cases. For
both first-match and ordered queries native and Chromium each match
all 193. Row 113 passes on both after [fragment selection](rendering.md#fragment-targets).
Four namespace mutation cases remain unrun. Three independent SVG
selector fixtures pass on both backends. Each backend rejects all 34
invalid cases on both operations. The element matching probe passes
328/328 assertions on each backend across 150 HTML rows. Row 12 awaits
namespace mutation and row 109 has no element assertions. Both backends
refuse 34/34 invalid selectors on element handles.
The element-rooted search matrix has 199 HTML rows. Both backends
pass 194 static rows, the fragment row and 34 invalid-selector checks
on first and all descendant searches. The same four namespace mutation
rows remain unrun.
Typed and untyped child positions agree on 378/378
additional queries, including negative strides and foster parenting.
Language selection matches 228/228 local Blink comparisons over 12
documents with explicit, inherited and default languages. Negation
agrees on 154/154 queries in quirks and standards modes. Compound lists
in `:is()` and `:where()` agree on 180/180 queries across both modes. Attribute
selectors ending at EOF agree on 36/36 queries with complete tokens.
On static HTML trees, namespace prefixes agree on 36/36 queries and
escaped attribute names and unquoted operands agree on 24/24 queries.
Escaped pseudo-class and pseudo-element names agree on 56/56 queries.
Terminal `::slotted()` agrees on 36/36 further queries. The
[checkedness index](rendering.md#checkedness) agrees on 192/192 local
comparisons, with a separate two-backend test for live checkbox input.
Explicit form owners and radio attribute order agree on 252/252 further
queries across 36 documents.
The [sibling index](rendering.md#typed-sibling-cost) skips sorting for
untyped positions. Independent scratch tables limit each query to the
positions its compounds require. Next expand coverage of functional
pseudo-classes and measure mixed queries on small documents.

The `style` diagnostic resolves attached elements in preorder, including nodes
whose parent has a later allocation index. A separate row per node stores
its computed colors and next node in document order. [Comparisons with
Blink](../tests/css/style_blink.py) cover 22 controlled light-theme documents.

The [embedded stylesheet pass](../source/subsystems/css/sheet.omg) stores
selector spans in the document byte arena and parses each declaration list
once. It scans every rule for every element. The [cascade](rendering.md#embedded-stylesheets) uses the maximum
argument weight for `:is()` and `:not()`, and zero for `:where()`.
The [48 comparison documents](../tests/css/sheet_blink.py)
match pinned Chromium at three stages, covering computed colors, block
bounds and 23,040,000 RGB pixel positions. These are local fixtures.
The [agent probe](../tests/benchmarks/measure.py) exercises two and 64 active rules
over the same 256 elements. Its first and repeated captures include the
driver and PNG costs. Add independent per-stage timings and peak memory
measurements before choosing a selector index or setting budgets.

The computed rows now distinguish auto sizes from fixed width and height, and
resolve `padding` (1- to 4-value shorthand and physical longhands) and
`box-sizing` (`content-box` and `border-box`).
A probe of pinned Blink at device scale one returned 19/64px for 0.3px,
127/64px for 1.999px and 33,554,428px for 10,000,000,000px. The initial
Omega sizing path uses exact decimal truncation at 1/64px boundaries and
the observed upper bound. Chromium floating-point rounding can differ for
values close to a boundary.

The [block pass](../source/subsystems/layout/blocks.omg) computes border-box
and content-box widths in preorder, auto heights in reverse and origins in
preorder. Its table uses DOM node IDs. All 23 [geometry fixtures](../tests/rendering/box_blink.py)
match the pinned browser at 800×600. A zero-height ancestor with a
positive-height descendant keeps the body margins apart, even when that
descendant contributes nothing to the body's height.

## Native rendering

The [line pass](../source/subsystems/layout/lines.omg) handles left-to-right
words using the pinned [Ahem test font](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/fonts/Ahem.ttf)
at 20px with a 20px line height. The [verifier](../tests/rendering/text/ahem_font.py)
checks the file digest before reading its tables. Name ID 0 places the
font in the public domain with a CC0 fallback. The font has a 1,000-unit
em, ascent 800 and descent 200. At this size each advance is 1,280 layout
units. The printable ASCII cmap omits the apostrophe. Lowercase p
paints only the four pixels below the baseline. A space has no ink.

Retain node IDs and local byte indices for up to 4,096 ink glyphs per
run. Support ASCII letters, digits and ampersands. Collapse spaces, tabs
and line breaks across chunks. Break before a whole word when its
preceding space and advance would exceed the available width. At 100px
`AB CD` fits. At one layout unit less it takes two lines. An overlong
word stays intact. Normal fonts still require shaping, fallback, bidi,
language-sensitive line breaking and glyph rasterization.

The [controlled text comparison](../tests/rendering/text/ahem.py) has 14 generated
fixtures using the pinned font. Both the native path and pinned Chromium
match 70 element boxes and all 6,720,000 RGB pixel positions per backend.
Only Chromium also checks text range rectangles. These are local
comparisons, outside the WPT reftest count. The native path uses a
separate document buffer for at most 4,096 ink glyphs. It fills line
boxes before computing intrinsic block heights and paints ink after
normal-flow backgrounds. Unsupported glyphs, mixed block and text
children, translucent foreground and fractional line origins reject
before producing output.

The [reference capture](../tools/reference/ahem.mjs) installs only the
verified bytes in a fresh font set with page scripts and networking
disabled. It checks the actual face with CDP and suppresses scrollbars
to match the fixed native viewport. With platform scrollbars enabled
12 of 14 match. In `clip right` the first different pixel is (0, 585).
In `clip bottom` Chromium reserves 15px on the right, giving the root
a width of 785px. Track scrollbar allocation and paint separately.

The [CPU rasterizer](../source/subsystems/graphics/raster.omg) paints
solid block backgrounds to a packed RGB surface. The [PNG encoder](../source/subsystems/graphics/png.omg)
requires no file or process authority. These are separate from the CLI.
The [pixel comparison](../tests/rendering/paint_blink.py) matches the pinned browser
on 29 light-theme fixtures at 800×600. This evidence covers 13,920,000
pixel positions with no tolerance. It excludes text and scrollbars.

Two observations at scale one are covered by regression tests.

- A 0.75px block starting at y=13.5px paints one row even though both
  edges round to 14px. Spans greater than 4/64px retain a pixel when
  snapped edges coincide. Smaller spans can still cross a pixel boundary.
- For #6293cb at alpha 1/255 over #204680 the browser gives #1f4680.
  The initial single-rounding implementation gave #204680. Premultiply
  the source with nearest rounding and scale the destination by
  (256 − alpha)/256 with truncation. Check all 256 alpha bytes against
  each fixture backdrop.

The [pure glyph decoder](../source/subsystems/text/glyphs.omg) accepts
bounded numeric runs for DejaVu Sans. It keeps clusters in UTF-8 byte
offsets and signed positions in 1/512 CSS pixels. Run `omega run --profile glyph tests/omega/build.omg`
and the corresponding native test in the [inventory](inventory.json)
to check malformed records and atomic publication.

The [explicit HarfBuzz target](shaping.md) shapes one LTR Latin run
at 20px. Run `python3 tools/verify.py shaping` on the pinned system.
The diagnostic covers 69 runs against direct C arrays, including six
fixed regression vectors, plus 38 rejection cases across three modes. This uses one library
through two interfaces. A separate `shaping-reference` profile matches
all 69 canvas, range and max-content widths plus the per-run glyph
counts against pinned Chromium. The [placement pass](../source/subsystems/layout/shaped.omg)
computes signed glyph origins relative to a common baseline. Preserve 1/512px precision through the
run and round the total up once to the 1/64px layout grid. The [Latin line breaker](../source/subsystems/layout/wrap.omg)
matches all 466 line widths in 180 pinned comparisons on single-spaced
words. Its output indexes the shaped glyphs. The [offline Latin target](latin.md)
now connects DOM text and the cascade to shaping and line breaking.
Native and Chromium match all 112 expected boxes across 19 fixtures.
Font fallback and bidi remain open.

The [whitespace collector](../source/subsystems/layout/collapse.omg)
retains a DOM node and byte offset for each normalized byte. A collapsed
space maps to the first byte of its source gap. Text split across comments
shares a run. Use the block width pass before shaping, then supply intrinsic
heights to the shared height and offset pass. The Ahem path uses this split
without any foreign font calls.

The [unhinted outline decoder](outlines.md) matches fontTools on all
6,253 glyphs of the pinned DejaVu Sans face. It reads quadratic contour
data and translated components after the same integrity check as the
shaping target. Run `python3 tools/verify.py outlines` for the full-font
comparison. The [Omega scan converter](coverage.md) retains exact
implied midpoints. All 6,308 masks match an independent polygon
reference. Direct quadratic sampling differs on 483 of 8,074,240
pixels with a peak alpha error of 8/255. Check these differences with
`python3 tools/verify.py coverage`. The [tile compositor](../source/subsystems/graphics/ink.omg)
clips signed origins to an RGB8 surface. The [Latin PNG path](latin.md#painting)
matches all 9,120,000 RGB pixel positions in the Python polygon
comparison. Against pinned Chromium 18 of 19 documents differ.
The [single glyph reduction](latin.md#single-glyph-reduction) shows
16 different pixels. Investigate vertical alignment and coverage
separately. Expose the optional face to headless agents explicitly
and keep ordinary sessions free of the native shaping dependency.

The [agent API](../tools/automation/README.md) exposes screenshots on
both backends. Each native session now keeps a parsed document alive
across captures. A process exit invalidates the page. The initial native
form-control snapshot uses document-scoped handles and matches 16
textbox and checkbox records in ten fixtures against the corresponding
subset of Chromium's AX tree. A disabled text input with readonly set
reports disabled with the AX readonly field false.

The agent API reads the [current HTML title](../source/subsystems/dom/title.omg)
on both backends. The native walk skips detached template contents and
foreign title elements. The CDP backend reads the document getter.
[Tests](../tests/automation/agent/documents.mjs) queue reads around a replacement
and check the UTF-8 limit after whitespace normalization.

Agents can query a static document and use a document-scoped element
handle to [read its text and attributes](../tools/automation/README.md#query-document-elements).
Both backends support `page.query()` for the first match and `page.queryAll()`
for up to 256 matches. The native first-match path stores one hit and
continues validating the remaining tree before returning it.
On both backends `page.matches(handle, selector)` tests a connected
element in the current document. Its scope stays fixed across
combinators, including when the target fragment changes. Tests cover
live input state and rejection of stale and control handles.
For a known parent, `queryWithin` and `queryAllWithin` return matching
descendants with the same handles and ordinals as page-wide queries.
`closest` tests the element itself before its ancestors. A match does
not grant input or navigation permissions. The pinned WPT closest
fixture passes 29/29 cases on both backends. Row 25 checks a
fieldset with an invalid descendant. Native handles lists of
relative chains inside `:has()` across all four combinators. It agrees
with Chromium on all 88 single-step queries, 264 chain and list queries
and 196 queries with multiple predicates. In particular,
`:is(div:has(input), svg:has(a))` returns positions 5 and 13 on both
backends. Native passes 53/53 cases in two WPT fixtures for `:has()`.
[Complex arguments](rendering.md#document-queries) in `:is()`, `:where()`
and `:not()` agree with Chromium on 192/192 additional comparisons.
Further nesting and full forgiving parsing remain open.
For mixed HTML, SVG and MathML documents, [tag lookup](../source/subsystems/dom/elements.omg)
supports qualified names and namespace lookups. Class lookup also
uses the same element records and document order. Only full quirks
mode folds ASCII case in class names. The agent
receives a snapshot. Live DOM collections remain open.
The [DOM implementation](../source/subsystems/dom/text_content.omg)
visits connected descendants in tree order. [Attribute lookup](../source/subsystems/dom/attributes.omg)
uses the same membership check and returns a span in the original DOM
storage. Tests on both backends cover
hidden and inert content, UTF-8 response limits and stale handles.
Rendered text, dynamic mutation and accessible names have separate semantics.

The [static link projection](../source/subsystems/accessibility/anchors.omg)
reads decoded names and hrefs from the native DOM. Agent tests compare ten
link records across six static documents with pinned Chromium. Walk the
AX child IDs in preorder because the protocol array visits siblings before
their descendants. Both drivers keep link handles distinct from form input.
Offline pages require absolute URLs. General name computation, mixed form
and link snapshots, visibility and hit testing remain open.

Static template contents contribute no rules, boxes, pixels or agent
records. A template between inputs occupies no space in a control row.
[Session tests](../tests/automation/session/controls.py) address the underlying IDs directly
and require bounds, editing and activation requests to fail without
changing focus or visible state. Unsupported host attributes still pass
through the same validation as other elements.

The [single-line control layout](../source/subsystems/layout/control_row.omg)
matches 150 input rectangles in 30 documents on pinned Chromium. At scale
one, unstyled checkboxes occupy 13×13 pixels with 20px horizontal advance.
Text fields occupy 185×21 and start one pixel lower when the same line
contains a checkbox. The observed collapsed gap is 4px. Reject wrapping
and wrappers until general inline layout and font metrics replace these
Linux defaults. The [document interaction state](../source/subsystems/input/interaction.omg)
tracks focus and an outstanding press. A blur request only releases
focus from the selected control. The [checkbox state machine](../source/subsystems/input/checkbox.omg)
checks eligibility on press and release, moves focus and toggles the live
checked state only on matching release. A five-action replay across two
checkboxes matches the pinned browser's control states and deltas.

[Tab and Shift+Tab](controls.md#keyboard-focus-order) now traverse this
line in tab index order and select the live value on entry. Native follows
Firefox and HTML on the recorded reverse traversal difference at
2,147,483,647. Mixed links and controls and browser UI traversal remain open.

The supported line fits four default text fields. Each edited field
retains its own value, byte caret and forward selection across explicit
focus changes. [Whole-field selection](../tools/automation/README.md#select-all-text-in-a-field)
can be replaced or collapsed without grapheme segmentation.
[Selection reads](../tools/automation/README.md#read-selection-offsets)
return UTF-16 offsets on both backends without moving focus.
A prefilled input starts at offset
zero and restores the last caret when focus returns. A 17-action replay
matches Chromium's textbox and checkbox states and deltas after each
step. For [required text and checkbox controls](controls.md), both
backends recheck validity after typing, clearing or toggling. A rejected
native edit preserves the previous validity. [Forward range selection](../tools/automation/README.md#select-a-range-in-a-field)
uses the same segmentation checks as edits. The [optional Strings profile](controls.md#unicode-caret-boundaries)
supports interior Unicode boundaries. Backward selections, IME and
event listeners remain open.

The [shared page queue](../tools/automation/page.mjs) replaces a static
fixture with a fresh isolated context. Both backends revoke prior handles
and reject cross-document deltas, including when reloading identical
HTML. The [optional native fixture loader](../tools/automation/hosted.mjs)
accepts independently named and pinned HTTPS documents for one granted
origin. The [loopback test](../tests/follow.mjs) exercises a redirect,
relative link resolution, matching a link with an approved destination,
a fresh form snapshot and a checkbox action. The server asserts the exact
request sequence, including the rejected digest. Optional [per-hop timing](hosted.md#per-hop-timing)
adds HTTP status, version, byte counts and timing to verified navigation
results. [Trusted origin sessions](origin.md) support live HTTPS links,
private cookies, HSTS and cancellation for a single numeric peer. Live
network events and per-page history are available. Unrestricted browsing and persistent storage
remain open.
The [WPT image runner](../tests/rendering/reftests.py) starts with three infrastructure
pairs. The first differs by exactly 100 pixels with maximum channel delta
255. The other two match exactly, exercising both zero-range rules.
The first CSS pair, `css/css-color/out-of-gamut-legacy-rgb.html`, covers
[Chromium issue 1483736](https://crbug.com/1483736). It checks that a
translucent background with channel values of 500 paints like the same
color with channel values of 255. Three CSS Backgrounds pairs exercise
the special case of hidden root and body boxes. A suppressed box cannot
supply a canvas background. The color-only background shorthand competes
with the longhand in the same cascade slot. Image layers remain unsupported.
Pinned Chromium matches all ten native WPT images pixel for pixel. Add support for more box types and shaped text.
Measure stage time and peak storage independently.

## URL parsing

The [URL runner](../tests/url/constructors.py) compares 987 cases from the pinned
`url/resources/urltestdata.json` including 682 successes and 305 expected
rejections. Compare all supplied constructor fields, including the 468
origin and nine query parameter expectations. Preserve null bases,
embedded NULs and malformed escapes. Exclude the 146 comment strings.

Node 24.22.3 with Ada 4.0.0 and ICU 78.3 matched 987 cases. Pinned Chromium
matched 888 and failed 99 with zero unrun. The inventory records all
failure numbers and the digest of their returned fields. Examples include
case 115, where Chromium keeps a base path before a Windows drive letter,
and case 279, where it accepts an ASCII space in a host and serializes it
as `%20`. WPT and Node reject that host. Follow the
[URL Standard](https://url.spec.whatwg.org/#forbidden-domain-code-point)
when handling forbidden domain code points.

The [native record](../source/subsystems/url/absolute.omg) handles
absolute and relative HTTP(S), WS(S) and FTP URLs with ASCII domains,
IPv4 and IPv6. Scheme identity controls default port elision and whether
a reference like `ftp:x` inherits a directory from the base. The
[resolver](../source/subsystems/url/relative.omg) parses the base first,
then selects the appropriate scheme, authority, directory, path or query
prefix for the reference. It preserves empty query and fragment markers.
The pure native and Psi paths match 664 valid and 290 invalid cases, with zero failures and
33 unrun due to unsupported syntax or bases. The runner checks the
digest of unrun indices so changes in coverage are visible. Invalid
syntax, unsupported behavior and exhausted storage have separate outcomes.

The authority parser splits the port and path before decoding host
bytes. For example, `%3A80` in the host fails domain validation and
`%30x7f.1` becomes `127.0.0.1`.
The [non-strict domain parser](https://url.spec.whatwg.org/commit-snapshots/a08ef586d5425254f5555838ab91ef80445b5843/#concept-domain-to-ascii)
lowercases an entirely ASCII domain even when strict ToASCII would
reject it. For example, `https://XN--/` serializes as `https://xn--/`.
Malformed decoded UTF-8 and U+FFFD are fatal. Check the entire domain for
non-ASCII before applying the forbidden list. WPT `toascii.json` case 41
contains U+003C and U+0338, which compose to U+226E. Rejecting the first
character in isolation gives the wrong result. Strict validation diagnostics
remain open.

The [ICU provider](../targets/url/icu.omg) uses a separate
Linux x86-64 native product. ICU supplies maintained Unicode mapping,
normalization, bidi, joiner and Punycode algorithms. The caller supplies
one scalar-valid UTF-8 domain after percent decoding. Use nontransitional
ToASCII with bidi and ContextJ checks. Per the non-strict URL algorithm,
ignore only empty-label, DNS length and hyphen diagnostics. Check both
ICU status and the separate UIDNA error bits. An empty result is invalid.
An exact buffer fit can omit the C string terminator. Use the reported
length. Callers still have to reject forbidden domain bytes and run IPv4
classification after mapping.

The [six ELF bindings](../targets/url/icu_bindings.omg) trust the Linux x86-64 C ABI,
including the 16-byte UIDNAInfo layout from
[ICU 76.1](https://github.com/unicode-org/icu/blob/8eca245c7484ac6cc179e3e5f7c1ea7680810f39/icu4c/source/common/unicode/uidna.h).
The provider checks runtime, data and Unicode versions, owns each handle
until close and copies at most 12,296 bytes each way. Failures leave the
caller buffer untouched. Missing libraries prevent program startup.
Version checks cannot authenticate the loader or data files. Pin the
loader environment and review transitive dependencies and license
notices before redistribution or untrusted use. The inventory records
the tested system library hashes. Pure URL and browser builds keep
their existing capabilities. Psi has no ICU binding.

[Omega #30265](https://github.com/CathedralOS/Omega/issues/30265) tracks
a lowering error on consecutive mutable foreign calls. The conversion
helper repeats the boundary preconditions and makes the call directly.

The [IPv4 pass](../source/subsystems/url/ipv4.omg) checks the final label
before numeric conversion. For example, a final `09` selects the IPv4
parser and fails octal validation. With `123site` the host stays a domain.
The canonical host in each successful record is also used for the origin.

[IPv6](../source/subsystems/url/ipv6.omg) accepts embedded IPv4 only as
four decimal octets without leading zeros. The parser keeps a separate
41-byte buffer for the canonical host since even a single compressed
zero can expand during serialization. The authority parser recognizes
a port only after the closing bracket.

The [form serializer](../source/subsystems/url/params.omg) splits pairs on
literal ampersands before decoding percent escapes, translates literal plus
signs into spaces and replaces malformed UTF-8 with U+FFFD per field. It
preserves duplicate keys and order. The diagnostic compares
`URLSearchParams.toString()` independently of the original query, including
eight constructor cases requiring that field. Mutation remains open.

The last literal `@` separates credentials from the host. The first
literal colon in the credentials splits username and password. Earlier
`@` signs and later colons are escaped. Relative paths retain credentials
from a base URL. Replacing the authority drops them. The diagnostic
checks a separate Omega origin serialization on every successful URL
against the scheme and host spans, excluding credentials. Network use
and redaction of sensitive URLs need separate policy and review.

The [opaque path serializer](../source/subsystems/url/opaque.omg)
preserves slashes and dot segments as data. In `data:x  ?q` only the
space immediately before the question mark becomes `%20`. The query
retains apostrophes. Fragment-only references resolve against opaque
paths. Other scheme-less references fail. Construction never executes
the payload. The serialized origin `null` carries no identity.

A single leading slash selects a hierarchical path even for a
non-special scheme. Backslashes remain data. Removing dots in
`sc:/a/..//x` yields pathname `//x`. The serializer inserts `/.` before
that path in the href, giving `sc:/.//x`. This preserves a hostless URL
when it is parsed again.

A non-special authority keeps the spelling of an opaque host, including
percent escapes and ASCII case. Bracketed IPv6 still uses the address
parser. For example, `sc://Ex%41MPLE:080` has host `Ex%41MPLE:80` and
an empty path. Resolving `x` against it supplies a leading slash. A
backslash remains path data and is forbidden inside the host.

[Origin serialization](../source/subsystems/url/origin.omg) handles
offline blob URLs without a registry. Parse only the path. An HTTP(S)
payload contributes its origin without credentials. Invalid payloads
and nested blob URLs serialize to `null`. Use opaque file origins.
Unsupported HTTP(S) domain conversion remains unsupported. A live blob
entry must use the creator environment's origin and enforce revocation
and storage partitioning before registry access can ship.

File URLs parse a host without credentials or a port. A canonical
`localhost` becomes an empty host. An authority containing only a drive
letter becomes a path segment. A drive such as `D|` is normalized to
`D:` only at the root, including after dot removal exposes it. Shortening
the path preserves that drive. The serialized file origin is `null`.

Against `file://host/C:/dir/name`, `/x` keeps the host and drive,
`D|/x` replaces the drive, and `//D:/x` replaces the entire authority.
The [file matrix](../tests/url/file_urls.py) compares 1,200 absolute inputs
and 9,240 references with bases against Node offline. The native backend
matches all 10,440 distinct pairs, including 644 rejections. These
generated pairs have their own denominator outside WPT.

All 33 unrun pure constructor cases involve Unicode domains. Of these,
18 expect a successful URL and 15 expect failure. The separate
[ICU constructor](../targets/url/international.omg) matches
all 987 cases, including those 33. Its `parse`, `resolve` and
`serialize_origin` machines use the same provider for the base, resolved
authority and offline blob payload. Only a pending domain crosses this
boundary. ASCII hosts and opaque hosts retain the pure algorithms.
A provider failure stays unsupported. Parsing gives no permission to
request URLs or open file paths.

### Internationalized domain names

The [IDNA runner](../tests/url/idna.py) compares URL construction using
three additional pinned WPT resources. It checks host, hostname, pathname
and href on success, and requires a syntax failure for a null expectation.
It does not test setters or DOM elements. Of 2,783 objects, 2,782 are
runnable. As in the upstream test, skip the empty host in `IdnaTestV2.json`
object 40. In objects 348 and 349, Web IDL USVString conversion replaces
isolated surrogates with U+FFFD before UTF-8 framing. The inventory keeps
per-file totals, skipped and failing indices, and result digests.

| Backend | Passed | Failed | Unrun |
| --- | ---: | ---: | ---: |
| Native | 1,021 | 0 | 1,761 |
| Psi | 1,021 | 0 | 1,761 |
| Native with ICU 76.1 | 2,772 | 10 | 0 |
| Node 24.22.3 | 2,775 | 7 | 0 |
| Pinned Chromium | 2,728 | 54 | 0 |

The ICU path matches all 87 `toascii.json` cases and all 20 removed
cases. Its ten `IdnaTestV2.json` failures are expected successes
rejected by ICU. The following individual scalars reproduce
`UIDNA_ERROR_DISALLOWED` with Unicode 16.0 data.

| Case numbers | Scalar |
| --- | --- |
| 1482–1484 | U+3F8CD |
| 1827 | U+32931 |
| 1916–1917 | U+32B9A |
| 2496–2497, 2499–2500 | U+3E8AC |

These scalars are unassigned in Unicode 16.0. Recheck against newer
Unicode data before updating the dependency. Do not ignore the
disallowed-character bit. The strict runner exits unsuccessfully on
the ten differences. Baseline mode checks the exact indices and results.

Chromium rejects `toascii.json` cases 41, 42, 44 and 45, including the
combining slash example above. Node and WPT agree on the mapped labels.
In case 56 Chromium accepts a non-breaking space mapped to ASCII space,
where Node and WPT reject the domain. Node's seven divergences occur in
`IdnaTestV2.json` cases 1482–1484, 2496, 2497, 2499 and 2500. Check
Unicode versions and mapping data before attributing the differences.

The generated WPT set excludes bidi, STD3 and IPv4-like tests. Add
versioned Unicode conformance data independently when evaluating a
UTS #46 provider. Track coverage of the provider separately from the
pure Omega path.

## Compiler follow-up

[Omega #30230](https://github.com/CathedralOS/Omega/pull/30230) fixed whole
linear owners at short-circuit joins. A release build with the fix merged as
`c4d01f39eff5` passed all 346 tree cases at Chromatic `fba1848` and the native
and Psi stack, adoption and fragment checks. The default pin is unchanged.

[Omega #30243](https://github.com/CathedralOS/Omega/pull/30243) fixed the
[recursive slice reborrow](https://github.com/CathedralOS/Omega/issues/30232)
and merged as `36b25accec7a`. Validation used the reviewed head
`e8c7c4014971` before a separate main update. All 294 focused compiler
tests passed. At Chromatic `205f521` the compiler passed 346 tree cases,
six native paint tests, eight protocol tests and nine native driver tests.
The [projected field loan](https://github.com/CathedralOS/Omega/issues/30235)
is tracked separately.

[Omega #30252](https://github.com/CathedralOS/Omega/pull/30252) fixed
[loan tracking for a slice selected from several sources](https://github.com/CathedralOS/Omega/issues/30249).
The reviewed branch had been tested before a separate main update and
missed the required rebase before merge. We repeated verification on
the exact squash commit `4b4ddfdbdf3a62fc7128df039ab08fdfc56260ec`.
All 1,123 focused compiler tests passed. A separate pre-merge borrow
suite had passed 76 of 77, with the same diagnostic mismatch on the
unmodified compiler recorded in [Omega #30255](https://github.com/CathedralOS/Omega/issues/30255).

At Chromatic `9c920bb`, the merged compiler with its matching library
passed 346 native tree cases, 12 session tests, six paint tests, 11
native driver tests with an empty PATH and seven URL runner tests.
Both native and Psi matched the URL baseline of 231 passed and 756
unrun at that revision. The release compiler SHA-256 was
`b945ebe0f0bb71268fde70979568f9172a42643a95e28d7935d284d09fccc186`.
To reproduce, use the matching compiler and library with the following
commands in a clean checkout of that Chromatic revision. That revision
predates the [current package layout](architecture.md). Its URL runner
expects `build/url/url_tests`.

```sh
omega build build.omg </dev/null
python3 -m tests.html.trees --backend native
python3 -m tests.automation.session -v
python3 -m tests.rendering.paint -v
node_path="$(command -v node)"
PATH="" "$node_path" --test tools/automation/native.test.mjs
omega build --build-dir build/url url_tests.omg </dev/null
python3 tests/url_runner.py -v
python3 tests/urls.py --backend native --check-baseline
python3 tests/urls.py --backend psi --check-baseline
```

[Omega #30259](https://github.com/CathedralOS/Omega/pull/30259) merged as
`4e614c265338` and closed the [cursor postcondition issue](https://github.com/CathedralOS/Omega/issues/30250).
The reduced case checks a direct return of the input cursor when another
arm recurses to the slice length. [Omega #30292](https://github.com/CathedralOS/Omega/pull/30292)
merged as `91593256d64b` and addressed the
[affine disposal regression](https://github.com/CathedralOS/Omega/issues/30286)
encountered during adoption agency compilation. Keep the compiler and
its bundled library at the same revision during downstream verification.
The [inventory](inventory.json) now pins that revision. See the
[combined run](verification/085de5a/README.md) and
[downstream verification](verification/73c1f5b/README.md) for the two
evaluated trees, reproduction steps and remaining differences.

[Omega #30476](https://github.com/CathedralOS/Omega/issues/30476) asks
how distinct recursive call sites may transfer a narrowing exclusive
slice. The pinned compiler accepts a single call after the branches
join and rejects the same transfer from two mutually exclusive arms.
The [selector list compiler](../source/subsystems/css/matching/complex.omg)
keeps one mutable slice and advances a checked offset. Revisit the
reduced examples when the ownership rule is clarified.

[Omega #30480](https://github.com/CathedralOS/Omega/issues/30480)
tracks a record field postcondition lost when recursion advances the
lower bound. The JavaScript scanner carries the original token boundary
separately from the opening slash and proves both bounds on every exit.

[Omega #30435](https://github.com/CathedralOS/Omega/pull/30435) merged as
`394420ed42c7`. A direct guard rejecting any of several malformed span
bounds now preserves each false comparison on fallthrough. This fixes the
original inlined namespace walk. The [current walk](../source/subsystems/dom/elements.omg)
keeps its helper for compatibility with the pinned compiler. Moving the
condition into an immutable Boolean local can still lose the bound
([Omega #30487](https://github.com/CathedralOS/Omega/issues/30487)).

The release compiler and matching library at that merged tree passed
918/918 selected WPT trees with scripting disabled, 41 session tests,
seven paint tests, 19 native automation tests and the CSS selector
baseline at Chromatic `377498d`. To repeat the downstream check on
Linux x86-64, follow the [quick start](../README.md#linux-x86-64-quick-start)
with that Omega revision, then run

```sh
python3 -m tests.automation.session
python3 -m tests.rendering.paint
node --test tests/automation/native.test.mjs
python3 -m tests.html.trees --backend native --check-baseline
python3 -m tests.css.selectors --backend native --check-baseline
```

This is a focused compiler check. A pin change still needs the broader
build and dependency checks. [Omega #30490](https://github.com/CathedralOS/Omega/issues/30490)
tracks 15 instruction selector diagnostics reported identically on
the compiler PR and its base by the local rules checker.

## Integration

Use the inventory to assign independently testable units. Agree on shared contracts before splitting work. Update status, dependencies, upstream paths, build instructions and tests alongside each implementation. Record license and attribution before importing third-party material. Review small PRs with independent checks and verify the merged revision. [Recheck upstream pins](verification.md#upstream-file-changes) periodically and report behavioral drift separately from local regressions.

Minimize Omega failures with native and Psi evidence. Fix general compiler defects with regression tests in Omega. File specification gaps for an owner decision and take an unblocked unit. Track the ratified language and supported bootstrap route as they evolve.

## JavaScript conformance

The [native scanner](javascript.md) reads tokens under caller-selected
lexical goals. It preserves raw spellings, strictness flags and the
distinction between invalid input and unsupported syntax. The optional
Strings target supplies Unicode properties. The [directive state](javascript.md#directive-prologues)
consumes parser-supplied expression spans. The [template scanner](javascript.md#template-literals)
tracks substitution boundaries and invalid escapes. The [regular expression scanner](javascript.md#regular-expression-literals)
finds delimiters and checks flags. The [value decoder](javascript.md#utf-16-string-values)
writes UTF-16 code units for quoted strings and individual template parts.
The [Script parser](javascript.md#script-recognition) recognizes a
subset of expressions, declarations, blocks, conditional statements and
directive prologues. It checks simple regular expression patterns before
accepting literals, including groups with lookahead and lookbehind.
Conditional expressions track each assignment arm independently.
Dynamic import syntax checks specifiers and options without loading modules.
The [expression tree](javascript.md#expression-trees) records token spans
and precedence for one expression with prefix, binary, conditional,
assignment and comma operators.
The [primitive operations](javascript.md#primitive-operations) accept
supplied numbers, strings, booleans, null and undefined. The isolated
[expression evaluator](javascript.md#standalone-evaluation) supports
decimal, binary, octal and hexadecimal Number literals, booleans,
null, quoted ASCII and escaped strings, short circuits,
conditional branches, comma expressions and `typeof` on evaluated primitives. Numeric operators and mixed comparisons
can convert strings to Numbers.
The [value comparison](verification.md#expression-value-comparison)
checks native, Psi, Chromium and Firefox together. The optional Strings decoder
also supports raw UTF-8 in quoted operands. The evaluator concatenates
adjacent string spans and converts Numbers, booleans, null and undefined
when adding them to strings. An explicit scope resolves `undefined`, `NaN`
and `Infinity` in the absence of shadowing. Continue with lexical bindings, remaining
semicolon insertion rules, single-statement branches and UnicodeSets operations.

The [Test262 inventory](verification.md#test262-inventory) pins 103,972
execution variants. The [isolated Script evaluator](javascript.md#script-completion)
handles empty and expression statements, hoisted `var` bindings with
plain, compound and logical assignments, blocks, `if`/`else`/`else if`
branches, bounded `while`/`do ... while`/`for` loops with unlabeled `break` and
`continue`, `switch`/`case`/`default` statements, `try`/`catch`/`finally`
blocks with lexical catch parameters, and primitive throws.
Of five [positive raw Scripts](verification.md#raw-script-execution),
four finish normally and one needs `with`. The other 103,967 variants
remain unrun. In the
[native syntax comparison](verification.md#native-script-recognition),
1,887 negative cases and 213 acceptance controls match. Another 6,890
Scripts are unsupported and 205 Module cases remain unrun. The
[Chromium parse comparison](verification.md#test262-script-parsing)
tracks 18 discrepancies and leaves Module inputs unrun. Track parse and early errors
separately from execution, then add harness bindings, fresh realms
and phase-specific negative checks. Keep script and module goals
separate. Browser pages must stay script-disabled until execution,
isolation and resource controls are available.

## Release gates

A working reference backend or a small green suite covers only its declared scope. Expand the inventory before claiming subsystem coverage. Each release candidate needs all of the following evidence.

- Reproducible clean builds on each declared platform, starting with Linux x86-64. Exercise both the desktop UI and headless workflows with Chromium absent. Verify there is no implicit backend fallback.
- Pin WPT, Test262, WebAssembly, rendering, accessibility, automation and regression suites. Publish total, passed, failed, expected-failure, skipped and unrun counts by backend and platform. Require all mandatory cases to pass and every remaining deviation to have a minimized fixture, owner and reviewed disposition. A zero-case suite cannot pass.
- Exercise real multi-page tasks with script, media, persistence, input, screenshots and recovery. Record observable divergences against pinned Chromium. Resolve ambiguity against web standards and independent implementations.
- Require isolation, origin, sandbox, permissions, profile separation and stale-handle tests to pass. Require independent security review and no unresolved release-blocking findings before browsing untrusted content.
- Establish reviewed budgets on fixed hardware before accepting performance results. Publish comparable cold startup, task latency distributions, throughput and peak memory with raw runs. Block regressions beyond those budgets.

The initial inventory covers the first document pipeline only. Browser-wide conformance, security review and performance baselines remain outstanding.
