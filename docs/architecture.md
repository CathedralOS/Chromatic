# Package boundaries

The repository root has one Omega entry, [build.omg](../build.omg).
`omega build build.omg` produces the offline browser in `build/chromatic`.
It also works without sibling source checkouts or installed browser libraries.
The reusable package is [chromatic_engine](../source/build.omg).
Executables import its public definitions through `{chromatic_engine}`.

| Directory | Responsibility |
| --- | --- |
| [source/subsystems](../source/subsystems) | Browser algorithms and data structures. Keep policy decisions and effects explicit at their boundaries. |
| [source/application](../source/application) | Offline process entry, diagnostics, session lifetime, style and paint orchestration. |
| [source/application/session](../source/application/session) | Non-rendering command dispatch, request decoding and replies for controls, document queries, links and fragment changes. |
| [source/tests](../source/tests) | White-box checks requiring private engine declarations. |
| [targets/encoding](../targets/encoding) | Label resolution, decoder selection and byte order mark policy. Strings receives no process services. |
| [targets/fixture](../targets/fixture) | Shared fixture policy, integrity checks and stylesheet discovery. No network services. |
| [targets/hosted](../targets/hosted) | HTTPS over TCP through Network, including HTTP/2 stylesheet requests. |
| [targets/input](../targets/input) | Unicode caret boundaries, editor checks and an optional offline browser session. Strings receives no process services. |
| [targets/javascript](../targets/javascript) | Optional Unicode target. Strings supplies UTF-8 decoding, identifier properties and exact Unicode property value aliases with no process services. |
| [targets/navigation](../targets/navigation) | Shared request framing, redirect policy, same-origin styles and admission to the renderer. No network services. |
| [targets/origin](../targets/origin) | [Live HTTPS pages](origin.md) over TCP scoped to one origin, a numeric peer and a trust bundle. |
| [targets/origin_quic](../targets/origin_quic) | [Live HTTP/3](origin.md#live-http3) with explicit local and peer addresses and a separate UDP provider. |
| [targets/quic](../targets/quic) | Loopback HTTP/3 over UDP through Network with an explicit native provider. |
| [targets/text](../targets/text) | Pinned face, HarfBuzz and integrity bindings, Latin layout and painting, font probes. Pure layout, outline decoding, scan conversion and compositing live in the engine. |
| [targets/url](../targets/url) | URL corpus protocol, optional ICU provider and internationalized URL applications. Pure URL algorithms live in the engine. |
| [tests/omega](../tests/omega) | Standalone subsystem checks against the engine package. Each profile chooses one test program and its required services. |
| [tests](../tests) | Integration tests, pinned corpus runners and differential checks. |
| [tests/automation](../tests/automation) | Native session and binding tests, plus agent comparisons against pinned Chromium. |
| [tests/automation/session](../tests/automation/session) | Native wire protocol tests for lifetime, queries, element reads, link records, controls and editing. Run all with `python3 -m tests.automation.session -v`. |
| [tests/benchmarks](../tests/benchmarks) | Linux process measurements and the [browser probe](../tests/benchmarks/measure.py) for screenshot latency, RSS and pixel agreement. |
| [tests/css](../tests/css) | Selector queries, color data, computed styles and embedded sheets. |
| [tests/encoding](../tests/encoding) | Document decoding, multibyte fixtures and reference comparisons. Decoded pages share the [offline paint helper](../tests/rendering/paint.py) with rendering tests. |
| [tests/html](../tests/html) | Tokenizer, attribute, document, fragment and compatibility mode tests. The tree comparison runner checks pinned WPT data against native and Chromium outputs. |
| [tests/javascript](../tests/javascript) | Test262 archive integrity, Script syntax and [raw execution](../tests/javascript/execution.py), plus primitive value comparisons. |
| [tests/javascript/primitives](../tests/javascript/primitives) | Fixed expression and Script generators share offline browser capture and primitive encoding. |
| [tests/rendering](../tests/rendering) | Block geometry, PNG encoding, paint and WPT pixel comparisons. The shared [capture helper](../tests/rendering/reference.py) verifies Chromium identity and batch size for queries, styles, boxes and screenshots. |
| [tests/rendering/text](../tests/rendering/text) | Ahem and Latin layout, shaping, font outlines, glyph masks and session checks. Pixel comparisons share the [native PNG reader](../tests/rendering/png.py) with the encoder tests. |
| [tests/reference](../tests/reference) | Chromium capture, session isolation, tree probes, [Firefox identity checks](../tests/reference/firefox.py) and native/Psi newline comparison. |
| [tests/url](../tests/url) | URL constructor, file and IDNA comparisons. Shared transport validates native frames and reference results. |
| [tools/automation](../tools/automation) | Agent-facing browser API with explicit backend selection and scoped handles. |
| [tools/reference](../tools/reference) | Offline Chromium fixtures and differential probes. |

Run the HTML checks as modules, for example `python3 -m tests.html.tree_runner`.
Keep `tests/html/` a namespace package without `__init__.py`. Direct
scripts under `tests/` put that directory first on Python’s import path.
An initializer would shadow the standard library’s `html` package for
those scripts and their dependencies.

## Dependency direction

Keep parsing, style, layout and graphics algorithms under `source/subsystems/`.
Keep dependencies between subsystem directories acyclic. The verification
runner checks formatted Omega imports in every subsystem, including files
outside the selected profile. It resolves local imports inside the engine
and rejects missing modules, cycles and imports from the application,
tests or optional packages.

The runner also resolves local imports from application code, build plans,
Omega tests and optional targets. It checks references to
`{chromatic_engine}`, `{chromatic_fixture}` and `{chromatic_navigation}`
against their own package roots. The same check covers `{chromatic_js_unicode}`. Missing external checkouts do not block
these checks. Omega still resolves symbols, visibility and capability
grants when building each profile.

When moving a module, update its imports, guide links and
[inventory](inventory.json) references together. The
[link checker](../tools/verification/guides.py) resolves inline relative
paths from the root README, Markdown under `docs/` and the tool READMEs.
Use plain destinations and percent-encode spaces. External URLs and
section IDs are outside this offline check. The
[package checker](../tools/verification/packages.py) checks
local file paths in unit fields such as `source`, `traversal` and
`resolver`. The `chromium` field refers to the upstream checkout.
The catalogue checks Python scripts, Python modules and Node test
entry points without importing test code. The [Python import check](../tools/verification/python_imports.py)
also resolves test modules inside `tests/`, including imports within
functions and namespace packages. For `from . import name`, use a sibling
module or an explicit package binding. Direct scripts in the top level
of `tests/` also use absolute sibling imports. The checker resolves those
paths after excluding standard library names and the optional packages in
`SCRIPT_DEPENDENCIES`. Keep this list current when adding dependencies to
direct scripts. The check leaves third-party imports
and individual names inside a referenced module to Python. Register each `*.test.mjs`
under `tests/` by its full path. Keeping the filenames explicit lets
the verifier detect missing files even when other suites still exist.
Run `python3 tools/verify.py all --list` to check the current tree and
`python3 tests/verification/packages.py -v` to exercise the checks.

The application layer assembles engine subsystems into streams, sessions and render operations. Consumers
choose capabilities and optional providers in their own build plans.

The [HTML stream](../source/subsystems/html/parser/stream.omg) requires
page memory alone. Callers with complete decoded input can parse directly
into fresh document storage. Chunked input uses the same begin, feed and
finish operations. Keep stdin, stdout, network policy and exit codes with
the caller. The CLI, hosted navigation, live origin sessions, HTTP/3 and Latin
document targets all use this parser. See [embedding HTML](html.md#embedding-html).

The [DOM](../source/subsystems/dom/tree.omg) owns node identity, byte
spans and structural links. The [HTML builder](../source/subsystems/html/parser/builder.omg)
chooses insertion sites and keeps parsing state in the parser package.
For example, the DOM stores a template's detached fragment. The HTML
parser redirects insertions into that fragment and restores the previous
mode when the template closes. Start document walks with
[`traversal::document`](../source/subsystems/dom/traversal.omg). It checks
the document root and both ends of its child list. Check `failed` before
interpreting index zero as the end. Advance with `next` and bound the
number of visits by the node count. Only the
[tree diagnostic](../source/application/dump.omg) explicitly walks
detached contents. Safe post-parse DOM mutations and LCA dirty-flag
invalidation live in [`mutate.omg`](../source/subsystems/dom/mutate.omg)
(preserving shared byte spans from parser formatting clones and enforcing
WHATWG hierarchy constraints), and pure bounded capture/target/bubble
dispatch lives in [`events.omg`](../source/subsystems/dom/events.omg).

The [JavaScript test plan](../tests/omega/javascript/build.omg) owns the
scanner, parser and corpus probe profiles. Imports within this
package start at `tests/omega/javascript/`. Keep its test programs out
of the parent build so that parser changes can be checked independently
of other test programs. Only the probes receive input and output services.
[Regular expression tests](../tests/omega/javascript/regexp/) separate
literal scanning from pattern recognition. Pattern and escape checks
use separate profiles so every failure code fits in a process exit byte.
Keep zero for success.

The [JavaScript scanner](javascript.md) borrows decoded UTF-8 and
returns token spans and diagnostics. The parser owns lexical goals and
strictness. The engine needs no process services or sibling checkout.
The optional [Unicode target](../targets/javascript/) binds Strings
providers for names, lexical lookahead, property escapes and raw
UTF-8 characters inside quoted expression operands. Keep Unicode
tables in Strings and language rules in [the engine](../source/subsystems/javascript/).
The [runtime](../source/subsystems/javascript/runtime/) owns primitive
operations. It consumes values independently of parser state and has
no authority to run page scripts.

The CSS [compound matcher](../source/subsystems/css/selectors.omg) is shared
by stylesheets and [document queries](../source/subsystems/css/query.omg).
Keep the token scanner and relationship walks in
[CSS matching](../source/subsystems/css/matching/). They read DOM nodes
without acquiring storage or process services. Queries own the temporary
compound spans and allocate scratch space according to selector features.
Numeric child positions need one child row per DOM slot. Typed positions
need a separate type row per slot. When both are requested, a single
traversal populates both tables. Relative selectors use a separate
[plan](../source/subsystems/css/matching/relative_plan.omg) and flags.
Stylesheet rules retain their own selector offsets.

[HTML forms](../source/subsystems/html/forms) owns disabledness, group
membership, selectedness and constraint validation. A query builds the
form table before matching if it needs checkedness or validity. The
[session](../source/application/session.omg) keeps the capture loop and
renderer handoff separate from [command dispatch](../source/application/session/commands.omg).
The dispatcher passes read-only
[input rows](../source/subsystems/dom/input_state.omg) after a successful
projection. With no live rows, HTML derives state from markup. The
[editor](../source/subsystems/input/text_field.omg) publishes only the
empty or nonempty state of the edited value to validation. CSS needs
no access to the editor or its buffers.

The [page queue](../tools/automation/page.mjs) presents one control API.
The [native driver](../tools/automation/controls/native.mjs) translates
requests into framed operations and resolves handles against a private
[control snapshot](../tools/automation/controls/snapshots.mjs). The
[Chromium driver](../tools/automation/controls/chromium.mjs) binds each
handle to an accessibility node and its DOM identity. The drivers
share an explicit [key list](../tools/automation/controls/keys.mjs).
Each session owns its transport, timeout and document lifetime. Closing
a document invalidates its control handles. Link and query handles
stay separate and grant no input access.

Shared web primitives belong in [Infra](../source/subsystems/infra/ascii.omg).
For example, the HTML tokenizer receives normalized newlines, while a
decoded attribute can contain CR. Both use the Infra definition of ASCII
whitespace, which excludes vertical tab. CSS, layout and accessibility can
use these rules without importing the tokenizer.
[Word matching](../source/subsystems/infra/words.omg) gives CSS and DOM
one rule for token boundaries. Each caller selects its case policy.
Class lookup tests every requested token against the attribute value
without allocating a token set. Its worst-case scan cost per element
is proportional to the attribute length times the number of requested
tokens, including duplicates. The session limits requests to 1,024 bytes.

The [UTF-8 scalar writer](../source/subsystems/infra/utf8.omg) takes an
output slice, offset and scalar. It returns the number of bytes written,
or zero if the scalar is invalid or the space is insufficient. Each
caller applies its own replacement rules before writing. For example,
HTML handles numeric references in the [tokenizer](../source/subsystems/html/tokenizer/reference.omg).

When a consumer needs an internal helper, first decide whether the helper
is a useful engine API or belongs in an engine-local test.

Keep build outputs, downloaded corpora and temporary experiments under
the ignored `build/` directory. Document new user workflows in the
corresponding [subsystem guide](../README.md#engine-guides). The root
README covers the quick start, agent entry point and navigation.
Group published runs by revision under `docs/verification/` and link
each report from the [verification guide](verification.md).

## Adding a target or test

Keep reusable code in the engine. The engine has no dependency on a
consumer, reference browser or optional native provider. Keep provider
bindings with the target that admits their services. Delegate only the
services needed by that dependency. The hosted, origin, origin_quic and
QUIC targets grant network services and delegate transport to Network.
Each origin build selects a numeric or DNSSEC-validated sender at compile
time. Only the DNSSEC profiles grant services to the validating resolver.
The renderer, shared navigation and fixture policy receive no network
services.

For another standalone test, add its source under the appropriate
subsystem in `tests/omega/` and register a named profile in the same
package. Use an engine-local test when a check needs private declarations.
A new external dependency or authority boundary can justify a separate
package in `targets/`. Use the existing package for another configuration
of the same target. Register the verification commands in
[the runner](../tools/verify.py) and [the inventory](inventory.json).

Run commands from the repository root. For example, to inspect and run
the standalone graphics checks for coverage compositing, use

```sh
omega build --list-profiles tests/omega/build.omg
omega build --build-dir build/tests/ink --profile ink tests/omega/build.omg </dev/null
build/tests/ink/ink_tests </dev/null
omega run --profile ink tests/omega/build.omg </dev/null
python3 tools/verify.py all --list
```

Generated test products live under `build/tests/`. Optional applications
and probes use `build/targets/`. Each build directory belongs to one
source entry. Historical verification reports preserve their original
commands and apply to the commits listed in them.
