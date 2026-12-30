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

The two input bytes decode to U+20AC and U+0081. The engine's
[label resolver](../source/subsystems/encoding/labels.omg) implements the
[Encoding Standard](https://encoding.spec.whatwg.org/#concept-encoding-get)
for the four decoders here. It trims leading and trailing ASCII whitespace
and ignores ASCII case. Vertical tab and nonbreaking space are significant.
The command accepts at most 1,024 label bytes, including whitespace.

| Decoder | Label count | Examples |
| --- | ---: | --- |
| Windows-1252 | 17 | `windows-1252`, `ascii`, `iso-8859-1`, `latin1` |
| UTF-8 | 6 | `utf-8`, `utf8` |
| UTF-16LE | 7 | `utf-16le`, `utf-16`, `unicode` |
| UTF-16BE | 2 | `utf-16be`, `unicodefffe` |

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

* [Native tests](../tests/encoding.py) check all 256 single-byte inputs
  against ASCII and the pinned WPT Windows-1252 index. The runner extracts
  JSON data from checksum-verified WPT resources without running the
  JavaScript harness. Of 228 labels for 40 encodings, 32 supported labels
  each have 17 spelling and whitespace cases. The other 196 must fail
  explicitly. Tests also cover empty input, size boundaries, invalid
  labels, BOM precedence and PNG equivalence with the UTF-8 path.
* [Differential tests](../tests/encoding_blink.py) run 21 directed cases
  plus 64 deterministic byte sequences and 32 mixed-whitespace uppercase
  labels, for 117 comparisons. The [offline page](../tools/reference/encoding.mjs)
  selects the effective encoding by signature, then uses Chromium's
  `TextDecoder` to consume the signature and decode the original bytes.
  This comparison covers scalar output. HTML encoding discovery remains open.
