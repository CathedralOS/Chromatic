# Offline Latin document layout

The optional Linux x86-64 target takes the [verified local face](shaping.md#local-assets-and-notices)
and an HTML document over standard input. It uses the ordinary Omega
parser, cascade and block layout. Only this explicit target grants the
document layout path the HarfBuzz shaping and font integrity capabilities.
It has no page-driven network or font lookup.

## Reproduce

Use the pinned Linux toolchain and shaping packages. The first profile
runs without a browser. The second also checks pinned Chromium through
the offline reference harness.

```sh
python3 tools/verify.py latin
python3 tools/verify.py latin-reference
{
  cat /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
  printf '%s' '<!doctype html><div style="font:20px/20px DejaVuSans;width:80px">Hello world</div>'
} | build/targets/latin/latin_document boxes
```

For `boxes` and `png`, input is exactly 759,720 font bytes followed by 1–65,536 bytes of
UTF-8 fixture HTML through EOF. The native target verifies the font
even on blank documents. Consume output only after exit 0. Each visible
block yields one line of `x y width height tag` in document order, in
1/64 CSS pixels. The example wraps to two lines, giving the div a
height of 2,560 units.

## Persistent sessions

The [agent profile](../tools/automation/README.md#latin-screenshots) starts
`build/targets/latin/latin_document session`. The same font prefix precedes
a four-byte big-endian document length and exactly that many bytes of HTML.
The target verifies the font before accepting commands and uses the same
[session protocol](../source/application/session.omg) as the default browser.
The DOM, controls and document-local identifiers survive repeated captures.
Each screenshot resolves styles, lays out text and paints a fresh RGB8
surface. Invalid layout returns the ordinary unsupported response.
Replacing content opens a new document and invalidates old handles.

Run `node --test tests/rendering/text/latin_session.mjs` for native sessions. The
`latin-reference` profile compares two Chromium agent screenshots across
document replacement with the independent platform-font probe.

## Scope

Use standards mode and the supported normal-flow blocks. Select
`font:20px/20px DejaVuSans` for visible text. The block may inherit
the face. Use opaque text colors. The 800 × 600 content viewport
excludes scrollbar space. The native path accepts at most 256 DOM
rows including internal rows, 16 nonempty runs, 256 UTF-8 bytes
per collapsed run and 4,096 placed glyphs in total. Text blocks are
limited to 16,384 CSS pixels of available width.

Each text block forms one left-to-right run with the restricted Latin
letters, digits and combining marks in the [shaping contract](shaping.md#contract).
Only interior spaces break words. Whitespace collapses across comments.
The shaper's cluster offset maps to the originating DOM text node and
byte offset. Placements retain signed offsets from the line baseline
in 1/512 CSS pixels. Line counts supply intrinsic heights to the reverse
block pass. Mixed inline and block content, punctuation, arbitrary fonts,
bidi and fallback remain outside this path.

The [fixture suite](../tests/rendering/text/latin.py) checks 112 boxes in 19 documents
against explicit line counts, dimensions and positions. Both native
and Chromium match all 112. Each reference document loads the verified
font from memory and checks actual custom font usage on its text blocks.
The native suite also checks 21 rejections with empty output. These
comparisons measure block geometry. Pixel comparisons are separate.

## Painting

Use the same input with `build/targets/latin/latin_document png` for a native
800 × 600 RGB8 PNG. No page can select another font file. The
[Omega painter](../targets/text/latin_paint.omg) measures
the control hull of each unhinted outline, rounds the tile bounds
outward, keeps the fractional origin and applies the
[coverage mask](coverage.md) after normal-flow backgrounds. It paints
overflow up to the viewport edge. At this fixed size the baseline is
17 CSS pixels from the top of the line. The CDP probe verifies this
using an empty inline block and removes it before taking the screenshot.

Run the first profile with the pinned fontTools and NumPy versions
from the coverage comparison. The second adds Node, Pillow and the
pinned Chromium build.

```sh
python3 tools/verify.py latin-pixels
python3 tools/verify.py latin-pixels-reference
```

| Comparison against native | Documents exact | Differing pixels / total | Maximum channel difference |
| --- | ---: | ---: | ---: |
| Python polygon renderer | 19/19 | 0 / 9,120,000 | 0 |
| Pinned Chromium | 1/19 | 20,879 / 9,120,000 | 206 |

The [Python renderer](../tests/rendering/text/latin_pixels.py) uses explicit normalized
lines, the same HarfBuzz through its C arrays, fontTools outlines and
the polygon reference from the glyph tests. It checks all RGB bytes
and 21 expected rejections. Its exact agreement covers this choice of
shaping, sampling and compositing.

The [browser comparison](../tests/rendering/text/latin_blink.py) records 18 failures.
Only the blank document matches exactly. The verification command
checks the full baseline, including digests of both sets of decoded
pixels. Compare [the recorded cases](latin-differences.json) with
`build/targets/latin/differences.json` to investigate a change.

### Single glyph reduction

The reference check also reproduces this case outside the 19 documents.

```html
<!doctype html><div style="font:20px/20px DejaVuSans">I</div>
```

With black text on white, exactly 16 pixels differ. At y = 10 the
native channel values at x = 10 and 11 are 96 and 116. Both reference
pixels are white. In rows 11 through 24, x = 10 is black on both and
x = 11 is 32 in Omega and 21 in Chromium. All other pixels are white.
This isolates a vertical edge and coverage difference with no wrap,
ligature, color or inter-glyph positioning involved. Hinting, sampling,
subpixel placement and color transfer still need separate measurements.
