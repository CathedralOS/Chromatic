# Linux verification at Chromatic 6033387

The combined run completed all 124 commands. **123 passed and one
failed.** Two Psi cases exceeded the deadline in the DOM suite.
[Both passed separately](#dom-retry) under the original time limits.
The combined command exited with status 1.

## Scope

This run covers the offline browser, native and Psi checks, optional ICU
and the pinned Chromium reference on Linux x86-64. It includes the first
implementation of live `:checked`. The snapshot predates the later form
owner, fragment and DOM namespace work. It excludes the separate network,
encoding and optional font profiles.

The [verification report](verification.json) records the exact Git revision,
input inventory, upstream commits, binary and compiler digests and commands.
A successful baseline comparison can include known mismatches. The
[selected results](results.json) use the same log numbers as the report.

## Case counts

| Check | Passed | Failed | Unsupported or unrun | Total |
| --- | ---: | ---: | ---: | ---: |
| HTML tokenizer initial states | 7,042 | 0 | 4 | 7,046 |
| HTML tags in the Data state | 6,700 | 0 | 4 | 6,704 |
| WPT trees, native | 918 | 0 | 0 | 918 |
| WPT trees, Chromium | 909 | 9 | 0 | 918 |
| Ahem, native and Chromium each | 14 | 0 | 0 | 14 |
| WPT selectors, native and Chromium each | 193 | 0 | 5 | 198 |
| WPT invalid selectors, native and Chromium each | 34 | 0 | 0 | 34 |
| WPT colors, native and Psi each | 685 | 0 | 0 | 685 |
| URL constructors, native and Psi each | 954 | 0 | 33 | 987 |
| URL constructors, ICU and Node each | 987 | 0 | 0 | 987 |
| URL constructors, Chromium | 888 | 99 | 0 | 987 |
| IDNA, native and Psi each | 1,021 | 0 | 1,761 | 2,782 |
| IDNA, ICU | 2,772 | 10 | 0 | 2,782 |
| IDNA, Node | 2,775 | 7 | 0 | 2,782 |
| IDNA, Chromium | 2,728 | 54 | 0 | 2,782 |

The tokenizer and tag exclusions contain unpaired surrogates. Tree tests
disable scripting. The tag checks overlap the tokenizer corpus. Chromium
reproduced the nine recorded tree differences, including their output
digests. The native comparison had no tree differences.

| WPT tree file | Chromium mismatch numbers |
| --- | --- |
| `plain-text-unsafe.dat` | 24, 25, 26, 47, 48 |
| `tests_innerHTML_1.dat` | 76 |
| `template.dat` | 120, 124 |
| `noscript01.dat` | 13 |

Selector results apply separately to the first match and the complete
ordered set. Both checks skipped the same four namespace mutations and
one fragment setup. Each rejected all 34 invalid inputs.

The [native capture](native.json) and [paired capture](measurement.json)
verify the RGB output for two and 64 active rules at 800 by 600. Each
used one repetition on a shared machine. The two warm captures reuse
the page. RSS sums live worker descendants, excludes Node and may
double-count shared pages. This sample cannot establish peak memory
or a performance threshold.

## DOM retry

Step 93 passed 46 of 48 tests. Psi exceeded the 60-second deadline
during formatting reconstruction and foster parenting. Both passed
in a [separate retry](retry.json) using the same compiler, browser
digest, source revision, worker count and original per-process timeout.
The retry took 90.674 seconds in total. It leaves the original command
failure in the report.

## Reproduction

Use the [inventory at this revision](https://github.com/CathedralOS/Chromatic/blob/6033387600a5b5289fc7ea86333e6bd410de74b2ff5fbd11a10d63a28029e6b5/docs/inventory.json).
Build Omega `91593256d64b05e3d3ddcf10c75e6e240e1c533f` in release mode
and point `OMEGA_LIBRARY_ROOT` at the matching library. Put the compiler
and sandboxed Chromium 156.0.8078.79 on `PATH`. Install ICU 76.1 with
matching data, Node 24.22.3, Python 3.12.14 and Pillow 13.0.0. The checkout
contains the original test paths and suite definitions.

```sh
git worktree add --detach ../chromatic-6033387 6033387600a5b5289fc7ea86333e6bd410de74b2ff5fbd11a10d63a28029e6b5
cd ../chromatic-6033387
export OMEGA_WORKERS=2
python3 tools/verify.py all --list
python3 tools/verify.py all
```

To repeat just the affected tests after building the same revision, run

```sh
python3 tests/dom.py -v DocumentTests.test_formatting_reconstruction DocumentTests.test_foster_parenting
```
