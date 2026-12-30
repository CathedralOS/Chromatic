# Pinned TrueType outlines on Linux x86-64

The optional `outlines` diagnostic decodes unhinted DejaVu Sans outlines in Omega. It preserves glyph order, signed design-unit coordinates, inclusive contour ends and the on-curve bit. Glyph selection, layout and rasterization remain separate.

## Reproduce

Run the synthetic cases in native Omega and Psi with the repository's pinned compiler. They need no font or external library.

```sh
export OMEGA_WORKERS=1
omega build --build-dir build/tests/outline-unit --profile outline source/build.omg </dev/null
build/tests/outline-unit/outline_tests </dev/null
omega run --profile outline source/build.omg </dev/null
```

The cases cover repeated flags, positive and negative deltas, byte and word translations, empty glyphs, malformed records, component cycles, unsupported transforms and capacity limits.

Run `python3 tools/verify.py outlines` for the full-font comparison and a recorded report. Use the local DejaVu Sans and OpenSSL files pinned in [shaping.md](shaping.md) and the Python package [fontTools 4.61.1](https://github.com/fonttools/fonttools/tree/4.61.1). The comparison requires that exact version. fontTools is a test dependency under the MIT license. Its distribution includes `LICENSE` and `LICENSE.external`. No font, library or generated outline data is vendored.

```sh
omega build --build-dir build/targets/outlines --profile outlines targets/text/build.omg </dev/null
python3 -m tests.rendering.text.outlines
```

The harness checks SHA-256 for the font and libcrypto against the existing Latin shaping pins before comparison. The native target separately authenticates the 759,720-byte font through the same `FontIntegrity` capability as the shaper before parsing any font structure. Only this digest check uses a foreign call. The target requires a trusted ELF loader and library environment. It neither links HarfBuzz nor opens font files.

The reference uses `glyf.getCoordinates` on each glyph to flatten components independently. The pinned face contains 6,253 glyphs, comprising 3,583 simple, 2,607 composite and 63 empty glyphs. We compare all 16,080 contours and 205,976 points. A separate reordered batch includes glyphs from the fixed Latin shaping regressions. Nine expected rejections cover invalid frames, out-of-range glyphs and three single-bit font changes. The comparison checks outline data only. It supplies no evidence of hinted or rendered pixel agreement.

## Contract

Pass the exact font bytes followed by 1–6,253 unsigned 16-bit big-endian glyph IDs through EOF. Valid IDs range from 0 through 6,252 inclusive. Consume output only on exit 0. Exit 64 indicates invalid framing or indices, 66 a failed integrity check, 70 an unexpected decode or serialization failure and 74 an output failure.

Each requested glyph produces one record with no padding. All multibyte fields are big-endian.

| Field | Encoding |
| --- | --- |
| Contour count, point count | Two unsigned 16-bit integers |
| Last point of each contour | One unsigned 16-bit zero-based index per contour |
| Points in contour order | Two signed 16-bit coordinates x and y, then one byte, 1 for on-curve and 0 for off-curve |

## Limits and integration

Call `outlines::decode` only with the same immutable buffer already verified by `pinned_font::verified`. On failure both live counts become zero. The caller owns and can reuse the fixed scratch storage. The decoder checks the pinned sfnt directory slots, table tags and extents, the 2,048-unit em and long [loca](https://learn.microsoft.com/en-us/typography/opentype/spec/loca) offsets. It supports this face's simple [glyf](https://learn.microsoft.com/en-us/typography/opentype/spec/glyf) streams and translated components. Instruction bytes are skipped without execution. It rejects transforms, point attachment, unexpected flags and out-of-budget work. Each decode allows 1,024 points, 64 contours, eight children per composite, five pending tasks and 32 total task steps. This code is specific to the trusted pin. Arbitrary page fonts require independent validation, isolation and resource controls.

At 20 CSS pixels, one design unit maps exactly to five 1/512-pixel placement units. Add x coordinates to the shaped origin and subtract y coordinates from the baseline adjusted by the glyph offset. Consecutive off-curve points imply an on-curve midpoint, including across the contour boundary. Retain an additional fractional bit for those midpoints before rasterization.
