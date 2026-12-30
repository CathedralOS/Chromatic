# Decoding HTML fixtures

The optional [encoding target](../targets/encoding/build.omg) reads up to
65,536 bytes of trusted input through EOF. It outputs decoded UTF-8 or sends
those same bytes to the offline PNG renderer. It performs no network
requests. It can restart once from memory. The default browser still accepts UTF-8.

| Command | Meaning of the required label | Result |
| --- | --- | --- |
| `decode-raw` | Codec | UTF-8 without signature handling |
| `decode`, `png` | Known transport charset | UTF-8 or PNG, with a leading signature taking precedence |
| `sniff` | Fallback | Initial encoding after signature detection and HTML prescan |
| `charset` | Fallback | Final encoding after checking parsed declarations |
| `html`, `html-png` | Fallback | UTF-8 or PNG using the same choice as `charset` |

Use a clean sibling checkout of [Strings](https://github.com/CathedralOS/Strings)
at the [inventory revision](inventory.json). From the Chromatic root run

```sh
python3 tools/verify.py encoding
printf '\200\201' | build/targets/encoding/encoded_document decode windows-1252
printf '<!doctype html><body style="background-color:blue">' |
  build/targets/encoding/encoded_document png utf-8 >build/encoded.png
printf '<meta charset=gbk>' | build/targets/encoding/encoded_document sniff utf-8
```

The native profile for this target checks the sibling revision and working
tree before building either executable. Run `python3 tools/verify.py encoding-reference`
to include sandboxed Chromium. Both profiles are separate from `all`.
An independent Psi smoke test uses

```sh
printf '\200\201' | omega run targets/encoding/build.omg -- decode windows-1252
```

The two input bytes decode to U+20AC and U+0081. The
[selection policy](../targets/encoding/selection.omg) uses the pinned
Strings registry for [web encoding labels](https://encoding.spec.whatwg.org/#concept-encoding-get).
It accepts 222 labels for 39 encodings. It ignores ASCII case and leading
and trailing Infra ASCII whitespace. Vertical tab and nonbreaking space
are significant. A label can contain up to 1,024 bytes including whitespace.
The core browser and its accessibility checks continue to work without
Strings. Their [label checks](../source/subsystems/encoding/labels.omg)
remain independent of this optional target.

| Family | Encodings | Labels |
| --- | ---: | ---: |
| UTF-8, UTF-16LE and UTF-16BE | 3 | 15 |
| Windows-1252 including `ascii`, `iso-8859-1` and `latin1` | 1 | 17 |
| Other indexed single-byte encodings, including both Hebrew variants | 27 | 151 |
| `x-user-defined` | 1 | 1 |
| GBK and gb18030 | 2 | 10 |
| Big5 | 1 | 5 |
| EUC-KR | 1 | 10 |
| EUC-JP, Shift_JIS and ISO-2022-JP | 3 | 13 |

The six remaining web labels name the replacement encoding. The adapter also rejects the library's ten extended
labels for CP437, UTF-32 and strict Latin-1.

HTML and TextDecoder use [the same decoder for GBK and gb18030](https://encoding.spec.whatwg.org/#gbk-decoder).
The target routes both to Strings' gb18030 decoder. This includes four-byte
sequences such as `94 39 FC 36` for U+1F600. The separate GBK encoder and
strict code-page APIs retain their own restrictions. A truncated prefix
such as `81 30` produces one U+FFFD. When the third byte is invalid,
decoding resumes at the digit, so `81 30 41` produces U+FFFD followed by
`0A`.

An unknown or unsupported explicit label fails before decoding, even for
input with a byte order mark. For document commands the adapter
consumes one leading UTF-8 or UTF-16 byte order mark, overriding a valid
fallback. The [Encoding Standard](https://encoding.spec.whatwg.org/#decode)
defines no UTF-32 signature. The bytes FF FE 00 00 decode to one U+0000.
Malformed sequences produce U+FFFD, with a single replacement for a final
UTF-16 high surrogate followed by an odd byte. The web Windows-1252 index
maps all bytes, including five C1 controls. The
[pinned Strings registry](https://github.com/CathedralOS/Strings/blob/8bc18d7102338472891a5d66a3fb8ce94ef03f814a804d5047d38fe065000c42/encodings/registry.omg)
now dispatches that label directly to the web decoder. The adapter uses
the same registry path for all supported single-byte codecs. Strings
retains separate strict and lossy APIs for other consumers.

Use `decode-raw` to test a codec without document signature detection.
For example, `FE FF` alone selects UTF-16BE and yields empty output with
`decode gbk`. The same bytes are an invalid GBK pair, so `decode-raw gbk`
produces U+FFFD. With a matching Unicode label the raw path preserves a
leading U+FEFF.

Bad arguments or excess input exit with 64. I/O errors exit with 74.
When the scanner selects a recognized but unavailable decoder, `sniff`
reports the name. The commands `charset`, `html` and `html-png` exit with
65 before writing anything if either pass selects an unavailable decoder. They never silently decode with the fallback.
Rendering inherits the offline browser's fixture limits and rejection codes.
Successful decoding alone does not guarantee a renderable document.

## HTML byte prescan

The engine can [scan undecoded HTML](../source/subsystems/html/encoding/prescan.omg)
without a Strings checkout, allocation or I/O. A caller with a complete
byte slice calls `prescan::next(input, 0)`. The window includes at most
the first 1,024 bytes. A tag must close within that window. Provide the
same input for subsequent calls.

* A UTF-16 XML prefix returns the byte order immediately.
* A `Meta` result gives a half-open label span and a resume offset. Use
  the original bytes for lookup. For an unknown label, pass the resume
  offset to `next`. A recognized encoding that lacks a decoder needs a
  separate unsupported result.
* After the last meta candidate, the scanner checks the initial XML
  declaration. An `Xml` label or `None` ends the scan.

The [attribute scanner](../source/subsystems/html/encoding/attributes.omg)
keeps the first occurrence of each relevant attribute. A direct charset
takes precedence over content, even if empty or invalid. The content path
requires `http-equiv=content-type` and uses the HTML
[charset extraction algorithm](https://html.spec.whatwg.org/multipage/urls-and-fetching.html#algorithm-for-extracting-a-character-encoding-from-a-meta-element).
This scan follows the [byte algorithm](https://html.spec.whatwg.org/multipage/parsing.html#prescan-a-byte-stream-to-determine-its-encoding)
before tokenization. The optional target retries unrecognized declarations,
maps UTF-16 declarations to UTF-8, and maps a meta declaration of
`x-user-defined` to windows-1252. The XML fallback preserves that last
encoding. A UTF-16 XML byte signature selects its actual byte order.
A transport label bypasses the scan. A byte order mark overrides either
path.

Run the [standalone tests](../tests/omega/html/prescan.omg) from the root.

```sh
omega build --build-dir build/tests/prescan --profile prescan tests/omega/build.omg </dev/null
build/tests/prescan/prescan_tests </dev/null
omega run --profile prescan tests/omega/build.omg </dev/null
```

## Confirming the encoding

The [provisional pass](../targets/encoding/restart.omg) runs only for
tentative HTML decoding. A signature, an explicit transport charset or
an active UTF-16 decoder prevents a switch. Otherwise the target feeds
the decoded text to the HTML parser in chunks of at most 4,096 bytes.
The parser normalizes newlines in scratch space. Both the input and the
decoded output retain their original line endings.

After each chunk the pass checks newly created HTML meta elements in
parser order. This avoids interpreting comments or script text as tags.
The parser has already resolved character references. Unlike the byte
prescan, an unrecognized direct label allows a pragma on the same tag.
The first recognized declaration confirms or changes the encoding. The
provisional DOM and tokenizer storage are released before any output.
A change causes one new decode from the complete original bytes. The
[restart budget](../targets/encoding/main.omg) then reaches zero, so a
later declaration cannot trigger another pass. PNG rendering starts from
the final UTF-8 bytes.

For example, compare the two decisions for a late declaration.

```sh
for mode in sniff charset; do
  printf '%1100s<meta charset=iso-8859-2>' '' |
    build/targets/encoding/encoded_document "$mode" windows-1252
  printf '\n'
done
```

The initial name is windows-1252 and the final name is ISO-8859-2.
This is the [in-memory restart](https://html.spec.whatwg.org/multipage/parsing.html#change-the-encoding)
for offline fixtures. It has no network, history or scripting effects.

## Evidence

* The two pinned html5lib encoding files contain 81 cases. With a
  windows-1252 fallback, the prescan agrees with 74 final encoding names.
  Cases 48–54 of `encoding/tests1.dat` expect ISO-8859-2. Their declarations
  begin at offsets 2,020 through 8,317, beyond the prescan window. The
  prescan retains windows-1252. Tests require this exact set of seven
  initial differences and all 81 final names to match after parsing.
* All 228 web labels are checked as meta declarations, including the
  unsupported codecs and the HTML-specific remappings.
* [Native tests](../tests/encoding/document.py) check all 256 bytes for each of 29
  single-byte decoders. The runner reads JSON data from 27 checksum-verified
  WPT indexes without executing JavaScript. ISO-8859-8-I shares the
  ISO-8859-8 index. `x-user-defined` maps its high bytes to U+F780 through
  U+F7FF. Undefined index entries produce one U+FFFD per byte.
* The WPT label table covers 228 labels for 40 encodings. Each of 222
  supported labels has 17 spelling and whitespace variants. The remaining
  six must fail explicitly. Tests cover empty input, size boundaries, invalid
  labels, BOM precedence and PNG equivalence with the UTF-8 path.
* The GB tests read 68 direct vectors and 207 range starts from the pinned
  gb18030 resources. Each runs under both labels. Another 82 GBK pointers
  check two-byte mappings. These 632 byte streams run individually to
  preserve EOF behavior. The runner extracts numbers and strings without
  evaluating the upstream JavaScript.
* [Multibyte vectors](../tests/encoding/multibyte.py) cover 500 rows
  of 256 trails across EUC-KR, Big5, Shift_JIS and both Japanese EUC
  planes. They use four pinned WPT index arrays. The four Big5 double
  mappings run separately. Another 30 streams exercise half-width kana,
  single bytes, truncated input, prefix recovery and the two EUC-JP
  introducers. The suite checks 534 streams including 128,000 trail
  combinations. An unmapped pointer followed by an ASCII byte must
  leave that byte available for decoding.
* 140 ISO-2022-JP streams cover 94 JIS X 0208 rows with all 256
  trail values, three single-byte states, all 25 pairs of valid escape
  sequences and 18 recovery cases. A trailing ESC starts a fresh escape.
  Other invalid JIS trails belong to the current pair. Adjacent valid
  switches cause an error but still change the output state.
* [Differential tests](../tests/encoding/blink.py) run 21 directed cases,
  64 deterministic byte sequences, 222 mixed-whitespace uppercase labels,
  29 full byte ranges and 1,306 raw streams for 1,642 comparisons. The
  [offline page](../tools/reference/encoding.mjs) selects the effective
  encoding by signature, then uses Chromium's `TextDecoder` to consume the
  signature for 336 document comparisons. The raw cases use the
  requested label with `ignoreBOM` enabled. This comparison covers scalar
  output. The Chromium fixtures do not test HTML encoding selection.

### Chromium differences

The pinned Chromium `TextDecoder` agrees on 1,634 of 1,642 fixtures.
A separate check with [encoding_rs 0.8.35](https://docs.rs/encoding_rs/0.8.35/encoding_rs/struct.Encoding.html#method.decode_without_bom_handling)
matched the native output for all 1,306 raw streams. This was an
independent comparison during development. No Rust library is linked
into the target.

#### Big5 double mappings

The [Big5 decoder](https://encoding.spec.whatwg.org/#big5-decoder)
requires two Unicode scalars for each of four pointers. Python’s
`big5hkscs` decoder independently confirms the four results. Pinned Chromium
returns an unpaired low surrogate as the second UTF-16 unit in each case.
The table gives hexadecimal values before any string repair.

| Input bytes | Pointer | Native scalars | Chromium UTF-16 units |
| --- | ---: | --- | --- |
| 88 62 | 1133 | 00CA 0304 | 0093 DF04 |
| 88 64 | 1135 | 00CA 030C | 0093 DF0C |
| 88 A3 | 1164 | 00EA 0304 | 00B3 DF04 |
| 88 A5 | 1166 | 00EA 030C | 00B3 DF0C |

#### ISO-2022-JP at end of input

For an incomplete escape, the [decoder](https://encoding.spec.whatwg.org/#iso-2022-jp-decoder)
restores the byte after ESC and processes it in the active output state.
In the JIS plane this leaves a truncated pair. In katakana it yields a
half-width character. Chromium instead emits the literal ASCII byte.

| Input bytes | Native scalars | Chromium scalars |
| --- | --- | --- |
| 1B 24 42 1B 24 | FFFD FFFD | FFFD 0024 |
| 1B 24 42 1B 28 | FFFD FFFD | FFFD 0028 |
| 1B 28 49 1B 24 | FFFD FF64 | FFFD 0024 |
| 1B 28 49 1B 28 | FFFD FF68 | FFFD 0028 |

Run `python3 -m tests.encoding.blink` for strict agreement. The
`encoding-reference` profile uses `--check-baseline` to require these
exact eight differences, including both outputs. A change on either side
requires review. The native index checks always require the standard
result.

## ASCII scanning benchmark

The [paired benchmark](../tests/benchmarks/encoding.py) compares two
standalone decoders. Build the same Chromatic checkout with the same
Omega compiler and library for both runs. To reproduce the Strings
comparison, first check out Strings at `e06a3a9` in the sibling directory.
From Chromatic run

```sh
omega build --build-dir build/before targets/encoding/build.omg </dev/null
git -C ../Strings switch --detach 25850d7
omega build --build-dir build/targets/encoding targets/encoding/build.omg </dev/null
python3 tests/benchmarks/encoding.py --repeats 9 build/before/encoded_document \
  build/targets/encoding/encoded_document >build/encoding-times.json
```

Each pair alternates process order after a warmup. Every output must match
Python's Windows-1252 decoding for these inputs. Results include process
startup, input, conversion and output. The report includes binary hashes,
individual wall and CPU times and median wall times. The gap counts ASCII
bytes before each `0x80` byte. These cases probe the switch from portable
scanning to AVX2 feature detection after 128 bytes. They measure neither
whole-page performance nor all possible byte distributions.

On one shared Linux x86-64 VM with processes pinned to a single CPU,
Chromatic `bbe42f0` and Omega `7a7089a`, the nine-pair medians were

| Input | Strings e06a3a9 | Strings 25850d7 |
| --- | ---: | ---: |
| 65,536 ASCII bytes | 1.92 ms | 2.10 ms |
| 8,192 bytes, gap 0 | 242.72 ms | 2.17 ms |
| gap 1 | 258.39 ms | 2.65 ms |
| gap 15 | 32.28 ms | 2.00 ms |
| gap 16 | 30.21 ms | 1.91 ms |
| gap 64 | 9.59 ms | 1.93 ms |
| gap 127 | 5.68 ms | 1.83 ms |
| gap 128 | 6.03 ms | 3.60 ms |
| gap 256 | 3.83 ms | 2.80 ms |

All gap fixtures are 8,192 input bytes. A separate 101-pair ASCII run
measured 1.97 ms and 1.96 ms. The short ASCII timings vary with process
startup. CPU feature checks can be particularly costly in a VM. These
observations carry no cross-machine performance threshold.
