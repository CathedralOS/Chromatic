# One Latin text run on Linux x86-64

The optional `shaping` diagnostic shapes one UTF-8 run in DejaVu Sans at 20 CSS pixels. It exercises the native HarfBuzz boundary independently of the renderer. Ordinary Chromatic builds and the pure glyph decoder need neither HarfBuzz nor the font. Existing Ahem tests continue to cover a separate layout and paint path.

## Reproduce

Use the repository's pinned Omega toolchain on Linux x86-64. The pure tests check signed offsets, exact and short capacities, malformed records, invalid UTF-8, glyph ranges and cluster boundaries. They run in native Omega and Psi.

```sh
omega build --build-dir build/tests/glyphs --profile glyph tests/omega/build.omg </dev/null
build/tests/glyphs/glyph_tests </dev/null
omega run --profile glyph tests/omega/build.omg </dev/null
```

For the native provider, use the packages below in a trusted environment. The Python harness verifies all three files locally and passes only the pinned font to the reference API. No browser or network is needed. Use `python3 tools/verify.py shaping` to record both commands, the input pins and the native binary digest.

```sh
omega build --build-dir build/targets/shaping --profile shaping targets/text/build.omg </dev/null
python3 -m tests.rendering.text.shaping
```

The 69 successful runs include six fixed regression vectors, thirteen other edge and coverage cases and fifty seeded Latin strings. Fourteen rejection cases in each of the glyph and measurement modes exercise malformed or unsupported text, input bounds, truncation and a changed font. Two more reject invalid command lines. Eight check wrapping bounds and unsupported text. The harness compares every field to direct C array reads from the **same HarfBuzz build**. This checks the Omega bindings, serialization and decoding. It does not establish agreement with a separate shaping engine, Chromium or browser layout. Psi covers the pure decoder and placement.

## Compare against pinned Chromium

Run `python3 tools/verify.py shaping-reference` with the same packages,
Node 24 and the [pinned browser](inventory.json). This runs the native
profile first. The [offline reference](../tools/reference/shaping.mjs)
installs the verified font from memory into a fresh document. It checks
the actual face and glyph count on each span. No remote font or network
access is required.

The [comparison](../tests/rendering/text/shaping_blink.py) requests the native measurement
for each of the 69 unbroken runs. All 69 match canvas widths exactly
at 1/512px precision. Rounding the total up once to the next 1/64px
layout unit matches all 69 text ranges and all 69 max-content blocks
with whitespace preserved. The per-run glyph counts also match, for
3,579 glyphs total. This checks advances. Ink, per-glyph positions,
line breaks, fallback and arbitrary fonts require additional tests.

For example, `a` advances 6,275/512px. Rounding each advance to the
nearest 1/64px gives 3,136px for 256 copies. The reference width is
3,137.5px. Keeping the exact advance until the run ends avoids this drift.

## Local assets and notices

The optional test profile pins the following Debian amd64 package files by SHA-256 in the [inventory](inventory.json). This repository contains no font or library binaries. Preserve applicable upstream notices when packaging them.

| Input | Debian package | Local path | SHA-256 |
| --- | --- | --- | --- |
| [DejaVu Sans 2.37](https://dejavu-fonts.github.io/) | fonts-dejavu-core 2.37-8 | /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf | `57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e` |
| [HarfBuzz 10.2.0](https://github.com/harfbuzz/harfbuzz/tree/10.2.0) | libharfbuzz0b 10.2.0-1+deb13u1 | /lib/x86_64-linux-gnu/libharfbuzz.so.0 | `c0cc41333a8fc0c24428a61ba0af6380aabb1f0d91ac48c13ed743b06c8ccc87` |
| [OpenSSL](https://openssl-library.org/) | libssl3t64 3.5.7-1~deb13u3 | /lib/x86_64-linux-gnu/libcrypto.so.3 | `8ae56f0a9481280a68c19f59809cd242a07a91ad7142944d21a878221992244b` |

- DejaVu Sans derives from Bitstream Vera. Copyright © 2003 Bitstream, Inc. Bitstream Vera is a trademark of Bitstream, Inc. DejaVu changes are public domain. The [font license](https://github.com/dejavu-fonts/dejavu-fonts/blob/version_2_37/LICENSE) requires preserving its notice and restricts renaming and standalone sales. See `/usr/share/doc/fonts-dejavu-core/copyright`.
- HarfBuzz uses a [permissive license](https://github.com/harfbuzz/harfbuzz/blob/10.2.0/COPYING) with additional notices for included data and components. See `/usr/share/doc/libharfbuzz0b/copyright`.
- OpenSSL 3 uses [Apache 2.0](https://github.com/openssl/openssl/blob/openssl-3.5.7/LICENSE.txt). See `/usr/share/doc/libssl3t64/copyright`. The only direct OpenSSL call is one-shot SHA256 for font integrity.

## Contract

`harfbuzz::latin_run` requires the dedicated `Shaping` and `FontIntegrity` capabilities and caller-owned buffers. The input consists of the exact 759,720-byte font and 1–256 bytes of UTF-8. It accepts printable ASCII, Latin-1 letters U+00C0 through U+00FF excluding multiplication and division signs, and combining marks U+0300–0308, U+0323 and U+0327. Direction is LTR, script Latin and language English. The default OpenType features are enabled. Clusters are zero-based byte offsets in this run. Multiple glyphs may share a cluster and multiple characters may contribute to one glyph.

The native adapter checks the runtime HarfBuzz version and font digest before opening a duplicate-memory blob. It checks face zero for 2,048 units per em and 6,253 glyphs. HarfBuzz retains its own blob reference for the face. The adapter releases its blob, face, font and buffer references on all result paths. The constant language token is interned by HarfBuzz.

The Linux System V AMD64 boundary uses opaque 64-bit handles and fixed-size borrows. HarfBuzz writes its numeric JSON representation into 32 KiB of caller storage. This avoids importing pointers into internal glyph arrays. The pure decoder checks the full record grammar and count, nonzero glyph IDs below 6,253, monotone UTF-8 cluster starts, signed positions within ±65,535, nonnegative horizontal advances and zero vertical advances. It publishes at most 256 complete results and leaves caller storage untouched on failure.

At this size 20 × 512 / 2048 = 5, so one unit in the original font maps to exactly five integer position units. Keep full precision through shaping. Rounding each advance to 1/64px loses 1.5px across 256 copies of `a`. The layout comparison needs a single rounding step at the run boundary.

The executable reads font bytes followed immediately by text through EOF. A successful run writes one 24-byte big-endian record per glyph to stdout. Each record contains unsigned 32-bit glyph ID and cluster, then signed 32-bit x and y offsets and x and y advances. Positions are in 1/512 CSS pixel units with positive y upward. Read stdout only on exit 0. The other exit codes are 64 for invalid input, 65 for unsupported text, 66 for a font digest mismatch, 67 for capacity, 70 for provider failure and 74 for output failure.

### Measuring a run

Pass `measure` to `build/targets/shaping/shape` with the same input to obtain
[Omega placement](../source/subsystems/layout/shaped.omg). The response
starts with three big-endian unsigned 32-bit integers giving the count,
advance in 1/512px and layout width in 1/64px. Each glyph contributes two
big-endian signed 32-bit values for its baseline-relative origin in 1/512px.
A combining mark can move back along the baseline without affecting the
next glyph. The native tests check all origins against direct C array
positions accumulated independently in Python.

### Breaking lines

`build/targets/shaping/shape wrap` expects a four-byte big-endian available
width in 1/64px units, from 0 through 1,048,576, followed by the font
and text. Each output line consists of four big-endian unsigned 32-bit
words giving the first glyph index, exclusive end index, advance in
1/512px units and layout width in 1/64px units. Zero lines is a failure.

The [Omega pass](../source/subsystems/layout/wrap.omg) accepts words
of Latin letters and ASCII digits with supported combining marks.
The input must already have exactly one space at each word boundary
and no leading or trailing spaces. Break before a word that would
overflow and discard the separating space. A long word can overflow
an otherwise empty line. The first word always starts at the left edge.

The [wrapping comparison](../tests/rendering/text/wrap_blink.py) runs with the
`shaping-reference` profile. The pinned browser allows one layout unit
of slack in these fixtures. For example, `a b` occupies 2,004 units
and stays together at 2,003. At 2,002 it yields lines of 785 and 813.
Across 30 runs at six widths, all 180 cases and 466 line widths match.
The harness also checks the reference rectangles at 20px line spacing
and the resulting block heights. Native output contains horizontal metrics
only. These measurements leave general Unicode line breaking, punctuation,
hyphenation, mixed styling and bidi open.

## Limits

The test harness uses an empty child environment and temporary working directory. ELF loading, transitive dependencies, memory allocation and native library execution remain trusted. Missing shared objects can prevent startup before any Omega error handling. A runtime version check alone cannot establish binary provenance. Use an immutable environment with controlled library resolution. No arbitrary page fonts are accepted. Per-run hashing and copying are deliberate for this diagnostic.

A renderer still needs script and bidi segmentation, fallback, line breaking, glyph rasterization and hit testing. Never split a longer run mechanically at the 256-byte bound. Doing so can break shaping context or clusters. Before accepting web fonts, design isolated decoding and shaping, font validation and resource budgets.
