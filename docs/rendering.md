# Style, layout and paint

Run these commands from the [project root](../README.md).

## CSS color values

The first CSS module parses single values independently of the DOM. It accepts
the 148 named colors, 3, 4, 6 and 8 digit hex colors, `transparent`,
`currentColor`, `inherit`, `initial` and `unset`, and CSS Color Level 4
functional notations:

- `rgb()` and `rgba()` in both legacy comma-separated syntax (three decimal
  numbers or three percentages plus optional alpha, including scientific
  notation) and modern space-separated syntax (mixed numbers, percentages, and
  `none` with optional `/ alpha`).
- `hsl()` and `hsla()` in both legacy comma-separated syntax (hue number or
  `deg`/`rad`/`grad`/`turn` angle, percentage saturation and lightness,
  optional alpha) and modern space-separated syntax (with number/percentage/
  `none` components and `/ alpha`).
- `hwb()`, `oklab()`, `oklch()`, `lab()`, `lch()`, and `color()` (`srgb`,
  `srgb-linear`, `display-p3`, `a98-rgb`, `prophoto-rgb`, `rec2020`, `xyz`,
  `xyz-d65`, `xyz-d50`) in modern space-separated syntax with optional
  `/ alpha` and `none` components, converted to sRGB via exact rational-root
  transfer functions and CSS Color 4 matrices in
  [color_space.omg](../source/subsystems/css/color_space.omg).

Keywords and function names use ASCII case folding. Comments and whitespace
can surround tokens. Channels clamp to `[0, 255]` and round half-up.
`color-mix()`, relative color syntax, `calc()` inside color channels, CSS
escapes, and system colors remain open.

```sh
omega build --build-dir build/tests/rgb --profile rgb tests/omega/build.omg </dev/null
build/tests/rgb/rgb_tests </dev/null
omega run --profile rgb tests/omega/build.omg </dev/null
```

The separate color and declaration suite uses the following commands.

```sh
omega build --build-dir build/tests/colors --profile color tests/omega/build.omg </dev/null
python3 -m tests.css.colors
```

The [runner](../tests/css/colors.py) reads 685 data rows from five pinned CSS Color
WPT files without executing their scripts. It checks validity and sRGB bytes
on native and Psi. The computed-value examples use the same red parent color
as the fixtures. Each executable also runs 71 local color checks, 200 declaration
checks and 39 sizing checks.
The declaration tests exercise inline `color`, `background-color`, `display`,
`box-sizing`, `margin`, `padding`, `border`, Flexbox, `overflow`, `position`,
`top`/`right`/`bottom`/`left`/`inset`, `z-index` and `opacity` values, source order, `!important`,
inheritance and recovery after invalid syntax. A flag reports rejected
declarations. Recovery stops beyond 64 nested blocks.

### Inline dimensions, margins, padding, borders, box-sizing, Flexbox, overflow, positioning and opacity

Computed rows retain `width`, `min-width`, `max-width`, `height`, `min-height`,
`max-height`, `margin-{top,right,bottom,left}` (plus
the 1- to 4-value `margin` shorthand, defaulting `body` to 8px when
unspecified) and `padding-{top,right,bottom,left}` (plus the 1- to 4-value
`padding` shorthand) as `auto`/`none` (for sizing and `margin`), fixed
lengths in units of 1/64 CSS pixel (`px`, `pt`, `pc`, `in`, `cm`, `mm`, `Q`),
relative lengths (`%`, `vw`, `vh`, `vmin`, `vmax` up to
4000, preserving percentage inheritance), or CSS Values 3/4 math expressions
(`calc()`, `min()`, `max()`, and `clamp()` in
[calc.omg](../source/subsystems/css/calc.omg)) combining absolute, font-relative,
percentage and viewport units (`+`, `-` with required whitespace, `*`, `/` by
nonzero numbers, nested `(...)`, `calc(...)`, `min(...)`, `max(...)`, and
`clamp(...)`, with exact negation/scaling duality and compile-time folding of
comparable terms; unsimplifiable nested comparisons exceeding three deferred
terms or two distinct non-px relative units per term fail closed). Border properties accept
`border-{top,right,bottom,left}-{width,style,color}` (plus the `border-width`,
`border-style`, `border-color`, `border-{top,right,bottom,left}` and `border`
shorthands) for `none`, `hidden`, `solid`, `dashed`, `dotted`, `double`,
`groove`, `ridge`, `inset`, and `outset` borders (rasterized on rectangular
boxes and collapsed tables in [border_paint.omg](../source/subsystems/graphics/border_paint.omg);
curved non-solid borders on `border-radius` boxes fail closed with exit 65), and
`box-sizing` accepts `content-box` (initial) or `border-box`. Flexbox properties accept
`display: flex`, `flex-direction` (`row`, `row-reverse`, `column`,
`column-reverse`), `flex-wrap` (`nowrap`, `wrap`, `wrap-reverse`), `flex-flow`
(1- or 2-value shorthand in either order), `justify-content` (`flex-start`,
`flex-end`, `center`, `space-between`, `space-around`, `space-evenly`),
`align-content` (`normal`, `stretch`, `flex-start`, `flex-end`, `center`,
`space-between`, `space-around`, `space-evenly`), `align-items` (`stretch`,
`flex-start`, `flex-end`, `center`), `align-self` (`auto`, `stretch`,
`flex-start`, `flex-end`, `center`), `order` (signed 32-bit integer), `gap`
(1–2 values), `row-gap`, `column-gap`, `flex-grow`, `flex-shrink`, `flex-basis`
and the `flex` shorthand (`none`, `auto`, `initial`, `inherit`, `unset`, and
1- to 3-token forms per CSS Flexbox Level 1 §7.1.1). Supported length inputs include
decimal `px`, physical absolute units (`pt`, `pc`, `in`, `cm`, `mm`, `Q`),
font-relative units (`em` resolved against the element's computed `font-size`,
and `rem` resolved against the root element's computed `font-size`, both absolutized
at computed-value time per CSS Values 3 §5.1.1), `%`, `vw`, `vh`, `vmin`, `vmax`,
`calc()`, `min()`, `max()`, and `clamp()` (combining absolute, font-relative,
percentage and viewport units),
unitless zero, `inherit`, `initial` and `unset`. `font-size` is inherited with
initial value `16px` (`medium`), accepts absolute size keywords (`xx-small` through
`xxx-large`), `px`/physical lengths, `em`, `rem`, `%` (relative to parent's computed
`font-size`), `calc()`/`min()`/`max()`/`clamp()` without viewport units, `inherit`, `initial`, `unset`, `!important`
and `var()`, and is also set to `20px` by the `font: 20px/20px Ahem|DejaVuSans` shorthand;
non-empty text runs whose computed `font-size` differs from `20px` fail closed with exit 65
until general glyph scaling is implemented. `visibility` is inherited with initial value
`visible`, accepts `visible`, `hidden`, `inherit`, `initial`, `unset`, `!important` and `var()`;
`visibility: hidden` boxes still occupy layout space while suppressing their own background,
border and text, allowing `visibility: visible` descendants to paint (and preserving canvas
background propagation on `html`/`body` per CSS Backgrounds 3 §2.11.2), while `visibility: collapse`
fails closed with exit 65.
`max-width` and `max-height` accept `none` and reject `auto`, while `min-width`
and `min-height` accept `auto` and reject `none`;
border widths accept absolute lengths (`px`, `pt`, `pc`, `in`, `cm`, `mm`, `Q`),
`em`/`rem`, `calc()`/`min()`/`max()`/`clamp()` over absolute and font-relative lengths, unitless zero, `thin` (1px),
`medium` (3px) and `thick` (5px), snap positive widths at scale 1 (snapping `(0, 1px)` up to `1px`
and flooring values `>= 1px`), and compute to `0` when the side's
`border-style` is `none` or `hidden`. Negative lengths (and negative constant
math expressions on margins/insets; negative constant math expressions clamp to `0` on
non-negative sizing, padding, border-width, border-radius and `font-size` properties per CSS
Values 3/4), percentages/viewport units on border widths, viewport units on `font-size`,
invalid `calc()`/`min()`/`max()`/`clamp()` expressions (missing whitespace around `+`/`-`, `length * length`,
empty or wrong-arity arguments, commas inside `calc()`, or bare `0` mixed with lengths),
`length / length`, division by zero, bare numbers), unsupported units (`ch`, `ex`, `lh`),
relative magnitudes above 4000 and CSS-wide keywords mixed into multi-value
shorthands fail closed; padding and border widths also reject `auto`. Pixel values
above 33,554,428px saturate. Block layout resolves `vw`/`vh`/`vmin`/`vmax`
against the 800×600 viewport, percentage (and `%`-bearing `calc()`)
`width`/`min-width`/`max-width`/`padding`/`margin` against the
containing block's content width, and percentage (and `%`-bearing `calc()`)
`height`/`min-height`/`max-height` per CSS 2.2 sections 10.5 and 10.7 (against
the containing block's definite content height, or `auto`/`0`/`none` when indefinite). It clamps widths and
heights per CSS 2.2 sections 10.4 and 10.7 (`min` takes precedence over `max`,
re-running horizontal `auto` margin centering/alignment when `auto` width is
clamped), and implements CSS 2.2 section 8.3.1 positive vertical margin
collapsing (adjoining siblings, parent/child and self-collapsing empty blocks,
excluding root `html`, with nonzero `min-height` or a clamping `max-height`
suppressing bottom-margin collapse and nonzero `min-height` suppressing
self-collapse) while tracking border-box
coordinates (`x`, `y`, `width`, `height`) alongside content-box origin and
width (`content_x`, `content_y`, `content_width`) so backgrounds and
non-overlapping solid border strips paint the border box while child blocks and
text lay out inside the content box. Single-line and multi-line Flexbox
containers ([flex.omg](../source/subsystems/layout/flex.omg) and
[blocks.omg](../source/subsystems/layout/blocks.omg)) establish a flex
formatting context (suppressing container self-collapse and item margin
collapse), sort items stably by `order` (propagating CSS Flexbox Level 1 §5.4
order-modified document order into [paint_order.omg](../source/subsystems/graphics/paint_order.omg)),
collect items into up to 128 flex lines per §9.3, run §9.7 flexible length
resolution with exact 1/64px subpixel residual distribution for up to 128 items
per container, distribute multi-line cross space per `align-content` and
`wrap-reverse`, propagate finalized nested container heights top-down, and
apply main-axis `auto` margins, `justify-content`, `gap` and cross-axis
`align-items`/`align-self` alignment. Multi-line `column` containers with a
definite height and non-empty `height: auto` items, `align-items: baseline`,
intrinsic max-content auto-width sizing of non-empty flex items, and
negative-coordinate overflow alignments fail closed with exit 65. CSS Grid
Layout Level 1 ([grid_tracks.omg](../source/subsystems/css/grid_tracks.omg),
[grid.omg](../source/subsystems/layout/grid.omg) and
[blocks.omg](../source/subsystems/layout/blocks.omg)) supports `display: grid`,
`grid-template-columns`, `grid-template-rows` (`none`, `auto`, lengths including
`em`/`rem`/`vw`/`vh`/`vmin`/`vmax`, `%`, `<flex>` `fr` tracks, `minmax(min, max)`
with `<flex>` forbidden as `<min>`, integer `repeat(N, <track-list>)`, and
`repeat(auto-fill|auto-fit, <fixed-size>+)` with CSS Grid 1 §7.2.3.2 repetition
counting and `auto-fit` empty-track/gutter collapsing, up to 16 explicit tracks
in style and 32 expanded tracks per axis), `grid-template-areas` (`none` or
quoted row strings with `.` null cells, rectangular area validation, and up to
16 distinct named areas), `grid-auto-rows`, `grid-auto-columns`,
`grid-auto-flow` (`row`, `column`, `row dense`, `column dense`), explicit item
placement and spanning (`grid-column-start`, `grid-column-end`, `grid-row-start`,
`grid-row-end`, `grid-column`, `grid-row`, `grid-area` 1–4-part shorthands with
positive/negative non-zero lines, `span N`, and `<custom-ident>` named areas /
`<area>-start` / `<area>-end` implicit lines), `justify-items`, `justify-self`,
`place-items`, `place-self`, `place-content`, `justify-content` (with `normal`
and `stretch` stretching `auto` column tracks while `start`/`flex-start` keeps
intrinsic track sizes), `align-content`, `align-items`, `align-self`, `gap` /
`row-gap` / `column-gap`, `order`, `margin: auto` cell alignment, percentage item
sizing against the grid area, CSS Custom Properties (`var()`), `@supports`, and
nested Grid/Flex/Block containers (bounded to 32 tracks per axis and 128 items
per grid). `display: inline-grid`, explicit bracketed named lines (`[name]`),
unresolved named areas, `subgrid`,
`min-content`/`max-content`/`fit-content()`, direct non-whitespace text children
inside a grid container, shrink-to-fit `width: auto` on non-empty grid items with
non-stretch inline alignment, and positioned grid-line placement on `position:
absolute`/`fixed` children fail closed with exit 65. CSS Overflow
Level 3 `overflow` (1- and 2-value shorthand), `overflow-x` and `overflow-y`
accept `visible`, `hidden`, `clip`, `inherit`, `initial` and `unset`. Non-root
boxes (and `body` when `html` has non-visible overflow) clip descendant
backgrounds, borders and text (both Ahem and DejaVu Sans) to the snapped
padding box per axis, and establish a block formatting context when either
used axis is `hidden` (while `clip` does not establish a BFC). `overflow`
values propagated from `html` (or from `body` when `html` is `visible`) apply
to the viewport rather than clipping the element's own box. Scrollable
containers (`scroll`, `auto`, and mixed `hidden`+`visible` pairs whose visible
axis computes to `auto`) fail closed with exit 65. CSS Positioned Layout Level 3
adds `position` (`static`, `relative`, `absolute`, `fixed`, `sticky`), `top`, `right`,
`bottom`, `left`, the 1- to 4-value `inset` shorthand and `z-index` (`auto` or
signed 32-bit integer). `position: relative` offsets the box and its descendants
without perturbing in-flow siblings or parent margin collapse. `position: sticky`
(CSS Positioned Layout Level 3 §3.4, evaluated at the initial scroll offset
`(0, 0)`) keeps the box in normal/flex/grid/inline-block/table flow, resolves
definite `top`/`right`/`bottom`/`left` insets (including percentages) against
the nearest scroll container ancestor's content box (nearest ancestor with
non-propagated `overflow-x`/`overflow-y: hidden`, skipping `overflow: clip`, or
the 800×600 viewport when none exists), clamps the sticky box's margin box
within its containing block's content box (giving `top`/`left` precedence over
`bottom`/`right` when over-constrained), establishes a containing block for
absolutely positioned descendants, and always creates a stacking context even at
`z-index: auto`. `position: absolute`
and `position: fixed` remove the box from normal and flex flow, resolve sizes,
margins (`margin: auto` centering) and insets against the nearest positioned
ancestor's padding box (or the 800×600 viewport for `fixed`, including deferred
percentage resolution against `auto`-height containing blocks and Flexbox §4.1
static positioning inside flex containers), and inherit overflow clips from
their containing block rather than intermediate DOM ancestors. CSS Color Level 4
`opacity` accepts `<number>` or `<percentage>` clamped to `[0, 1]` (plus
`inherit`, `initial`, `unset` and `var()`). Any computed `opacity < 1` creates
a stacking context per CSS Color 4 §3.2 (with `z-index` ignored on static
non-flex elements), skips painting entirely at `opacity: 0`, and composites
the element and its entire subtree as a single group layer over the saved
backdrop up to 8 nested layers deep (failing closed with exit 65 beyond that
limit, and allocating zero layer buffers when a document has no translucent
layers). The paint planner
([paint_order.omg](../source/subsystems/graphics/paint_order.omg)) orders
backgrounds, borders, in-flow text, opacity layers and stacking contexts per
CSS 2.1 Appendix E (creating stacking contexts on `html`, `position: fixed`,
`position: sticky`, `opacity < 1`, and positioned elements or flex items with
integer `z-index`, up to 64 nested contexts and 512 entries). Non-zero scroll
offsets for `position: sticky` are not yet modeled, and negative inset
lengths, non-integer `z-index`, negative final box coordinates and
shrink-to-fit auto-width absolutely positioned boxes with non-empty content
fail closed with exit 65. Adjacent nonzero borders of different colors (and rounded boxes with distinct
border colors across active sides) fail closed on PNG output until antialiased
miter joins are implemented. CSS Backgrounds 3 `border-radius` (1- to 4-value
shorthand with optional `/` elliptical vertical radii) and the four corner
longhands (`border-top-left-radius`, `border-top-right-radius`,
`border-bottom-right-radius`, `border-bottom-left-radius`, 1 or 2 values) accept
non-negative `px`, physical absolute units (`pt`, `pc`, `in`, `cm`, `mm`, `Q`),
`0`, `%`, `vw`, `vh`, `vmin`, `vmax`, `calc()`, `inherit`, `initial`, `unset`,
`!important` and `var()`. Corner overlap reduction follows CSS Backgrounds 3
§4.5 in 1/64-px fixed point; rounded backgrounds, uniform-color borders and
rounded `overflow: hidden`/`clip` clipping (including box fills, Ahem ink and
DejaVu Sans glyph masks) use 4×4 subpixel supersampling in curved corner regions
with a zero-overhead rectangular fast path for square boxes. Nested distinct
rounded overflow clips and single-axis overflow clips with non-zero inner radii
fail closed with exit 65. CSS Images Level 3/4 `background-image` (`none`,
`linear-gradient(...)`, `repeating-linear-gradient(...)`, `radial-gradient(...)`,
`repeating-radial-gradient(...)`, `conic-gradient(...)`,
`repeating-conic-gradient(...)`, `inherit`, `initial`, `unset`, `!important`,
and `var()`), CSS Backgrounds and Borders Level 3 `background-clip` and
`background-origin` (`border-box`, `padding-box`, `content-box`),
`background-size` (`auto`, `cover`, `contain`, and 1- to 2-value non-negative
`<length-percentage>`), `background-position` (1- to 4-value `<position>`) plus
`background-position-x`/`background-position-y` (edge + signed offset),
`background-repeat` (`repeat`, `no-repeat`, `repeat-x`, `repeat-y`, and 2-value
`[repeat | no-repeat]{2}`), and the single-layer `background` shorthand
(`<image>`, `<position> [ / <size> ]?`, `<repeat>`, `scroll`, 1–2 `<box>`
keywords, and `<color>` in any order, resetting omitted longhands to their
initial values) support linear angles (`deg`, `rad`, `grad`, `turn`, and
unitless `0`) and side/corner keywords (`to top`/`right`/`bottom`/`left` and
orthogonal corners using the exact adjacent-corners perpendicular gradient line
on non-square boxes), radial shapes (`circle`, `ellipse`), extent keywords
(`closest-side`, `farthest-side`, `closest-corner`, `farthest-corner`), explicit
non-negative circle and ellipse radii, 1- to 4-value `at <position>` centers,
conic `from <angle>` rotations (`deg`, `rad`, `grad`, `turn`, and unitless `0`)
and `at <position>` centers with signed `<angle-percentage>` stops (`100% = 360deg`),
repeating modular wrapping with CSS Images 3/4 degenerate zero-span average
colors, up to 8 color stops (including CSS Images 4 double-position stops,
`currentcolor`, negative lengths/angles/percentages, `em`/`rem`/`vw`/`vh`/`vmin`/`vmax`/physical
units, and `calc()` for length stops), CSS Images 3/4 monotonicity clamping and even
distribution, premultiplied sRGB interpolation over `background-color`,
per-box `background-origin` positioning and `background-clip` clipping
(including rounded `border-radius` inner/content clips and root/body canvas
propagation), and `opacity` group compositing
([gradient.omg](../source/subsystems/css/gradient.omg),
[gradient_paint.omg](../source/subsystems/graphics/gradient_paint.omg), and
[raster.omg](../source/subsystems/graphics/raster.omg)). Single-stop gradients,
`url()`, `background-clip: text`, `background-repeat: space`/`round`,
`background-attachment: fixed`/`local`, multiple comma-separated background
layers, color interpolation hints/spaces (`in oklch`), angle `calc()` in conic
stops/`from`, and more than 8 color stops fail closed with exit 65.
CSS Backgrounds and
Borders Level 3 `box-shadow` (`none`, `inherit`, `initial`, `unset`,
`!important`, `var()`, and up to 4 comma-separated outer or `inset` layers with
`<length>{2,4}`, optional `<color>` or `currentcolor`, signed offsets and
spread, non-negative blur radius, `em`/`rem`/`vw`/`vh`/`vmin`/`vmax`/physical
units, and `calc()`) paints outer shadows behind backgrounds and borders with
border-box cutout and ancestor clipping, and paints `inset` shadows above
backgrounds and below borders clipped to the padding box, using exact
spread-adjusted elliptical radii and pure-Omega Gaussian blur
([shadow.omg](../source/subsystems/css/shadow.omg),
[shadow_paint.omg](../source/subsystems/graphics/shadow_paint.omg), and
[raster.omg](../source/subsystems/graphics/raster.omg)). Negative blur radii,
percentage lengths, malformed syntax, and more than 4 shadow layers fail closed
with exit 65. CSS Text Decoration Level 3 `text-shadow` (`none`, `inherit`,
`initial`, `unset`, `!important`, `var()`, `@supports`, and up to 4
comma-separated `<length>{2,3}` layers with optional `<color>` or
`currentcolor` preserved across inheritance and resolved at paint time against
the descendant's `color`) paints shadows front-to-back behind text glyphs and
text decorations using exact analytical Gaussian blur for Ahem runs
([raster.omg](../source/subsystems/graphics/raster.omg)) and separable 1D
Gaussian glyph-mask blur for Latin runs
([latin_paint.omg](../targets/text/latin_paint.omg)). `inset`, 4th spread
lengths, negative blur radii, percentage lengths, and more than 4 shadow layers
fail closed with exit 65. CSS Basic User Interface Level 4 `outline` shorthand and
`outline-width` (`thin`/`medium`/`thick` and non-negative lengths/`em`/`rem`/`calc()`),
`outline-style` (`none`/`solid`/`dashed`/`dotted`/`double`/`groove`/`ridge`/`inset`/`outset`), `outline-color` (defaulting to `currentcolor`),
and `outline-offset` (signed lengths/`em`/`rem`/`calc()`, not reset by `outline`)
paint outside layout in CSS 2.2 Appendix E step 10 order over in-flow content,
with per-axis negative-offset clamping, border-radius-following curved solid outlines,
rectangular styled outlines via [border_paint.omg](../source/subsystems/graphics/border_paint.omg),
ancestor `overflow` clipping without self-clipping, `opacity` group compositing,
`visibility: hidden` suppression, and 2D transform scaling
([declarations.omg](../source/subsystems/css/declarations.omg),
[paint_order.omg](../source/subsystems/graphics/paint_order.omg), and
[raster.omg](../source/subsystems/graphics/raster.omg)). Unsupported outline
styles (`auto`, `hidden`), curved non-solid outlines on `border-radius` boxes,
`outline-color: invert`, negative `outline-width`, and
percentage/viewport `outline-offset` fail closed with exit 65. CSS 2.2 `display: inline-block`, `text-align` (`start`, `end`,
`left`, `right`, `center`), `line-height` (`normal`, unitless `<number>`,
non-negative lengths/percentages/`em`/`rem`/`calc()` with exact unitless vs.
resolved-length inheritance, and `font` shorthand resetting `line-height`), and
`vertical-align` (`baseline`, `top`, `middle`, `bottom`) are supported across
CSS declarations, computed styles, inline-block line packing
([inline_block.omg](../source/subsystems/layout/inline_block.omg)), Ahem line
layout ([lines.omg](../source/subsystems/layout/lines.omg)), block/flex/grid
layout ([blocks.omg](../source/subsystems/layout/blocks.omg)), and CSS 2.1
Appendix E §7.2 atomic inline-block paint order
([paint_order.omg](../source/subsystems/graphics/paint_order.omg)). Common
inline HTML elements (`span`, `a`, `b`, `i`, `em`, `strong`, `code`, `small`,
`label`) are accepted once an explicit box `display` (`block`, `inline-block`,
`flex`, or `grid`) is declared; `display: inline-block` blockifies inside flex
and grid containers, evaluates CSS 2.2 §10.3.9 shrink-to-fit `width: auto` for
empty, Ahem-text, and fixed-width block children, resolves `margin: auto` to
`0`, establishes an independent BFC, and computes CSS 2.2 §10.8.1 line-box
struts and baselines (including Ahem `x-height` for `vertical-align: middle` and
direct Ahem text baselines). Inline-block containers whose strut depends on an
unpinned system font (`font-size > 0` without controlled `Ahem`), mixed block or
inline-text siblings alongside `inline-block`, default inline `<span>` without
explicit box display, negative `line-height`, `text-align: justify`,
unsupported `vertical-align` values (`sub`/`super`/lengths), Ahem `line-height`
`< 20px` or odd half-leading, fractional Ahem `text-align` pixel origins, and
non-default `text-align` or non-20px `line-height` on DejaVu Sans Latin text
runs fail closed with exit 65. CSS Text Level 3 `white-space` (`normal`,
`nowrap`, `pre`, `pre-wrap`, `pre-line`, `inherit`, `initial`, `unset`,
`!important`, and `var()`) controls whitespace collapsing, forced `\n`/`\r\n`/`\r`
line breaks (including blank lines), soft wrapping, and `inline-block`
shrink-to-fit intrinsic widths in Ahem line layout
([lines.omg](../source/subsystems/layout/lines.omg) and
[blocks.omg](../source/subsystems/layout/blocks.omg)); `break-spaces` and literal
`\t` tabs inside `pre`/`pre-wrap` fail closed with exit 65. CSS Text Level 3
`text-transform` (`none`, `uppercase`, `lowercase`, `capitalize`),
`letter-spacing` (`normal` or signed `<length>`, including `em`, `rem`, viewport
units, and `calc()`), `word-spacing` (`normal` or signed `<length>`), and
`text-indent` (signed `<length-percentage>`, including `%` against containing
block content width and `calc()`) are inherited across cascade, `var()`, and
`@supports` ([size.omg](../source/subsystems/css/size.omg),
[declarations.omg](../source/subsystems/css/declarations.omg),
[computed.omg](../source/subsystems/css/computed.omg)); Ahem layout applies all
four properties across line breaking, `text-align`, `white-space`, and
`inline-block`/table-cell intrinsic sizing (percentage `text-indent` contributes
`0` to intrinsic widths), while DejaVu Sans Latin shaping applies ASCII
`text-transform` in [collapse.omg](../source/subsystems/layout/collapse.omg).
Unsupported values (`full-width`, percentage `letter-spacing`/`word-spacing`,
`hanging`/`each-line`), non-ASCII bytes under non-`none` `text-transform`,
non-positive Ahem character advance, negative Ahem space advance or effective
`text-indent`, fractional Ahem spacing/indent pixels, and non-zero
`letter-spacing`/`word-spacing`/`text-indent` on DejaVu Sans runs fail closed
with exit 65. CSS Text Level 3 `overflow-wrap` (`normal`, `break-word`,
`anywhere`), its legacy alias `word-wrap`, `word-break` (`normal`, `break-all`,
`keep-all`, legacy `break-word`), and CSS Overflow Level 3 `text-overflow`
(`clip`, `ellipsis`, non-inherited) are supported across cascade, inheritance,
`var()`, and `@supports` ([declarations.omg](../source/subsystems/css/declarations.omg),
[computed.omg](../source/subsystems/css/computed.omg)); Ahem layout applies
emergency mid-word breaking (`overflow-wrap: break-word`/`anywhere`,
`word-break: break-word`), character-boundary breaking (`word-break: break-all`),
min-content width shrinking for `anywhere`/`break-all`/`word-break: break-word`
(leaving `overflow-wrap: break-word` min-content unchanged per spec), and
ellipsis truncation when `overflow-x` is not `visible` (preserving the first
character on an overflowing line and matching WPT Ahem's 1em `U+2026` glyph in
[lines.omg](../source/subsystems/layout/lines.omg) and
[raster.omg](../source/subsystems/graphics/raster.omg)). Custom string or
two-value `text-overflow`, unsupported keywords such as `word-break: auto-phrase`,
and non-default wrapping/ellipsis settings on DejaVu Sans runs fail closed with
exit 65. CSS Sizing Level 4 `aspect-ratio` (`auto`, `<ratio>`, `auto <ratio>`,
`<ratio> auto`, `inherit`, `initial`, `unset`, `!important`, `var()`, and
`@supports`, with fixed-point non-negative decimal ratios scaled by `10000` up
to `10^9` and degenerate `0` ratios behaving as `auto`) is supported across
declarations ([declarations.omg](../source/subsystems/css/declarations.omg)),
computed styles ([computed.omg](../source/subsystems/css/computed.omg)), and
layout ([blocks.omg](../source/subsystems/layout/blocks.omg)) for normal-flow
blocks (including `box-sizing: border-box` vs `content-box`, transferred
`min`/`max-height` constraints, percentage-height children against ratio-derived
heights, and automatic content-based minimum height when `overflow-y: visible`
and `min-height: auto`), replaced `<img>` elements (`<ratio>` overrides the
natural ratio while `auto <ratio>` retains the natural ratio), `inline-block`,
`position: absolute`/`fixed`, Flexbox row/column items, and CSS Grid items;
negative ratios, units, missing denominators, and extra tokens fail closed with
exit 65. CSS Text Decoration Level 3/4 `text-decoration` 4-component shorthand
(`<line> || <style> || <color> || <thickness>`), `text-decoration-line` (`none`,
`underline`, `overline`, `line-through` combinations), `text-decoration-color`
(including `currentcolor`), `text-decoration-style` (`solid`, `double`, `dotted`,
`dashed`, `wavy`), `text-decoration-thickness` (`auto`, `from-font`, non-negative
`<length-percentage>` including `em`/`rem`/`calc()` without viewport units),
`text-underline-offset` (`auto`, signed `<length-percentage>` including
`em`/`rem`/`calc()` without viewport units, inherited and preserved across
`text-decoration` shorthands), and `text-decoration-skip-ink` (`auto`/`none`)
implement §3 ancestor decoration propagation (propagating line, color, style,
thickness, and effective underline offset to in-flow block descendants while
stopping at `inline-block`, flex/grid containers or items, tables, and
`position: absolute`/`fixed`) and paint all five styles on both Ahem and
DejaVu Sans runs with `overline` and `underline` under glyphs and `line-through`
over glyphs ([declarations.omg](../source/subsystems/css/declarations.omg),
[decoration_paint.omg](../source/subsystems/graphics/decoration_paint.omg),
[raster.omg](../source/subsystems/graphics/raster.omg), and
[latin_paint.omg](../targets/text/latin_paint.omg)); duplicate line, style, or
thickness tokens, negative `text-decoration-thickness`, viewport units on
thickness or underline offset, and unknown keywords fail closed with exit 65. CSS Transforms Level 1/2 `transform` (`none`,
`inherit`, `initial`, `unset`, `!important`, `var()`, and up to 8 chained
functions: `translate()`, `translateX()`, `translateY()`, `translate3d(..., 0)`,
non-negative `scale()`/`scaleX()`/`scaleY()` with numbers or percentages, and
axis-aligned `matrix(a, 0, 0, d, e, f)`) and `transform-origin` (1-, 2-, and
zero-Z 3-value keywords, lengths, percentages, `em`/`rem`, and `calc()`) are
supported across declarations ([transform.omg](../source/subsystems/css/transform.omg)),
layout ([blocks.omg](../source/subsystems/layout/blocks.omg)), paint order
([paint_order.omg](../source/subsystems/graphics/paint_order.omg)), and rasterization
([raster.omg](../source/subsystems/graphics/raster.omg)). Non-`none` transforms
establish a stacking context and act as the containing block for both
`position: absolute` and `position: fixed` descendants; chained and nested
axis-aligned affine transforms compose in exact fixed-point without altering
surrounding flow layout, `scale(0)` collapses boxes and suppresses subtree
painting, and pure translations support borders, `border-radius`, `box-shadow`,
`linear-gradient()`, `overflow: hidden`, `opacity`, and integer-aligned text.
Winning `rotate*()`, `skew*()`, `perspective()`, 3D Z transforms or origins,
negative scales, non-axis-aligned `matrix()`, more than 8 transform functions,
negative visual coordinates, and non-unit scaling of text, `border-radius`,
`box-shadow`, `linear-gradient()`, `clip-path`, or fractional scaled borders fail closed
with exit 65. CSS Masking Level 1 `clip-path` (`none`, `inherit`, `initial`,
`unset`, `!important`, `var()`, `@supports`, `<geometry-box>` keywords
`border-box`/`padding-box`/`content-box`/`margin-box` standalone or paired with
a `<basic-shape>`, `inset()` with 1–4 signed edges and optional `round`
1–4/`/` corner radii, `circle()` and `ellipse()` with `closest-side`,
`farthest-side`, or non-negative lengths/percentages and 1–4-token `at <position>`,
and `polygon()` with `nonzero`/`evenodd` fill rules up to 16 vertices) is
supported across declarations ([clip_path.omg](../source/subsystems/css/clip_path.omg),
[declarations.omg](../source/subsystems/css/declarations.omg)), stacking-context
paint order ([paint_order.omg](../source/subsystems/graphics/paint_order.omg)),
and offscreen layer compositing ([clip_paint.omg](../source/subsystems/graphics/clip_paint.omg),
[raster.omg](../source/subsystems/graphics/raster.omg)). Any active `clip-path`
establishes a stacking context and clips backgrounds, borders, box-shadows,
outlines, text, and descendants (composing with `opacity` and nested `clip-path`
layers up to depth 8). SVG `url(...)` clip sources, `path()`, `shape()`,
`xywh()`, `rect()`, SVG reference boxes (`fill-box`/`stroke-box`/`view-box`),
polygons exceeding 16 vertices, and non-unit scaled transforms with `clip-path`
fail closed with exit 65. CSS Filter Effects Level 1 `filter` (`none`, `inherit`,
`initial`, `unset`, `!important`, `var()`, `@supports`, and chains of up to 8
functions from `blur()`, `brightness()`, `contrast()`, `drop-shadow()`,
`grayscale()`, `hue-rotate()`, `invert()`, `opacity()`, `saturate()`, and
`sepia()`) is supported across declarations ([filter.omg](../source/subsystems/css/filter.omg),
[declarations.omg](../source/subsystems/css/declarations.omg)), layout containing
blocks ([blocks.omg](../source/subsystems/layout/blocks.omg)), stacking-context
paint order ([paint_order.omg](../source/subsystems/graphics/paint_order.omg)),
and offscreen premultiplied-RGBA layer filtering ([filter_paint.omg](../source/subsystems/graphics/filter_paint.omg),
[raster.omg](../source/subsystems/graphics/raster.omg)). Any active `filter`
establishes a stacking context (and, on non-root elements, a containing block for
`position: absolute` and `position: fixed` descendants), filters the isolated
element subtree in sRGB (using separable Gaussian convolution up to radius 64 px
for `blur()` and `drop-shadow()`), and composites with `clip-path` and `opacity`
(nested up to layer depth 8). SVG `url(...)` filter references, unknown functions,
negative amounts or blur radii, percentages in `blur()` or `drop-shadow()`,
`inset` or 4th spread-radius lengths in `drop-shadow()`, unitless non-zero
`hue-rotate()` angles, chains exceeding 8 filter functions, and non-unit scaled
transforms with `filter` fail closed with exit 65. CSS Compositing and Blending
Level 1 `mix-blend-mode`, `background-blend-mode` (all 16 `<blend-mode>` values:
`normal`, `multiply`, `screen`, `overlay`, `darken`, `lighten`, `color-dodge`,
`color-burn`, `hard-light`, `soft-light`, `difference`, `exclusion`, `hue`,
`saturation`, `color`, `luminosity`, plus `inherit`, `initial`, `unset`,
`!important`, `var()`, and `@supports`), and `isolation` (`auto`, `isolate`,
`inherit`, `initial`, `unset`, `!important`, `var()`, and `@supports`) are
supported across declarations ([declarations.omg](../source/subsystems/css/declarations.omg)),
stacking-context paint order ([paint_order.omg](../source/subsystems/graphics/paint_order.omg)),
and single-pass dual-backdrop premultiplied-RGBA compositing
([blend_paint.omg](../source/subsystems/graphics/blend_paint.omg),
[filter_paint.omg](../source/subsystems/graphics/filter_paint.omg),
[raster.omg](../source/subsystems/graphics/raster.omg)) in both the Ahem and
Latin rasterizers. Any non-`normal` `mix-blend-mode` or `isolation: isolate`
establishes a stacking context and isolated backdrop group (all stacking contexts
with blended participants isolate their backdrop up to layer depth 8), composing
with `filter`, `clip-path`, and `opacity`. `background-blend-mode` blends the
single `background-image` layer against the element's `background-color` inside
an isolated background group (never blending against content behind the element,
including across `border-radius`, `background-clip`, and root/`body` canvas
propagation), is not reset by the `background` shorthand, and composes with
`mix-blend-mode`, `opacity`, `filter`, and `clip-path`. Unknown or Level 2 blend
modes (such as `plus-lighter`), comma-separated multi-layer `background-blend-mode`
lists, and invalid `isolation` keywords fail closed with exit 65.
CSS Filter Effects Level 2 `backdrop-filter` (`none`, `inherit`, `initial`,
`unset`, `!important`, `var()`, `@supports`, and chains of up to 8 filter
functions from `blur()`, `brightness()`, `contrast()`, `drop-shadow()`,
`grayscale()`, `hue-rotate()`, `invert()`, `opacity()`, `saturate()`, and
`sepia()`) is supported across declarations ([filter.omg](../source/subsystems/css/filter.omg),
[declarations.omg](../source/subsystems/css/declarations.omg)), layout
containing blocks ([blocks.omg](../source/subsystems/layout/blocks.omg)),
Backdrop Root paint planning ([paint_order.omg](../source/subsystems/graphics/paint_order.omg)),
and border-box clipped edge-clamped ROI filtering ([clip_paint.omg](../source/subsystems/graphics/clip_paint.omg),
[filter_paint.omg](../source/subsystems/graphics/filter_paint.omg),
[raster.omg](../source/subsystems/graphics/raster.omg)) in both the Ahem and
Latin rasterizers. Any active `backdrop-filter` establishes a stacking context,
a containing block for `position: absolute` and `position: fixed` descendants on
non-root elements, and a Backdrop Root (alongside `opacity < 1`, `filter`,
`clip-path`, and non-`normal` `mix-blend-mode`, while `isolation: isolate` does
not form a Backdrop Root per §3), filtering the backdrop behind the element's
rounded border box before painting the element's own background, borders,
content, and `mix-blend-mode` blend. SVG `url(...)` references, unknown filter
functions, negative amounts or blur radii, chains exceeding 8 functions, and
non-unit scaled transforms with `backdrop-filter` fail closed with exit 65.
The `style` command still prints only colors and declaration status.

### Compound selectors

The [selector matcher](../source/subsystems/css/selectors.omg) takes a lowercase
HTML element name and accepted DOM attributes. It checks every member of a
comma-separated list, including nonmatching members. Each compound can
combine a type or `*` with class, ID and attribute selectors.
For example, `a[href]` matches anchors with any `href`, including an empty
string. The attribute contributes the same specificity as a class. HTML
type and attribute names ignore ASCII case. IDs and class tokens ignore ASCII case only in full quirks
mode. They use exact case in limited-quirks and no-quirks documents.
UTF-8 identifiers and comments between complete tokens are
supported. Names keep their Unicode spelling. For example, `.é` differs
from a class spelled with `e` followed by U+0301. Case-insensitive matching
folds only ASCII. Malformed UTF-8 rejects the entire selector list.
Queries and stylesheets decode escapes in [type, class and ID names](../source/subsystems/css/matching/names.omg).
For example, `#\31 0` matches `id="10"` and `.one\,two` matches the single
class `one,two`. Escaped punctuation stays in the token. A final
backslash contributes U+FFFD. A backslash followed by a newline rejects
the list. Attribute names and unquoted values use the same identifier
scanner. For example, `[data\:key=\31 \ a]` matches `data:key="1 a"`.
The scanner finds the end of each token before decoding it, so an
escaped bracket stays inside the name or value. Only strings allow
escaped line continuations. Stylesheets support the three
[logical functions](#embedded-stylesheets). Namespace prefixes and
other pseudo-classes remain outside the stylesheet subset.

[Attribute matching](../source/subsystems/css/matching/attribute.omg)
accepts identifiers such as `[type=checkbox]` and an optional ASCII
case-insensitive flag as in `[data-state=open i]`. Both queries and stylesheets
accept single- or double-quoted strings. Equality with an empty operand
requires a present empty value. By default the [HTML case rules](https://html.spec.whatwg.org/multipage/semantics-other.html#case-sensitivity-of-selectors)
fold ASCII for 46 names including `type` and `lang`. In quirks mode
`#ID` can match `id="id"`, while `[id=ID]` still compares the exact value.
The `s` flag remains unsupported.

The [escape scanner](../source/subsystems/css/matching/escapes.omg)
follows [CSS Syntax](https://drafts.csswg.org/css-syntax-3/#consume-an-escaped-code-point)
in identifiers and quoted attribute values. For example, `[title="caf\e9"]` matches
`title="café"`. A hex escape consumes up to six digits and one optional
whitespace character. CRLF counts as one newline. Zero, surrogates and
values above U+10FFFF decode to U+FFFD. Backslash followed by a newline
continues the string. An unescaped newline or missing closing quote
rejects the entire query before it returns any elements.

At the end of a document query, [CSS block recovery](https://drafts.csswg.org/css-syntax-3/#consume-simple-block)
allows a missing final `]` after a complete name, operand or flag.
For example, `[align="center"` matches the same elements as
`[align="center"]`. A missing operand still rejects the list. An
unterminated string remains unsupported even where Chromium recovers
at EOF. The stylesheet matcher still requires the bracket because its
input can end at a rule boundary.

The [value matcher](../source/subsystems/css/matching/values.omg) compares
whole words separated by ASCII whitespace for `~=`. The `|=` operator checks
equality or a prefix followed by a hyphen, so `[lang|=en]` matches both
`en` and `en-US`. Prefix `^=`, suffix `$=` and substring `*=` comparisons
all require a nonempty operand. Every operator requires a present attribute.

```sh
omega build --build-dir build/tests/selectors --profile selector tests/omega/build.omg </dev/null
build/tests/selectors/selector_tests </dev/null
omega run --profile selector tests/omega/build.omg </dev/null
```

### Document queries

The [query API](../source/subsystems/css/query.omg) reads the parsed
document mode and returns one hit per matching element in tree order.
Each hit pairs a document-local node ID with the element's zero-based
position among all attached elements. The caller owns the result buffer.
A new query replaces its contents and a failed query leaves it empty.
Results are static. Discard IDs when the document is replaced.

```sh
omega build --build-dir build/tests/query --profile query tests/omega/build.omg </dev/null
build/tests/query/query_tests </dev/null
omega run --profile query tests/omega/build.omg </dev/null
printf '<div id=Start><p class=note>' | build/chromatic query '.note, #start'
python3 -m tests.css.queries -v
python3 -m tests.css.query_blink -v
```

The example prints 3 and 4 on separate lines. The implied `html`, `head`
and `body` elements occupy positions 0 through 2. A query can match the
template element itself. Its detached contents are outside the document.
No matches produce empty output with exit 0. Unsupported queries
give exit 65 before output. The CLI takes one selector
list of at most 1,024 bytes. Incorrect arguments give exit 64.

Queries also support child (`>`) and descendant (whitespace) combinators.
For example, `main > div a[href]` matches anchors nested anywhere in a
`div` that is a direct child of `main`. The [parser](../source/subsystems/css/matching/complex.omg)
stores up to 512 compound spans, enough for a 1,024-byte request.
The [matcher](../source/subsystems/css/matching/relationships.omg) starts at the
candidate element and follows parent links. When searching for an
ancestor, it tests the entire child chain at each possible starting
point. A closer `div` with the wrong parent cannot mask a match above it.

[Sibling matching](../source/subsystems/css/matching/siblings.omg) uses the
preceding elements of the same parent. `h2 + p` matches the immediately
following paragraph, skipping text and comments. `h2 ~ p` matches all
later sibling paragraphs. A selector such as `b + i ~ em` checks the
adjacent pair together, even when other `i` elements intervene.

The engine's [select_element](../source/subsystems/css/query.omg) implements
[Element.matches](https://dom.spec.whatwg.org/#dom-element-matches)
for connected elements in the supported selector subset. It evaluates
the supplied element only. The rest of the tree still determines
ancestor relationships, sibling ranks, language and form state.
`:scope` stays bound to the supplied element throughout the query.
For a paragraph directly inside `main`, `main > :scope` matches and
`:scope > p` misses. The document's fragment target is independent.
A valid miss returns zero hits. A detached, missing or non-element ID
is rejected. An invalid list publishes no partial result.

For [Element.closest](https://dom.spec.whatwg.org/#dom-element-closest),
the [candidate matcher](../source/subsystems/css/matching/candidates.omg)
walks from the connected element toward the root. Each step evaluates
the entire selector list. The nearest match wins regardless of list
order. A winning ancestor gets its document ordinal from one additional
preorder walk. The engine reuses the selector plan, live state and
sibling indexes throughout the search. `:scope` stays fixed at the
starting element even after the search reaches a parent.

The same engine implements [scoped descendant queries](https://dom.spec.whatwg.org/#scope-match-a-selectors-string).
It locates the connected parent in document order and continues with its
children. The parent's descendants keep their original document ordinals.
The parent itself cannot appear in the results. A selector can use
ancestors above the parent, for example `body > :scope > button` for
a search within a form that is a direct child of the body.
First and bounded queries share the same selector plan. A result that
exceeds the bound is rejected in full.

For document queries, `:root` and `:scope` both select the document
element. The [structural matcher](../source/subsystems/css/matching/structural.omg)
checks `:first-child`, `:last-child` and `:only-child` against element
siblings in the parsed tree. For example, `main > i:only-child` still
matches the `i` in `<main>before<i></i>after</main>`.

For `:nth-child()` and `:nth-last-child()`, the [sibling index](../source/subsystems/css/matching/sibling_index.omg)
counts attached elements under each parent in a single traversal. An
element's reverse position is the parent count minus its forward position
plus one. A query with only untyped positions skips the name sort.
The [formula matcher](../source/subsystems/css/matching/nth.omg) checks
[An+B](https://drafts.csswg.org/css-syntax-3/#anb-microsyntax) using
division remainders. For example, `li:nth-child(-2n + 5)` matches list
items in child positions 1, 3 and 5, counting all element siblings.
The current subset accepts odd, even, signed integers and unescaped
formulas with a closing parenthesis and magnitudes through 2,147,483,647.
Filtered lists such as `:nth-child(2 of .active)` remain unsupported.

The [typed sibling selectors](https://drafts.csswg.org/selectors-4/#typed-child-index)
`:first-of-type`, `:last-of-type` and `:only-of-type` compare HTML local
names. In `<main><i></i><b></b><i class=x></i></main>`, the `b` is the
only element of its type. The last `i` matches `.x:last-of-type`. The
earlier `i` prevents `.x:first-of-type` even though it has no class.
The same rule applies to `:nth-of-type()` and `:nth-last-of-type()`.
In this example, `.x:nth-of-type(2)` matches the second `i`.
The formula counts all earlier siblings of that type, regardless of class.

A query that needs these tests builds a [type index](../source/subsystems/css/matching/sibling_index.omg)
once. A stable merge groups attached elements by parent, namespace and exact local
name in O(n log n) comparisons. Equal keys retain tree order, even if
the parser moved elements. A forward pass assigns one-based positions.
When a group ends, a second walk assigns reverse positions just within
that group. The two passes together visit each row twice. Each candidate
can now read either position in constant time. The query releases its
scratch rows on every exit.

Document queries decode the names of supported pseudo-classes and
pseudo-elements with the same [identifier scanner](../source/subsystems/css/matching/tokens.omg).
For example, `p:\6e ot(:\65 mpty)` matches `p:not(:empty)`. The
[dispatcher](../source/subsystems/css/matching/pseudo.omg) uses the raw
end of the name to recognize a function. An escaped parenthesis is part
of the name. An actual opening parenthesis must follow the name directly.
The grammar inside each function still applies. For example, an escaped
function name does not enable escapes in the numeric formula.

Document queries accept [negation](https://drafts.csswg.org/selectors-4/#negation)
over a list of selectors. For example, `p:not(.note, [hidden])` selects
paragraphs with neither condition. The [compound scanner](../source/subsystems/css/selectors.omg)
keeps the enclosing match and list result in a stack of 16 frames.
It checks every argument even after a match. Empty arguments, invalid
list members, pseudo-elements and deeper nesting reject the whole query.

The [matches-any](https://drafts.csswg.org/selectors-4/#matches) selectors
`:is()` and `:where()` share the same stack. For example,
`main > :is(a, button):not([hidden])` selects anchors and buttons
without a hidden attribute. CSS visibility and actionability require
separate checks. An empty alternative contributes no matches, so
`:where(,a,)` selects anchors and `:is()` selects nothing. The native
query rejects unsupported nonempty arguments. Full forgiving parsing
remains open.

For a list with combinators, the [logical argument planner](../source/subsystems/css/matching/logical_plan.omg)
prepares the same [complex selectors](../source/subsystems/css/matching/complex.omg)
used by the outer query. For example, `div:has(:is(p + div i))` matches
a div containing an i that descends from a div immediately after a p.
The [relationship matcher](../source/subsystems/css/matching/relationships.omg)
tests each candidate within the original query scope. A match marks that
element. Subsequent relative steps can use the mark to find anchors.

Complex lists work directly in a compound, including a relative step.
The lists share a budget of 64 argument compounds per query. Each list
uses one bit of the same 64-bit index as relative steps. Empty alternatives,
pseudo-elements and further indexed predicates inside a complex list
refuse the whole query. The stylesheet matcher still accepts only compound
alternatives. The [comparison](../tests/css/query_blink.py) tests all
192 combinations of three functions, eight lists and eight contexts.

Queries accept [`:has()`](https://drafts.csswg.org/selectors-4/#relational)
with relative selector lists. For example, `label:has(> :checked)`
looks for a checked child and `dt:has(+ dd)` looks for an immediately
following description. The relative anchor moves with the element under
test. The query scope stays fixed. Calling `closest` with `:has(> :scope)`
on a nested element therefore returns its parent.

The [relative index](../source/subsystems/css/matching/relative.omg)
uses one 64-bit word per DOM slot for the duration of a query that
uses `:has()` or complex logical arguments. Each relative compound gets a bit. Matching elements
mark their parents, ancestors or preceding siblings in the active tree.
Marking stops at an existing bit because earlier nodes on that path
were already covered. Both sides share the same [compound evaluation](../source/subsystems/css/matching/subject.omg),
live state and structural indexes. Template contents stay separate.

The [planner](../source/subsystems/css/matching/relative_plan.omg)
records a bit for each step in a chain, then the index processes steps
from right to left. In `div:has(> b + i, > em)` the first pass for
`+ i` marks each immediately preceding element. Only marked `b`
elements can satisfy the child step of that branch. A separate
`> em` step marks its own parents. Either leading bit suffices for
the outer `div`. A malformed alternative rejects the whole query.

For repeated predicates, the planner records the first bit of each
argument and the bits for its alternatives. The compound matcher
consumes the corresponding group of results at each `:has()`, including
inside `:is()` and `:not()`. For example, `div:has(i):has(b)` requires
both descendants while `div:has(i, b)` requires either one. They can
appear in either tree order.

Native rejects nested `:has()`, pseudo-elements in the argument
and queries exceeding the shared 64-bit limit. Each argument
must close with a parenthesis. Stylesheets do not yet support `:has()`.

Document queries support [namespace prefixes](https://drafts.csswg.org/selectors-4/#type-ns)
on type and universal selectors. In an HTML-only tree, `*|div` matches
HTML divs and `*|*` matches all elements. The selectors `|div` and `|*`
require elements with no namespace, so both are valid and match nothing.
The parsed attributes of those HTML elements have no namespace.
Both `[|title]` and `[*|title]` match a title attribute. The prefix
in `[|lang|=en]` leaves the value operator `|=` intact.

Comments can separate a prefix from its local name. Whitespace inside
the name, an undeclared prefix, or a missing local name invalidates
the whole list.
The [Chromium comparison](../tests/css/query_blink.py) checks 36
combinations on a static HTML tree. The four WPT rows requiring
namespace mutations remain separate.

In HTML documents with attached SVG or MathML elements, native supports
type, universal, class, ID and attribute selectors, combinators, logical functions,
structural tests and fragment targets. Typed sibling positions group by
both namespace and local name, even for identical spellings.

[HTML 4.16.2](https://html.spec.whatwg.org/multipage/semantics-other.html#case-sensitivity-of-selectors)
requires exact type names on foreign elements. For
`<svg><linearGradient/></svg>`, the native matcher and Firefox 153.0
match only the exact spelling `linearGradient`.
Chromium 156.0.8078.79 also matches `lineargradient`. This applies
inside combinators and logical functions. For example, `a` matches
both HTML and SVG anchors. With `A`, Chromium still matches both
while native and Firefox match only the HTML anchor.

The [comparison](../tests/css/query_blink.py) checks 37 queries in each
of standards and quirks modes. Native and Chromium agree on 50 of 74.
The test checks the exact ordered results of both engines for the
remaining 24. Firefox 153.0 (Playwright Python 1.62.0, Firefox build
1538) agreed with native on all 74 in isolated script-disabled pages.
Use the [independent profile](verification.md#independent-firefox-comparison)
to repeat this check.

On SVG and MathML elements, use the exact attribute local name after
HTML parsing, for example `[viewBox]` and `[definitionURL]`. The `i` flag
folds ASCII in the value only. The [DOM lookup](../source/subsystems/dom/attributes.omg)
distinguishes the null namespace in `[href]` or `[|href]` from the
wildcard in `[*|href]`. For an SVG anchor with both `href="plain"` and
`xlink:href="XL"`, `[*|href=XL]` matches in either attribute order.
The selector `[href=XL]` misses. A literal colon in an HTML attribute
such as `xlink:href` remains part of its unprefixed name.

Firefox agrees on all 37 attribute queries and Chromium on 32. Chromium
folds four foreign attribute names where native and Firefox require
exact spelling. On `<a type="ABC">`, only Chromium misses `[|type=abc]`.
All three match `[type=abc]` and miss `[*|type=abc]`.

The [language matcher](../source/subsystems/css/matching/lang.omg)
accepts one unescaped basic range. For example, `:lang(en)` matches
`EN-us` and excludes `english`. Pinned Chromium requires a complete
subtag prefix, so `:lang(en-US)` misses `en-Latn-US`. Extended language
filtering, quoted ranges, wildcards and lists remain open.

The [DOM lookup](../source/subsystems/dom/language.omg) starts at the
subject and follows the [HTML language rules](https://html.spec.whatwg.org/multipage/dom.html#the-lang-and-xml:lang-attributes).
A language in the XML namespace takes priority on SVG and MathML.
Plain `lang` applies to HTML and SVG. An empty declaration stops
inheritance. An HTML element's literal `xml:lang` has no XML namespace.
For example, in `<math lang="es"><mi xml:lang="fr">x</mi></math>` the
math element inherits its language and the identifier matches `:lang(fr)`.
Native, Chromium and Firefox agree on 32 queries over two mixed documents.

Without a declaration on the ancestor chain the parser's last applicable
`<meta http-equiv=content-language content=...>` supplies a default.
Template contents and fragment parsing do not set this default.
The static backend has no response language header. The query follows
Blink for malformed values and tests the entire pragma value. In
particular, `content=" en "` and `content="en fr"` both miss `:lang(en)`.
These are regression fixtures for the difference from HTML's
[first-token processing](https://html.spec.whatwg.org/multipage/semantics.html#attr-meta-http-equiv-content-language).
A query can walk the ancestor chain for each candidate.

The `:empty` query follows pinned Chromium. A child element or any nonempty
text node prevents a match, including whitespace-only text. Comments,
processing instructions and detached template contents do not. The
[Selectors Level 4 draft](https://drafts.csswg.org/selectors-4/#the-empty-pseudo)
allows document whitespace. Track this difference separately from WPT
rows 106 and 107, which both match their expected ID lists.

The [link pseudo-classes](../source/subsystems/css/matching/pseudo.omg)
never read browsing history. In a document query `:link` and `:any-link`
match HTML `a` and `area` elements with an `href` attribute and
[SVG anchors](https://svgwg.org/svg2-draft/linking.html#Links) with
`href` or `xlink:href`. An empty or malformed URL still qualifies.
An HTML `link` element and an SVG `image` do not qualify.
`:visited` always yields no matches. Querying grants no navigation
or network access.

Native matches pinned Chromium on all 22 mixed link queries. Both
follow the [June 2025 MathML Core snapshot](https://www.w3.org/TR/2025/CR-mathml-core-20250624/).
For example, in `<math href="#"><mi href="#">x</mi></math>` neither
element matches `:link`. Firefox 153.0 returns both. Five queries have
different results in Firefox, all recorded in the [inventory](inventory.json).
The [editor's draft](https://w3c.github.io/mathml-core/#x3-6-linking-a)
adds a MathML `a` element with HTML link semantics. That extension
remains open. Embedded HTML and SVG links inside MathML use their
own namespace rules.

The [required attribute rules](../source/subsystems/html/forms/requirements.omg)
resolve [`:required`](https://html.spec.whatwg.org/multipage/semantics-other.html#selector-required)
and [`:optional`](https://html.spec.whatwg.org/multipage/semantics-other.html#selector-optional).
They apply to HTML selects, textareas and inputs except hidden, range,
color, submit, image, reset and button states. Unknown input types use
the text state. The presence of the boolean attribute counts even for
`required=false`. Disabled or read-only controls retain their status.
Radio buttons are tested individually. Checking whether a group has a
missing value is a separate constraint validation operation.

Native and Firefox agree on 48/48 queries. Chromium agrees on 38/48.
The difference is visible in `<input type=hidden required>` and
`<button required></button>`. Chromium selects both with `:optional`.
HTML excludes both, as do native and Firefox. The [differential tests](../tests/css/query_blink.py)
check the ordered positions in each engine, including negated,
adjacent and enabled selectors.

The [validity walk](../source/subsystems/html/forms/validity.omg) runs
after initial selections have settled and only for queries that need
[`:valid`](https://html.spec.whatwg.org/multipage/semantics-other.html#selector-valid)
or [`:invalid`](https://html.spec.whatwg.org/multipage/semantics-other.html#selector-invalid).
A missing value marks the control, its form owner and each containing
fieldset. An explicit `form` ID can name an earlier or later form,
or leave a control without an owner. A disabled fieldset exempts
descendants of its first legend from inherited disabledness. The
fieldset itself still reflects the validity of those descendants.

The [candidate rules](../source/subsystems/html/forms/constraints.omg)
cover required plain text, search, telephone and password inputs,
checkboxes, empty file inputs, textareas and selects in offline HTML.
A required single-row dropdown rejects an empty first placeholder
option that is a direct child. Other selected empty options can satisfy
the requirement. Disabled controls, read-only inputs and textareas
and descendants of a datalist are barred from validation.
Typed numeric and temporal values, color, URL, email,
pattern constraints and complex option content can still refuse the
whole query. This scope excludes scripted custom errors, form submission
and the `:user-valid` and `:user-invalid` states.

Across 168 queries, native agrees with Chromium on 166 and Firefox on
164. The two Chromium differences involve an
[image submit button](https://html.spec.whatwg.org/multipage/input.html#image-button-state-(type=image)).
HTML and Firefox include it in validation. The four Firefox differences
involve a disabled fieldset with an invalid, enabled input inside its
first legend. HTML and Chromium treat the fieldset as invalid.
The [fixtures](../tests/css/form_cases.py) exercise each difference with
the same document on both reference engines.

The [form state matcher](../source/subsystems/html/forms/disabled.omg)
supports `:enabled` and `:disabled` on HTML buttons, inputs, textareas,
selects, fieldsets, options and option groups. A disabled fieldset
exempts the subtree of its first legend child. Each outer fieldset
still applies its own rule. Following pinned Chromium, options and
groups take the disabled state of an owning select into account.
Without a select they do not inherit from a fieldset directly.
An arbitrary element with a `disabled` attribute matches neither
pseudo-class. These static queries confer no input permissions.

Form-state queries work across HTML, SVG and MathML boundaries. A
foreign element named `input` never matches `:checked`, `:enabled` or
`:disabled`. An HTML input inside `foreignObject` still belongs to its
ancestor form. The [checkedness walk](../source/subsystems/html/forms/checked.omg)
carries the form and select ancestry through foreign elements. A foreign
element named `form` cannot own a radio button via an explicit ID.
The [mixed fixtures](../tests/css/foreign.py) match Chromium and Firefox
on all 64 queries. First-match requests continue validating the rest of
the tree before publishing a handle.

The parser records which compounds need sibling, child or form traversal in
the same pass that checks their syntax. For example, in `a:link + p:empty`,
only the paragraph needs its children inspected. The adjacent combinator
locates the preceding element independently. Embedded stylesheets still
exclude structural, link and form-state tests.

The four [legacy pseudo-elements](https://drafts.csswg.org/selectors-4/#pseudo-elements)
`::before`, `::after`, `::first-line` and `::first-letter` also accept
one colon. They must end a selector in this subset. A document query can
return only elements, so `p::before` has no hits and `p::before, b`
returns the same elements as `b`. The parser validates the full list
before matching. An invalid continuation such as `b, p::before > i`
rejects the entire query. This adds no generated content to layout.

A terminal [`::slotted()`](https://drafts.csswg.org/css-scoping/#slotted-pseudo)
takes one compound selector. Document queries validate the argument and
return no elements for that branch. A complete argument can end at EOF
without a closing parenthesis. Lists inside `:not()` remain valid, while
`::slotted(p, b)` rejects the query. The outer function uses one of the
16 parser frames. Shadow tree distribution and styling remain open.

### Fragment targets

A [fragment request](../source/application/session/fragment_target.omg) sets
the target for `:target` in the current offline document. The [HTML resolver](../source/subsystems/html/navigation/fragment.omg)
uses caller-owned scratch space of up to three times the input length.
The session keeps the DOM index, with zero for an absent target. A replacement starts
without a target. The [agent API](../tools/automation/README.md#select-an-offline-fragment)
accepts decoded text. Both backends first look for the component-encoded
spelling and then the decoded text. For each spelling the first exact ID
across HTML, SVG and MathML takes precedence over any HTML `a[name]`.
An SVG anchor name never participates. HTML anchor names fold ASCII case in
quirks mode. The [tree lookup](../source/subsystems/dom/identifiers.omg)
skips detached content. See the [HTML fragment algorithm](https://html.spec.whatwg.org/multipage/browsing-the-web.html#find-a-potential-indicated-element).
The resolver and `:target` accept mixed namespaces. Scrolling and
history remain open.

### Focus in document queries

The [session](../source/application/session.omg) supplies the focused control
ID used by accessibility snapshots to the [selector engine](../source/subsystems/css/query.omg).
[`:focus`](https://drafts.csswg.org/selectors-4/#the-focus-pseudo) matches that
element throughout a query, including in relative selectors. Element scope
and the fragment target are independent. The static diagnostic and a fresh
native session have no focused control. Successful explicit focus,
text editing and checkbox activation set focus. A read-only field
can take focus even though it rejects edits.

[`:focus-within`](https://drafts.csswg.org/selectors-4/#the-focus-within-pseudo)
also matches the ancestors of that element. Only compounds that request
it walk the parent links. The walk costs at most the focused element's
depth per candidate. The current input model admits actions on direct
children of the body. Revisit indexing before allowing focus at arbitrary
depth. Shadow trees, tab traversal, autofocus, focus events and focus
styling remain open.

[`:focus-visible`](https://drafts.csswg.org/selectors-4/#the-focus-visible-pseudo)
adds a heuristic to `:focus`. A focused textbox matches even if it is
read-only. A focused checkbox initially matches. A pointer transfer to a
different checkbox hides its indicator. A click on an already focused
checkbox leaves its indicator unchanged. A successful key press restores
keyboard indication. Explicit focus and blur preserve this history.
Clearing a field through `fill` dispatches Backspace on the reference
backend. Other fills, selection and direct insertion have no key event.

The [focus tests](../tests/automation/agent/focus.mjs) compare the native
single-row model against the pinned Chromium session. This models selector
matching only. User preferences, tab order and painting a focus ring
remain open.

### Placeholder display

The [placeholder pass](../source/subsystems/html/forms/placeholder.omg)
evaluates [`:placeholder-shown`](https://drafts.csswg.org/selectors-4/#placeholder)
for HTML inputs and textareas in the active tree. An empty `placeholder`
attribute counts. A title or ARIA hint alone never matches. Read-only
and disabled controls can match. Checkbox, radio and date controls cannot.
Unrecognized input types default to text.

The [value checks](../source/subsystems/html/forms/value.omg) are shared
with constraint validation. For single-line fields they ignore CR and LF,
and for URL and email types they also ignore outer ASCII whitespace.
Textarea content retains spaces. After editing, the live empty or nonempty
state takes precedence over the original input attribute. This works
inside relative and logical selectors, including after clearing a field.
The pass does not depend on checking validity or resolving radio groups.

A [number input](https://html.spec.whatwg.org/multipage/input.html#number-state-(type=number))
with an invalid value attribute has an empty live value. The selector
does not measure placeholder painting or implement a `::placeholder` style.

[Six documents](../tests/css/form_cases.py) cover 72 queries. All agree
with pinned Chromium. Firefox agrees on 66. For example, with
`<input type=month placeholder=x>`, Firefox matches `:placeholder-shown`.
Pinned Chromium excludes it.
The same difference occurs for `week`. The [Firefox comparison](../tests/css/query_gecko.py)
checks both ordered results for all six differences. HTML excludes
`placeholder` from the [Month state](https://html.spec.whatwg.org/multipage/input.html#month-state-(type=month))
and [Week state](https://html.spec.whatwg.org/multipage/input.html#week-state-(type=week)).

#### Numeric attributes

The [numeric check](../source/subsystems/html/forms/number.omg) determines
whether a decimal attribute survives sanitization. It skips leading zeros,
counts decimal places and applies the exponent. At 309 places it compares
the significant digits with the exact overflow midpoint
`2^1024 - 2^970`. Equality rounds to infinity. Underflow to zero still
leaves a nonempty value. A saturated exponent never skips lexical checks.
This supplies only the predicate needed here. Numeric editing, step and
range validation and `valueAsNumber` remain open.

The [native tests](../tests/css/queries.py) use Python binary64 conversion
and a separate grammar for 1,138 cases. In the [64 browser comparisons](../tests/css/form_cases.py),
all matched Chromium. Firefox matched 62. For `2.` and the full-width
digit `０`, Chromium clears the value while Firefox retains it. Both
accept `2.e2`, even though HTML's [valid floating-point number](https://html.spec.whatwg.org/multipage/common-microsyntaxes.html#valid-floating-point-number)
syntax requires a digit after a decimal point. This narrow compatibility
choice applies to number input sanitization.

### Checkedness

The [HTML form pass](../source/subsystems/html/forms/checked.omg)
computes [`:checked`](https://drafts.csswg.org/selectors-4/#checked)
once per query that requests it. An active-tree walk resolves later
overrides before matching, including for `query`. Other selectors
need no form table. The pass reads the complete session projection
when available and otherwise uses markup. A query never enables input.

* A checkbox follows live input. `[checked]` still tests attribute presence.
* Checked radios with empty or absent names remain independent. For a
  nonempty case-sensitive name and the same form owner (or no owner),
  the last marked radio in the group wins. The query tracks up to 256
  groups with a checked member.
* A single-select uses the last explicitly selected option. Without
  one, a display size of one selects the first option outside disabled
  groups that is itself enabled. A disabled select can still have a
  selected option. Multiple selects and standalone options retain
  individual `selected` attributes.

The [form owner](../source/subsystems/html/forms/owner.omg) defaults
to the nearest ancestor form. An explicit `form` attribute uses the
[first matching ID](../source/subsystems/dom/identifiers.omg) in active
document order. An empty or missing target or a first match of the wrong
type means no owner. A query caches up to 64 distinct nonempty targets
including misses. Exceeding either limit rejects the whole query.

The parser can place a late input before a table. Collect connected
elements and ancestry in document order, replay the marked inputs in
insertion order, then return results in document order. This lets the
later radio win even when it is the first of the two in the final tree.

Two further insertion details follow pinned Chromium. Until a referenced form
appears, its radio competes with other unowned radios. Moving into a form
cannot restore lost checkedness. Inside an ancestor form, `name` and
`checked` preceding `form` in the tag can clear an earlier radio before
the owner changes. The comparison covers all 24 attribute orders with
and without an ancestor. Associations established only by the parser in
malformed trees remain open.

Radio and option interaction, script changes and form resets remain open.

### Radio group validity

The [group pass](../source/subsystems/html/forms/radio_constraints.omg)
reads the final checkedness of connected radios. Equal nonempty names
are case-sensitive and must share a form owner, including no owner.
If any member requires a choice, an unchecked group makes every eligible
member invalid. A disabled radio can require a choice or satisfy the
group. It never propagates its own invalidity. The pass supports 256
named groups and shares the 64-target lookup cache with validation.
Exceeding either limit refuses the query before it returns any result.

The [HTML radio rules](https://html.spec.whatwg.org/multipage/input.html#radio-button-state-(type=radio))
require a nonempty name to group two radios. For a missing or empty name,
native follows both reference engines and the
[pinned empty-name expectation](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/html/semantics/forms/constraints/form-validation-validity-valueMissing.html#L110).
The control can match `:required` without suffering from a missing value.

The 16 [radio fixtures](../tests/css/form_cases.py) cover 192 queries.
Native matches Chromium on all 192 and Firefox on 187. The five Firefox
differences share a single document. A required checked radio names a
future form. A second unowned radio with the same name clears the first
before its form arrives. All three engines leave only the second radio
checked. Native and Chromium then mark the first radio and its newly
associated form invalid. Firefox reports both as valid.

### Typed sibling cost

The original index sample below compared `5f89985` with `b662ee2`.
Build both separately and pass the older binary first. Run both
on the same CPU with the same Omega compiler. The optional mapping check
requires Linux and `strace`.

```sh
python3 tests/benchmarks/typed_siblings.py --mappings /path/to/previous build/chromatic
```

For `:only-of-type[hidden]`, these are median milliseconds over three
fresh processes per case, including startup, HTML parsing and output.
Each process must return only ordinal 3. This sample used Omega
`7a7089a` on a shared Linux x86-64 host pinned to one logical CPU.

| Siblings | Distinct names | Previous | Indexed |
| ---: | ---: | ---: | ---: |
| 1,025 | 1,025 | 24.52 | 3.01 |
| 2,049 | 2,049 | 93.94 | 4.83 |
| 4,097 | 4,097 | 347.74 | 10.84 |
| 4,097 | 5 | 9.49 | 8.98 |

The typed queries added one mapping. At 257 and 513 siblings peak live
mappings grew by 4 KiB. At 4,097 the peak across parsing and querying
remained 831,488 bytes. All mappings were released. The `:first-child[hidden]`
control added no mappings and took 9.10 and 9.39 ms respectively with
4,097 distinct names. Small timing differences are sensitive to host load.

To compare position storage, use the same script with the binary from
`e10625a` first. The harness checks reverse child, reverse typed and mixed
queries as well as the two controls. Every query must return ordinal 3.

```sh
python3 tests/benchmarks/typed_siblings.py --positions --mappings /path/to/e10625a build/chromatic
```

The `extra_mapped_bytes` field subtracts the cumulative mapped bytes of
the `:first-child[hidden]` control on the same input. It measures the
additional mapping requests independently of the process peak. With
4,097 distinct names the process peak stayed at 831,488 bytes during
parsing for every variant. The later scratch allocations changed as follows.

| Positions requested | Previous bytes | Separate tables, bytes | Extra mappings |
| --- | ---: | ---: | ---: |
| Child | 212,992 | 81,920 | 1 |
| Typed | 212,992 | 114,688 | 1 |
| Both | 212,992 | 196,608 | 2 |

A mixed query now requests two mappings. On the 257-sibling fixture,
minimum allocation sizes raised combined scratch space from 16 to 32 KiB.
It was unchanged at 513, 1,025 and 2,049 siblings. All 100 mapping
traces across both binaries, five sizes and two name distributions
balanced. These sizes describe the Linux page allocator used in this run.

### Static WPT selector cases

The [runner](../tests/css/selectors.py) reads WPT's
[`validSelectors`](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/dom/nodes/selectors.js)
and `invalidSelectors` as data. The [agent probe](../tests/css/selectors.mjs)
loads the HTML fixture once and runs both public operations on each row.
It compares `query` with the first expected ID or an empty result, and
`queryAll` with the complete ordered list. IDs come from
`getAttribute(handle, "id")`. The first handle and ordinal must agree
across the two operations.

Of 207 rows, 198 apply to HTML document queries. Five require setup that
the static fixture omits. Rows 12 and 157–159 depend on namespace mutations
made by the upstream harness and remain unrun. After the static checks
the probe sets the fragment to `target` on the same document. Row 113
passes for each operation on both backends and is reported separately.
Numbers are one-based before filtering. The remaining 193 rows measure
static ordered results. They do not exercise the JS bindings, element
contexts, detached roots, error types or NodeList lifetime.

| Backend | Operation | Static cases | Matched | Wrong IDs | Unsupported | Fragment passed | Unrun |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native | `query` | 193 | 193 | 0 | 0 | 1 | 4 |
| Native | `queryAll` | 193 | 193 | 0 | 0 | 1 | 4 |
| Pinned Chromium | `query` | 193 | 193 | 0 | 0 | 1 | 4 |
| Pinned Chromium | `queryAll` | 193 | 193 | 0 | 0 | 1 | 4 |

For searches within an element, the runner filters `TEST_QSA` by
the HTML element context. It follows the
[WPT in-document setup](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/dom/nodes/ParentNode-querySelector-All.html)
by appending a second copy of the root markup outside the search scope.
The parser creates both subtrees from bytes. This measures query scope
on a static document and leaves `cloneNode` itself untested. IDs occur
in both copies. Every result ordinal must fall strictly between the two
root ordinals. A failed recovery lookup after invalid selectors also
fails the run.

There are 199 eligible element rows. Each backend passes 194 static
cases for both `queryWithin` and `queryAllWithin`, plus row 113 with
the target fragment. Both operations reject 34 of 34 invalid selectors.
The same four namespace mutation rows remain unrun. The JSON report
keeps these numbers under `within`.

The [element probe](../tests/css/matches.mjs) loads a fresh copy of
the fixture, sets the fragment to `target` and reuses handles obtained
by literal ID. It follows the in-document `validSelectors` checks in
[Element-matches.js](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/dom/nodes/Element-matches.js).
Each ID under `expect` must match and each ID under `unexpected` must
miss. Of 153 rows flagged `TEST_MATCH`, 152 apply to this HTML document.
Row 12 needs a namespace mutation. Row 109 supplies no IDs to check.
On the remaining 150 rows, each backend passed 316 positive and 12
negative assertions. Each refused all 34 invalid selectors on the
element with ID `root` and matched `#root` again after those refusals.
These totals exclude the separate `scopedSelectors` array, detached
trees and fragments. The two probes measure different APIs and their
row counts overlap.

The same probe opens
[Element-closest.html](https://github.com/web-platform-tests/wpt/blob/268d47fe0e5c674060fc32e088cf956d754715b0/dom/nodes/Element-closest.html)
in a fresh page with scripts disabled. It reads the 29 literal
`do_test` triples as data. A successful lookup must return the same
handle as a direct ID lookup. An empty expected ID requires a null
result. Both backends pass all 29, including row 25 (`:invalid`)
and row 29 (`:has(> :scope)`). The baseline
records the exact refused rows for each backend.

The [relative selector probe](../tests/css/relational.py) extracts
literal calls from two further WPT pages with scripts disabled. For
`querySelectorAll` it compares IDs in tree order, which also matches
the order in the pinned expected lists. Single results and
`matches` booleans are checked separately. Pinned Chromium passes
all 53 assertions.

| WPT page | Native passes | Unsupported | Wrong result |
| --- | ---: | ---: | ---: |
| `css/selectors/has-basic.html` | 18/18 | 0 | 0 |
| `css/selectors/has-relative-argument.html` | 35/35 | 0 | 0 |

Rows 8 and 9 of `has-basic.html` exercise
`:has(:is(.target ~ .sibling .descendant))`. Row numbers follow the test calls in source
order, starting at one. The [inventory](inventory.json) pins the
exact rows for each backend.

Three separate WPT documents check selectors on SVG. Both backends
pass all three cases. The probe loads each pinned HTML document with
scripts disabled and performs its checks through the agent API.

| Fixture in WPT `dom/nodes/` | Check |
| --- | --- |
| `ParentNode-querySelector-svg-not-root.html` | `svg:not(:root)` returns the same element as the literal ID lookup. |
| `ParentNode-querySelectorAll-svg-class.html` | `svg.test` returns exactly one match despite an HTML element with the same class. |
| `ParentNode-querySelectors-namespaces.html` | First and all matches of <code>[*&#124;href]</code> identify the SVG element bearing an XLink attribute. |

The report lists these fixtures under `svg` separately from the 198
document cases. The [inventory](inventory.json) pins the source paths
and digests. No page script or testharness code runs.

Each operation also rejects 34 of 34 invalid selectors on both backends.
This checks the agent API's refusal and recovery. The native protocol
reports unsupported syntax and invalid syntax together. The CDP probe
checks the DOM command error. Neither verifies the JavaScript exception
class. A successful lookup after the invalid rows checks recovery.

```sh
python3 -m tests.css.selectors --backend native --check-baseline
python3 -m tests.css.selectors --backend chromium
```

The strict command fails on any unsupported static query or wrong result.
The baseline additionally checks exactly which rows native supports. A
change in either direction calls for reviewing the [inventory](inventory.json).
Unrelated driver, browser and attribute errors always fail the run.

### Embedded stylesheets

```sh
printf '<!doctype html><style>.sky{height:40px;background-color:teal}</style><div class=sky>' | build/chromatic png >build/sky.png
python3 -m tests.css.sheets -v
python3 -m tests.css.sheet_blink -v
```

Use trusted [no-quirks documents](html.md#document-compatibility-mode) with attribute-free `<style>` elements
and up to 1,024 flat rules in total. Rules support compound selectors (including
`:root`), `:is()`, `:where()`, `:not()`, and complex selectors combining
descendant (whitespace), child (`>`), adjacent sibling (`+`) and subsequent
sibling (`~`) combinators (up to 128 compounds per complex rule). The supported
properties are `color`, `background-color`, single-color `background`, `width`,
`min-width`, `max-width`, `height`, `min-height`, `max-height`, `margin` (and
side longhands), `padding` (and side longhands), `box-sizing`, `border`
(and side/component longhands across `none`, `hidden`, `solid`, `dashed`,
`dotted`, `double`, `groove`, `ridge`, `inset`, `outset`), `overflow` (`visible`, `hidden`, `clip`),
`position` (`static`, `relative`, `absolute`, `fixed`), `top`/`right`/`bottom`/`left`/`inset`,
`z-index`, `display` (`none`, `block`, `inline-block`, `flex`, `grid`, `table`,
`table-row-group`, `table-header-group`, `table-footer-group`, `table-row`,
`table-cell`), single-line and multi-line Flexbox
properties (`flex-direction`, `flex-wrap`, `flex-flow`, `justify-content`,
`align-content`, `align-items`, `align-self`, `order`, `gap`, `row-gap`,
`column-gap`, `flex-grow`, `flex-shrink`, `flex-basis`, `flex`), CSS Grid Level 1
properties (`grid-template-columns`, `grid-template-rows`, `grid-template-areas`, `grid-auto-rows`,
`grid-auto-columns`, `grid-auto-flow`, `grid-column-start`, `grid-column-end`,
`grid-row-start`, `grid-row-end`, `grid-column`, `grid-row`, `grid-area`,
`justify-items`, `justify-self`, `place-items`, `place-self`, `place-content`),
CSS 2.2 §17 / CSS Tables 3 properties (`table-layout: auto | fixed`,
`border-collapse: separate | collapse`, `border-style: none | hidden | solid | dashed | dotted | double | groove | ridge | inset | outset`,
`border-spacing` 1- or 2-value non-negative lengths,
HTML UA defaults for `table`/`thead`/`tbody`/`tfoot`/`tr`/`td`/`th`, `colspan`/
`rowspan` slot placement with section-boundary clamping, visual `thead`/`tbody`/
`tfoot` section ordering and CSS 2.2 §17.5.1 background layering behind cells,
CSS 2.2 §17.6.2 collapsed border conflict resolution (`hidden` > wider width >
style precedence `double > solid > dashed > dotted > ridge > outset > groove > inset` >
`cell` > `row` > `row-group` > `table` > top-most/left-most origin), Blink-exact
`floor(w/2)`/`ceil(w/2)` half-border splitting, spanning-cell interior edge
suppression, priority-ordered joint segment rasterization via `Kind::TableBorders`,
table padding/`border-spacing`/`border-radius` suppression in collapsed mode,
cell `vertical-align: top | middle | bottom | baseline`, shrink-to-fit `margin: auto`
centering, and fixed/auto column & row distribution in
[table.omg](../source/subsystems/layout/table.omg),
[blocks.omg](../source/subsystems/layout/blocks.omg),
[paint_order.omg](../source/subsystems/graphics/paint_order.omg), and
[raster.omg](../source/subsystems/graphics/raster.omg); non-unit scale transforms
on collapsed tables, `display: inline-table`, `<caption>`, `<colgroup>`/`<col>`,
`colspan="0"`/`rowspan="0"`, orphan internal table parts outside a table, and
nested `width: auto` tables inside `width: auto` cells fail closed with exit 65),
and CSS Custom Properties (`--*` declarations and
`var()` substitution with fallbacks, computed-value inheritance, cycle
detection, and invalid-at-computed-value-time `unset` semantics per CSS
Variables Level 1, implemented in [variables.omg](../source/subsystems/css/variables.omg)
with bounded 256-binding / 8,192-byte storage). Stylesheets also support
`@media` rule blocks (nested up to depth 8, evaluated against the 800×600
screen viewport by [media.omg](../source/subsystems/css/media.omg)): `all`,
`screen`, and `print` media types; `not`, `only`, `and`, `or`, parenthesized
grouping, and comma-separated query lists; and `width`, `height` (accepting
physical absolute lengths and constant `calc()`),
`orientation` (`portrait`/`landscape`), and `aspect-ratio` features in colon
(`min-`/`max-`/exact), boolean, and Media Queries Level 4 range syntax
(`<`, `<=`, `>`, `>=`, `=`), as well as CSS Conditional Rules Level 3
`@supports` feature queries (implemented in
[supports.omg](../source/subsystems/css/supports.omg)): `(property: value)`
tested against Chromatic's live declaration parser (including custom
properties, `var()`, `!important`, `calc()`, gradients, and transforms),
`not`, `and`, `or`, parenthesized grouping, nesting with `@media` up to depth
8, and balanced-block skipping of non-matching `@supports` bodies so
progressive-enhancement fallbacks do not fail on unsupported declarations inside
inactive `@supports` blocks, plus CSS Cascading and Inheritance Level 5
`@layer` cascade layers (implemented in
[layers.omg](../source/subsystems/css/layers.omg) with bounded 63-layer /
1,024-byte name storage and nesting depth 8 shared with `@media`/`@supports`):
statement pre-declarations (`@layer a, b;`), named, dot-separated sub-layer
(`@layer a.b`), nested, re-opened, and anonymous (`@layer { ... }`) blocks
across embedded and attached stylesheets, post-order sub-layer ranking (sub-layers
precede their parent layer), `!important` layer reversal (earlier layers win
over later layers and unlayered `!important`, while inline `!important` wins
over all layers), and layered custom properties (`--*`). Inactive `@media` and
`@supports` blocks do not register layers. Stylesheets also support CSS
Nesting Module Level 1 ([sheet.omg](../source/subsystems/css/sheet.omg) and
[selectors.omg](../source/subsystems/css/selectors.omg), bounded to style
nesting depth 8 and 65,536 matcher steps per element-rule check): explicit `&`
nesting selectors (compound `&.active`, `div&`, `&&`, `:is(&.a, &.b)`,
`:where(&)`, `:not(&)`, complex `.outer &`, `& + &`, and top-level `&` matching
`:root` with specificity `(0,0,0)`), implicit `& ` descendant prepending for
nested selectors without `&`, leading-combinator relative selectors (`> .a`,
`+ .b`, `~ .c`), `:is(<parent-selector-list>)` maximum-specificity semantics
for `&`, interleaved `CSSNestedDeclarations` source-order cascade (including
custom properties `--*`/`var()`), and nested `@media`, `@supports`, and
`@layer` block rules inside style rules. Each property is selected by
importance, inline priority, cascade layer rank, selector specificity and document
order. Later sheets can style earlier elements. A quoted selector operand such as
`[title="}"]` can contain braces and comment markers. Escaped braces inside a
class or ID also leave the rule intact. String values in declarations remain
unsupported. Unsupported selectors, other at-rules (`@import`,
`@keyframes`, etc.), Level 4 `@supports` function forms (`selector(...)`,
`font-tech(...)`, etc.), `revert-layer`, unknown media types or features,
malformed `@layer` rules or layer statements inside style rules, style nesting
beyond depth 8, layer capacity overflows, unsupported
declarations in a sheet (including inside active `@supports` and non-matching
`@media` blocks) and mixing rules with foreign elements give exit 65 before
`style`, `boxes` or `png` writes any output.

The [specificity calculation](../source/subsystems/css/matching/specificity.omg)
tracks the strongest matching selector and the strongest selector overall,
summing component weights across combinators within each complex selector.
In the following examples the element is `<div class=item>` inside `<main id=hero>`.

| Selector | Specificity | Reason |
| --- | --- | --- |
| `#missing, .item` | (0,1,0) | Only the class matches this selector list. |
| `#hero > div, main > div` | (1,0,1) | Both match; the strongest matching complex selector wins. |
| `:is(.item, #missing)` | (1,0,0) | The ID is the strongest argument. |
| `div:not(#missing, .skip)` | (1,0,1) | Negation adds the strongest argument to the outer type. |
| `div:where(.item, #missing)` | (0,0,1) | The function adds zero. |

[Selectors 4](https://drafts.csswg.org/selectors-4/#specificity-rules)
defines these weights. Each component can reach 255 across a complex selector.
A larger sum rejects the rule before rendering. Arguments use the same 16-frame
stack as document queries and must stay within the supported stylesheet
subset (complex selectors inside `:is()`/`:not()`/`:where()` remain excluded).
An unsupported nonempty argument rejects the whole sheet.

### Document colors

```sh
printf '<div style="color:teal"><p style="background-color:currentColor">Hi' | build/chromatic style
python3 -m tests.css.styles -v
python3 -m tests.css.style_blink -v
```

The `style` diagnostic parses a trusted document in Omega and emits one row
per attached element in document order. Each row contains foreground and
background in `#rrggbbaa` form, an inline declaration status and the local
element name. A row marked `partial` had at least one invalid or unsupported
declaration. An `ok` row can have no inline style. The status covers only
that element's style attribute.

The initial foreground is black and the initial background is transparent.
The diagnostic ignores external sheets, user agent rules and
presentation attributes. CSSOM serialization remains pending.
The Blink comparisons use a separate script-disabled Chromium process under
a light color scheme. They check computed values on selected fixtures,
including reparented nodes and 256 alpha levels.

## Native block geometry

```sh
printf '<!doctype html><div style="width:50.5px;height:20px"></div>' | build/chromatic boxes
python3 -m tests.rendering.boxes -v
python3 -m tests.rendering.box_blink -v
```

Each line gives `x y width height name` in document order. All four numbers
are integers in 1/64 CSS pixel units. Compare with Chromium at 800×600,
device scale one, without scrollbars. The body has an 8px default margin.
Children can overflow fixed heights. The diagnostic handles `html`, `body`,
`div`, `main`, `section`, `header`, `footer`, `nav`, `article` and `aside`.

A `display:none` element generates no boxes for itself or its descendants.
A hidden `html` produces zero rows and a white page. A hidden `body` cannot
supply the canvas background. Explicit `display:block` is supported on the
listed block elements.

The HTML parser selects the document mode once. Both stylesheet collection
and block layout read it from the same document. Quirks and limited-quirks
documents give exit 65 with no output for boxes, PNGs and embedded sheets.
The inline-only `style` diagnostic remains available in all three modes.
A failed capture leaves the agent session open.

Visible text without a supported font, unsupported inline declarations,
unsupported links, `hidden` and `dir` on rendered blocks also give exit 65.
Other browser defaults and presentational attributes remain outside the
comparison scope.

## Controlled text layout and paint

The CSS fixture shorthand recognizes `font:20px/20px Ahem` and
`font:20px/20px DejaVuSans` as separate faces. The second name is a
single controlled family identifier. Neither enables automatic font loading.
The style computation follows importance, specificity and declaration
order. A child specifying its own face overrides an inherited one.
Ordinary and Ahem rendering reject visible blocks selecting DejaVuSans.

For static font tests, select `boxes-ahem` or `png-ahem` and specify
`font:20px/20px Ahem` in the document. The computed face inherits. These
modes use metrics and rectangles verified against WPT Ahem 1.50. They
load no system or page fonts. This fixture path is separate from ordinary
screenshots, agent sessions and hosted navigation.

```sh
printf '<!doctype html><div style="width:99px;font:20px/20px Ahem;color:navy">AB CD' | build/chromatic boxes-ahem
printf '<!doctype html><div style="width:99px;font:20px/20px Ahem;color:navy">AB CD' | build/chromatic png-ahem >build/words.png
python3 -m tests.rendering.text.ahem_font
python3 -m tests.rendering.text.ahem_tests -v
python3 -m tests.rendering.text.ahem --backend native
python3 -m tests.rendering.text.ahem --backend chromium
```

Visible text must be left-to-right leaf content with opaque color and
an integral line origin. Use ASCII letters, digits, ampersands and
collapsible spaces, tabs or line breaks. The document can contain at
most 4,096 ink glyphs. A word can overflow its containing block.
The [comparison](plan.md#native-rendering) uses an 800×600 content
viewport with scrollbars hidden. Use `--platform-scrollbars` with the
Chromium command to reproduce two known differences.

## Native screenshots

```sh
printf '<!doctype html><body style="background-color:navy"><div style="height:40px;background-color:gold">' | build/chromatic png >build/example.png
python3 -m tests.rendering.paint -v
python3 -m tests.rendering.paint_blink -v
```

The `png` command takes the same trusted inputs as `boxes` and writes
one 800×600 opaque RGB8 image on stdout. It paints inline and embedded
`background-color` in normal flow, clips at the viewport and propagates
the root or body background over white. It runs offline without Chromium.
Discard output on any nonzero exit. Ordinary screenshots do not support
visible text, scrollbars, image loading or script execution yet.

The first test runs the native executable with an empty PATH and a fresh
working directory. The separate differential suite needs pinned Chromium,
Node 24 and Pillow (tested with 13.0.0). It compares all RGB pixels in 29
documents at scale one, including five sweeps of all 256 alpha values.

To test the rasterizer directly with both native and Psi, run the following
from the repository root. The 3×2 fixture exercises overlapping translucent
fills, clipping and paint order independent of node IDs. Separate checks
reject invalid dimensions, inconsistent buffers and malformed traversal links.

```sh
omega build --build-dir build/tests/raster --profile raster tests/omega/build.omg </dev/null
build/tests/raster/raster_tests </dev/null
omega run --profile raster tests/omega/build.omg </dev/null
```

## WPT rendering pairs

```sh
python3 -m tests.rendering.reftests -v
python3 -m tests.rendering.reftests --compare-chromium -v
```

The first command renders the pinned HTML files unchanged with the native
binary. The second also requires an exact RGB match with Chromium for **each
file**, including references. Only the test-to-reference check applies WPT
fuzzy metadata. The runner accepts one relative `rel=match` reference
and optional reference-specific numerical ranges. It checks the observed
maximum channel difference and count of differing pixels against the
inventory. Three infrastructure pairs test the comparison rules themselves. One CSS
Color pair tests clamping in a translucent legacy RGB background. Three
CSS Backgrounds pairs check canvas propagation under `display:none`.

Layout ignores links whose `rel` is exactly `match`, `mismatch`, `author` or
`help`. The engine never fetches an `href`. The test runner downloads only
inventory entries and checks their SHA-256 digests.

## PNG encoder

```sh
omega build --build-dir build/tests/png --profile png tests/omega/build.omg </dev/null
python3 -m tests.rendering.encoder -v
```

The [encoder](../source/subsystems/graphics/png.omg) takes tightly packed,
top-down RGB8 data. Each dimension must be between 1 and 4096. Call
`required` for the exact output size. Invalid dimensions return zero.
The encoder uses uncompressed DEFLATE blocks and takes 1,443,663 bytes
for 800×600. The test harness validates the PNG chunks and scanlines
with Python's standard library and compares native and Psi bytes.

## PNG, JPEG, and GIF decoders, DEFLATE/zlib and base64

```sh
omega build --build-dir build/tests/png_decode --profile png_decode tests/omega/build.omg </dev/null
python3 -m tests.rendering.png_decode -v
omega build --build-dir build/tests/jpeg_decode --profile jpeg_decode tests/omega/build.omg </dev/null
python3 -m tests.rendering.jpeg_decode -v
omega build --build-dir build/tests/gif_decode --profile gif_decode tests/omega/build.omg </dev/null
python3 -m tests.rendering.gif_decode -v
```

The pure-Omega graphics decoders live under `source/subsystems/graphics/` with
bounded caller-provided buffers, zero ambient I/O and fail-closed
`Invalid`/`Unsupported`/`Limit` outcomes:

- [inflate.omg](../source/subsystems/graphics/inflate.omg) decodes RFC 1950
  zlib streams and RFC 1951 DEFLATE blocks (stored `BTYPE=0`, fixed Huffman
  `BTYPE=1`, and dynamic Huffman `BTYPE=2` with canonical Kraft validation,
  single-symbol/empty distance tables, overlapping LZ77 run-length copies, and
  Adler-32 verification). Preset dictionaries (`FDICT=1`) and non-DEFLATE
  methods return `Unsupported`; malformed streams return `Invalid`; output
  overflow returns `Limit`.
- [png_decode.omg](../source/subsystems/graphics/png_decode.omg) decodes
  non-interlaced ISO/IEC 15948 PNG images into tightly packed top-down RGBA8
  across all five color types (Grayscale 1/2/4/8-bit + `tRNS`, Truecolor RGB8 +
  `tRNS`, Indexed 1/2/4/8-bit + `PLTE` + partial/full `tRNS`, Grayscale+Alpha8,
  and RGBA8), all five scanline filters (`None`, `Sub`, `Up`, `Average`,
  `Paeth`), multi-IDAT concatenation, full CRC-32 verification on every chunk,
  and ancillary chunk skipping. Adam7 interlaced images, 16-bit depths, and
  unknown critical chunks return `Unsupported`.
- [jpeg_decode.omg](../source/subsystems/graphics/jpeg_decode.omg) decodes
  ITU-T T.81 Baseline Sequential DCT (`SOF0`) 8-bit grayscale and 3-component
  YCbCr/RGB images (`4:4:4`, `4:2:2`, `4:4:0`, and `4:2:0` with in-place
  sliding-window `[3/4, 1/4]` triangle fancy chroma upsampling matching
  libjpeg-turbo/Chromium), `DQT`, `DHT`, `DRI`/`RST0`–`RST7`, `APPn`/`COM`
  (including JFIF/Adobe RGB detection), and Loeffler 13-bit integer IDCT into
  tightly packed RGBA8 (up to 4096×4096 and 1,048,576 pixels). Progressive
  (`SOF2`), extended/lossless/arithmetic modes, 12-bit precision, 16-bit
  quantization tables, 4-component CMYK/YCCK, `DNL` height=0, and non-interleaved
  multi-scan streams return `Unsupported`.
- [gif_decode.omg](../source/subsystems/graphics/gif_decode.omg) decodes
  GIF87a and GIF89a first-frame images into tightly packed RGBA8 (up to
  4096×4096 and 1,048,576 pixels) with Global and Local Color Tables, Graphic
  Control Extension transparency, sub-frame canvas placement, 4-pass
  interlacing, variable-width 3–12-bit LZW decompression with clear and
  deferred-clear handling, and extension sub-block skipping. Malformed streams
  fail closed as `Invalid` and over-limit dimensions/buffers return `Limit`.
- [base64.omg](../source/subsystems/graphics/base64.omg) implements WHATWG
  Infra forgiving-base64 decoding and `data:image/png;base64,...`,
  `data:image/jpeg;base64,...`, `data:image/jpg;base64,...`, and
  `data:image/gif;base64,...` URL parsing.
- [image_table.omg](../source/subsystems/graphics/image_table.omg) decodes
  active inline `<img>` PNG, Baseline JPEG, and GIF data URLs into bounded RGBA8
  storage (up to 64 images and 4 MiB total pixel storage) before layout and
  rasterization. HTML `width`/`height` dimension attributes apply as
  specificity-0 presentational hints; CSS 2.2 replaced sizing preserves
  intrinsic dimensions, single-axis aspect ratios and `min`/`max` constraint
  transfer across `display: block`, inline / `inline-block` and
  `position: absolute`/`fixed` images; rasterization applies CSS Images 3
  `object-fit` (`fill`, `contain`, `cover`, `none`, `scale-down`) and CSS Values
  4 `object-position` (1-, 2-, and 4-value `<position>` keywords, lengths,
  percentages, `em`/`rem`, viewport units, and `calc()`, default `50% 50%`)
  with content-box clipping, background letterboxing, and Skia-compatible 8-bit
  fixed-point premultiplied bilinear sampling alongside `border-radius`,
  `padding`, `border`, `box-shadow`, `opacity`, `visibility: hidden`, and 2D
  translations. Missing, remote, or unsupported image formats (such as
  progressive JPEG or GIF), invalid 3-value `object-position` declarations, and
  non-unit `transform: scale()` on replaced images with non-default
  `object-fit`/`object-position` fail closed with exit 65 while images inside
  `display: none`, `<head>` or `<template>` are skipped.


