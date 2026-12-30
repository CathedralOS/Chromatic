# Decoding labelled HTML fixtures

The optional [encoding target](../targets/encoding/build.omg) reads up to
65,536 bytes of trusted input through EOF. It outputs decoded UTF-8 or sends
those same bytes to the offline PNG renderer. The label is an explicit
caller choice. The target performs no network requests, content sniffing,
meta prescan or document restart. The default browser still accepts UTF-8.

Use a clean sibling checkout of [Strings](https://github.com/CathedralOS/Strings)
at the [inventory revision](inventory.json). From the Chromatic root run

```sh
python3 tools/verify.py encoding
printf '\200\201' | build/targets/encoding/encoded_document decode windows-1252
printf '<!doctype html><body style="background-color:blue">' |
  build/targets/encoding/encoded_document png utf-8 >build/encoded.png
```

The native profile for this target checks the sibling revision and working
tree before building either executable. Run `python3 tools/verify.py encoding-reference`
to include sandboxed Chromium. Both profiles are separate from `all`.
An independent Psi smoke test uses

```sh
printf '\200\201' | omega run targets/encoding/build.omg -- decode windows-1252
```

The two input bytes decode to U+20AC and U+0081. The
[document adapter](../targets/encoding/document.omg) uses the pinned
Strings registry for [web encoding labels](https://encoding.spec.whatwg.org/#concept-encoding-get).
It accepts 184 labels for 32 decoders. It ignores ASCII case and leading
and trailing Infra ASCII whitespace. Vertical tab and nonbreaking space
are significant. A label can contain up to 1,024 bytes including whitespace.
The core browser and its accessibility checks continue to work without
Strings. Their [label checks](../source/subsystems/encoding/labels.omg)
remain independent of this optional target.

| Family | Decoders | Labels |
| --- | ---: | ---: |
| UTF-8, UTF-16LE and UTF-16BE | 3 | 15 |
| Windows-1252 including `ascii`, `iso-8859-1` and `latin1` | 1 | 17 |
| Other indexed single-byte encodings, including both Hebrew variants | 27 | 151 |
| `x-user-defined` | 1 | 1 |

The 44 remaining web labels name seven multibyte encodings and the
replacement encoding. The adapter also rejects the library's ten extended
labels for CP437, UTF-32 and strict Latin-1.

An unknown or unsupported explicit label fails before decoding, even for
input with a byte order mark. The [adapter](../targets/encoding/document.omg)
consumes one leading UTF-8 or UTF-16 byte order mark, overriding a valid
fallback. The [Encoding Standard](https://encoding.spec.whatwg.org/#decode)
defines no UTF-32 signature. The bytes FF FE 00 00 decode to one U+0000.
Malformed sequences produce U+FFFD, with a single replacement for a final
UTF-16 high surrogate followed by an odd byte. The web Windows-1252 index
maps all bytes, including five C1 controls. Strings retains separate strict
and lossy conversion APIs for other consumers.

Bad arguments or excess input exit with 64. I/O errors exit with 74.
Rendering inherits the offline browser's fixture limits and rejection codes.
Successful decoding alone does not guarantee a renderable document.

## Evidence

* [Native tests](../tests/encoding.py) check all 256 bytes for each of 29
  single-byte decoders. The runner reads JSON data from 27 checksum-verified
  WPT indexes without executing JavaScript. ISO-8859-8-I shares the
  ISO-8859-8 index. `x-user-defined` maps its high bytes to U+F780 through
  U+F7FF. Undefined index entries produce one U+FFFD per byte.
* The WPT label table covers 228 labels for 40 encodings. Each of 184
  supported labels has 17 spelling and whitespace variants. The remaining
  44 must fail explicitly. Tests cover empty input, size boundaries, invalid
  labels, BOM precedence and PNG equivalence with the UTF-8 path.
* [Differential tests](../tests/encoding_blink.py) run 21 directed cases,
  64 deterministic byte sequences, 184 mixed-whitespace uppercase labels
  and 29 full byte ranges for 298 comparisons. The
  [offline page](../tools/reference/encoding.mjs) selects the effective
  encoding by signature, then uses Chromium's `TextDecoder` to consume the
  signature and decode the original bytes. This comparison covers scalar
  output. HTML encoding discovery remains open.
