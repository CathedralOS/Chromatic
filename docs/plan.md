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
and failed end tag prefixes are covered in [DOM tests](../tests/dom.py).
The [tree runner](../tests/trees.py) compares native and pinned Chromium results
separately against WPT. Review each changed mismatch before updating the inventory.

The parser now uses a form element pointer and removes an open form without
closing unrelated descendants. Form ownership of controls and template parsing
are separate tasks.

Table foster parenting uses a pending text buffer and insertion before an
existing sibling. The DOM has bidirectional sibling links.

Active formatting reconstruction now covers nested select closure in
`tests1.dat` cases 30 and 100. Reconstructed elements share immutable name
and attribute bytes with the originals and have fresh node identities.

The HTML adoption agency implementation moves existing nodes, rejects cycles,
wraps block children and updates both parser lists. All 112 documents in
`tests1.dat` pass.

Namespace-aware insertion and scope checks resolve the remaining SVG
cases. The div fragment parser creates a synthetic html root and starts in
the in-body insertion mode. All 225 whole documents and one fragment in the
seven selected files pass on both backends with scripts disabled.

The [Blink tests](../tests/blink.py) record a separate difference for a NUL
inside CDATA in SVG `desc`. Pinned Chromium and Python html5lib 1.1 emit
U+FFFD. The [tree construction dispatcher](https://html.spec.whatwg.org/multipage/parsing.html#tree-construction)
sends character tokens at an HTML integration point to HTML rules. The
in-body rules ignore NUL. Chromatic follows those rules and the equivalent
`foreignObject` example in pinned WPT `plain-text-unsafe.dat` case 26.
That file is outside the seven-file count.

1. Expand the WPT inventory, including `#description` directives, and add
   context-sensitive tokenizer states and table modes to the fragment parser.
2. Resolve qualified attribute namespaces and cover foreign fragments.
3. Complete template handling, including template-specific foster insertion.
   Preserve DOCTYPE identifiers and select quirks mode.
4. Before exposing node handles, verify that a discarded document's handles
   cannot address a new tree.

Before exposing this path to untrusted pages, bound duplicate attribute lookup
cost on wide tags and measure allocations on adversarial input sizes.

## Integration

Use the inventory to assign independently testable units. Agree on shared contracts before splitting work. Update status, dependencies, upstream paths, build instructions and tests alongside each implementation. Record license and attribution before importing third-party material. Review small PRs with independent checks and verify the merged revision. Recheck upstream pins periodically and report behavioral drift separately from local regressions.

Minimize Omega failures with native and Psi evidence. Fix general compiler defects with regression tests in Omega. File specification gaps for an owner decision and take an unblocked unit. Track the ratified language and supported bootstrap route as they evolve.

## Release gates

A working reference backend or a small green suite covers only its declared scope. Expand the inventory before claiming subsystem coverage. Each release candidate needs all of the following evidence.

- Reproducible clean builds on each declared platform, starting with Linux x86-64. Exercise both the desktop UI and headless workflows with Chromium absent. Verify there is no implicit backend fallback.
- Pin WPT, Test262, WebAssembly, rendering, accessibility, automation and regression suites. Publish total, passed, failed, expected-failure, skipped and unrun counts by backend and platform. Require all mandatory cases to pass and every remaining deviation to have a minimized fixture, owner and reviewed disposition. A zero-case suite cannot pass.
- Exercise real multi-page tasks with script, media, persistence, input, screenshots and recovery. Record observable divergences against pinned Chromium. Resolve ambiguity against web standards and independent implementations.
- Require isolation, origin, sandbox, permissions, profile separation and stale-handle tests to pass. Require independent security review and no unresolved release-blocking findings before browsing untrusted content.
- Establish reviewed budgets on fixed hardware before accepting performance results. Publish comparable cold startup, task latency distributions, throughput and peak memory with raw runs. Block regressions beyond those budgets.

The initial inventory covers the first document pipeline only. Browser-wide conformance, security review and performance baselines remain outstanding.
