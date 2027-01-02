# JavaScript syntax and values

The native [scanner](../source/subsystems/javascript/) reads decoded UTF-8
without allocation or I/O. The caller owns the source and retains it
for the lifetime of all byte spans. Page scripts remain disabled.
The scanner and parser recognize syntax. A separate
[standalone evaluator](#standalone-evaluation) computes selected literal
expressions without a JavaScript realm or access to a document.

## Reading tokens

Use the [token reader](../source/subsystems/javascript/tokens.omg)
on the full decoded UTF-8 source. Pass zero or the previous token’s
exclusive end, the Script or Module goal, the current lexical goal and
the enclosing strictness. Module code is always strict. Each call skips
trivia, records whether it crossed a line break and reads one token.
Retain the source for raw bytes at `[start, next)`. For a private name
the span includes its leading hash. Parser lookahead can rescan the
same offset with a different goal.

Stop on `End`, `Invalid` or `Unsupported`. The latter two use `next` as
a diagnostic offset. Never consume an unresolved Unicode boundary
as punctuation.
The optional [token adapter](../targets/javascript/tokens.omg) exposes
the same `scan` signature with Unicode 18 identifier properties. For `scan_with`,
supply matching providers for names, numeric lookahead and flag boundaries.
The name reader returns offsets relative to its suffix. The token reader
checks range and forward progress before exposing them to the parser.

## Whitespace, comments and punctuators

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
## Regular expression literals

After comments, the parser chooses whether a slash starts division
or a [regular expression](../source/subsystems/javascript/regexp.omg).
Under a regular expression goal the scanner ignores escaped slashes
and slashes inside character classes. Even an escaped line break
ends the scan with an error. `RegularExpression` retains the closing
slash offset. The bytes between the slashes hold the pattern and the
bytes after the second slash up to the token end hold the flags.

The [flag grammar](https://tc39.es/ecma262/#prod-RegularExpressionFlags)
uses raw identifier continuation characters. A combining mark counts
as a flag character and is invalid. A backslash ends the flags, so a
subsequent Unicode escape needs separate handling by the parser.
Reject unknown or repeated flags and the combination of `u` and `v`.
A complete token still requires a Pattern parse. For example, `/(/`
has a closing slash and no flags but an unclosed group.

The [pattern parser](../source/subsystems/javascript/parser/regexp/pattern.omg)
checks [Pattern](https://tc39.es/ecma262/#prod-Pattern) under the
legacy, Unicode (`u`) or UnicodeSets (`v`) mode selected by the flags.
It recognizes literal characters, dots, alternatives, capturing and
noncapturing groups, anchors, word boundaries, character class escapes
such as `\d`, control escapes and escaped syntax characters. The quantifiers `?`,
`*`, `+`, `{n}`, `{n,}` and `{n,m}` may have one lazy suffix.
Repeating a quantifier is an error.

The [group reader](../source/subsystems/javascript/parser/regexp/groups.omg)
distinguishes positive and negative lookahead and lookbehind from
capturing groups and scoped modifiers. Under [Annex B](https://tc39.es/ecma262/#sec-regular-expressions-patterns),
only legacy lookahead can take a quantifier. For example, `/(?=a)?/`
is valid, while `/(?=a)?/u` and `/(?<=a)?/` are invalid.
A stack records the group depths of up to 64 open assertions that
cannot take quantifiers. An additional nested assertion of that kind
returns Unsupported. Ordinary groups and legacy lookaheads consume
no slots.

The [character escape reader](../source/subsystems/javascript/parser/regexp/characters.omg)
uses the [shared hexadecimal and Unicode decoder](../source/subsystems/javascript/escapes.omg).
It accepts two hexadecimal digits after `\x`, four after `\u` and
a braced code point through U+10FFFF in either Unicode mode.
Escaped punctuation remains an atom. In legacy mode malformed hex
escapes leave the letter as an identity escape and preserve the rest
of the pattern. For example, `/\u{3}+/` repeats a quantifier, while
`/\u{3}+/u` quantifies a single code point. A control escape requires an
ASCII letter. Defer malformed legacy control escapes and legacy
octal forms. A zero escape is valid on its own.

The [class reader](../source/subsystems/javascript/parser/regexp/classes.omg)
checks ASCII characters, escapes and ranges in legacy and Unicode
modes. Only an initial caret negates the class. Empty classes, an inner
slash, a literal opening bracket and a final dash are valid. Each
range consumes both endpoints. In `[a-b-c]` the second dash is literal.
A reversed range points to its dash.

Inside a class, `\b` is backspace and `\-` is a literal dash.
Compare decoded endpoints. In Unicode mode a pair of adjacent fixed-width
surrogate escapes names a single code point. Braced escapes stay separate.
In legacy mode each surrogate is a separate UTF-16 unit. Annex B allows
a shorthand set such as `\d` at either end of a range in legacy mode and
treats the dash as literal. Unicode mode rejects that range. Under the `u` flag, property escapes
use the same resolver inside and outside classes. A property can occur
as a class member but cannot start or end a range. Defer UnicodeSets classes.

The optional Strings parser decodes raw UTF-8 class members. In legacy
mode a supplementary character contributes two UTF-16 units. The first
can end one range and the second can start another. For example,
`/[a-😀-z]/` has a reversed second range. Under `u`, the emoji ends the
first range as a single code point and the next dash is literal. Both
modes report the original byte position of an invalid range's dash.
The standalone parser defers raw non-ASCII class members.

The [counted repetition parser](../source/subsystems/javascript/parser/regexp/repetitions.omg)
compares decimal bounds after stripping leading zeros. It compares
lengths first and then digits, so counts larger than a machine word
retain their exact order. A reversed range points to the opening
brace. See the
[syntax comparison](verification.md#regular-expression-syntax-comparison)
for large bounds where both reference browsers diverge.

Under the [Annex B grammar](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/spec.html#L53983-L54000),
a malformed quantifier prefix leaves a literal opening brace. Stray
`]` and `}` are also literal in legacy mode. In either Unicode mode
these forms are syntax errors, regardless of Script strictness.

The [modifier parser](../source/subsystems/javascript/parser/regexp/modifiers.omg)
checks the [scoped modifier rules](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/spec.html#L37287-L37306)
for noncapturing groups. Each of `i`, `m` and `s` may occur once across
the enabled and disabled sets. Both `(?i-m:x)` and `(?-i:x)` are valid.
The separator in `(?-:x)` requires a flag on at least one side.
Nested groups have independent sets.

In either Unicode mode, the [property escape reader](../source/subsystems/javascript/parser/regexp/properties.omg)
checks the spelling of `\p{…}` and `\P{…}` before consulting Unicode data.
Only the six [nonbinary property names and aliases](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/table-nonbinary-unicode-properties.html)
can precede `=`. Values require ASCII letters, digits or underscores.
For example, `\p{ASCII=Y}` is invalid. In legacy mode, escaped `p`
and `P` are ordinary characters and the following braces retain their
usual quantifier rules outside classes. Inside a legacy class the braces
are literal characters.

Both parsers check [binary properties](../source/subsystems/javascript/parser/regexp/binary.omg)
against the pinned ECMAScript tables. The 98 [code point spellings](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/table-binary-unicode-properties.html)
allow either polarity with `u` or `v`. The seven [properties of strings](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/table-binary-unicode-properties-of-strings.html)
allow only positive escapes with `v`. For example, `/\p{RGI_Emoji}/v`
is valid and `/\P{RGI_Emoji}/v` is invalid. See the [Ecma terms](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/LICENSE.md)
and the table digests in the [inventory](inventory.json).

The standalone parser defers property values that need Unicode data.
The [optional Script parser](../targets/javascript/script.omg) supplies
the same Strings revision for names, lookahead and property values.
It accepts lone general categories and checks named values for
`General_Category`, `Script` and `Script_Extensions`. Names are
case-sensitive. For example, `\p{sc=Grek}` is valid and `\p{sc=grek}`
is invalid. The optional parser rejects lone names outside both the
binary and general category tables. No lookup here tests a scalar
against a property.

The parser counts open groups, validates ES2018 named capture groups
(`(?<name>...)` with `RegExpIdentifierName` escapes, duplicate-name rejection,
and `Strings` UCD `ID_Start`/`ID_Continue` checks in `targets/javascript`),
verifies `\k<name>` named backreferences (including forward references and
Annex B legacy `\k` when no named groups exist), rejects invalid Unicode-mode
ASCII-letter identity escapes, and tracks whether a quantifier can follow.
An unmatched closing parenthesis points to itself. An unclosed group
points to the closing slash. Defer numeric backreferences and other
mode-specific escapes. No matcher runs during parsing.

## Numeric literals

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

## Escapes and quoted strings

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
The scanner preserves the spelling and escape flags. Only an exact
unescaped spelling can enable strict mode.
For example, `'\08'` is illegal in strict mode while `'\0'` is legal.

## UTF-16 string values

Pass one complete quoted token, strictness and a caller-owned
`@mutable [u16]` to the [value decoder](../source/subsystems/javascript/string_value.omg).
It checks the token before writing, removes line continuations and
handles single-character, hexadecimal, Unicode and permitted legacy
escapes. The input byte length is a conservative capacity in code units.

The [raw source reader](../source/subsystems/javascript/source_text.omg)
is shared with identifiers. Its callback decodes non-ASCII UTF-8 scalars.
The standalone `defer` callback leaves these unsupported. The
[Strings adapter](../targets/javascript/string_value.omg) supplies
a complete decoder. A raw UTF-8 surrogate is invalid. An escape such
as `\uD800` contributes one UTF-16 unit. A supplementary scalar requires
two available slots before either is written.

Use the first `written` units as a value only on `Ready`. The `next`
offset counts input bytes from the opening quote. It reaches the input
end on success. On `Full`, `Invalid` or `Unsupported` it locates the
problem and the output may contain a diagnostic prefix. Retry from
the start with adequate space or an appropriate provider.

## Template literals

The [template scanner](../source/subsystems/javascript/templates.omg)
reads one part at a time. A backtick starts a whole template or a head.
After the parser consumes a substitution expression, pass the offset
before its closing brace with the `TemplateTail` or
`RegExpOrTemplateTail` goal. The brace then starts a middle or a tail.
Nested expressions and the choice of goal belong to the parser.
Each returned span includes its delimiters. Keep the original source
for raw and cooked value construction.

The parser decides whether a template is tagged. An invalid escape
records `Cooking::Undefined` with the first offending backslash. Reject
that part in an untagged template. In a tagged template the part has
an undefined cooked value. Unterminated parts fail in either context.

Pass an exact part span with delimiters to `string_value::template`
with `Mode::Raw` or `Mode::Cooked`. Both normalize literal CR and CRLF
to LF. [Raw values](https://tc39.es/ecma262/#sec-static-semantics-trv)
retain escape spellings and line continuations. Cooked values interpret
escapes and omit line continuations. A cooked result of `Undefined`
writes no units and reports the first malformed escape. The original
part is still available for a raw read. The quoted decoder’s capacity
and prefix rules also apply here.
Escaped backticks and dollar signs never open a new part.

## Directive prologues

Start a fresh [prologue](../source/subsystems/javascript/directives.omg)
with the inherited strictness of each script or function body. The
parser determines statement boundaries, including automatic semicolon
insertion. For each expression statement pass its full expression span,
excluding outer trivia and the terminator. Parentheses remain part of
the span. A line break followed by `+ value` continues the expression,
so an initial `"use strict"` in that expression has no directive effect.
Call `finish` at another statement type or the end of the body.

An exact strict directive sets both `strict` and `explicit`. Keep the
second flag for the early error on non-simple parameter lists, even
if the function inherited strictness. An escaped spelling can be a
directive but cannot enable strict mode. A legacy escape saves its
first diagnostic offset until a strict directive makes it invalid or
the prologue closes. A lexical error remains invalid after closure.

## Names and reserved words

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

## Script recognition

The [Script parser](../source/subsystems/javascript/parser/script.omg)
recognizes a subset of the [Script grammar](https://tc39.es/ecma262/#sec-scripts).
It borrows the full decoded UTF-8 input. Each call starts a new directive
prologue. It has no access to a page, realm or external services.

- Accept empty statements, expressions and nested [blocks](https://tc39.es/ecma262/#sec-block).
  A block ends the Script directive prologue. A quoted expression in
  a block cannot enable strict mode. An opening brace in an initializer
  still defers to the unsupported object literal grammar.
- An [if statement](https://tc39.es/ecma262/#sec-if-statement) needs
  a parenthesized expression. A comma can separate operands in the
  condition. An empty test or a trailing comma is invalid. Accept
  a block or empty statement in either arm and support `else if` chains.
  Only the first token after a completed consequent can be its `else`.
  For example, `if (x); else {}` is valid, while `if (x) {}; else {}`
  has an intervening statement. Defer other statement bodies.
- Track up to 128 nested braced consequents by block depth, separately
  from expression frames. At the next opening brace the parser reports
  `Unsupported`. Ordinary blocks and alternatives use no branch slots.
- A [throw statement](https://tc39.es/ecma262/#sec-throw-statement) needs
  an expression on the same line as `throw`. A line terminator inside a
  comment between them also causes a syntax error.
- A [variable statement](https://tc39.es/ecma262/#sec-variable-statement)
  has one or more identifier bindings. Each binding can have its own
  initializer. Apply strict-mode name checks to every binding.
- A comma inside a call separates arguments. Outside a call it starts
  another binding in a `var` list or continues a [comma expression](https://tc39.es/ecma262/#sec-comma-operator).
  For example, `var x = f(a, b), y = x` has two bindings. In contrast,
  `'use strict', x` is one expression and never enables strict mode.
  A trailing comma is valid in an argument list.
- An expression or initializer may be a number, quoted string, boolean,
  `null`, `this` or an identifier reference. The [grammar](../source/subsystems/javascript/parser/grammar.omg)
  also handles repeated [property access](https://tc39.es/ecma262/#sec-property-accessors)
  and calls on those expressions. Dot properties accept IdentifierName,
  including reserved words. Calls can nest and take a trailing comma
  after the last argument. Defer spread arguments and private names.
- A [dynamic import](https://tc39.es/ecma262/#prod-ImportCall)
  (including the `import.defer(...)` and `import.source(...)` phase forms)
  takes one specifier and an optional second expression for options.
  A trailing comma is valid after either argument. Reject spread,
  extra arguments and direct assignment to the result. A subsequent
  property access can be assigned to. The grammar rejects
  `new import(x).C`, `new import.defer(x)`, `new import.source(x)`,
  `import.meta` in Script goal, escaped or unknown import phase names,
  bare `import`, and static `import` declarations in Script goal.
  Parsing never requests or evaluates a module.
- A [`new` expression](https://tc39.es/ecma262/#sec-new-operator)
  accepts simple and dotted constructor names, with or without arguments.
  In `new ns.C` the dot extends the constructor name. The whole expression
  cannot be assigned to. In `new C().x` the property belongs to the result
  and can be assigned to. Whether a value is constructible is a runtime
  question. Defer computed constructors, nested `new new` prefixes,
  `new.target` and constructors that use tagged templates.
- A computed key takes an expression. Its commas stay inside the
  brackets, even in `var x = f(o[a, b], c), y`.
  An unescaped `let` at the start of a statement followed by `[`
  may introduce a declaration, so defer it even across a line break.
- [Parentheses](https://tc39.es/ecma262/#sec-grouping-operator)
  preserve a single reference. For instance, `(obj[k]) = y` is valid.
  A comma, assignment, unary prefix or binary operator at that level produces
  a value, so `(x, y) = z` is invalid. Empty parentheses `()` and trailing commas
  `(x,)` are accepted as arrow function parameter lists when immediately followed
  by `=>` on the same line, and rejected as syntax errors in ordinary grouping
  expressions.
- A [shared stack](../source/subsystems/javascript/parser/nesting.omg)
  records opening call depths for computed keys, conditions, import arguments
  and groups. It holds
  128 such delimiters at once. The next opening bracket or grouping
  parenthesis reports `Unsupported`. Ordinary calls alone use no stack slots.
- Recognize [binary expressions](../source/subsystems/javascript/parser/operators.omg)
  with arithmetic, exponentiation, shifts, bitwise, equality, relational,
  logical and coalescing operators. A binary expression cannot be an
  assignment target. Inside `a + f(x = 1)`, the argument starts its own
  expression, so its assignment is legal. Mixing `??` with `||` or `&&`
  in one chain is a syntax error. A call, computed key or parenthesized
  expression can contain an independent chain.
- Recognize `+`, `-`, `!`, `~`, `typeof` and `void` before operands. The
  [exponentiation grammar](https://tc39.es/ecma262/#sec-exp-operator)
  rejects `-x ** y` but accepts `(-x) ** y` and `x ** -y`. A prefix
  applies through calls and property accesses. The resulting unary
  expression cannot be assigned to. Defer `delete` and update expressions.
- Each arm of a [conditional expression](https://tc39.es/ecma262/#sec-conditional-operator)
  accepts an assignment. For example, `a ? b = x : c = y` is valid.
  An unparenthesized comma cannot separate the middle arm from its
  colon. Track outstanding question marks at the current delimiter and
  call depths so that `a ? f(b, c) : d` and `a ? b ? c : d : e` are valid.
  A colon starts a fresh operator chain. Defer labelled statements.
- The parser stores up to 128 simultaneous operator chains, keyed by the
  enclosing call and delimiter depths. The next nested chain reports
  `Unsupported`. More operators at the same level reuse the entry.
  Recognition checks operand placement and early errors. The
  [expression tree](#expression-trees) covers a subset of accepted Scripts.
  The [expression comparison](verification.md#expression-syntax-comparison)
  checks syntax across Omega, Chromium and Firefox.
- Each [assignment operator](https://tc39.es/ecma262/#sec-assignment-operators)
  must follow a valid target. Accept identifiers, dot properties and computed properties.
  In strict code reject an assignment to `eval` or `arguments`, including
  escaped spellings. Properties with those names are valid targets.
  An assignment can start another assignment on the right. Defer
  destructuring and direct assignments to call results.
- A [template](#template-literals) (substitution-free or with nested
  `${...}` interpolations) can start an expression or follow a tag, even across
  a line break. Only an untagged template rejects an invalid cooked escape
  across head, middle and tail spans, reporting the byte offset of its first
  bad backslash; tagged templates admit undefined cooked escapes per the
  ECMAScript 2018 Template Literal Revision. Expression lowering and the
  runtime evaluator evaluate untagged templates (including nested templates,
  CR/CRLF normalization, cooked escapes, and primitive `ToString` coercion)
  while failing closed as `Unsupported` on tagged template calls and
  non-primitive interpolation coercions.
- ES6 spread elements (`[...a]`, `f(...args)`), ES2018 object spread
  properties (`{...o}`), and function/arrow rest parameters
  (`function f(a, ...rest)`, `(a, ...rest) => ...`) are recognized, lowered
  via `Form::Spread` / `Kind::FuncRestParam`, and evaluated in the runtime.
  Array and call spread iterate arrays (turning holes into present `undefined`
  values) and strings by UTF-16 code points; object spread follows ES2018
  `CopyDataProperties` (ignoring `null`/`undefined`/primitives/functions,
  copying own enumerable properties from objects, non-hole array indices, and
  UTF-16 string code units). Non-iterable array/call spreads and destructuring
  rest patterns (`...[a]`, `...{a}`) fail closed as `Unsupported`; malformed
  spreads, trailing commas or defaults after a rest parameter, duplicate
  parameters with a rest parameter, and an explicit `'use strict'` directive
  inside a function or arrow with a rest parameter are rejected as `Invalid`.
- ES6 default function parameters (`function f(a = 1, b = a + 2)`,
  `(a = 1, ...rest) => ...`, including nested functions/arrows, templates,
  and expressions inside default initializers) are recognized, lowered via
  `Kind::FuncParamWithDefault` / `Kind::FuncParamDefault` /
  `Kind::FuncBodyStart`, and evaluated left-to-right only when the argument is
  omitted or `undefined`. Parameter bindings are pre-declared in TDZ before
  evaluating defaults (reading an uninitialized self or forward parameter fails
  closed as `Unsupported`), and body `var` declarations are hoisted into a
  separate `varEnv` (copying matching parameter values per ECMA-262 §9.2.12
  step 27). Empty defaults, duplicate parameter names with defaults, defaults
  on rest parameters, and explicit `'use strict'` directives inside functions
  or arrows with default parameters are rejected as `Invalid`; destructuring
  parameter patterns (`function f([a] = [])`, `({a} = {}) => a`) fail closed
  as `Unsupported`.
- End a statement at a semicolon, a closing block brace or EOF. A line break after a literal,
  call or uninitialized binding can also separate statements before a
  number, quoted string or name other than `in` or `instanceof`. Line
  breaks inside comments count. A numeric or quoted literal on the next
  line also ends an ordinary reference, including the last operand of
  a throw expression. Never insert inside a call argument
  list, computed key, condition or group. Bracket access can continue a quoted
  expression across a line break, preventing it from acting as a
  directive. Defer ambiguous operator continuations.
- A standalone quoted expression can enable strict mode only after its
  statement terminator is known. The next token sees the new strictness.
  A previous legacy escape can instead cause a retrospective error.

Only `Accepted` covers the entire input. `Invalid` gives the byte offset
of a known lexical or grammar error. `Unsupported` stops at an unresolved
token or production. For example, `var a = ;` lacks an initializer and
is invalid, while a destructuring declaration is unsupported. The default
entry point uses the standalone scanner. Supply the same name and
lookahead providers as the token reader to `parse_with` for Unicode names.
Use `parse_with_properties` to supply an additional property resolver.
Use `parse_with_unicode` to supply all three callbacks and the source
decoder for raw class members.
No result implies that the script was executed.

## Expression trees

Use [expression](../source/subsystems/javascript/parser/expression/lower.omg)
for one expression with an optional trailing semicolon. It validates the
entire Script first, then reads tokens again to build a tree. It supports
identifier references, `this`, numeric and quoted literals, booleans,
`null`, parentheses, unary prefixes, binary operators, conditionals,
assignments and commas. It leaves calls, property access and multiple
statements to future work. The standalone scanner determines identifier
coverage.

Provide decoded source bytes and a mutable slice of
[nodes](../source/subsystems/javascript/parser/expression/tree.omg).
Only `Ready` publishes a usable prefix. Keep the source alive for every
token span. `Invalid` and `Unsupported` carry source offsets. `Limit`
reports insufficient output space or more than 128 simultaneous
parentheses and pending operators in the tree builder. The Script
recognizer can reach its own limits before tree construction.

For `a + b * c`, the nodes in postorder are `a b c * +` with subtree
starts `0 1 2 1 0`. The final node is the root. At operator index `i`,
the final child ends at `i - 1`. For a binary operator the left child
ends at `nodes[i - 1].first - 1`. A whole subtree is contiguous, which
lets consumers skip a short-circuited operand. Exponentiation associates
to the right. Parentheses control grouping without adding nodes.

A conditional stores the span of `?` and has three children in source
order. For `a ? b : c ? d : e` the postorder is `a b c d e ? ?`.
Reading `:` finishes the middle arm of the nearest open question at
that parenthesis depth. A conditional inside either arm completes
before the outer operator. Follow the subtree starts backward twice
from the last child to locate the test in constant time.

The [comma operator](https://tc39.es/ecma262/#sec-comma-operator) binds
below the conditional. Both `a ? b : c, d` and `(a ? b : c), d` produce
`a b c ? d ,`. A chain `a, b, c` groups from the left. The evaluator
visits each operand in order, stopping on a failed evaluation. For
`'a' + ('x', 'b')` it reclaims the temporary `'x'` before decoding `'b'`.
Only the final operand supplies the result. Calls and declarations
continue to use their own comma rules in Script recognition.

Run the [tree checks](../tests/omega/javascript/expressions/tree.omg)
for precedence, equal-level associativity, exact byte spans, syntax
errors, deferred forms and capacity boundaries.

```sh
omega build --build-dir build/tests/expression_tree --profile expression_tree tests/omega/javascript/build.omg </dev/null
build/tests/expression_tree/expression_tree_tests </dev/null
omega run --profile expression_tree tests/omega/javascript/build.omg </dev/null
```

## Primitive operations

The [runtime](../source/subsystems/javascript/runtime/primitive.omg)
accepts supplied Number, Boolean, Null, Undefined and String values. It uses
Omega binary64 arithmetic for `+`, `-`, `*` and `/`. The numeric comparisons
and strict and loose equality operations cover the four nonstring types. Unary
`+` and `-` apply numeric conversion. Logical negation and `void` return
a Boolean and Undefined respectively.

[Number remainder](../source/subsystems/javascript/runtime/remainder.omg)
implements [ECMAScript %](https://tc39.es/ecma262/#sec-numeric-types-number-remainder).
Truncating a rounded floating quotient can pick the wrong multiple.
For example, `1 % 0.1` is just below 0.1. The runtime expresses both
magnitudes as integer significands times powers of two. Compute the
integer remainder at the dividend scale, then shift down to the
divisor scale in steps of up to 11 bits. Each reduction leaves at
most 53 bits, so every intermediate fits in a 64-bit word. The
largest exponent gap takes at most 186 shifts. Scale the exact
integer result by the divisor’s power of two. The dividend supplies the sign, including
for a zero result. An infinite dividend, zero divisor or NaN operand
produces NaN. A finite dividend modulo infinity survives unchanged.

The [bitwise operations](../source/subsystems/javascript/runtime/bitwise.omg)
cover `~`, `&`, `|`, `^`, `<<`, `>>` and `>>>`. Truncate toward zero and keep
the low 32 bits before applying the sign modulo 2³². Nonfinite values
and magnitudes below one produce zero. At 2⁸⁴ and above the spacing of
finite Numbers is at least 2³², so the low word is also zero. Only the
low five bits of a shift count matter. The unsigned right shift returns
an unsigned magnitude. For example, `-1 >>> 0` yields 4,294,967,295.

A String value holds a half-open range of UTF-16 code units. Pass the
same backing slice to `binary` for both operands. String comparisons
use code unit order, including lone surrogates. For example,
`'\u{1f600}' < '\ue000'` is true because the first unit is 0xd83d.
Only an empty string is falsy. A string is always distinct from a
different type under strict equality, and from null and undefined under
loose equality.

For two adjacent string spans, `+` returns the range from the first
start to the second end. The evaluator keeps the spans adjacent by
reclaiming temporary storage as soon as a comparison, unary operation
or logical branch discards its inputs. For example, in
`'a' + ('x' && 'b')`, the right branch reuses the slot that held
`'x'`. The result occupies two slots with no copy. No scalar
conversion takes place at a join, so even a surrogate pair split
between two literals survives. The primitive API reports unsupported
for nonadjacent spans, mixed-type concatenation and numeric string
coercion.

Check `keep_left` before evaluating the right operand of `&&`, `||`
or `??`. A true result preserves the left value, including its type
and zero sign. For example, `0 ?? 1` yields zero while `0 || 1` yields
one. `Unsupported` indicates that an operation or operand is outside the
implemented subset. Never convert it to JavaScript `undefined`.

The [primitive tests](../tests/omega/javascript/runtime/primitive.omg)
compare number bits, classify NaN separately and verify that unknown
operands propagate only on evaluated branches. They require no realm,
browser process, network access or page script.

```sh
omega build --build-dir build/tests/primitives --profile primitives tests/omega/javascript/build.omg </dev/null
build/tests/primitives/primitives_tests </dev/null
omega run --profile primitives tests/omega/javascript/build.omg </dev/null
```

## Script completion

The [Script evaluator](../source/subsystems/javascript/runtime/script.omg)
runs a primitive subset with bounded `var` bindings using caller-owned
nodes, frames, UTF-16 buffers and a 64-slot [environment](../source/subsystems/javascript/runtime/bindings.omg).
Recognition checks the entire Script before hoisting or running the first
statement. For example, `missing; -2 ** 3` reports a syntax error at `**`
before evaluating the unsupported name.

The [parser](../source/subsystems/javascript/parser/script.omg) records
[statement spans](../source/subsystems/javascript/parser/statement_list.omg)
in caller-owned storage during recognition. Explicit semicolons, closing
braces, end of input and automatic semicolons all use the grammar's
statement transitions. For example, `1\n2` returns two and `8\n- 4`
returns four. Quoted punctuation and comments never supply tokens.
The grammar still defers some line breaks following bare names.

An empty statement needs no span; blocks, `switch` case blocks and `for` headers
record `ScopeEnter`/`ScopeExit` markers (marked inactive at runtime when the scope
has no lexical declarations). With insufficient capacity,
the parser continues checking the Script for syntax errors, then reports
a limit for an otherwise supported Script. The probe provides 4,096
spans for at most 8,192 bytes. Each expression needs at least one byte
and every adjacent pair needs a separator. Recognition alone allocates
no statement table.

Before executing statements, a hoisting pass declares every `var` binding
across all branches as `undefined` (up to 64 live ASCII slots of at
most 64 bytes, with an 8,192-unit string pool), followed by top-level
lexical `let`/`const` declarations in the uninitialized temporal dead zone
(TDZ). Re-declaring a `var` preserves its existing slot and value.
Lexical `let` and `const` bindings are tracked per block, `switch` case block,
`for` header and `catch` body via `ScopeEnter`/`ScopeExit`/`LexDeclare`/`LexInit`
spans (up to 64 active lexical scopes), unwinding automatically on normal exit,
`break`, `continue` and `throw`. Static early-error checking in
[scopes.omg](../source/subsystems/javascript/parser/scopes.omg) diagnoses
duplicate lexical bindings, `let`/`const` vs `var` collisions (including `var`
hoisted out of nested blocks while allowing Annex B.3.5 `catch (e) { var e; }`),
`let` as a bound name in `let`/`const`, missing `const` initializers, and `const`
or strict `let` in single-statement positions as `Invalid` SyntaxErrors.
Reading or writing a lexical binding in TDZ and assigning to a `const` binding
fail closed with `Unsupported` (Error objects are not yet modeled). Initializers
(`var x = expr`, `let x = expr`, `const x = expr`) evaluate their right-hand side
before initializing the slot while preserving the previous completion value and
its live string units. Plain (`=`), compound (`+=`, `-=`, `*=`, `**=`, `/=`,
`%=`, `<<=`, `>>=`, `>>>=`, `&=`, `|=`, `^=`), short-circuiting logical
(`&&=`, `||=`, `??=`), and prefix/postfix update (`++`, `--`, with ECMAScript
`[no LineTerminator here]` ASI before postfix updates and strict target checks)
expressions write declared mutable slots, array elements/lengths, and plain
object properties; assignments to undeclared names, `undefined`/`NaN`/`Infinity`,
or non-ASCII names report `Unsupported`. Empty statements and empty blocks preserve
the previous completion. The initial result is Undefined. For example,
`1; {2;} {};` returns two, `1; var x = 2;` returns one, `1; let a = 2;` returns
one, and `1; void 0;` returns Undefined. Each new Script starts with fresh
scratch state and [initial values](../source/subsystems/javascript/runtime/bindings.omg).

A [throw statement](https://tc39.es/ecma262/#sec-throw-statement)
evaluates its operand once. A primitive result ends the Script with a
Throw completion, even when that result is Undefined. The caller keeps
the same UTF-16 buffer live for a thrown string as for a normal one.
For example, `throw 'stop'; missing` throws the string without reading
the name.

An [if statement](https://tc39.es/ecma262/#sec-if-statement) records its
condition as a `Branch` entry with a forward target and emits a forward
`Jump` before each `else` clause, supporting nested blocks, empty arms
and `else if` chains up to 128 pending branch or jump slots. At runtime,
evaluating the condition resets the completion value to Undefined per
`UpdateEmpty` and skips the unselected arm without evaluating it. For
example, `1; if (false) { missing }` yields Undefined while
`if (false) { 1 } else if (true) { 2 } else { 3 }` yields two. A `while`,
`do ... while` or `for (init; test; update)` loop emits a `Clear` span to reset
completion to Undefined on entry, evaluates conditions via `LoopBranch` or
`LoopBack` (and `for` init/update expressions via `Init`) while preserving the
previous completion value and its live string units, and supports `var`, `let`
and `const` initializations, omitted clauses, nested blocks, empty bodies,
labeled statements (up to 64 nested labels with Unicode escape normalization,
duplicate-label rejection within a function/script/static-block boundary,
single-statement declaration restrictions, and Annex B non-strict labeled
function declarations), and unlabeled or labeled `break` and `continue`
statements (diagnosing bare `break` outside loops/`switch`, bare `continue`
outside a loop, undeclared labels, or `continue label` targeting a
non-iteration statement as early SyntaxErrors, with `try`/`finally`, lexical
scope, `switch`, and multi-level `for await...of` async iterator unwinding).
`for..of` and `for..in` loops (`ForOfEnter`, `ForInEnter`, `ForIterNext` over a
16-deep iterator stack with 512 key-snapshot slots) support `var`, `let`, `const`
and simple identifier targets, `{ ... }` and `;` bodies, `break`/`continue`/
`return`/`throw` and `try`/`finally` unwinding, outer-header TDZ during RHS
evaluation (`for (let x of x)` fails closed), and fresh per-iteration lexical
environments for `let`/`const` bindings so closures capture each iteration's
value. `for..of` iterates Arrays dynamically (visiting appended elements, stopping
on truncation, yielding `undefined` for holes) and Strings by Unicode code point
(surrogate pairs as 2 UTF-16 code units), rejecting top-level comma RHS and
`for (let of ...)` / `for (async of ...)` as early SyntaxErrors and failing
closed on non-iterables; `for..in` enumerates own keys of plain Objects in
`OrdinaryOwnPropertyKeys` order (skipping properties deleted before visit),
present Array indices, UTF-16 String indices, and zero iterations on
`null`/`undefined`/primitives. Destructuring or member/index LHS targets, sloppy
Annex B `for (var x = init in ...)`, `for await`, and custom `[Symbol.iterator]`
protocols fail closed as `Unsupported`. A
`switch` statement records `SwitchEnter`/`SwitchCase`/`SwitchDefault`/`SwitchEnd`
spans and maintains a 64-deep switch stack at runtime: it saves the discriminant
in `env_units`, evaluates `case` expressions lazily in source order inside the
switch case-block lexical scope (including clauses after `default:`) using
ECMAScript `IsStrictlyEqual` (`===`), falls through matched clauses without
re-evaluating subsequent `case` expressions, diagnoses duplicate `default:`
clauses and misplaced `case`/`default` tokens as early SyntaxErrors, and unwinds
enclosing `try`/`finally`, switch and lexical scope frames on `break`, `continue`,
and `throw`. A `try`/`catch`/`finally` statement records
`TryEnter`/`TryEnd`/`CatchEnter`/`CatchEnd`/`FinallyEnd` spans and maintains a
64-deep handler stack at runtime: `catch (id)` pushes a lexical shadowing slot
(supporting Annex B.3.5 `var` re-declarations and optional parameterless
`catch {}`), `finally` runs across normal, thrown, `break`, and `continue`
exits while saving and restoring live string completion values in `env_units`,
and abrupt completions in `finally` override pending completions. Destructuring
catch parameters remain `Unsupported`.

Explicit Resource Management `using` and `await using` declarations are parsed,
validated for early errors, and executed in block, function, generator, async
function, async generator, and `for`/`for..of`/`for await..of` positions
(contextual lookahead preserving `using` as an identifier, `using[i] = v`, and
`for (using of xs)`; rejecting top-level Script placement, direct `switch`
`case`/`default` clauses, single-statement and labeled bodies, non-async
`await using`, destructuring patterns, missing initializers, `for..in`, lexical
redeclarations, and escaped keywords). At runtime, `Symbol.dispose`,
`Symbol.asyncDispose`, and `SuppressedError(error, suppressed, message)`
(inheriting from `Error` / `Error.prototype` with non-enumerable `message`,
`error`, and `suppressed` properties) are available, and `using` / `await using`
declarations perform ES2025 `AddDisposableResource` (`null`/`undefined` no-op
for `using`, microtask `await undefined` for `await using`, `Symbol.asyncDispose`
to `Symbol.dispose` fallback, getter lookup, `TypeError` on non-object or
non-callable dispose method) and LIFO disposal across normal scope exit,
`break`/`continue`, `return`, `throw`, `try`/`finally`, `for`/`for..of`/
`for await..of` iterations, and generator/async suspension (bounded to 64 active
disposal entries and 16 nested disposal tasks), chaining multiple errors into
`SuppressedError(newError, previousError, "An error was suppressed during disposal.")`.
`DisposableStack` / `AsyncDisposableStack` built-ins and TDZ/reassignment
runtime throws remain follow-up work.

Hoisted `function` declarations, anonymous and named `function` expressions
(including IIFEs and immutable per-expression NFE self-bindings per
ECMA-262 15.2.5), and ES6 arrow functions (`x => expr`, `() => expr`,
`(a, b,) => { ... }`, curried chains `a => b => ...`, parenthesized IIFEs)
with simple identifier parameter lists, postfix call
expressions (`f()`, `f(a, b,)`, nested and chained calls), `return` statements
(including `[no LineTerminator here]` ASI), direct and mutual recursion,
first-class function values (`typeof f === "function"`, unique per-evaluation
identity for `===`/`!==`/`==`/`!=`), per-function `"use strict"` directive
prologues, and heap-retained lexical closures (across function, block, and
`catch` environments) are supported up to 32 active call frames, 256 live
binding slots, and 1,024 monotonic environment IDs. Uncaptured environments
reclaim slots in O(1) on exit while environments captured by a closure remain
live behind a retained high-water mark. Static checking in
[scopes.omg](../source/subsystems/javascript/parser/scopes.omg) enforces
ECMA-262 early errors for top-level `return`, `break`/`continue` across
function boundaries, duplicate arrow parameters (always forbidden even in
sloppy mode) and duplicate strict parameters (including retroactive
`"use strict"` prologues), `[no LineTerminator here]` before `=>`,
`eval`/`arguments` strict names and parameters
(including named function expressions and arrows), `let`/`const` colliding with
formal parameters, and block-scoped `function` declarations colliding with
`let`/`const` or block-contained `var`. Returning from inside `try`/`finally`
executes in-frame `finally` blocks (allowing `finally` to override the return
or throw), and uncaught throws unwind across call frames into enclosing caller
handlers. Assigning to an NFE's immutable self-binding, invoking a
non-function, constructing with `new function() {}`, executing a block-nested
`function` declaration, or ending a Script with a function value fail closed
with `Unsupported`. Array literals (`[]`, `[1, 2,]`, elision holes `[1,,3]`, nested arrays),
computed index access (`a[i]`, `a["0"]`, `a["length"]`, string indexing `"abc"[1]`),
`.length` reads on arrays and strings, and mutable element/length assignments
(`a[i] = v`, `a[i] += v`, `a[i] ||= v`, `a.length = n` with truncation clearing)
run on a bounded per-Script heap (`64` arrays, `1,024` element slots, max index
`255`) in [heap.omg](../source/subsystems/javascript/runtime/heap.omg). Plain
object literals (`{}`, `{ a: 1, "b": 2, 0: 3, if: 4, }`, shorthand `{ a }`,
computed keys `{ [k]: v }`, nested objects/arrays), static and computed own
property reads and writes (`o.p`, `o[k]`, `o.p = v`, `o[k] += v`, `o.p ||= v`),
the `in` operator on objects and arrays (respecting sparse holes and `"length"`),
and `delete` (`delete o.p`, `delete o[k]`, `delete a[i]`, and non-reference
operands) share the same bounded heap (`64` objects, `512` live properties,
`2,048` UTF-16 key units). Both arrays and plain objects preserve reference
identity (`===`/`!==`/`==`/`!=`, `switch`), truthiness, `typeof v === "object"`,
and persistent UTF-16 keys/values in `env_units`. The parser enforces
ECMA-262 13.2.5.1 duplicate `__proto__:` early `SyntaxError`s and shorthand
`IdentifierReference` validation, and fails closed (`Unsupported`) on object
destructuring, spread properties (`{ ...o }`), methods, getters/setters,
`__proto__` prototype mutation, absent `Object.prototype` built-in lookups
(`toString`, `valueOf`, `hasOwnProperty`, `constructor`, etc.), strict-mode
`delete`, `delete` of identifier bindings or `a.length`, array spread/destructuring,
prototype methods, non-canonical array keys, invalid `.length` values, and
returning or throwing an uncaught object or array at Script exit; exceeding heap
capacity fails closed with `Limit`.
Execution is bounded to 8,192 steps per Script so
non-terminating loops and unbounded recursion fail closed with `Limit`. A later
syntax error still prevents execution. ES2020 optional chaining (`a?.b`,
`a?.#priv`, `a?.[k]`, `f?.(args)`, chained `.`/`[]`/`()` suffixes, `super.m?.()`,
and `delete a?.b` / `delete a?.[k]` / `delete a?.()`) wraps each maximal chain in
a `Form::OptChain` boundary with short-circuit unwinding (returning `undefined`,
or `true` for `delete`, without evaluating skipped keys or call arguments, while
preserving `this` receivers on method calls and respecting grouping boundaries
such as `(a?.b).c`); static early errors reject tagged templates inside optional
chains (`a?.b\`x\``), `super?.`, `new a?.b()`, assignment/update/destructuring/
`for-in`/`for-of` optional-chain targets, and `delete a?.#priv` / `delete (a?.#priv)`.
Event dispatch and page script access remain unavailable.

The [Script probe](../tests/omega/javascript/probes/value.omg) has a
separate build profile. It uses the expression wire format for normal
values and sets bit 4 of a primitive tag for a thrown value. The decoder
rejects this bit on diagnostics and on every expression-only response.
Run [the raw Script checks](verification.md#raw-script-execution)
for native and Psi results. These checks include synthetic control cases
for evaluation order, resource limits and string storage reuse.
Use [the completion comparison](verification.md#script-completion-comparison)
to check normal and thrown values against Chromium and Firefox.

## Standalone evaluation

Call [evaluate](../source/subsystems/javascript/runtime/expression.omg)
with decoded source and three mutable slices for tree nodes, pending
operations and UTF-16 code units. Reuse the node and frame slices as
soon as the call returns. For a String result, keep the unit slice
unchanged until the last read of `units[start..stop]`. No value
borrows the source. Discard scratch contents after any error.

The evaluator validates and lowers the complete expression before reading
any values. It visits children left to right. For example, `1 || missing`
returns one without looking up a name. `0 || missing` reports
`Unsupported` at the identifier. `true || -2 ** 2` reports `Invalid`
because a syntax error in a skipped operand still invalidates the source.
A skipped call remains unsupported during tree construction.

For `test ? yes : no`, the evaluator converts the test to a Boolean,
releases its temporary string storage and enters just the selected arm.
For example, `'a' + ('x' ? 'b' : 'unused')` fits in two UTF-16 slots
because the selected string replaces `'x'`. A skipped subtree still
uses tree nodes, but consumes no evaluation frames or string slots.

For [`typeof`](https://tc39.es/ecma262/#sec-typeof-operator), the
[type name writer](../source/subsystems/javascript/runtime/string_result.omg)
replaces an evaluated operand with its name in the UTF-16 buffer.
Numbers (including NaN), strings, booleans and undefined yield
`"number"`, `"string"`, `"boolean"` and `"undefined"` respectively.
The result for null is `"object"`. A nested `typeof typeof null` yields
`"string"`. The primitive `prefix` API has no output buffer and
continues to report this operation as unsupported. An unknown name
may still have a binding in a full realm. For this reason `typeof missing`
remains unsupported at the identifier in either scope.

[Literal conversion](../source/subsystems/javascript/runtime/literal.omg)
supports booleans, null and selected Number literals. Numeric separators
are allowed. Negation is a separate operation, so
`1 / -0` gives negative infinity. Use `void 0` to produce Undefined.
BigInt is deferred.

The default `evaluate` and `evaluate_with` entry points use an empty scope.
For a fresh environment without shadowing, pass `Scope::InitialValues`
to `evaluate_in` as the [comparison probe](../tests/omega/javascript/probes/value.omg)
does. The [binding lookup](../source/subsystems/javascript/runtime/bindings.omg)
resolves three [global values](https://tc39.es/ecma262/#sec-value-properties-of-the-global-object).
The names `undefined`, `NaN` and `Infinity` refer to Undefined, a Number
NaN and positive infinity. These are ordinary identifiers. An escaped
spelling such as `N\u0061N` resolves to the same value. The shared
identifier decoder preserves case and rejects a longer name even when
its first nine characters spell `undefined`. The scope grants no access to
objects or host capabilities. Declarations, shadowing and assignment
remain unsupported.

The evaluator uses the [quoted literal decoder](#utf-16-string-values)
for ASCII source and escapes. For raw non-ASCII string content,
call `evaluate` on the [optional Strings adapter](../targets/javascript/string_value.omg).
It uses the same evaluator with the Strings UTF-8 reader. For example,
`'π' === '\u03c0'` returns true. The comparison uses the original code
units without normalization, so a precomposed é and an e followed by
a combining acute accent still differ. The provider changes only how
the evaluator reads string content. The standalone grammar continues
to determine which identifiers it recognizes.
String storage grows for visited literals, type names and mixed addition.
A result can exceed the source byte length. For example, `''+!1+!1`
produces ten UTF-16 units for `falsefalse`. Exhaustion reports `Limit`
without publishing a partial value. For example, `1 || 'skip'` needs
no string storage, while `'a' === 'b'` needs two slots.

The [coercion layer](../source/subsystems/javascript/runtime/coercion.omg)
converts strings to Numbers for unary `+`, `-` and `~`, numeric binary
operations, mixed relational comparisons and loose equality with a
Number or Boolean. For example, `'2' > '10'` compares code units and
returns true, while `'2' > 10` returns false. Strict equality preserves
types.

When one operand of `+` is a string, the evaluator can convert the other
operand to decimal text, `"true"`, `"false"`, `"null"` or `"undefined"`. It checks the
combined length before writing. A suffix goes directly at the cursor.
For a prefix, the evaluator moves the live string backward from its end
to open a gap at the frame base. Nested results keep adjacent spans
and preserve individual surrogates.

The [Number formatter](../source/subsystems/javascript/runtime/number_text.omg)
writes both signs of zero as `0`. The string writer handles `NaN`,
`Infinity` and `-Infinity` directly. For each finite nonzero magnitude,
find the shortest decimal that rounds to that binary64 value. Use
fixed notation for decimal powers −6 through 20. For example, `1e-6`
becomes `0.000001`, while `1e21` becomes `1e+21`. A 25-byte scratch
buffer fits a minus sign, `0.`, five leading zeros and 17 digits.

To find the digits, [expand](../source/subsystems/infra/decimal/dyadic.omg)
the value and both adjacent rounding midpoints using integer arithmetic.
A negative power of two becomes a power of five and a shift of the
decimal point. Keep the leading 18 digits and whether any remaining
digit is nonzero. This resolves a tie even at the 17th significant digit.

The [selection step](../source/subsystems/infra/decimal/shortest.omg)
tests one to 17 digits in order. A midpoint belongs to the interval
when the binary significand is even. The lower spacing at a normal
power of two is half the upper spacing, except at the smallest normal.
If two candidates fit, take the one closer to the exact value. An
exact tie selects the even decimal coefficient. A carry can change
the decimal power before formatting.

[StringToNumber](../source/subsystems/javascript/runtime/string_number.omg)
trims ECMAScript whitespace and line terminators at both ends. An empty
result gives positive zero. Decimal strings allow signs, leading zeros
and `Infinity`. For example, `+'010'` gives ten. Radix prefixes require
an unsigned spelling. Invalid inputs such as `'+0xff'`, `'1_000'` and
`'2n'` yield NaN. The converter uses the same rounded decimal and radix
paths as literals. A trimmed input above 8,192 UTF-16 units exceeds its
scratch space and reports `Unsupported`.

The [decimal fast path](../source/subsystems/javascript/runtime/decimal.omg)
accumulates an integer coefficient up to 2⁵³, ignoring the decimal point
and separators. Subtract the number of fractional digits from the
explicit exponent. For example, `1.25e-1` gives `125 / 1000`.
For a nonzero coefficient the net exponent must be between −22 and 22.
The coefficient and scaling factor are then exactly representable in
binary64. One multiplication or division rounds the final value.
For other decimal spellings the [exact conversion](../source/subsystems/javascript/runtime/decimal_exact.omg)
counts whole digits and the signed exponent independently of separators.
[Digit placement](../source/subsystems/infra/decimal/input.omg) accounts
for leading zeros and exponent cancellation before classifying overflow
or underflow. Binary64 rounding boundaries are multiples of 2⁻¹⁰⁷⁵.
Their decimal expansions end by the 1,075th fractional position. The
converter retains 1,080 fractional places and a flag for any nonzero
digits beyond that window.

[Word conversion](../source/subsystems/infra/decimal/words.omg) uses
groups of eight decimal digits. Divide the whole part and multiply
the fractional part by 2²⁴ to emit 24 binary bits at a time.
[Final rounding](../source/subsystems/infra/decimal/round.omg) uses the
next bit and all remaining nonzero data to distinguish a tie from a
larger remainder. It selects the even significand at a tie, including
the transition from the largest subnormal to the smallest normal.
Storage stays fixed for long spellings.

[Binary, octal and hexadecimal integers](../source/subsystems/javascript/runtime/radix.omg)
can exceed 64 bits. Ignore leading zeros and separators. Keep the 53
significant bits of a Number, the following rounding bit and whether any
later bit is set. Round once to the nearest binary64 value, choosing the
even significand at a tie. A carry at the top of the exponent range can
produce infinity. The scanner decides which legacy integers are octal
and which are decimal before conversion.

The traversal uses at most two transitions per node. `Limit` covers
insufficient node or frame capacity and tree builder limits. The
[evaluator tests](../tests/omega/javascript/runtime/evaluation.omg)
check the storage boundaries and short circuits as well as results.
Run the [value comparison](verification.md#expression-value-comparison)
to check the same generated expressions across four runtimes.

```sh
omega build --build-dir build/tests/evaluation --profile evaluation tests/omega/javascript/build.omg </dev/null
build/tests/evaluation/evaluation_tests </dev/null
omega run --profile evaluation tests/omega/javascript/build.omg </dev/null
omega build --build-dir build/tests/coercion --profile coercion tests/omega/javascript/build.omg </dev/null
build/tests/coercion/coercion_tests </dev/null
omega run --profile coercion tests/omega/javascript/build.omg </dev/null
omega build --build-dir build/tests/format --profile format tests/omega/javascript/build.omg </dev/null
build/tests/format/format_tests </dev/null
omega run --profile format tests/omega/javascript/build.omg </dev/null
```

### Method calls, `this` binding and built-in methods

In isolated Script execution (`runtime/script.omg`), calling an object or array
property (`obj.m(...)`, `obj[k](...)`, `(obj.m)(...)`, `arr[0](...)`) binds
`this` in the callee's lexical environment (`runtime/bindings.omg`). Arrow
functions inherit their enclosing lexical `this`, including when returned as
closures and attached to another object. Plain calls (`f(...)`, `(0, o.m)()`)
bind `this` to `undefined` inside strict functions and fail closed as
`Unsupported` in sloppy mode or at top level (no global object is modeled).

Pure, bounded built-in methods and namespaces live in
[builtins.omg](../source/subsystems/javascript/runtime/builtins.omg) and
[math.omg](../source/subsystems/javascript/runtime/math.omg) and
execute synchronously without host I/O (shadowable by lexical/`var` bindings
and exposed only in `Scope::InitialValues`):
- `Array.prototype`: `push`, `pop`, `shift`, `unshift`, `at`, `indexOf`,
  `lastIndexOf`, `includes`, `slice`, `reverse`, `toReversed`, `with`,
  `concat`, `join`, `fill`, `copyWithin`, `flat` (bounded iterative flattening),
  and higher-order callback methods `forEach`, `map`, `flatMap`, `filter`,
  `reduce`, `reduceRight`, `some`, `every`, `find`, `findIndex`, `findLast`,
  and `findLastIndex` (re-entering the script evaluator for user functions and
  closures with `thisArg` binding, lexical `this` in arrows, `try`/`catch`
  unwinding, sparse-hole semantics, and synchronous built-in callbacks such as
  `map(String)` and `filter(Boolean)`).
- `String.prototype`: `charAt`, `charCodeAt`, `at`, `slice`, `substring`,
  `indexOf`, `lastIndexOf`, `includes`, `startsWith`, `endsWith`, `concat`,
  `repeat`, `trim`, `trimStart`/`trimLeft`, `trimEnd`/`trimRight`,
  `toLowerCase`, `toUpperCase` (ASCII-only; non-ASCII fails closed as
  `Unsupported`), `padStart`, `padEnd`, and `split` (string separators only).
- `Math` (`typeof Math === "object"`): constants `PI`, `E`, `LN2`, `LN10`,
  `LOG2E`, `LOG10E`, `SQRT2`, `SQRT1_2`, and bit-exact IEEE-754 functions
  `abs`, `floor`, `ceil`, `trunc`, `round` (ties toward `+Infinity`, `[-0.5, -0]`
  -> `-0`), `sign`, `min`, `max`, `sqrt`, `pow` (all special values, integer
  exponents including subnormal negative powers, and `±0.5`; other finite
  non-integer exponents fail closed as `Unsupported`), `imul`, and `clz32`.
- `Number`, `Array`, `Object`, `String`, `Boolean`, and globals (`isNaN`,
  `isFinite`): `Number(x)`, `Number.isNaN`, `Number.isFinite`,
  `Number.isInteger`, `Number.isSafeInteger`, `Number.{NaN,POSITIVE_INFINITY,
  NEGATIVE_INFINITY,MAX_SAFE_INTEGER,MIN_SAFE_INTEGER,EPSILON,MAX_VALUE,
  MIN_VALUE}`, `Array.isArray`, `Array.of`, `Array.from` (arrays, UTF-16
  strings with surrogate-pair splitting, array-like objects, optional `mapFn`
  and `thisArg`), `Object.keys`, `Object.values`,
  `Object.entries` (with ECMA-262 `OrdinaryOwnPropertyKeys` ascending array-index
  ordering), `Object.is`, `Object.hasOwn`, `Object.assign`, `String(x)`,
  `String.fromCharCode`, `Boolean(x)`, `isNaN(x)`, and `isFinite(x)`.
- `JSON` (`typeof JSON === "object"`, pure iterative state machines in
  [json.omg](../source/subsystems/javascript/runtime/json.omg)):
  - `JSON.parse(text[, reviver])`: strict RFC 8259 / ECMA-262 section 25.5.1
    grammar (JSON whitespace only, strict number grammar without leading zeros
    or leading `+`, exact IEEE-754 parsing including `-0`, string escapes
    including `\uXXXX` surrogate pairs and lone surrogates, nested objects and
    arrays, duplicate key overwrite, non-string `ToString` coercion, non-callable
    `reviver` ignored). Malformed JSON, callable `reviver`, and `__proto__`
    keys fail closed as `Unsupported`; nesting past depth 32 or heap/step
    exhaustion fails closed as `Limit`.
  - `JSON.stringify(value[, replacer[, space]])`: primitives (`-0` -> `"0"`,
    `NaN`/`±Infinity` -> `"null"`, top-level `undefined`/callable -> `undefined`),
    RFC 8259 string quoting with ES2019 well-formed lone-surrogate `\uXXXX`
    escaping while preserving valid surrogate pairs, arrays (holes and
    unserializable elements -> `"null"`), objects (`OrdinaryOwnPropertyKeys`
    order, unserializable properties omitted, shared non-cyclic DAG references
    supported), `replacer` array PropertyList allowlist (string/number coercion
    and deduplication), and `space` indentation (numeric clamped `0..10` or
    string truncated to 10 UTF-16 code units). Cyclic graphs, callable
    `replacer`, and callable `toJSON` methods fail closed as `Unsupported`;
    depth/output/step bounds fail closed as `Limit`.
- `RegExp` (`typeof /re/ === "object"`, pure iterative bytecode compiler and
  explicit-stack backtracking VM in
  [regexp.omg](../source/subsystems/javascript/runtime/regexp.omg)):
  - RegExp literals (`/pattern/flags`) and `RegExp(pattern[, flags])`
    (including `RegExp(re)` identity pass-through and `RegExp(re, flags)`
    cloning), with `.source` (`EscapeRegExpPattern`), `.flags` (canonical
    `dgimsuy` order), `.hasIndices`, `.global`, `.ignoreCase`, `.multiline`,
    `.dotAll`, `.unicode`, `.sticky`, `.lastIndex` (read and non-negative
    integer write), `.toString()`, `.exec(str)` (returning match arrays with
    `.index`, `.input`, `.groups` — a `null`-prototype object mapping group
    names to their captured strings or `undefined`, or `undefined` when the
    pattern has no named groups — and, when `/d` is set, `.indices` with
    `[start, end]` pairs or `undefined` and `.indices.groups` referencing the
    exact same pair arrays or `undefined`), and `.test(str)`.
  - Supported pattern constructs: literals, `.` (with `s`/`dotAll`), `^`/`$`
    (with `m`/`multiline`), `\b`/`\B`, character classes (`[...]`, `[^...]`,
    ranges, escapes, shorthands), `\d\D\w\W\s\S`, control/hex/Unicode escapes
    (`\t\n\r\f\v\0\xHH\uHHHH\cA`), alternation (`|`), capturing `(...)`,
    named capturing `(?<name>...)`, non-capturing `(?:...)` groups, numeric
    backreferences (`\1..\15` via `RegExp(...)`; literal decimal escapes remain
    deferred in the early-error parser), named backreferences (`\k<name>` with
    forward-reference support and Annex B legacy `\k` when no named groups
    exist), positive and negative lookaheads (`(?=...)`, `(?!...)`), positive
    and negative lookbehinds (`(?<=...)`, `(?<!...)` with ECMA-262 right-to-left
    evaluation, arbitrary-length bodies, captures, backreferences, and
    non-quantifiable enforcement), and greedy/lazy quantifiers (`*`, `+`, `?`,
    `{n}`, `{n,}`, `{n,m}`) with ECMA-262 capture resetting and zero-length
    empty-match loop guards.
  - String RegExp methods: `String.prototype.search`, `match` (non-global with
    `.index`/`.input`/`.groups`/`.indices` and global with zero-length advance),
    `replace` and `replaceAll` (both string and RegExp searchers with `$$`,
    `$&`, `` $` ``, `$'`, `$1..$15`, and `$<name>` substitution templates), and
    `split(re[, limit])` (with capturing-group splicing).
  - Invalid/duplicate flags, `v` flag, nested lookarounds, non-ASCII runtime
    group names, Unicode property escapes (`\p{...}`), non-ASCII `i` folding,
    surrogate `u` folding, non-global `replaceAll(re, ...)`, callable replacers,
    and non-uint32 `lastIndex` assignments fail closed as `Unsupported`;
    excessive backtracking (bounded step budget) or pattern/pool limits fail
    closed as `Limit`.
Prototype method tear-offs (`let p = arr.push`), unsupported built-ins (such as
`sort`/`toSorted`/`toSpliced` and custom iterables), non-callable callbacks,
empty `reduce`/`reduceRight` without initial value, out-of-range `with` indices,
and non-primitive coercions fail closed as `Unsupported`;
array and buffer bounds fail closed as `Limit`. Static built-in functions (for
example `let f = Math.max; f(1, 5)`) are first-class callable values.

### Destructuring binding patterns

`var`, `let`, and `const` declarations, `for..of` and `for..in` loop targets,
function and arrow parameters (including rest parameters), and `catch` clauses
support nested ES6 array and object destructuring binding patterns:
- Array patterns support elisions, trailing commas, default initializers, rest
  elements (`...id` and nested `...[a, b]`), and iterable arrays or UTF-16
  strings (code-point aware for surrogate pairs).
- Object patterns support shorthand and renamed properties, quoted/numeric/
  keyword keys, computed keys (`{[expr]: target}`), default initializers,
  `...rest` (excluding all previously read static and computed keys in
  `OrdinaryOwnPropertyKeys` order), and property reads on plain objects,
  arrays, strings, and static built-in namespaces.
- Destructuring assignment expressions (`[a, b] = [b, a]`, `({ a, b = 1 } = o)`,
  chained assignments returning the RHS value, member/index targets `o.a`/`arr[i]`,
  parenthesized simple/member targets `(a)`/`(o.x)`, and bare `for ([k, v] of ...)`
  / `for ({ a } in ...)` loop headers) use the pure ECMA-262 §13.15.5
  [AssignmentPattern validator](../source/subsystems/javascript/parser/assign_pattern.omg)
  and bounded expression frame stack. `CoverInitializedName` (`{ a = 1 }`) is
  rejected with `Invalid` whenever it escapes without an enclosing assignment
  pattern or bare `for-in`/`for-of` target.
- Syntax and early errors (missing initializers, `let` in lexical patterns,
  duplicate lexical/parameter/catch-pattern bindings, non-simple `"use strict"`
  directives, trailing commas or initializers on rest elements, nested patterns
  in object rest, parenthesized assignment patterns `([a]) = rhs`, strict-mode
  `eval`/`arguments` targets, `for-in`/`for-of` initializers) fail with `Invalid`.
- Non-iterable array targets, `null`/`undefined` object targets, TDZ reads in
  defaults, `const`/undeclared assignment targets, and unknown non-object
  prototype property reads fail closed as `Unsupported`; stack and heap
  capacities fail closed as `Limit`.

### Prototypes, constructors, and function binding

- Every heap object carries an explicit `[[Prototype]]` link (`Object.prototype`,
  `Array.prototype`, `Function.prototype`, `RegExp.prototype`, another heap
  object, or `null`) traversed up to `MAX_PROTO_DEPTH = 32` for property reads,
  `in`, `for..in` (skipping shadowed and non-enumerable keys), `instanceof`,
  and `Object.prototype.isPrototypeOf`.
- `Object.create(proto)`, `Object.getPrototypeOf(val)`, `Object.setPrototypeOf(obj, proto)`
  (with cycle rejection), `Object.prototype.hasOwnProperty`, and
  `Object.prototype.isPrototypeOf` execute against bounded heap metadata
  (`MAX_OBJECTS = 128`, `MAX_PROPS = 768`, `MAX_FUNCS = 64`,
  `MAX_BOUND_ARGS = 128`).
- `new C(...)`, bare `new C`, `new ns.C(...)`, `new C(...args)`, and built-in
  constructors (`new Object`, `new Array`, `new RegExp`) allocate a fresh
  instance with `C.prototype` (lazily initialized to `{ constructor: C }` with
  non-enumerable `constructor`, falling back to `Object.prototype` when
  `C.prototype` is not an object), bind `this`, and override the result when the
  constructor returns an object/array/function/RegExp/builtin.
- `Function` global, `Function.prototype` (callable no-op returning `undefined`),
  `Function.prototype.call`, `Function.prototype.apply` (arrays, array-like
  objects, and `null`/`undefined`), and `Function.prototype.bind` (partial
  application, chaining, `new` overriding bound `this`, `instanceof` unwrapping
  bound targets, and bound callbacks in `Array.prototype` iteration methods) run
  purely in the bounded runtime.
- `new` on arrows, class methods, or non-constructors, prototype cycles,
  non-object/non-null `Object.create` prototypes, non-callable `instanceof`
  targets, `__proto__`, parenthesized/nested `new (expr)` / `new new C()`
  grammar forms, and accessors remain explicitly `Unsupported`.

### ES6 classes, inheritance, and `super`

- Class declarations (`class A [extends Base] { ... }`) and anonymous or named
  class expressions (`class [Name] [extends Base] { ... }`) are parsed and
  evaluated purely in strict mode per ECMA-262 §14.5:
  - Lexical TDZ declaration binding (mutable outside, immutable `const` inside
    the class body for both declarations and named expressions).
  - Non-enumerable prototype methods, non-enumerable `static` methods, own
    static properties (`A.x = ...`, `Object.keys`/`values`/`entries`/`hasOwn`
    on functions and classes), contextual method names (`static`, `get`, `set`,
    `async`, `constructor`), and empty `;` class elements.
  - Default base and derived constructors, `extends` with classes, functions,
    `Object`, `null`, or arbitrary `LeftHandSideExpression`s (including nested
    class expressions), setting both `[[Prototype]]` of `Sub.prototype` and
    `[[Prototype]]` of `Sub` (enabling static method inheritance).
  - `super(...)` constructor calls (including inside nested blocks, `try`/`catch`,
    and arrow functions via `env_this_owner` indirection, with TDZ `this` checks,
    double-`super()` rejection, derived return-value validation, and `new.target`
    prototype propagation), plus `super.prop` and `super[key]` property reads
    and method calls on both instance and static home objects.
- Early errors (duplicate `constructor`, `static prototype`, `super()` outside
  derived constructors, `super.prop` outside methods, strict-mode syntax inside
  class bodies, missing declaration identifier) fail with `Invalid`.
- Class fields, private `#names`, `static {}` blocks, `get`/`set` accessors,
  `async`/`*` methods, computed method names, calling a class without `new`,
  constructing a class method with `new`, reassigning non-writable `C.prototype`,
  and runtime `super` / `this` TDZ errors fail closed as `Unsupported`.

### Error and NativeError objects

- `Error`, `TypeError`, `ReferenceError`, `RangeError`, `SyntaxError`,
  `URIError`, and `EvalError` constructors are callable both with and without
  `new` per ECMA-262 §20.5:
  - Prototype hierarchy: `Object.getPrototypeOf(NativeError) === Error`,
    `Object.getPrototypeOf(Error) === Function.prototype`,
    `Object.getPrototypeOf(NativeError.prototype) === Error.prototype`, and
    `Object.getPrototypeOf(Error.prototype) === Object.prototype`.
  - Own `message` (non-enumerable, created only when argument `0` is not
    `undefined`), ES2022 `InstallErrorCause` (`{ cause }` non-enumerable own
    property when present on an object options argument), prototype defaults
    `.name` / `.message` / `.constructor`, and `Error.prototype.toString()`
    per ECMA-262 §20.5.3.4 (failing closed as `Unsupported` on primitive `this`).
  - Full ES6 `class CustomError extends Error` and `extends NativeError`
    subclassing (both default derived constructors and explicit `super(...)`,
    preserving `instanceof`, `super.toString()`, and `{ cause }`).
  - `AggregateError`, `.stack` strings, and implicit engine-thrown runtime
    exceptions (which still fail closed as `Unsupported`) remain outside scope.

### Map and Set collections

- `Map` and `Set` constructors require `new` (calling `Map()` or `Set()` without
  `new` fails closed as `Unsupported`) and accept no argument, `null`,
  `undefined`, or a supported iterable:
  - `new Map(iterable)` populates `[key, value]` entries from arrays of
    entry objects/arrays, other `Map` instances, or `Map`/`Set` iterators
    (failing closed on non-iterable arguments or non-object entries).
  - `new Set(iterable)` populates values from arrays, strings (iterating by
    UTF-16 code point / surrogate pairs), other `Set`/`Map` instances, or
    collection iterators.
- Keys and elements use ECMA-262 `SameValueZero` equality (`NaN` matches `NaN`,
  `-0` and `+0` match and canonicalize to `+0`, strings compare by UTF-16 code
  units, objects/arrays/functions/regexps/builtins compare by identity) and
  preserve insertion order (updating an existing `Map` key keeps its slot;
  deleting and re-inserting appends at the end).
- Prototype methods and getters:
  - `Map.prototype`: `.size` (getter-only; assigning `m.size = ...` fails closed
    as `Unsupported`), `.get(key)`, `.set(key, value)`, `.has(key)`,
    `.delete(key)`, `.clear()`, `.keys()`, `.values()`, `.entries()`, and
    `.forEach(callback[, thisArg])`.
  - `Set.prototype`: `.size`, `.add(value)`, `.has(value)`, `.delete(value)`,
    `.clear()`, `.values()`, `.keys()` (strictly equal to `Set.prototype.values`),
    `.entries()`, and `.forEach(callback[, thisArg])`.
  - Collection iterators expose `.next()` returning `{ value, done }`, observe
    live additions/deletions before exhaustion, and stay permanently exhausted
    (`done: true`) once complete.
- Iteration and composition: `for..of` (including destructuring `for (const [k, v] of map)`),
  array and call spread (`[...map]`, `[...set]`, `fn(...map.keys())`),
  `Array.from(coll[, mapFn])`, `instanceof Map`/`Set`, `Object.getPrototypeOf`,
  and ES6 `class extends Map`/`Set` subclassing (default and explicit `super(...)`
  constructors) are supported.
- Bounded heap capacities (`32` collections, `512` live/tombstone entries, `32`
  collection iterators) fail closed with `Limit`; `Map.groupBy`, ES2025 `Set`
  set-theory methods, custom `[Symbol.iterator]` overrides on `Map`/`Set`
  prototypes, and incompatible `Map`/`Set` receivers (such as
  `Map.prototype.size` or `Map.prototype.get.call({}, k)`) fail closed as
  `Unsupported`.

### WeakMap and WeakSet collections

- `WeakMap` and `WeakSet` constructors require `new` (calling `WeakMap()` or
  `WeakSet()` without `new` throws `TypeError`) and accept no argument, `null`,
  `undefined`, or a supported iterable (arrays, `Map`/`Set`/collection iterators,
  or objects with `[Symbol.iterator]`; non-iterable arguments such as `{}` throw
  `TypeError`).
- Keys (`WeakMap`) and values (`WeakSet`) follow ES2023 `CanBeHeldWeakly`:
  objects, arrays, functions, `RegExp` instances, builtin objects, and
  non-registered symbols (`Symbol(...)`) are accepted; primitive values and
  registry symbols (`Symbol.for(...)`) throw `TypeError` on `set`/`add` (and
  in constructor iterables) while `get` returns `undefined` and `has`/`delete`
  return `false`.
- Prototype methods enforce receiver brand checks (non-objects and mismatched
  receivers such as `WeakMap.prototype.get.call(new WeakSet(), k)` throw
  `TypeError`):
  - `WeakMap.prototype`: `.get(key)`, `.set(key, value)` (returns `this`),
    `.has(key)`, `.delete(key)`, and `[Symbol.toStringTag] === "WeakMap"`.
  - `WeakSet.prototype`: `.add(value)` (returns `this`), `.has(value)`,
    `.delete(value)`, and `[Symbol.toStringTag] === "WeakSet"`.
- `WeakMap` and `WeakSet` instances are non-iterable (no `[Symbol.iterator]`),
  support `Object.prototype.toString` (`"[object WeakMap]"` / `"[object WeakSet]"`),
  `instanceof`, and ES6 `class extends WeakMap`/`WeakSet` subclassing. They share
  the bounded collection pool (`Limit` on overflow). Overriding
  `WeakMap.prototype.set` / `WeakSet.prototype.add` during construction,
  `IteratorClose` on infinite iterables, and ES2026 `getOrInsert*` methods are
  not implemented and fail closed.

### Property descriptors, Object integrity, and `Object.prototype.toString`

- Own data properties on plain objects track ECMA-262 `writable`, `enumerable`,
  and `configurable` attributes alongside per-object `[[Extensible]]` state:
  - `Object.defineProperty(obj, key, desc)` and `Object.defineProperties(obj, props)`
    (plus the optional `propertiesObject` argument to `Object.create(proto, props)`)
    validate and apply data descriptors per ECMA-262 §10.1.6.3 (`SameValue`
    checks on non-configurable non-writable properties, omitted attributes
    defaulting to `false` on creation, inherited descriptor fields read from
    `desc`'s prototype chain). Accessor descriptors (`get`/`set`) fail closed as
    `Unsupported`.
  - Writing to a non-writable own or inherited data property, adding properties
    to a non-extensible object, changing the prototype of a non-extensible object
    to a different value, or deleting a non-configurable own property fail closed
    as `Unsupported`.
  - `Object.getOwnPropertyDescriptor(obj, key)` and
    `Object.getOwnPropertyNames(obj)` cover objects (all own properties including
    non-enumerable in `OrdinaryOwnPropertyKeys` order), arrays (elements and
    `"length"`), strings (character indices and `"length"`), and non-nullish
    primitives.
  - Accessor properties (`get` / `set` descriptors) defined through
    `Object.defineProperty`, `Object.defineProperties`, and
    `Object.create(proto, props)` are validated per ECMA-262 §6.2.5.5 and
    §10.1.6.3 (rejecting mixed data/accessor descriptors, non-callable
    `get`/`set`, and non-configurable invariant violations, while supporting
    configurable data↔accessor conversion). `Object.getOwnPropertyDescriptor`
    and `Object.getOwnPropertyDescriptors` return `{ get, set, enumerable,
    configurable }` for accessors and `{ value, writable, enumerable,
    configurable }` for data properties. Reading a setter-only accessor yields
    `undefined`; writing to a getter-only accessor fails closed. Getters and
    setters (JS functions, closures, bound functions, and callable built-ins)
    execute with receiver `this` across dot/bracket reads and writes,
    compound/logical assignments (`+=`, `&&=`, `||=`, `??=`), prefix/postfix
    updates (`++`/`--`), method calls, `super` property lookups, prototype
    inheritance (including inherited setters on non-extensible receivers), and
    object/array assignment destructuring. `Object.freeze` and `Object.isFrozen`
    follow ECMA-262 accessor semantics. Object literal shorthand methods
    (`{ m() {} }`, quoted, numeric, and computed `[k]() {}`) and `get`/`set`
    accessors (static, quoted, numeric, and computed `[k]`), plus ES6 class
    prototype and `static` `get`/`set` accessors, are parsed with ECMA-262 early
    syntax errors (zero parameters for getters, one non-rest parameter for
    setters, unique formal parameters and directive-prologue checks on methods,
    forbidden `get`/`set constructor` and `static get`/`set prototype`) and
    installed with spec-mandated descriptors (`enumerable: true` on object
    literals, `enumerable: false` on classes), `[[HomeObject]]` for `super`
    lookups, and non-constructible method metadata. Class static accessors
    support dot/bracket reads and writes, compound/update operations, method
    calls on getter-returned functions, inheritance, and assignment
    destructuring; `Object.getOwnPropertyDescriptor` also inspects own function
    properties. Synchronous internal readers (`Object.values`, `Object.entries`,
    `Object.assign`, `JSON.stringify`, object spread/rest, declaration
    destructuring `let { a } = o`, and accessor properties on the `props` map
    passed to `Object.defineProperties`) still fail closed on accessors.
  - `Object.preventExtensions`, `Object.isExtensible`, `Object.seal`,
    `Object.isSealed`, `Object.freeze`, and `Object.isFrozen` enforce object
    integrity transitions and follow ES6+ primitive semantics.
  - `Object.fromEntries(iterable)` builds plain objects from arrays of `[k, v]`
    pairs, `Map`, and collection iterators.
  - `Object.prototype.toString()` returns exact ECMA-262 tags (`[object Undefined]`,
    `[object Null]`, `[object Boolean]`, `[object Number]`, `[object String]`,
    `[object Symbol]`, `[object Object]`, `[object Array]`, `[object Function]`,
    `[object RegExp]`, `[object Error]` via `[[ErrorData]]`, `[object Map]`,
    `[object Set]`, `[object Map Iterator]`, `[object Set Iterator]`,
    `[object Math]`, `[object JSON]`) and honors string-valued own or inherited
    `[Symbol.toStringTag]` properties, while `Object.prototype.propertyIsEnumerable(key)`
    reports own enumerability on objects, arrays, strings, and primitives.
  - ES6 `Symbol` primitives: `Symbol([description])` creates unique primitive
    values (`typeof s === "symbol"`, truthy, `===`/`==`/`Object.is`/`switch`/
    `Map`/`Set` identity, `s.description`, `s.toString()`, `s.valueOf()`,
    explicit `String(s)`, and `Symbol.prototype[Symbol.toStringTag]`), with
    `Symbol.for(key)` / `Symbol.keyFor(sym)` global registry support and all 13
    well-known symbols (`iterator`, `toStringTag`, `toPrimitive`, `hasInstance`,
    `isConcatSpreadable`, `species`, `match`, `matchAll`, `replace`, `search`,
    `split`, `unscopables`, `asyncIterator`). Symbol-keyed properties work on
    objects and functions across computed literals (data, method, `get`/`set`),
    bracket reads/writes/updates/deletes, `in`, `super[sym]`, `Object.defineProperty`,
    `Object.defineProperties`, `Object.getOwnPropertyDescriptor`,
    `Object.getOwnPropertyDescriptors`, `Object.getOwnPropertySymbols`,
    `Object.hasOwn`, `Object.assign`, `{ ...obj }`, `Object.fromEntries`,
    `Object.freeze`/`seal`, and declaration destructuring (`const { [sym]: v, ...r } = o`),
    while remaining excluded from `Object.keys`/`values`/`entries`/
    `getOwnPropertyNames`, `for...in`, and `JSON.stringify`. Non-constructible
    `new Symbol()`, implicit symbol-to-string/number coercion (`+sym`, `"" + sym`,
    `` `${sym}` ``, `Symbol(sym)`), and non-symbol `Symbol.keyFor` / prototype
    method receivers fail closed.
  - ES6 `Symbol.iterator` protocol & built-in iterators:
    `Array.prototype.values` (`=== Array.prototype[Symbol.iterator]`),
    `Array.prototype.keys`, `Array.prototype.entries`,
    `String.prototype[Symbol.iterator]` (UTF-16 surrogate-pair aware),
    `Map.prototype[Symbol.iterator]` (`=== Map.prototype.entries`), and
    `Set.prototype[Symbol.iterator]` (`=== Set.prototype.values`) return
    self-iterable iterator objects (`it[Symbol.iterator]() === it`) with
    `Symbol.toStringTag` (`"Array Iterator"`, `"String Iterator"`,
    `"Map Iterator"`, `"Set Iterator"`), live array/collection observation, and
    permanent exhaustion once `done` is `true`. Custom iterables defining own,
    inherited, or getter `[Symbol.iterator]()` returning an iterator with
    `.next()` (including user JS closures, getters on `.next`/`.done`/`.value`,
    and overridden `[Symbol.iterator]`/`.next` on `Map`/`Set`/iterators) work
    across `for...of`, array/call/`new` spread, declaration/parameter/assignment
    destructuring (lazily stopping before exhaustion on finite patterns or
    `break`), `Array.from` (preserving array-like `{ length }` fallback when
    `[Symbol.iterator]` is absent), `new Map`/`new Set` (and `extends`
    subclasses), and `Object.fromEntries`. Non-iterable targets, non-callable
    `[Symbol.iterator]`/`.next`, non-object iterator or step results, and
    incompatible receivers fail closed as `Unsupported`; iterator collection
    exceeding `MAX_ARRAY_CAP` fails closed as `Limit`. Iterator abrupt closing
    (`iterator.return()` on `break`/`throw`/early destructuring exit) and
    expression-level `({ [sym]: v } = o)` assignment destructuring remain
    unsupported and fail closed.
  - ES6 computed, quoted, and numeric class methods and accessors: class
    declarations and class expressions support computed property names
    (`[expr]()`, `static [expr]()`, `get [expr]()`, `set [expr](v)`,
    `static get [expr]()`, `static set [expr](v)`), quoted string method names
    (`'a-b'()`, `'constructor'()`, `static 'constructor'()`), and numeric
    method names (`0()`, `1.5()`, `0x10()`, `get 2()`, `static 9()`). Computed
    keys evaluate in source order after `extends` with the inner class `const`
    name binding still in TDZ, convert via `ToPropertyKey` (strings, numbers,
    booleans, `null`, `undefined`, and `Symbol`s including `[Symbol.iterator]`
    and `[Symbol.toStringTag]`), support `super[key]()` calls and nested class
    expressions / IIFEs inside keys, unwind cleanly across `try`/`catch`/
    `finally`, and install non-enumerable, writable/configurable prototype or
    static methods (computed `['constructor']()` installs a regular prototype
    method rather than the class constructor). Early errors reject duplicate
    quoted `'constructor'`, accessor `'constructor'`, static `'prototype'`,
    and empty/comma-separated computed keys (`Invalid`), while runtime
    `static ['prototype']()`, TDZ reads (`class C { [C]() {} }`), BigInt
    method names, and object computed keys fail closed as `Unsupported`.
  - ES2022 public and static class fields and static initialization blocks:
    class declarations and class expressions support initialized and
    uninitialized instance fields (`x = expr;`, `y;`), static fields
    (`static s = expr;`, `static s;`), contextual-keyword field names
    (`static`, `get`, `set`, `async` including `async\nx = 1` ASI), reserved
    word, quoted, numeric, and computed / `Symbol` field names (`['constructor']`),
    automatic semicolon insertion between class elements, and `static { ... }`
    initialization blocks. Evaluation follows ECMAScript two-phase class
    definition order: Phase 1 evaluates `extends` and all computed method/field
    keys in source order with the inner `const` class name in TDZ; Phase 2
    initializes the inner `const` class name and runs static field initializers
    and `static { ... }` blocks in exact source order with `this` and
    `[[HomeObject]]` bound to the constructor (supporting `super.prop`,
    isolated `var`/`let`/`const`/nested function scopes inside static blocks,
    and exception unwinding). Instance fields install via
    `CreateDataPropertyOrThrow` (`writable: true, enumerable: true,
    configurable: true`, bypassing prototype setters), run before constructor
    parameter defaults on base classes and immediately after `super()` on
    derived classes (across explicit, default-derived, and builtin base chains
    such as `Error`, `Map`, `Set`, and `Object`), and support `super.prop`
    reads/calls in initializers and arrow functions captured inside them.
    Early errors reject `constructor`/`'constructor'` fields, `static prototype`
    fields, `return`/`break`/`continue` in static blocks, `super()` in field
    initializers or static blocks, `ContainsArguments` (`arguments` in field
    initializers, static blocks, arrows, and nested class headers), `await`
    identifiers/bindings in static blocks (`[+Await]`, resetting in nested
    non-arrow functions and nested field initializers), `get`/`set` field
    modifiers, and unparenthesized comma initializers (`Invalid`); runtime
    `static ['prototype']` fields and Phase-1 TDZ reads fail closed as
    `Unsupported`.
  - ES2022 private class elements: class declarations and class expressions
    support instance and static private fields (`#x = expr;`, `#y;`,
    `static #s = expr;`, `static #s;`), private methods (`#m()`, `static #m()`),
    private getters and setters (`get #x()`, `set #x(v)`, `static get #x()`,
    `static set #x(v)`, paired in either order), private member reads/writes,
    compound and logical assignments (`+=`, `||=`, `&&=`, `??=`), prefix and
    postfix updates (`++`/`--`), destructuring assignment targets
    (`[this.#a] = [1]`, `({ a: this.#a } = o)`), ergonomic brand checks
    (`#x in obj`), escaped ASCII private names (`#\u0078`), nested classes
    with lexical shadowing, distinct per-class-evaluation `PrivateEnvironment`
    brands, and derived-class return-override stamping (throwing `TypeError`
    when re-stamping an object that already holds the private slot or brand).
    Private property keys stay disjoint from public `"#x"` string keys.
    Parser early errors reject `#constructor`, duplicate private names (except
    matched instance/static `get`/`set` pairs), undeclared `#name` references
    (via a bounded lexical private-name stack), `super.#x`, `delete o.#x`
    (including parenthesized `delete (o.#x)`), strict-mode `delete ident`,
    and `#name` outside the LHS of `in` (`Invalid`). Async private methods
    (`async #m()`) and heap capacity overflow (`MAX_PRIV_DESCS = 128`,
    `MAX_PRIV_SLOTS = 256`, `MAX_PRIV_BRANDS = 128`) fail closed as
    `Unsupported` or `Limit`.
  - **ES6 generators**: `function*` declarations and expressions, object and
    class generator methods (`*m()`, `static *m()`, `*[expr]()`, `*#m()`),
    `yield` and `yield*` expressions (including `[no LineTerminator here]`
    before `*` and generator-context early errors forbidding `yield` as a
    binding or in generator parameter defaults), and the generator runtime
    VM (`%GeneratorPrototype%` `.next`, `.return`, `.throw`, `[Symbol.iterator]`
    returning `this`, `[Symbol.toStringTag]` `"Generator"` / `"GeneratorFunction"`).
    Generators eagerly evaluate default/destructuring parameters, suspend and
    restore expression stacks, call arguments, lexical scopes, `try`/`catch`/
    `finally` handlers, `switch` frames, active `for..in`/`for..of` iterators,
    and destructuring frames across `yield`, propagate `.next(v)`, `.return(v)`,
    and `.throw(e)` through `finally` and `yield*` delegation, integrate with
    `for..of`/spread/destructuring/`Array.from`/`Set`/`Map`/`Object.fromEntries`,
    throw `TypeError` on `new genFn()`, re-entrant resumption, invalid receiver,
    and non-iterable `yield*`, and fail closed with `Limit` beyond the bounded
    generator pool (`MAX_GENERATORS = 8`).
  - **ES6+ `Promise`, `AggregateError`, and FIFO microtask queue**
    ([`promise.omg`](../source/subsystems/javascript/runtime/promise.omg)):
    `new Promise(executor)` (with synchronous executor invocation, one-shot
    resolving/rejecting guard, executor throw-to-rejection capture, and
    self-resolution `TypeError`), `Promise.prototype.then`, `.catch`,
    `.finally` (preserving original value/rejection while awaiting returned
    thenables and letting throws/rejections override), `Promise.resolve`,
    `Promise.reject`, `Promise.all`, `Promise.race`, `Promise.allSettled`,
    `Promise.any` (rejecting with `AggregateError`), ES2024
    `Promise.withResolvers`, `AggregateError(errors, message)`,
    `Promise.prototype[Symbol.toStringTag]` (`"Promise"`),
    `Promise[Symbol.species]`, `class Sub extends Promise`, custom thenable
    assimilation, and a bounded FIFO microtask queue drained on top-level
    completion (matching V8/ECMA-262 2-tick `resolve(promise)` and `.finally`
    ordering, unwrapping top-level settled primitive Promises to `Normal` or
    `Thrown`, and failing closed with `Unsupported` for unsettled top-level
    Promises, accessor `.then` getters, or custom `[Symbol.iterator]` inputs to
    combinators, and `Limit` beyond `MAX_PROMISES = 64`, `MAX_GUARDS = 128`,
    `MAX_REACTIONS = 128`, `MAX_JOBS = 128`, `MAX_COMBINATORS = 16`,
    `MAX_FINALLYS = 32`).
  - **ES2017 `async` functions, `async` arrows, `async` methods, and `await` (ECMA-262 §15.8 / §27.7)**:
    hoisted `async function` declarations, anonymous and named `async function` expressions, single- and
    multi-parameter `async` arrow functions (preserving `async => ...` as a synchronous arrow with parameter
    `async`), `async` object and class methods (instance, `static`, computed, and private `#method`), and
    unary `await` inside `async` bodies. Parser early errors reject `await` in `async` parameter lists and
    nested arrow parameter lists, `await` as a named `async function` expression binding, `async` class
    `constructor`, line breaks between `async` and `=>` heads, and `async function` in single-statement
    positions. The runtime returns a capability `Promise`, converts synchronous throws (including parameter
    default throws) into Promise rejections, rejects `new asyncFn()` with `TypeError`, reports
    `[object AsyncFunction]` without an own `.prototype`, suspends and resumes full expression and control-flow
    stacks (`try`/`catch`/`finally`, loops, `switch`, closures) across `await` using recyclable bounded slots
    (`MAX_GENERATORS = 8`) with cached native resume callbacks, and preserves ES2019 single-tick microtask
    ordering for native Promises.
  - **ES2018 async generators and `for await...of`:** supports `async function*` declarations and expressions,
    object and class `async *m()` methods (instance, static, computed, and private), `AsyncGenerator.prototype`
    (`.next()`, `.return()`, `.throw()`, `[Symbol.asyncIterator]()`, `[Symbol.toStringTag]`), bounded FIFO
    request queueing (`AGEN_MAX_QUEUE = 16`), awaited `yield` and `return` expressions, `yield*` delegation
    across both async and sync iterables, and `for await (... of ...)` loops inside async functions and async
    generators with `AsyncIteratorClose` on `break` (including across `try`/`finally`). Async generators remain
    bounded by `MAX_GENERATORS = 8` and fail closed with `Result::Limit` when the request queue or generator
    slot pool is exhausted.
  - **Braceless single-statement control-flow bodies (`if`/`else`/`while`/`do-while`/`for`/`for-in`/`for-of`/`for await...of`)**:
    supports arbitrary nested single-statement bodies (up to 64 nested synthetic single-statement frames),
    ECMA-262 dangling-`else` binding, flat `else if` chains, `do <stmt> while (<cond>)` with automatic
    semicolon insertion after the condition, ASI termination before `}` / EOF / newline / `else` / `while`,
    and `try`/`catch`/`finally` and `switch` inside single-statement loop bodies. Early SyntaxErrors reject
    disallowed declarations in single-statement positions (`const`, `class`, `async function`, `async function*`,
    `function*`, `function` in loop bodies or strict `if`/`else`, lexical `let` declarations and `let[`
    lookahead) while preserving sloppy-mode `let` expression statements and Annex B.3.4 sloppy `if`/`else`
    function declarations.

## Verification

Run the Script grammar cases with the `parser` profile.

```sh
omega build --build-dir build/tests/parser --profile parser tests/omega/javascript/build.omg </dev/null
build/tests/parser/parser_tests </dev/null
omega run --profile parser tests/omega/javascript/build.omg </dev/null
```

Run the [operator and nesting cases](../tests/omega/javascript/expressions/operators.omg)
and the [constructor and import cases](../tests/omega/javascript/expressions/calls.omg)
as separate profiles. Each uses a nonzero exit status to identify a failing
case. The `u8` status keeps these numbers within the process exit range.

```sh
omega build --build-dir build/tests/expressions --profile expressions tests/omega/javascript/build.omg </dev/null
build/tests/expressions/expressions_tests </dev/null
omega run --profile expressions tests/omega/javascript/build.omg </dev/null
omega build --build-dir build/tests/calls --profile calls tests/omega/javascript/build.omg </dev/null
build/tests/calls/calls_tests </dev/null
omega run --profile calls tests/omega/javascript/build.omg </dev/null
```

Run the [statement cases](../tests/omega/javascript/statements.omg) with their own profile.

```sh
omega build --build-dir build/tests/statements --profile statements tests/omega/javascript/build.omg </dev/null
build/tests/statements/statements_tests </dev/null
omega run --profile statements tests/omega/javascript/build.omg </dev/null
```

The [pattern tests](../tests/omega/javascript/regexp/patterns.omg) check
groups, assertions and quantifiers. The [escape tests](../tests/omega/javascript/regexp/escapes.omg)
cover property values and their interaction with the pattern mode.

```sh
omega build --build-dir build/tests/patterns --profile patterns tests/omega/javascript/build.omg </dev/null
build/tests/patterns/patterns_tests </dev/null
omega run --profile patterns tests/omega/javascript/build.omg </dev/null

omega build --build-dir build/tests/pattern_escapes --profile pattern_escapes tests/omega/javascript/build.omg </dev/null
build/tests/pattern_escapes/pattern_escapes_tests </dev/null
omega run --profile pattern_escapes tests/omega/javascript/build.omg </dev/null
```

Run scanner integration checks with the `syntax` profile.

```sh
omega build --build-dir build/tests/syntax --profile syntax tests/omega/javascript/build.omg </dev/null
build/tests/syntax/syntax_tests </dev/null
omega run --profile syntax tests/omega/javascript/build.omg </dev/null
```

The standalone `lexical` profile runs without the adapter.

```sh
omega build --build-dir build/tests/lexical --profile lexical tests/omega/javascript/build.omg </dev/null
build/tests/lexical/lexical_tests </dev/null
omega run --profile lexical tests/omega/javascript/build.omg </dev/null
```

Run `python3 tools/verify.py javascript-unicode` with the
[pinned Strings checkout](encoding.md) to exercise the optional package.
See [Unicode identifier names](verification.md#unicode-identifier-names)
for the independent browser checks and known Unicode version differences.
See [literal comparison](verification.md#literal-comparison)
for the separate numeric, string and template syntax results. None of these checks
counts as [Test262 execution](verification.md#test262-inventory).
