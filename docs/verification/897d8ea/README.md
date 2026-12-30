# Linux compiler evaluation on Chromatic b580816

This run changed only the Omega revision in the inventory after
[the encoding prescan](https://github.com/CathedralOS/Chromatic/pull/156).
It exercises the compiler fixes for cursor postconditions and affine
disposal on an earlier browser snapshot. Subsequent browser and library
changes need their own verification.

## Results

The [combined run](verification.json) passed 117 of 119 commands.
Two Python suites hit five 60-second timeouts in Psi subprocesses on a
shared host. The [separate retry](retry.json) lists the affected tests.
It used a clean checkout of the same revision with two workers and the
original timeouts. All 48 DOM tests and 11 tag tests passed. The rebuilt
native executable compared byte for byte equal to the first build. The
combined report retains the original failures.

The [hosted run](hosted.json) passed five commands, including 19 hosted
tests and 12 origin tests. The [first HTTP/3 run](quic-initial.json)
passed three commands and failed one. The coded response fixture could
not launch `nginx`. With `NGINX_BIN` pointing to the HTTP/3 build from
Debian package `nginx` version `1.26.3-3+deb13u10`, the [second HTTP/3
run](quic.json) passed four commands, including all six HTTP/3 tests.

A baseline pass can include expected divergences. The native tree builder
matched 918 of 918 scripting-disabled WPT cases. Pinned Chromium matched
909 of 918 with the nine recorded divergences. The [screenshot samples](measurement.json) include one repetition
on a shared host. Use them for capture and RGB verification only.

## Reproduction

The combined run and the network runs used local commits `897d8ea` and
`c5d08d2` respectively. Their Git tree, inventory digest, compiler digest
and offline executable digest match. Recreate the tree from a clean
Chromatic clone using a new worktree. The local commit ID will vary.

```sh
base=b580816ee41fccc291c9aaa7427a30f6b8712cf0751c3d98d186d1c50255649b
git worktree add --detach ../compiler-evaluation "$base"
cd ../compiler-evaluation
old=7a7089a994961ec1bfc24727ddf7f50b8ce763ee
new=91593256d64b05e3d3ddcf10c75e6e240e1c533f
sed -i "s/$old/$new/" docs/inventory.json
git add docs/inventory.json
test "$(git write-tree)" = f8ad204ee92b1faa11cc0e520f7b3524b5c79461571154254a62e2ece835d4b8
git commit -m "Evaluate Omega $new"
```

Use the compiler and bundled library at `$new` and the dependencies
listed in the recreated checkout's verification and hosted guides.
The HTTP/3 peer needs quiche and an HTTP/3-enabled nginx. Keep each
sibling library at the revision recorded in the recreated inventory.

```sh
export OMEGA_WORKERS=2
python3 tools/verify.py all
python3 tools/verify.py hosted
python3 tools/verify.py quic
```

Run the two suites separately in a clean worktree of the same tree.

```sh
omega build build.omg </dev/null
sha256sum build/chromatic
python3 tests/dom.py -v
python3 tests/tags.py -v
```
