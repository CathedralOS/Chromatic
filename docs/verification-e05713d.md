# Linux verification at e05713d

The first complete inventory run used a clean checkout of
`234a3401f3c29af46b06510847ac31a0f8af32bde7e45d0c7b1e97d34c9966aa`.
[PR 55](https://github.com/CathedralOS/Chromatic/pull/55) merged during
the run. Its squash commit `e05713d22df0252e304e14b6d4f1a36132f6e3d33a7c031aa9be6d3b23eda148`
has the identical source tree `49c987272d2b0ece17605f061f4acca50cae0305de4b0ef819c76dcb4b61df20`.

Use the [inventory at that revision](https://github.com/CathedralOS/Chromatic/blob/e05713d/docs/inventory.json)
for the exact commands, upstream commits, SHA-256 checksums and scope. With
the matching Omega binary and library on Linux x86-64, Node 24.22.3, Python
3.12.14, Pillow 13.0.0 and sandboxed Chromium 156.0.8078.79, run the following
in a clean checkout of that revision.

```sh
python3 tools/verify.py all --list
python3 tools/verify.py all
```

All 43 commands passed, with zero failed or unrun. The [run report](verification-e05713d.json)
includes the compiler and binary digests. Times reflect a shared cloud host
with concurrent work. Use the timings only to estimate test duration.

| Selected case counts | Passed | Failed | Unsupported | Unrun |
| --- | ---: | ---: | ---: | ---: |
| html5lib tokenizer initial states | 7,042 | 0 | 4 | 0 |
| html5lib tag assembly in Data | 6,700 | 0 | 4 | 0 |
| WPT trees, native | 346 | 0 | 0 | 0 |
| WPT trees, Chromium | 341 | 5 | 0 | 0 |
| WPT hex and named color rows, native | 655 | 0 | 0 | 0 |
| WPT hex and named color rows, Psi | 655 | 0 | 0 | 0 |
| Shared and native Node automation tests | 22 | 0 | 0 | 0 |
| Computed color documents | 17 | 0 | 0 | 0 |
| Block geometry documents | 23 | 0 | 0 | 0 |
| Control rectangle documents | 30 | 0 | 0 | 0 |
| Solid background documents | 29 | 0 | 0 | 0 |

The four unpaired-surrogate inputs occur in both html5lib rows. The five
Chromium failures are the recorded NUL divergences in `plain-text-unsafe.dat`
cases 24, 25, 26, 47 and 48. The reference command checks their identities
and output digest. See [NUL handling](plan.md#nul-handling).

The rows overlap. Repeated native runs count once per case. The selected
tree cases use disabled scripting. The color rows check extracted values.
All 13,920,000 screenshot pixel positions matched. Later additions such as
embedded stylesheets and WPT rendering pairs require separate evidence.
