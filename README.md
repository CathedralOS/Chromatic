# Chromatic

Chromatic is a browser engine in Omega with headless automation and desktop browsing as its target workflows. The first native component normalizes newlines in the HTML input stream. There is no native document parser or renderer yet.

## Linux x86-64 quick start

Use the [pinned Omega revision](docs/inventory.json) and its matching bundled library. With Omega checked out beside Chromatic, build the compiler using Rustup and the toolchain specified in Omega.

```sh
(cd ../Omega && cargo build --locked --release -p omega)
export PATH="$PWD/../Omega/target/release:$PATH"
export OMEGA_LIBRARY_ROOT="$PWD/../Omega/source/library"
omega build build.omg </dev/null
printf 'one\r\ntwo\r' | build/chromatic_preprocess
python3 tests/input.py -v
```

The executable reads UTF-8 on stdin and writes normalized bytes to stdout. Each CRLF or lone CR becomes LF, including across reads. The 4096-byte buffer limits working space only. Empty input succeeds. Reported I/O failures return exit status 74. Decoding, BOM removal, character references and tokenizer-specific NUL handling belong to other stages.

The test command uses Python 3's standard library, rebuilds the executable and compares five cases against expected bytes in native and Psi modes. It also runs all 363 nonempty sequences of up to five CR, LF and ordinary bytes and a 16 MiB stream through the native path.

See the [development plan](docs/plan.md) and [dependency and test inventory](docs/inventory.json).

## Headless reference

Run the [Chromium adapter](tools/reference/README.md) explicitly on a trusted static fixture. This Node 24 tool is separate from the native engine. The comparison suite requires the exact Chromium version and CDP revision recorded in the inventory.

```sh
printf '<title>Example</title><button>Next</button>' | node tools/reference/chromium.mjs
node --test tools/reference/chromium.test.mjs tests/reference.mjs
```

The differential test compares plain text in an explicit HTML body with the same text passed through the Omega preprocessor. A browser upgrade fails the pin check until the reference is reviewed.
