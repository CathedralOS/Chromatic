# Combined compiler evaluation on Chromatic 18684b7

All 121 commands in the [verification report](verification.json) passed
in one run on Linux x86-64. This snapshot changes only the Omega pin to
`91593256d64b`. It includes the original DOM and tag suites with their
normal deadlines. The [earlier run](../897d8ea/README.md) records their
timeouts on a different browser snapshot.

## Coverage

Command success includes matching expected divergences. Each line
below refers to this snapshot. The [selected result records](results.json)
are keyed by log number in the report. They retain unsupported selector
rows, URL mismatch IDs and IDNA suite details.

| Check | Passed | Failed | Unsupported or unrun | Total |
| --- | ---: | ---: | ---: | ---: |
| HTML tokenizer initial states | 7,042 | 0 | 4 | 7,046 |
| WPT trees, native | 918 | 0 | 0 | 918 |
| WPT trees, Chromium | 909 | 9 | 0 | 918 |
| WPT static selectors, native | 76 | 0 | 117 | 193 |
| WPT static selectors, Chromium | 193 | 0 | 0 | 193 |
| URL constructors, native and Psi each | 954 | 0 | 33 | 987 |
| URL constructors, ICU and Node each | 987 | 0 | 0 | 987 |
| URL constructors, Chromium | 888 | 99 | 0 | 987 |
| IDNA, native and Psi each | 1,021 | 0 | 1,761 | 2,782 |
| IDNA, ICU | 2,772 | 10 | 0 | 2,782 |
| IDNA, Node | 2,775 | 7 | 0 | 2,782 |
| IDNA, Chromium | 2,728 | 54 | 0 | 2,782 |

The four tokenizer exclusions are unpaired surrogates. Tree checks
disable scripting. Five additional selector cases need namespace or
fragment setup. Later changes to query parsing, first-match automation
and the test packages require their own checks. The combined run
excludes the separately invoked network profiles.

The [native capture](native.json) and [paired capture](measurement.json)
used one repetition on a shared host. They record image checks and
timings for reproduction. A single sample cannot establish a performance
threshold.

## Reproduction

The local evaluation commit is `085de5a`. Recreate its exact tracked
contents from the merged base and verify the Git tree before building.
Local commit IDs and timings will differ.

```sh
base=18684b7bb94fd8beb688c9e4a97f571820548d3989338f109f99668a605385eb
git worktree add --detach ../omega-121 "$base"
cd ../omega-121
old=7a7089a994961ec1bfc24727ddf7f50b8ce763ee
new=91593256d64b05e3d3ddcf10c75e6e240e1c533f
sed -i "s/$old/$new/" docs/inventory.json
git add docs/inventory.json
test "$(git write-tree)" = 02654f490ef4ff174389c682829d07dbbac3c3f506efcc05b6fbe3717751e01c
git commit -m "Evaluate Omega $new"
```

Use the release compiler and bundled library at `$new`. Install the
dependencies in the recreated checkout's verification guide, including
the pinned Chromium reference. Check its inventory for library revisions.
The report records compiler, inventory and executable SHA-256 digests.

```sh
export OMEGA_WORKERS=2
python3 tools/verify.py all
```
