# HTML named character reference table

Run from the repository root with Python 3.10+ and the project's Omega compiler on PATH.

```sh
python3 tools/entities/generate.py --output source/subsystems/html/tokenizer/entity_table.omg
python3 tools/entities/generate.py --output source/subsystems/html/tokenizer/entity_table.omg --check
```

The generator fetches the immutable [WHATWG HTML build snapshot](https://github.com/whatwg/html-build/blob/283a3531a61106d07d9a7d9fb3e6f3b9bfd33d70/entities/out/entities.json). For offline use pass `--input path/to/entities.json`. Both paths verify the SHA-256 digest before parsing or writing anything. The [published table](https://html.spec.whatwg.org/entities.json) had the same digest at import. To update, compare both sources, review the licensing and changed mappings, change the pinned revision and digest together, regenerate and run tokenizer tests.

Rows use case-sensitive ASCII order after removing the leading ampersand. The 2,231 rows include all 106 legacy spellings without a semicolon. Name bytes occupy a shared pool with a final offset marking its end. For row indices below `COUNT`, `name_byte(row, position)` returns zero past the last byte, which sorts a shorter spelling before all longer names that share the prefix. This supports binary searches within a matching range of rows. `MAX_LENGTH` includes the semicolon where present. `first(row)` and `second(row)` return Unicode scalar values, with zero reserved for a missing second scalar.

The [WHATWG license](https://github.com/whatwg/html-build/blob/283a3531a61106d07d9a7d9fb3e6f3b9bfd33d70/LICENSE) applies BSD-3-Clause to portions incorporated into source code. Keep [NOTICE.txt](NOTICE.txt) with the generated source and include it with distributed binaries. The notice also preserves the upstream XML entity data terms.
