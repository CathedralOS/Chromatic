# URLs and origins

Run these commands from the [project root](../README.md).

## Native URL components

```sh
omega build --build-dir build/tests/opaque --profile opaque tests/omega/build.omg </dev/null
build/tests/opaque/opaque_tests </dev/null
omega run --profile opaque tests/omega/build.omg </dev/null
omega build --build-dir build/tests/params --profile params tests/omega/build.omg </dev/null
build/tests/params/params_tests </dev/null
omega run --profile params tests/omega/build.omg </dev/null
omega build --build-dir build/tests/ipv6 --profile ipv6 tests/omega/build.omg </dev/null
build/tests/ipv6/ipv6_tests </dev/null
omega run --profile ipv6 tests/omega/build.omg </dev/null
omega build --build-dir build/tests/ipv4 --profile ipv4 tests/omega/build.omg </dev/null
build/tests/ipv4/ipv4_tests </dev/null
omega run --profile ipv4 tests/omega/build.omg </dev/null
omega build --build-dir build/tests/authority --profile authority tests/omega/build.omg </dev/null
build/tests/authority/authority_tests </dev/null
omega run --profile authority tests/omega/build.omg </dev/null
omega build --build-dir build/tests/components --profile component tests/omega/build.omg </dev/null
build/tests/components/component_tests </dev/null
omega run --profile component tests/omega/build.omg </dev/null
```

The [authority parser](../source/subsystems/url/authority.omg) uses a caller
buffer at least as large as the UTF-8 input. It parses absolute HTTP(S), WS(S)
and FTP URLs with ASCII domains, IPv4, bracketed IPv6 and decimal ports. A numeric final label
selects the IPv4 parser, including short forms and hexadecimal or octal
numbers. The URL serializer writes four decimal octets. The parser decodes
host escapes after finding the port and path. The [IPv6 parser](../source/subsystems/url/ipv6.omg)
serializes the first longest run of at least two zero pieces as `::`.
ASCII hosts include `xn--` labels. Invalid decoded UTF-8 and U+FFFD
fail parsing. A non-ASCII domain returns `NeedsIdna`. Use its decoded
host span only to request whole-domain ToASCII. Pass a successful
result separately to `absolute::mapped_domain` with the unchanged
scratch buffer. The pure constructor reports `Unsupported` without a
provider.
For non-special schemes such as `sc:`, opaque hosts retain ASCII case
and literal percent escapes. A host may be empty when neither credentials
nor a port separator is present. Only `Ready` yields usable URL components.

The [serializer](../source/subsystems/url/components.omg) accepts a
preprocessed suffix after the authority or a hostless slash-led path.
Use `serialize` for special network URLs, `hierarchy` for non-special
hierarchical paths and `file` for absolute file paths. Drive-letter parsing
works on Linux too. Constructing a file URL never opens a file. The three returned offsets separate path,
query and fragment, preserving empty delimiters. Discard output on failure.

The [form serializer](../source/subsystems/url/params.omg) consumes the query
without its leading `?`. It returns the byte length, including zero for
an empty result. Discard partial writes on capacity failure. All URL
components run without network authority.

The [absolute URL record](../source/subsystems/url/absolute.omg) indexes
the canonical URL in an output buffer. The href may contain credentials.
Use [origin serialization](../source/subsystems/url/origin.omg) with that
record and its matching buffer to serialize only
the scheme, host and optional port for network URLs. For supported non-special URLs
such as `data:text/plain,x` and `sc://Host` the serialized origin is `null`. Never use
that string as an identity or permission. For offline `blob:` URLs,
the serializer uses a second pair of scratch buffers to parse the
payload once. There is no live blob registry. Parsing credentials grants no
permission to transmit them. The diagnostic accepts length-prefixed
UTF-8 inputs. A null base selects absolute parsing. An explicit empty
base fails even with an absolute input. A supported base enables
relative resolution, including scheme-relative URLs and query or fragment
replacement. The diagnostic limits each input, base and intermediate
resolved URL to 4,096 bytes and reads batches smaller than 32 KiB.
Exceeding capacity fails the test. Unsupported rows count as unrun.

Run the [URL tests](../tests/url/) as Python modules from the repository
root. The [transport](../tests/url/transport.py) checks each backend's
response format and verifies Chromium's revision. The comparison modules
own their fixtures, expected values and baseline checks.

```sh
omega build --build-dir build/targets/url targets/url/build.omg </dev/null
python3 -m tests.url.protocol -v
python3 -m tests.url.constructors --backend native --check-baseline
python3 -m tests.url.constructors --backend psi --check-baseline
```

## URL constructor comparison

Run `python3 -m tests.url.file_urls` after the URL build to compare 10,440
file URL inputs against Node. It exercises drive replacement, dot
segments, host inheritance and mixed separators without opening paths.

```sh
python3 -m tests.url.constructors --backend node
python3 -m tests.url.constructors --backend chromium --check-baseline
```

Both runs compare URL constructor results independently with the pinned
WPT data. These are reference backends. Only input and optional base
strings reach the constructor. The harness never requests the URLs.
The Node run records its Ada, Unicode and ICU versions. The Chromium run
checks the installed browser revision and uses the offline CDP session.

Omit `--check-baseline` to fail on any disagreement. Case numbers start
at one and exclude comment strings. The [plan](plan.md#url-parsing)
records differences and the scope of the comparison.

### Internationalized domain names

After the URL build, run the [IDNA comparison](../tests/url/idna.py) separately.
The constructor receives each input as a host in `https://…/x`. The
[results](plan.md#internationalized-domain-names) include known
reference differences, unsupported native cases and one upstream skip.
Omit `--check-baseline` for a strict check of runnable cases.

```sh
python3 -m tests.url.idna --backend native --check-baseline
python3 -m tests.url.idna --backend psi --check-baseline
python3 -m tests.url.idna --backend node --check-baseline
python3 -m tests.url.idna --backend chromium --check-baseline
```

The separate [native ICU constructor](../targets/url/international.omg)
uses the same offline fixtures and reporting. Select it explicitly on
Linux x86-64 with ICU 76.1 and Unicode 16.0. The full `icu` profile above
runs the provider checks and these commands. Without `--check-baseline`
the IDNA comparison reports ten failures and exits unsuccessfully.

```sh
omega build --build-dir build/targets/url-icu --profile url_icu targets/url/build.omg </dev/null
python3 -m tests.url.international -v
python3 -m tests.url.constructors --backend icu --check-baseline
python3 -m tests.url.idna --backend icu --check-baseline
```
