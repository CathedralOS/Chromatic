# Omega 91593256 on Chromatic 60fef72

This check covers the browser and library changes since the
[121-command evaluation](../085de5a/README.md). It changes only the
compiler pin at `60fef72`. The combined suite has since grown to 124
commands. The runs below are focused checks on the newer snapshot.

## Optional integrations

All five reports have the same source revision, inventory, release
compiler and native executable digests. All 22 commands passed.

| Profile | Commands | Test coverage |
| --- | ---: | --- |
| [hosted](hosted.json) | 8 | 19 hosted, 19 origin, 4 CORS, 7 transfer and 1 event stream |
| [dnssec](dnssec.json) | 3 | 6 validated origin tests |
| [quic](quic.json) | 4 | 14 HTTP/3 tests |
| [quic-dnssec](quic-dnssec.json) | 3 | 5 validated HTTP/3 tests |
| [encoding-reference](encoding-reference.json) | 4 | 19 encoding tests and 1,642 Chromium comparisons |

The two DNSSEC suites include signed-answer expiry with pooled requests.
The encoding comparison includes 336 documents and 1,306 raw byte
inputs. Chromium matched 1,634 cases. The eight known differences are
described in the [encoding guide](../../encoding.md#big5-double-mappings).

## Offline engine and automation

* The stack, selector and query profiles passed as native executables
  and in Psi.
* All 918 scripting-disabled WPT tree cases passed natively. The
  tokenizer passed 7,042 of 7,046 initial-state cases with four
  unsupported unpaired surrogates.
* Both [native query operations](selectors.json) matched 184 of 193
  static WPT selectors. Nine were unsupported, zero returned wrong
  IDs and five additional cases need setup. Each operation rejected all
  34 invalid inputs.
* All 30 session tests and 38 automation tests passed. The latter
  exercise explicit native and Chromium backends.
* The offline CSS suites passed 23 query, 7 style and 8 stylesheet tests.
  The first query comparison run passed 11 tests. The 39-document
  fixture hit the Chromium session deadline during concurrent builds.
  The unchanged 12-test suite passed in 55.944 seconds on three logical
  CPUs with the original deadlines. The 3 computed color tests and the
  32-document stylesheet comparison also passed.

## Reproduction

Create the evaluated Git tree from the merged base. The local evaluation
commit was `73c1f5b`. A different local commit ID is expected.

```sh
base=60fef72af9c429dee0e310197a588c3721aa2edf071d431f9254b9b84663f713
git worktree add --detach ../omega-integration "$base"
cd ../omega-integration
old=7a7089a994961ec1bfc24727ddf7f50b8ce763ee
new=91593256d64b05e3d3ddcf10c75e6e240e1c533f
sed -i "s/$old/$new/" docs/inventory.json
git add docs/inventory.json
test "$(git write-tree)" = a188bd76a2a52ba6b41e3eafacb90aa37c89d9f1c465c5af408e792a8364256e
git commit -m "Evaluate Omega $new"
```

Use the compiler and bundled library at `$new` and the sibling library
pins in the recreated inventory. Follow the checkout's verification,
hosted, origin and encoding guides to prepare the optional dependencies.
These runs used one worker for the standalone Omega profiles and the
encoding profile, two for network and CSS tests. The integration reports
list the exact commands for each profile.

```sh
set -eu
export OMEGA_WORKERS=1
omega source format --check $(git ls-files '*.omg')
python3 tests/verification/packages.py
omega build build.omg </dev/null
sha256sum build/chromatic
python3 -m tests.css.selectors --backend native --check-baseline
python3 tests/session.py -v
python3 tests/trees.py --backend native --check-baseline
python3 tests/html5lib.py
for item in 'query query query_tests' 'selectors selector selector_tests' 'stack default stack_tests'
do
  set -- $item
  omega build --build-dir "build/tests/$1" --profile "$2" tests/omega/build.omg </dev/null
  "build/tests/$1/$3" </dev/null
  omega run --profile "$2" tests/omega/build.omg </dev/null
done
python3 tools/verify.py encoding-reference
export OMEGA_WORKERS=2
node --test --test-concurrency=1 tools/automation/*.test.mjs
python3 -m tests.css.queries -v
python3 tests/styles.py -v
python3 tests/sheets.py -v
python3 -m tests.css.query_blink -v
python3 tests/style_blink.py -v
python3 tests/sheet_blink.py -v
for suite in dnssec quic-dnssec hosted quic
do
  python3 tools/verify.py "$suite"
done
```
