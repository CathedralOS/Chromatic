# Package boundaries

The repository root has one Omega entry, [build.omg](../build.omg).
`omega build build.omg` produces the offline browser in `build/chromatic`.
It also works without sibling source checkouts or installed browser libraries.
The reusable package is [chromatic_engine](../source/build.omg).
Executables import its public definitions through `{chromatic_engine}`.

| Directory | Responsibility |
| --- | --- |
| [source/subsystems](../source/subsystems) | Browser algorithms and data structures. Keep policy decisions and effects explicit at their boundaries. |
| [source/application](../source/application) | Offline process entry, diagnostic output, session protocol, style and paint orchestration. |
| [source/tests](../source/tests) | White-box checks requiring private engine declarations. |
| [targets/encoding](../targets/encoding) | Label resolution, decoder selection and byte order mark policy. Strings receives no process services. |
| [targets/fixture](../targets/fixture) | Shared fixture policy, integrity checks and stylesheet discovery. No network services. |
| [targets/hosted](../targets/hosted) | HTTPS over TCP through Network, including HTTP/2 stylesheet requests. |
| [targets/javascript](../targets/javascript) | Optional Unicode identifier package. Strings supplies UTF-8 decoding and identifier properties with no process services. |
| [targets/navigation](../targets/navigation) | Shared request framing, redirect policy, same-origin styles and admission to the renderer. No network services. |
| [targets/origin](../targets/origin) | [Live HTTPS pages](origin.md) over TCP scoped to one origin, a numeric peer and a trust bundle. |
| [targets/origin_quic](../targets/origin_quic) | [Live HTTP/3](origin.md#live-http3) with explicit local and peer addresses and a separate UDP provider. |
| [targets/quic](../targets/quic) | Loopback HTTP/3 over UDP through Network with an explicit native provider. |
| [targets/text](../targets/text) | Pinned face, HarfBuzz and integrity bindings, Latin layout and painting, font probes. Pure layout, outline decoding, scan conversion and compositing live in the engine. |
| [targets/url](../targets/url) | URL corpus protocol, optional ICU provider and internationalized URL applications. Pure URL algorithms live in the engine. |
| [tests/omega](../tests/omega) | Standalone subsystem checks against the engine package. Each profile chooses one test program and its required services. |
| [tests](../tests) | Integration tests, pinned corpus runners and differential checks. |
| [tests/automation](../tests/automation) | Native session and binding tests, plus agent comparisons against pinned Chromium. |
| [tests/css](../tests/css) | Selector queries, color data, computed styles and embedded sheets. |
| [tests/javascript](../tests/javascript) | Test262 archive integrity, execution inventory and parse comparisons. |
| [tests/rendering](../tests/rendering) | Block geometry and pixel tests. The shared [capture helper](../tests/rendering/reference.py) verifies Chromium identity and batch size for queries, styles, boxes and screenshots. |
| [tests/reference](../tests/reference) | Chromium capture, session isolation, tree probes, [Firefox identity checks](../tests/reference/firefox.py) and native/Psi newline comparison. |
| [tests/url](../tests/url) | URL constructor, file and IDNA comparisons. Shared transport validates native frames and reference results. |
| [tools/automation](../tools/automation) | Agent-facing browser API with explicit backend selection and scoped handles. |
| [tools/reference](../tools/reference) | Offline Chromium fixtures and differential probes. |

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
entry points without importing test code. Register each `*.test.mjs`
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
detached contents.

The [JavaScript scanner](../source/subsystems/javascript/trivia.omg) takes
a borrowed, decoded UTF-8 source and a byte offset at the end of a token
or zero for a fresh source. Pass the entire source each time. Slicing at
the cursor would incorrectly allow another hashbang. A leading U+FEFF
is whitespace and also prevents a hashbang. Script admits
[HTML-like comments](https://tc39.es/ecma262/#sec-html-like-comments)
under Annex B. Module leaves those bytes for the token parser.

A successful scan returns the first byte after the gap and a flag for
any line terminator, including those inside block comments. Use that
flag for restricted productions and automatic semicolon insertion.
An unterminated block returns its opening slash for diagnostics. The
scanner does no decoding, allocation or I/O.

After a successful gap, pass its end to the
[punctuator scanner](../source/subsystems/javascript/punctuation.omg).
It recognizes the longest spelling at that byte. An unchanged cursor
leaves the input to another production. The parser chooses whether a
slash can start division and whether a closing brace continues a
template. The scanner never infers those choices from prior tokens.
With `a?.5:b` it recognizes only `?` and leaves `.5` for a number.
The [numeric scanner](../source/subsystems/javascript/numbers.omg)
returns a byte end, a classification and a BigInt suffix flag. The
caller supplies strictness. Legacy octal and non-octal leading zeros
stay distinct. In a non-strict script `07.x` starts with `07` and a
property dot, while `08.1` is one decimal token. Signs belong to
operators except inside an exponent. Preserve the original span for
conversion. Do not use the suffix flag or advance past an error.
At the token boundary, reject a decimal digit or an `IdentifierStart`.
The check examines a single raw or escaped character. A missing Unicode
property produces `Unsupported`. Call the optional
[numeric adapter](../targets/javascript/numbers.omg) to resolve it
through Strings. In `1π` and `1\u03c0` both spellings of π start an
identifier. Both invalidate the number. A raw combining mark can only
continue an identifier, so it remains for the next token. The rest
of the source can still be malformed.

The [Unicode escape reader](../source/subsystems/javascript/escapes.omg)
expects the offset of the initial backslash. It reads either four hex
digits after `\u` or a nonempty braced sequence up to U+10FFFF. Arbitrary
leading zeros are valid inside braces. The result retains a UTF-16
surrogate value for string literals. Never combine two such escapes
into an identifier character. An invalid result gives the first
unexpected byte or the source end.

The [string scanner](../source/subsystems/javascript/strings.omg)
reads single and double quotes from decoded UTF-8. `Ready` points one
byte past the closing quote. `Invalid` points at the offending backslash,
unescaped CR or LF, or the source end for an unclosed string. A CRLF
continuation consumes both bytes. Raw U+2028 and U+2029 are legal.
The scanner preserves the spelling and escape flags. During a directive
prologue, only an unescaped spelling can enable strict mode. Keep the
legacy flag of each preceding directive until strictness is known.
For example, `'\08'` is illegal in strict mode while `'\0'` is legal.

The [identifier scanner](../source/subsystems/javascript/identifiers.omg)
recognizes `IdentifierName`. For ASCII use `ascii`. For full Unicode,
supply the UTF-8 decoder and identifier property lookup as compile-time
arguments to `scan`. Both run without I/O. ECMAScript additions such as
the dollar sign and join controls belong to the scanner. A missing
property yields `Unsupported` even after an ASCII prefix. Never treat
that prefix as a completed name. Only `Ready` gives a usable token.
`Absent` means a different token may start here. `Invalid` reports the
start of an illegal escape or malformed encoding. Keep the escape flag
for exact keyword matching.

Pass a complete name span and its escape flag to the
[word classifier](../source/subsystems/javascript/words.omg).
It compares the decoded name case-sensitively. Both `if` and
`\u0069f` are reserved as bindings, but only the raw spelling starts
an if statement. Neither rule applies to names after a dot.
The parser supplies strict mode, module code and the Yield and Await
grammar parameters. This separates strict binding errors such as
`var eval` from valid reads of `eval`. Declaration-specific restrictions
such as `let let` still belong to the enclosing production.

The optional [Strings adapter](../targets/javascript/identifiers.omg)
connects both providers. Import
`{chromatic_js_unicode}/identifiers.omg` and call `scan(input, start)`
to recognize raw UTF-8 and escaped names with Unicode 18 properties.
It preserves source bytes and performs no normalization. See the
[registered comparison](verification.md#unicode-identifier-names).

Use the [token reader](../source/subsystems/javascript/tokens.omg)
on the full decoded UTF-8 source. Pass zero or the previous token’s
exclusive end, the Script or Module goal, the current lexical goal and
the enclosing strictness. Module code is always strict. Each call skips
trivia, records whether it crossed a line break and reads one token.
Retain the source for raw bytes at `[start, next)`. For a private name
the span includes its leading hash. Parser lookahead can rescan the
same offset with a different goal.

Stop on `End`, `Invalid` or `Unsupported`. The latter two use `next` as
a diagnostic offset. Never advance past an unsupported regular expression,
template or unresolved Unicode boundary as though it were punctuation.
The optional [token adapter](../targets/javascript/tokens.omg) exposes
the same `scan` signature with full Unicode support. For `scan_with`,
supply matching name and numeric lookahead providers.
The name reader returns offsets relative to its suffix. The token reader
checks range and forward progress before exposing them to the parser.

Run the integration checks with the `syntax` profile.

```sh
omega build --build-dir build/tests/syntax --profile syntax tests/omega/build.omg </dev/null
build/tests/syntax/syntax_tests </dev/null
omega run --profile syntax tests/omega/build.omg </dev/null
```

The standalone `lexical` profile runs without the adapter.

```sh
omega build --build-dir build/tests/lexical --profile lexical tests/omega/build.omg </dev/null
build/tests/lexical/lexical_tests </dev/null
omega run --profile lexical tests/omega/build.omg </dev/null
```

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
[session](../source/application/session.omg) passes read-only
[input rows](../source/subsystems/dom/input_state.omg) after a successful
projection. With no live rows, HTML derives state from markup. The
[editor](../source/subsystems/input/text_field.omg) publishes only the
empty or nonempty state of the edited value to validation. CSS needs
no access to the editor or its buffers.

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
