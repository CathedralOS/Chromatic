# Linux verification at 5ed1e80

The [run report](verification-5ed1e80.json) covers the 84 commands in
the [inventory at 5ed1e80](https://github.com/CathedralOS/Chromatic/blob/5ed1e80/docs/inventory.json).
This revision measures the pure native and Psi URL constructors. Later
work on ICU, hosted HTTPS and Ahem is outside this run.

To reproduce, check out `5ed1e801b01cdd190da9f1d007cfc9c1af6045e9b2b91fb486546dd7eb72bfee`
in a clean directory. Set up the matching pinned Omega compiler, library
and sandboxed Chromium per that revision's README. This run used Linux
x86-64, Python 3.12.14, Pillow 13.0.0 and Node 24.22.3.

```sh
export OMEGA_WORKERS=1
python3 tools/verify.py all --list
python3 tools/verify.py all
```

All 84 commands passed, with zero failed or unrun. Commands with known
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
| WPT URL constructors, native | 954 | 0 | 0 | 33 |
| WPT URL constructors, Psi | 954 | 0 | 0 | 33 |
| WPT URL constructors, Node | 987 | 0 | 0 | 0 |
| WPT URL constructors, Chromium | 888 | 99 | 0 | 0 |
| WPT IDNA projection, native | 1,021 | 0 | 0 | 1,761 |
| WPT IDNA projection, Psi | 1,021 | 0 | 0 | 1,761 |
| WPT IDNA projection, Node | 2,775 | 7 | 0 | 0 |
| WPT IDNA projection, Chromium | 2,728 | 54 | 0 | 0 |
| File URL differential against Node | 10,440 | 0 | 0 | 0 |
| Shared and native automation tests | 22 | 0 | 0 | 0 |
| Solid background documents | 29 | 0 | 0 | 0 |
| Style, geometry and screenshot documents | 25 | 0 | 0 | 0 |

All 33 unrun URL constructor cases have non-ASCII domains. The IDNA
projection uses 2,782 runnable cases from three separate WPT resources.
It excludes one upstream skip, the empty host in `IdnaTestV2.json`
object 40. The generated file URL comparison includes 644 expected
rejections. Its own denominator excludes all WPT resources.

Four unpaired-surrogate inputs remain unsupported in both html5lib
runs. See the [five tree cases](plan.md#nul-handling) and the URL failure
indices and observed output digest in the pinned inventory. The rendering
pairs include three infrastructure checks and four CSS comparisons.
One intentional fuzzy comparison differs by 255 across 100 pixels.
All ten corresponding native and Chromium images agreed pixel for pixel.

## Screenshot measurement

The [raw sample](measurement-5ed1e80.json) includes one trial per backend
and fixture. Two or 64 rules paint the same 256 stripes. Each worker
opened one page and produced three captures. All 12 decoded images
matched the independent RGB expectation at 800 × 600. Reproduce the
measurement with `python3 tests/measure.py --repeats 1` after the build.

The shared host was running concurrent work. The native backend here
only implements a limited document pipeline. Process RSS was sampled
after warm captures, excludes Node, can count shared pages more than once
and does not measure peak memory. These data check the measurement
procedure. Release budgets require controlled hardware and repeated trials.
