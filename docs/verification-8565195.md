# Linux verification at 8565195

This baseline adds controlled Ahem text, an explicit ICU domain provider
and a separate loopback HTTPS fixture run. The [combined profile](verification-8565195.json)
passed 100 of 100 commands. The [hosted profile](hosted-8565195.json)
passed three of three, including the repeated offline build. Both clean
checkouts produced the same offline binary digest.

A command passes when its results meet its declared test conditions.
Baseline checks require the exact recorded divergences, including
unsupported inputs. The numbers below count cases. Suites overlap.

| Cases | Passed | Failed | Unsupported | Unrun |
| --- | ---: | ---: | ---: | ---: |
| html5lib tokenizer initial states | 7,042 | 0 | 4 | 0 |
| html5lib tag assembly in Data | 6,700 | 0 | 4 | 0 |
| WPT trees with scripting disabled, native | 346 | 0 | 0 | 0 |
| WPT trees with scripting disabled, Chromium | 341 | 5 | 0 | 0 |
| WPT color values, native | 685 | 0 | 0 | 0 |
| WPT color values, Psi | 685 | 0 | 0 | 0 |
| WPT rendering pairs, native | 7 | 0 | 0 | 0 |
| WPT URL constructors, native | 954 | 0 | 0 | 33 |
| WPT URL constructors, Psi | 954 | 0 | 0 | 33 |
| WPT URL constructors, native with ICU | 987 | 0 | 0 | 0 |
| WPT URL constructors, Node | 987 | 0 | 0 | 0 |
| WPT URL constructors, Chromium | 888 | 99 | 0 | 0 |
| WPT IDNA projection, native | 1,021 | 0 | 0 | 1,761 |
| WPT IDNA projection, Psi | 1,021 | 0 | 0 | 1,761 |
| WPT IDNA projection, native with ICU | 2,772 | 10 | 0 | 0 |
| WPT IDNA projection, Node | 2,775 | 7 | 0 | 0 |
| WPT IDNA projection, Chromium | 2,728 | 54 | 0 | 0 |
| File URL differential against Node | 10,440 | 0 | 0 | 0 |
| Shared and native automation tests | 22 | 0 | 0 | 0 |
| Solid background documents | 29 | 0 | 0 | 0 |
| Style, geometry and screenshot documents | 25 | 0 | 0 | 0 |
| Ahem documents, native | 14 | 0 | 0 | 0 |
| Ahem documents, Chromium | 14 | 0 | 0 | 0 |
| Hosted loopback tests | 9 | 0 | 0 | 0 |

## Interpreting the results

The pure Omega URL constructor leaves 33 non-ASCII domains unrun. The
explicit native ICU build handles all 987 constructor cases. The IDNA
projection covers 2,782 inputs from three resources after excluding
one upstream skip for an empty host. The ten ICU differences reduce to
four scalars unassigned in Unicode 16.0, U+3F8CD, U+32931, U+32B9A and
U+3E8AC. The [pinned inventory](https://github.com/CathedralOS/Chromatic/blob/8565195/docs/inventory.json)
gives case indices and result digests. The generated file URL comparison
has a separate denominator including 644 expected rejections.

Both html5lib runners exclude four unpaired surrogate inputs. The five
tree failures are on the Chromium reference side. See the [tree analysis](plan.md#nul-handling).
The seven WPT rendering pairs include three infrastructure checks and
four CSS pairs. One fuzzy pair differs by 100 pixels with a maximum
channel difference of 255. The ten images in the cross-backend check
matched exactly.

The Ahem checks compare 70 boxes and 6,720,000 pixel positions per
backend with a fixed 800 × 600 content viewport. Chromium scrollbars
are suppressed. A separate platform-scrollbar probe has two known
clipping differences, outside this denominator. The hosted checks use
a temporary loopback TLS peer, an explicit trust file and pinned bodies.
Later work on link discovery, following links, linked CSS and ordinary
font shaping is outside this revision.

## Reproduce

Check out `8565195f7145f49ae7b125e2b5ccfed132a303834cd6d996a1f0583f46b15c9e`.
Follow the [setup instructions for that revision](https://github.com/CathedralOS/Chromatic/blob/8565195/README.md)
with the pinned Omega compiler and library, ICU 76.1 and sandboxed
Chromium. These runs used Linux x86-64, Python 3.12.14, Pillow 13.0.0
and Node 24.22.3. For the hosted profile use clean sibling Network and
Cryptography checkouts at the hashes in the report.

```sh
export OMEGA_WORKERS=1
python3 tools/verify.py all
python3 tools/verify.py hosted
```

## Screenshot measurements

The [raw sample](measurement-8565195.json) measures one trial for each
backend on two fixtures with 256 stripes and either two or 64 rules.
Three captures per page yielded 12 images. Every decoded RGB pixel
matched the independent expectation. Repeat with
`python3 tests/measure.py --repeats 1` after the build.

Use this sample to verify the procedure. The host was shared, and the
backends have different feature coverage. Sampled resident memory
excludes Node and may count shared pages multiple times. It measures
warm captures and can miss peaks. Performance gates still require
controlled, repeated trials.
