# Linux verification at 966be24

The [run report](verification-966be24.json) covers the 57 commands in
the [inventory at 966be24](https://github.com/CathedralOS/Chromatic/blob/966be24/docs/inventory.json).
This revision predates the native URL constructor. The URL rows below
measure only the two external references.

To reproduce, check out `966be241128ca1878e6fea83e37f6fb0a5d89acfe397acb08c03fd17d3815792`
in a clean directory. Set up the matching pinned Omega compiler, library
and sandboxed Chromium per that revision's README. This run used Linux
x86-64, Python 3.12.14, Pillow 13.0.0 and Node 24.22.3.

```sh
export OMEGA_WORKERS=1
python3 tools/verify.py all --list
python3 tools/verify.py all
```

All 57 commands passed, with zero failed or unrun. Commands with known
divergences require exact recorded baselines. Selected results follow.
Rows overlap and repeated runs of the same cases count once.

| Cases | Passed | Failed | Unsupported | Unrun |
| --- | ---: | ---: | ---: | ---: |
| html5lib tokenizer initial states | 7,042 | 0 | 4 | 0 |
| html5lib tag assembly in Data | 6,700 | 0 | 4 | 0 |
| WPT trees with scripting disabled, native | 346 | 0 | 0 | 0 |
| WPT trees with scripting disabled, Chromium | 341 | 5 | 0 | 0 |
| WPT color values, native | 685 | 0 | 0 | 0 |
| WPT color values, Psi | 685 | 0 | 0 | 0 |
| WPT rendering pairs, native | 7 | 0 | 0 | 0 |
| WPT URL constructors, Node | 987 | 0 | 0 | 0 |
| WPT URL constructors, Chromium | 888 | 99 | 0 | 0 |
| Shared and native automation tests | 22 | 0 | 0 | 0 |
| Solid background documents | 29 | 0 | 0 | 0 |
| Style, geometry and screenshot documents | 25 | 0 | 0 | 0 |

Four unpaired-surrogate inputs remain unsupported in both html5lib
runs. See the [five tree cases](plan.md#nul-handling) and the URL failure
indices and observed output digest in the pinned inventory. The rendering
pairs include three infrastructure checks and four CSS comparisons.
One intentional fuzzy comparison differs by 255 across 100 pixels.
All ten corresponding native and Chromium images agreed pixel for pixel.

## Screenshot measurement

The [raw sample](measurement-966be24.json) includes one trial per backend
and fixture. Two or 64 rules paint the same 256 stripes. Each worker
opened one page and produced three captures. All 12 decoded images
matched the independent RGB expectation at 800 × 600. Reproduce the
measurement with `python3 tests/measure.py --repeats 1` after the build.

The shared host was running concurrent work. The native backend here
only implements a limited document pipeline. Process RSS was sampled
after warm captures, excludes Node, can count shared pages more than once
and does not measure peak memory. These data check the measurement
procedure. Release budgets require controlled hardware and repeated trials.
