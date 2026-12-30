# Unhinted glyph coverage at 20 CSS pixels

The optional `coverage` target turns one [pinned TrueType outline](outlines.md) at a time into a clipped, row-major 8-bit alpha mask. The Omega scan converter makes no foreign calls. The native diagnostic uses the shared `FontIntegrity` capability and OpenSSL SHA-256 before decoding the font. The mask covers one glyph. Page layout, run compositing, hinting, gamma correction and browser pixel matching are outside this test.

## Reproduce

Run `python3 tools/verify.py coverage` for the optional full-face comparison and a machine-readable command report. The synthetic tests also run in the standard native profile.

The synthetic cases exercise nonzero winding, reversed contours, clipping, exact edge contacts, implied midpoints, strip boundaries and rejection of malformed inputs. They need no font, Python or native library.

```sh
export OMEGA_WORKERS=1
omega build --build-dir build/tests/scan --profile scan tests/omega/build.omg </dev/null
build/tests/scan/scan_tests </dev/null
omega run --profile scan tests/omega/build.omg </dev/null
```

The complete comparison uses the Linux x86-64 toolchain and verified DejaVu Sans and libcrypto files from [shaping.md](shaping.md). It requires [fontTools 4.61.1](https://github.com/fonttools/fonttools/tree/4.61.1) under the MIT license and [NumPy 2.3.5](https://github.com/numpy/numpy/tree/v2.3.5) under the BSD 3-Clause license. Preserve each distribution's notices, including those for bundled components, if packaging these test dependencies.

```sh
omega build --build-dir build/targets/coverage --profile coverage targets/text/build.omg </dev/null
python3 -m tests.rendering.text.coverage
```

## Independent comparisons

The Python reference asks fontTools to draw the original face into a pen that records line and quadratic commands. NumPy evaluates winding from the right. The first check independently constructs the same polygon approximation and requires exact byte equality. The second solves each quadratic directly at the same sample rows using binary64 arithmetic. It resolves contacts within one billionth of a sample spacing to the sample center. The test compares the resulting alpha bytes exactly and pins all observed differences.

| Batch | Polygon masks exact | Direct curve masks differing | Differing pixels / total | Peak absolute alpha error | Sum of absolute errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| Every glyph | 6,253 / 6,253 | 421 | 482 / 8,003,840 | 8 | 1,925 |
| Clip and phase probes | 55 / 55 | 1 | 1 / 70,400 | 4 | 4 |

The full face batch fits each glyph's bounding box into the tile. It includes 604,311 nonzero pixels. The second batch places 11 glyphs at five origins each, including the signed extremes, and includes 1,974 nonzero pixels. Seven malformed request or digest checks must reject without output.

The harness writes `build/targets/coverage/face.json` and `build/targets/coverage/clip.json`. Each contains aggregate counts and every differing sample in case and row-major order. A SHA-256 digest pins the raw native masks. A second digest pins the compact JSON list of glyph IDs, origins, pixel locations and both alpha values. Equal totals alone cannot pass. Review any changed location against the source curve before updating a pin.

## Algorithm and bounds

`scan::glyph` accepts an outline decoded from the immutable verified font, a baseline origin in units of 1/512 pixel from the upper left, dimensions from 1×1 to 40×32 and an exact-size caller buffer. Positive device y points down. Discard the mask on failure.

At this scale a design unit equals 10/1024 pixel. Contour endpoints and implicit midpoints remain exact on the 1/1024 grid. Each quadratic uses the smallest power of two from 2 through 256 whose square reaches twice the maximum absolute second difference across both axes, capped at 256. Vertices truncate toward zero on a 1/262144 grid. Coordinates outside ±128 pixels fail before subdivision.

Edges contribute signed crossings to the first sample on or to their right. Upper endpoints count and lower endpoints do not. Crossings to the left of the tile affect its first sample. Each pixel uses an 8×8 grid of sample centers. Coverage is the number of samples with nonzero winding, scaled to 0–255 and rounded to nearest with ties up. The fixed 40 KiB crossing array holds eight pixel rows. This requires up to four contour passes while keeping each strip in the same coordinate system.

## Native transport

Write the exact 759,720-byte font followed by 1–6,253 six-byte records through EOF. Each record holds one unsigned 16-bit glyph ID below 6,253 and signed 16-bit x and y origins, all big-endian. A successful process writes one 40×32 A8 tile per record with no padding. Consume output only on exit 0. Exit 64 indicates malformed framing or IDs, 66 a failed font check, 70 a decoding or rendering failure and 74 an output error.

## Compositing one mask

The [compositor](../source/subsystems/graphics/ink.omg) places a tile at
a signed integer pixel offset on a packed RGB8 surface. It clips each
edge before writing. Valid surfaces are 1 to 4096 pixels per dimension.
The foreground is an opaque RRGGBBAA color. For each sRGB channel it
rounds `(dst * (255 - coverage) + src * coverage) / 255` to nearest.
Invalid input leaves the surface untouched.

Run the clipping and overlap checks independently of font decoding.

```sh
omega build --build-dir build/tests/ink --profile ink tests/omega/build.omg </dev/null
build/tests/ink/ink_tests </dev/null
omega run --profile ink tests/omega/build.omg </dev/null
```
