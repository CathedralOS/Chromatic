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
} | build/latin/latin_document boxes
```

The input is exactly 759,720 font bytes followed by 1–65,536 bytes of
UTF-8 fixture HTML through EOF. The native target verifies the font
even on blank documents. Consume output only after exit 0. Each visible
block yields one line of `x y width height tag` in document order, in
1/64 CSS pixels. The example wraps to two lines, giving the div a
height of 2,560 units.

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

The [fixture suite](../tests/latin.py) checks 112 boxes in 19 documents
against explicit line counts, dimensions and positions. Both native
and Chromium match all 112. Each reference document loads the verified
font from memory and checks actual custom font usage on its text blocks.
The native suite also checks 21 rejections with empty output. These
comparisons measure block geometry. Pixel comparisons are separate.
