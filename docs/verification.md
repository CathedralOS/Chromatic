# Verification and measurement

Run these commands from the [project root](../README.md).

## Verification on Linux

Run one profile at a time in a clean checkout.
Use the pinned compiler with its matching library, Python 3.10+ and Node 24.
The first corpus run fetches pinned data into `build/corpus/wpt/` and
`build/corpus/html5lib/`. The [loader](../tests/corpus.py) checks SHA-256
on every read. Filenames include the expected digest. Existing flat
cache files under `build/` are reused when their contents match.
The `reference` and `all` profiles also require sandboxed Chromium at the
[inventory pin](inventory.json) and Pillow (tested with 13.0.0).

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
three. The separate [hosted](hosted.md), [DNSSEC](origin.md#dnssec),
[QUIC](hosted.md#http3-loopback-fixtures) and
[validated QUIC](origin.md#validated-quic) profiles exercise network-enabled
HTTPS fixtures. The [encoding profile](encoding.md)
checks the HTML prescan and decodes fixtures with the optional Strings package. The separate
[shaping profile](shaping.md) exercises a Linux x86-64 native
HarfBuzz boundary with pinned DejaVu Sans. Run `python3 tools/verify.py shaping`
with the documented system libraries. Add the pinned Chromium installation
and use `python3 tools/verify.py shaping-reference` to compare text widths
and glyph counts. The [outline profile](outlines.md) compares
every unhinted glyph in the pinned font with fontTools 4.61.1.
Run `python3 tools/verify.py outlines` for that optional comparison.
Run `python3 tools/verify.py latin-reference` for [document layout](latin.md)
with the same verified face, or `python3 tools/verify.py latin` without Chromium.
Use `python3 tools/verify.py latin-pixels-reference` for [Latin PNG output](latin.md#painting)
and the measured differences from Chromium. The `latin-pixels` profile
checks the same native images against the Python renderer offline.
The [coverage profile](coverage.md) tests individual glyph masks
against polygon and quadratic references with `python3 tools/verify.py coverage`.
The pure font decoder checks run under `native` and `all`. The catalogue checks all declared test commands, implementation paths and dependency edges
before execution. Each run creates a private directory under `build/` with
individual logs and a `report.json` updated after each command. A failed
build stops execution to avoid stale binaries. Other failures are recorded
and the runner continues. Any failed or unrun command fails the run.

Report totals count commands. Read the logs for case counts, known
reference differences and unsupported inputs. Matching a recorded
baseline can include known failures. For example, the
[tree inventory](html.md#native-document-trees) lists each corpus file
and separates native results from the pinned Chromium differences.
Use `python3 -m tests.html.trees --backend chromium` for a strict comparison
or add `--check-baseline` to check the exact expected set of mismatches.
The [native and Psi query suite](../tests/css/queries.py) runs with
`python3 -m tests.css.queries -v`. Run
`python3 -m tests.css.query_blink -v` for the corresponding
[local Chromium comparisons](../tests/css/query_blink.py).
The [static selector comparison](rendering.md#static-wpt-selector-cases)
reports unsupported rows separately from cases needing extra setup.
The [pin verification](verification/73c1f5b/README.md) records focused
checks on Chromatic `60fef72`, including the network and encoding profiles.
The [124-command run at 6033387](verification/6033387/README.md)
passed 123 commands. Two Psi cases in the DOM suite timed out and
passed separately. The report preserves the original failure.
The [combined Omega 91593256 run](verification/085de5a/README.md)
passed all 121 commands on the Chromatic `18684b7` snapshot. Its evidence
separates command outcomes from case counts and known divergences.
The [earlier Omega 91593256 evaluation](verification/897d8ea/README.md) records
117 of 119 commands passing on an earlier snapshot, two timed-out suites
that passed separately and the hosted and HTTP/3 results.
The [100-command run at 8565195](verification/8565195/README.md) covers
Ahem layout, ICU and a separate hosted HTTPS profile.
The [84-command run at 5ed1e80](verification/5ed1e80/README.md) records
the first complete inventory run with the pure URL constructors. See also
the [57-command run at 966be24](verification/966be24/README.md) and the
[first full inventory run](verification/e05713d/README.md). Each report
covers only the listed revision and links to raw screenshot measurements
where available.

## Upstream file changes

The [comparison command](../tests/verification/drift.py) hashes tracked
files at a specified Git commit without running them, changing pins or
writing the corpus cache. The normal verification profiles run only
[offline tests](../tests/verification/upstream.py) of the comparison logic.
A live comparison uses HTTPS access to raw.githubusercontent.com.

Reproduce the [inventory](inventory.json) sample with these commands.

```sh
python3 -m tests.verification.drift chromium --against adff52f4fe668b0613128218bf9a74aae97aecb5
python3 -m tests.verification.drift wpt --against 33cad22735ee5a834e3c4ea81683b9a2c6dd3b83
python3 -m tests.verification.drift html5lib --against c5495c539ca8a79c3c5107f5f14010bcff9a35d5
python3 -m tests.verification.drift whatwg_entities --against 283a3531a61106d07d9a7d9fb3e6f3b9bfd33d70
```

Each command emits JSON with both revisions, per-file SHA-256 results
and counts. Exit 0 means all bytes matched. Exit 1 reports changed
content. Exit 2 indicates an incomplete comparison or invalid input.
A 404 can indicate a missing revision or file. Each path is counted
once, and each response is limited to 16 MiB.

The sample found no changes in 64 WPT files, 16 html5lib files or the
WHATWG entity table. The latter two projects were still at their pins.
All three tracked Blink parser files changed, so the first command
returns 1. This measures only the selected files. It cannot detect
new upstream tests or establish a behavior change.

When qualifying a new reference binary, recheck the following changes.

* [Input preprocessing](https://github.com/chromium/chromium/blob/adff52f4fe668b0613128218bf9a74aae97aecb5/third_party/blink/renderer/core/html/parser/input_stream_preprocessor.h)
  exposes the pending newline flag. Exercise CRLF split across reads.
* [Tokenization](https://github.com/chromium/chromium/blob/adff52f4fe668b0613128218bf9a74aae97aecb5/third_party/blink/renderer/core/html/parser/html_tokenizer.cc)
  adds feature-gated vector scanning. Compare short and long script
  data, raw text and attribute values containing CR, LF and NUL.
* [Tree construction](https://github.com/chromium/chromium/blob/adff52f4fe668b0613128218bf9a74aae97aecb5/third_party/blink/renderer/core/html/parser/html_tree_builder.cc)
  adds a switch for whitespace-only frameset eligibility. Revisit
  [the replacement character cases](plan.md#nul-handling) with the
  candidate's feature configuration recorded.

## Test262 inventory

The optional [Test262 index](../tests/javascript/test262.py) counts the
ECMAScript inputs and required execution modes. This profile only reads
metadata. It does not run JavaScript, extract archive members to disk or
grant a browser access to a test host.

Use the normal verification environment with PyYAML 6.0.3 and LibYAML.

```sh
python3 -m pip install PyYAML==6.0.3
python3 tools/verify.py test262-index
```

The first run downloads the [pinned archive](https://github.com/tc39/test262/tree/3bdf15a6e251c469fea90cc613486b84272785a7).
Every run verifies the compressed bytes, the BSD-3-Clause
[license](https://github.com/tc39/test262/blob/3bdf15a6e251c469fea90cc613486b84272785a7/LICENSE)
and the [execution rules](https://github.com/tc39/test262/blob/3bdf15a6e251c469fea90cc613486b84272785a7/INTERPRETING.md).
A change in archive packaging also requires review. The runner only
publishes `build/corpus/test262/index.jsonl` after checking the counts
and digest in the [inventory](inventory.json). Each row retains the
source path and SHA-256, flags, features, harness includes, execution
modes and any expected exception type and phase.

The 54,112 test files yield **103,972 variants**. Indexing assigns no execution credit.
A test normally runs twice. Module, raw and explicit strictness flags
select a single run. Two modules also carry the raw flag. Each counts
once as a module and retains its raw flag for harness setup.

| Mode | Variants |
| --- | ---: |
| Non-strict script | 52,552 |
| Strict script | 50,543 |
| Module | 847 |
| Raw script | 30 |

Of these, 94,907 expect normal completion. Expected exceptions account
for 8,965 parse or early errors, 34 resolution errors and 66 runtime
errors. A parse rejection cannot satisfy a runtime expectation.

The archive includes 314 fixture files and 44 harness files outside
the test count. The 119 tests under `test/harness/` are ordinary tests.
One [using declaration test](https://github.com/tc39/test262/blob/3bdf15a6e251c469fea90cc613486b84272785a7/test/language/statements/using/initializer-disposed-at-end-of-each-iteration-of-forofstatementjs)
lacks the dot before `js`. Its metadata specifies both script modes.
Indexing all non-fixture files under `test/` keeps both variants visible.

## Raw Script execution

Run `python3 tools/verify.py test262-execution` with the index prerequisites
and pinned Omega toolchain. The [runner](../tests/javascript/execution.py)
selects every positive raw Script from the hash-checked index. It checks
each file digest and preserves the UTF-8 input, including line endings.
No harness, strict directive or host callback is injected. Modules and
negative expectations require separate handling. Each native and Psi
probe gets identical inputs and has no browser connection.

| Outcome | Variants |
| --- | ---: |
| Normal completion | 4 |
| Unsupported | 1 |
| Failed or skipped | 0 |
| Unrun | 103,967 |
| Total | 103,972 |

The four passes are hashbang tests. One contains no statements and
three contain an empty block following a line terminator (CR, U+2028
or U+2029). All four yield Undefined. The [fifth Script](https://github.com/tc39/test262/blob/3bdf15a6e251c469fea90cc613486b84272785a7/test/language/comments/hashbang/use-strict.js)
needs a `with` statement at byte 378. Record that outcome as unsupported
and retain the filename and offset. A positive Script that reports
a syntax error, throws or exhausts its budget fails. Separately, 70
synthetic controls check primitive results, empty completions, automatic
semicolons, throws, unsupported forms, diagnostics and isolation. The
runner requires native and Psi to agree on all 75 responses. Page script execution remains disabled.

## Test262 Script parsing

Run `python3 tools/verify.py test262-reference` with the index prerequisites
and pinned Chromium. The [runner](../tests/javascript/compile.py) rebuilds
the index, checks individual source digests and sends decoded text to the
[compile adapter](../tools/reference/scripts.mjs). Strict variants get a
leading `"use strict"` directive. Sloppy and raw sources retain their
original bytes, including any leading U+FEFF. No harness or source runs.

| Pinned input | Total | Agreed | Disagreed | Skipped | Unrun |
| --- | ---: | ---: | ---: | ---: | ---: |
| Parse and early error negatives | 8,965 | 8,742 | 18 | 0 | 205 |
| Script acceptance controls | 230 | 230 | 0 | 0 | 0 |

The 205 unrun negatives need Module parsing. Controls cover every other
Script variant under `language/comments`, `annexB/language/comments`,
`language/white-space` and `language/line-terminators`. A runtime negative
in those directories must compile. Its runtime result remains unknown.
The [inventory](inventory.json) records exact changes as path, mode,
expected exception class and observed class. A null class means acceptance.
Both new and resolved differences require review.

Chromium accepted eight strict-mode uses of a call as an assignment
or update target and ten escaped spellings in resource declarations.
The [assignment target rules](https://tc39.es/ecma262/#sec-static-semantics-assignmenttargettype)
and [grammar notation](https://tc39.es/ecma262/#sec-grammar-notation)
guide the native implementation. Keep the original Test262 expectations.
These parse observations do not change the execution baseline.

### Expression syntax comparison

Run `python3 tools/verify.py expression-reference` with pinned Omega,
Chromium and the [Firefox setup](#independent-firefox-comparison).
The [generator](../tests/javascript/expressions.py) pairs all 25 supported
binary operators in flat, left-grouped and right-grouped expressions.
Another 636 cases cover six unary prefixes, including the restriction
on the left operand of exponentiation. Another 678 cases check conditional
arms, nested tests, missing operands and assignments. Another 368 cover
dynamic import arguments, nesting and assignment targets. The generator combines 24
assignment targets with 16 operators in strict and
non-strict code. The inventory pins the ordered inputs and expectations.

All three parsers accepted 3,545 cases and rejected 780 with a syntax
error, with zero disagreements, unsupported cases or skips out of 4,325
per parser. Native Omega and Chromium parse Scripts. Firefox compiles
function bodies without calling them. The corpus avoids productions that
depend on this distinction. These syntax checks do not measure precedence
in a syntax tree, runtime semantics or Test262 execution.

### Script completion comparison

Run `python3 tools/verify.py completion-reference` with the same pinned
browsers, Playwright and Omega. The [generator](../tests/javascript/primitives/scripts.mjs)
builds 217 distinct Scripts from a fixed list. There are 126 cases using
18 primitive expressions in seven contexts, 84 cases with seven line
breaks or comments, and seven empty Scripts or blocks.

Native Omega and Psi execute the original bytes. Chromium and Firefox
use indirect `eval` on these closed, declaration-free sources in an
offline blank document. The [capture code](../tests/javascript/primitives/capture.mjs)
encodes the primitive result, including the sign of zero and individual
UTF-16 units. The comparison distinguishes normal completion from a
throw of the same value. The fixture generator accepts no external input.
No Test262 source enters this reference path.

All four engines agreed on 131 normal and 86 thrown values, with zero
differences, skips or unrun cases. The [inventory](inventory.json) pins
the ordered fixtures, browser programs and Chromium outcome digest.

### Expression value comparison

Run `python3 tools/verify.py value-reference` with the same pinned tools.
The [offline generator](../tests/javascript/primitives/expressions.mjs) builds
11,279 distinct expressions. There are 14 single operands, 70 prefix cases,
4,312 binary pairs, 480 ungrouped chains, 968 grouped chains, 186 radix
cases, 198 decimal fast path cases, 52 wider decimal cases, 308 bitwise
cases, 144 remainder cases, 2,418 string cases, 185 concatenations,
616 conditionals, 108 `typeof` expressions, 504 numeric string cases,
56 whitespace cases, 136 mixed additions, 104 Number formatting cases
plus 162 comma expressions and 258 global value cases. For `undefined`,
`NaN` and `Infinity`, evaluate the plain name and both forms of Unicode
escape at each character. Each of 43 spellings appears alone, under
`typeof`, in strict equality, in nullish coalescing, in concatenation
and in division. Each of 27 operands appears in six comma
contexts covering conditional grouping, string concatenation, logical
operators, chains and `typeof`.
Each Boolean, null and undefined appears on both sides of 13 strings
and four nested operands. Add each of 52 Number expressions to an
empty string on the left and a ten-character string on the right.
The inputs include subnormals, infinities, NaN and values near powers
of ten. Twelve operations cover each of 42 numeric string spellings.
Whitespace cases put each of 25 whitespace or line terminator characters
and three lookalikes both around and inside a number.
For each of 27 primitive operands, compare the type name, a second `typeof`, a concatenated
name and the type of a selected conditional arm.
The conditional cases exercise the truth values of
14 primitives, including NaN, both zero signs and a nonempty string
containing NUL. Each pair appears with a nested conditional in the
test, the middle arm and the alternate arm.
The concatenations include all ordered pairs of 13 strings and two
groupings of eight expressions with discarded temporaries.
The remainder pairs span subnormals to
the largest finite dividend and include negative exact multiples.
Bitwise cases check truncation toward zero, sign extension, large operands
and the low five bits of shift counts. The radix cases cover exact values, ties
in each rounding direction, distant nonzero bits and the midpoint for
overflow to infinity. Decimal cases include each net exponent from −22
to 22 and integer coefficients at the exact conversion boundary.
Wider inputs include both signed zero and infinity, very long coefficients,
very large exponents, subnormals and midpoints with distant nonzero tails. The four invalid mixtures of
coalescing and logical operators are left to the syntax comparison.

The [driver](../tests/javascript/values.py) checks the source and batch
hashes and runs the same fixtures in Chromium, Firefox, native Omega and
Psi. The browser probes use offline blank pages with page scripts
disabled. Only generated expressions enter the reference evaluations.
The [value probe](../tests/omega/javascript/probes/value.omg) uses the
same [batch reader](../tests/omega/javascript/probes/batch.omg) as the
Script syntax probe. Each expression gets 256 nodes, 128 frames and
8,192 UTF-16 slots. String results have tag 8, an eight-byte unit
count and that many big-endian UTF-16 code units. Mixed addition can
produce more units than the source byte length. The probe still limits
the result to 8,192 units. The two browser
probes use `charCodeAt` to report the identical units in hex. This
preserves NUL, isolated surrogate escapes and supplementary pairs.
The runner rejects truncated or trailing bytes and oversized counts.

Compare types before comparing values. Preserve binary64 bits including
negative zero and both infinities. Count all NaN payloads as the same
JavaScript value. A case passes only if all four results agree. Check
the Chromium result digest separately so that a change shared by all
engines also triggers review. The report records failed sources and all
four outcomes. An unexpected syntax error, unsupported operand or
capacity limit fails the case. This measures a closed expression subset
and contributes zero Test262 execution cases.

The same command runs an independent [rounding check](../tests/javascript/rounding.py)
against the native probe. For each of 2,047 finite nonnegative exponent
fields, take the first and last significands as lower endpoints. Form the
exact midpoint to the next value using integers, then test one decimal
unit below, at and above that midpoint. The even endpoint wins at a tie.
For the largest finite value the upper result is infinity. The resulting
12,282 cases use neither a browser nor a host decimal-to-float parser
to derive expectations. Report these counts separately from the four-way
comparison.

A second [native check](../tests/javascript/remainders.py) covers 12,282
remainders. For each finite exponent field, take one positive and one
negative dividend and three divisors. Express both magnitudes as integer
multiples of the smallest positive subnormal. Compute their integer
remainder and restore the dividend sign, including on zero. Check the
full returned bit pattern.

A third [native check](../tests/javascript/formatting.py) covers 12,282
Number spellings. For each finite exponent field, select six significands
with alternating signs and supply 31 significant digits in scientific
notation. CPython supplies independent shortest round-trip digits.
Adjust the decimal point, exponent style and zero sign to ECMAScript
rules, then compare the entire UTF-16 result.

To isolate arithmetic cost, build the optional native
[remainder timing probe](../tests/omega/javascript/runtime/remainder_range.omg).
It runs 65,536 large exponent gaps without parsing source or reading
input. It checks that the sum of the result bits is 2,154,180,279.
Reproduce this sum with integers and run the same profile on each revision.

```sh
python3 -c 'print(sum((((1 << 53) - 1 - i) << 2045) % (2*i + 3) for i in range(1, 65537)))'
omega build --build-dir build/tests/range --profile remainder_range tests/omega/javascript/build.omg </dev/null
time build/tests/range/remainder_range </dev/null
```

Alternate the binaries on one CPU after warming up each. Report
the median process CPU time separately from expression evaluation.
The sum is a quick check. Use the integer case comparisons above
to verify individual results.

On Linux x86-64 (Xeon Platinum 8573C, Omega `91593256`), the
[scaled subtraction baseline](https://github.com/CathedralOS/Chromatic/commit/7c28bab)
took 6.60 seconds of CPU time for this probe. The 11-bit reduction
took 0.45 seconds. Each number is the median of five measured runs
after one warmup, alternating order and using the same logical CPU.
This input deliberately exercises the maximum scale gap. A separate
native run of the 12,282 decimal-spelled remainder cases including
parsing took 6.08 and 5.98 seconds respectively (seven runs each).
That difference was within the observed run-to-run variation.

### Regular expression syntax comparison

Run `python3 tools/verify.py pattern-reference` with the same pinned tools
as the [expression comparison](#expression-syntax-comparison). The
[generator](../tests/javascript/patterns.py) combines atoms, assertions
and quantifiers in legacy, Unicode and UnicodeSets modes. It also checks
528 lookaround cases, 241 character escape cases, 508 bracket classes,
970 ranges with escapes, repeated quantifiers,
225 ordered pairs of decimal bounds, 66 cases
with stray delimiters, 600 combinations of scoped flags and 420 binary
property escapes outside classes. Another 630 cases use binary properties
as class members or range endpoints. The
[shared runner](../tests/javascript/syntax_reference.py) never evaluates
the generated code or matches input against a pattern.

| Grammar | Total | Agreed | Disagreed | Unsupported | Unrun |
| --- | ---: | ---: | ---: | ---: | ---: |
| Native Script | 4,780 | 4,780 | 0 | 0 | 0 |
| Chromium Script | 4,780 | 4,765 | 15 | 0 | 0 |
| Firefox FunctionBody | 4,780 | 4,765 | 15 | 0 | 0 |

Both browsers accepted the same 15 reversed ranges. The smallest
example here is `/a{2147483648,2147483647}/`. Both rejected
`/a{2147483647,2147483646}/`. The [early error rule](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/spec.html#L37281-L37286)
compares mathematical values. The generator uses Python integers and
Omega compares decimal spans. Both reject all reversed ranges. The
inventory records each browser difference by source and result.
Verification fails on a changed difference or any native discrepancy.

### Native Script recognition

Run `python3 tools/verify.py test262-native` with the [index prerequisites](#test262-inventory)
and pinned Omega. The [native runner](../tests/javascript/native.py)
uses the [same Script selection and strict-mode prefix](../tests/javascript/compile.py)
as the browser comparison. It keeps comments, harness markers and
source spelling intact. It never launches a browser or evaluates a script.

| Pinned input | Total | Agreed | Disagreed | Unsupported | Skipped | Unrun |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Parse and early error negatives | 8,965 | 2,323 | 0 | 6,437 | 0 | 205 |
| Script acceptance controls | 230 | 215 | 0 | 15 | 0 | 0 |

The 205 unrun negatives require Module grammar. Unsupported means the
[native parser](javascript.md#script-recognition) reached a production
it cannot yet decide. An expected rejection counts only when the parser
reports a syntax error. The comparison checks the outcome class. It
cannot establish that the parser detected the intended error in a file
with several errors.

The [probe](../tests/omega/javascript/probes/script.omg) accepts up to
1,024 sources per batch, each at most 8,192 bytes of UTF-8. It starts
fresh on every source. Oversized or malformed batches fail verification.
The final command log records path, mode, expectation, outcome and byte
offset for every Script input. The inventory pins a digest of those rows.
Offsets include the strict prefix when present. Psi rechecks both outcome
and offset on the two shortest inputs per observed expectation and
outcome pair, breaking ties by path and mode. These eight checks are a
separate sample. Execution coverage remains zero.

### Reduced syntax differences

With the [Firefox setup](#independent-firefox-comparison) below and
pinned Chromium, run `python3 tools/verify.py parse-reductions`.
This uses only [local examples](../tests/javascript/reductions.py).
Each engine accepts three valid controls, including ordinary `using`
and `await using` declarations, and rejects a malformed initializer.

| Example | Modes | Inputs | Chromium Script | Firefox FunctionBody |
| --- | --- | ---: | --- | --- |
| `f()=0`, updates and loop targets | strict | 8 | accepts | SyntaxError |
| `{\u0075sing a=null}`, escaped loop and async declarations | sloppy and strict | 10 | accepts | SyntaxError |

Firefox compiles the fixed strings with the Function constructor and
never calls the functions. The grammar differs from Script, so use
these results as supporting evidence for the two specific rules.
Keep them separate from Test262 counts. Both probes run offline with
page scripts disabled.

### Literal comparison

Run `python3 tools/verify.py literal-reference` with the [Firefox setup](#independent-firefox-comparison), pinned Chromium and Omega.
The [generator](../tests/javascript/literals.py) supplies 707 distinct numeric
spellings in sloppy and strict modes. Each candidate starts with a
digit or a decimal point and digit. The generator avoids expressions
such as `0x1e+2`, which parses as addition. Both browser probes wrap
one candidate in parentheses without executing it.

The [Omega probe](../tests/omega/javascript/literal_probe.omg) accepts
a spelling only if the probe accounts for the whole input. The native
executable and Psi each emit a pair of status bytes per spelling.
The probe checks framing separately and preserves unsupported results.
All four paths agree on 1,414 numeric cases. They accept 225 sloppy and 171 strict
inputs and reject 1,018.

The same command checks 362 quoted strings in both modes. These include
both delimiters, embedded NUL, raw and escaped line terminators,
decimal and octal escapes, and incomplete or out-of-range Unicode
escapes. All four paths agree on 724 string cases. Each accepts
392 and rejects 332.

The third group checks 109 [template spellings](javascript.md#template-literals)
in tagged and untagged contexts. The generator puts each body in a
whole template and on either side of a fixed `${0}` substitution.
It also includes five unterminated inputs. The probe handles only the
exact digit zero in a substitution. Other expressions remain unsupported.
All four paths agree on 218 cases. They accept 44 untagged templates and
104 tagged templates and reject 70 cases. The tag is never called.

The previous `numeric-reference` command also runs all three groups.

The inventory pins input and native result digests separately per group.
This compares syntax only and gives no evidence of string values, number
conversion, rounding, BigInt arithmetic or Test262 execution.

## Unicode identifier names

Use the [pinned Strings checkout](encoding.md) alongside Chromatic.
Run `python3 tools/verify.py javascript-unicode` to compare six
[name and token checks](../targets/javascript/tests/names.omg), three
[string value checks](../targets/javascript/tests/values.omg), four
[Script checks](../targets/javascript/tests/scripts.omg) and one
[radix check](../targets/javascript/tests/radix.omg) in native Omega
and Psi. The radix check compares 12 integer conversions against the
Strings parser within its unsigned 64-bit range. The Script checks cover 32 accepted Scripts, 30 exact syntax error
offsets and one explicit unsupported outcome. They include property
escapes in classes, raw UTF-8 ranges, UTF-16 surrogate order and invalid
UTF-8. The older `unicode-identifiers` command selects the same suite.
The value tests cover raw and escaped non-ASCII characters, surrogate
pairs, isolated surrogate escapes, line separators, invalid UTF-8 and
a one-unit output buffer. A template tail checks raw and cooked values
across a supplementary character and both Unicode line separators.

For identifier scanning, the optional package tests 11 raw inputs, nine escaped
names, four malformed UTF-8 sequences and 12 numeric boundaries.
Five integration assertions cover a mixed token stream and an invalid
starting character. Eight flag boundaries distinguish raw continuation
characters from delimiters and escapes. These checks cover token
spans and error positions, including U+3FC3F at the end of the Unicode
18 Small Seal range. They do not decide keyword legality or evaluate
a script.

The separate `parse-reductions` profile checks
[40 declarations](../tests/javascript/identifier_reference.py)
against the [Unicode 18 properties](https://www.unicode.org/Public/18.0.0/ucd/DerivedCoreProperties.txt).
Each of ten characters appears alone and after `a`, both raw and in
a Unicode escape. Chromium parses Script and Firefox parses FunctionBody.
Each agrees with 32 expectations. Both reject U+3D000 and U+3FC3F in all
four positions and spellings, accounting for eight differences per
engine. For example, both reject `var \u{3d000};`. The UCD lists
U+3D000 through U+3FC3F inclusive in both `ID_Start` and `ID_Continue`.
Retain the Unicode 18 boundary and recheck at the next browser update.
These browser-only counts are separate from the Omega checks.

## Independent Firefox comparison

The optional `gecko-reference` profile compares native document queries
with Firefox on the same [mixed namespace fixtures](../tests/css/foreign.py)
and [control fixtures](../tests/css/form_cases.py)
used for the [Chromium comparison](rendering.md#document-queries).
It also checks [keyboard focus](../tests/reference/focus.py) in both
directions at the maximum signed 32-bit tab index and its neighbors.
This separate check covers six transitions and three reflected values.
See the [reverse traversal divergence](controls.md#keyboard-focus-order).
Use Debian 13 x86-64 and the usual Omega toolchain. The following
commands install Playwright into an isolated environment and fetch
its Firefox build.

```sh
python3 -m venv build/gecko-venv
. build/gecko-venv/bin/activate
python3 -m pip install playwright==1.62.0
python3 -m playwright install firefox
python3 tools/verify.py gecko-reference
```

The runner checks the executable and `libxul.so` digests plus the
reported Firefox version. It uses a fresh offline page per fixture.
Page scripts stay disabled. The test harness reads ordered positions
through Playwright. The [inventory](inventory.json) records the pin
and expected counts. This profile runs separately from `all`.
The report counts all differences as failed comparisons. The baseline
check requires both the recorded totals and the exact ordered results
on both sides of each [known difference](rendering.md#document-queries).
A fixed difference therefore also requires review.

## Headless reference

Run the [Chromium adapter](../tools/reference/README.md) explicitly on a trusted static fixture. This Node 24 tool is separate from the native engine. The comparison suite requires the exact Chromium version and CDP revision recorded in the inventory.

```sh
printf '<title>Example</title><button>Next</button>' | node tools/reference/chromium.mjs
node --test tests/reference/chromium.test.mjs tests/reference/session.test.mjs tests/reference/trees.test.mjs
node --test tests/reference/newlines.test.mjs
python3 -m tests.html.blink -v
python3 -m tests.html.trees --backend chromium --check-baseline
```

The differential test compares plain text in an explicit HTML body with the same text passed through the Omega preprocessor. The markup checks compare ordered attributes, DOCTYPE fields, processing instructions and 1,029 comment tokens against Blink DOM data in static fixtures. A browser upgrade fails the pin check until the reference is reviewed.

Processing instructions such as `<?pi>` emit a target and data. Invalid and reserved targets become comments. A known difference between stages is visible with `<?a x\0y>`, where `\0` denotes a NUL byte. The [HTML processing instruction data state](https://html.spec.whatwg.org/multipage/parsing.html#processing-instruction-data-state) appends that byte to the token. Pinned Blink exposes U+FFFD in its DOM. The comparison checks both stages, including the same replacement at the native DOM boundary.

## Native session storage

The default CLI finishes parsing and releases temporary name, tag, stack,
formatting and table buffers before starting its session loop. The loop
borrows the completed DOM. An in-memory renderer can likewise take the
tree with `|storage|::finish` after parsing. The Latin and hosted targets
manage their own lifetimes.

The [attribute benchmark](../tests/benchmarks/attributes.py) sends one
framed document and a quit command. It verifies the acknowledgement,
records peak concurrent mapped bytes and counts mappings still live
at the acknowledgement. It also checks that every mapped buffer is
released before exit. Run on Linux x86-64 with strace and a previous
build in a separate worktree.

```sh
python3 tests/benchmarks/attributes.py --session --mappings build/before/build/chromatic build/chromatic
```

The following observations use the pinned compiler with 8,192 attributes.
They cover anonymous page allocations during the session, excluding the
initial process image and stack. They do not estimate resident memory.

| Attribute pattern | Earlier ready KiB | New ready KiB | Earlier peak KiB | New peak KiB |
| --- | ---: | ---: | ---: | ---: |
| Short distinct names | 904 | 132 | 1,028 | 1,028 |
| 32-byte prefix | 1,880 | 340 | 1,880 | 1,868 |
| Cycling through 20 names | 40 | 24 | 40 | 24 |

Retiring parser storage chiefly reduces retained memory. Wide input still
needs a separate resource budget during parsing.

## Agent screenshot measurements

Build Chromatic first, then run the [probe](../tests/benchmarks/measure.py) on Linux
x86-64. The paired run uses the pinned Chromium and Pillow. Native-only
runs need Node and the Python standard library.

```sh
python3 -m tests.benchmarks.measure --backend native --repeats 1
python3 -m tests.benchmarks.measure --repeats 3 >build/agent-measurements.json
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
