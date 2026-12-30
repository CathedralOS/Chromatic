# Trusted HTTPS fixtures

Run these commands from the [project root](../README.md).

## Opt-in HTTPS fixture rendering

The separate [hosted target](../targets/hosted/build.omg) exercises real HTTPS navigation
for **trusted test fixtures** on Linux x86-64. The default application still
has no network dependency. This target gives native libraries process
privileges, including filesystem and network access. Only use trusted local
libraries, resolver configuration, URLs and peers. These tests do not
establish safety for arbitrary web content.

Check out [Network](https://github.com/CathedralOS/Network/commit/401e7e14dd0dbfdbcee52f0bfe4c6dd0c07c9061)
and [Cryptography](https://github.com/CathedralOS/Cryptography/commit/29a81b9b08873f3cffd2b248bd214ca0c8f909b9159553acaca92db656656f07)
beside Chromatic. Install libsoup 3.6, glib-networking, libidn2, libpsl,
libbrotli1, libzstd1 and OpenSSL 3. Install the zstd CLI to generate
checksummed test responses. The hosted tests also require Python h2 4.2 (Debian
`python3-h2`) for an independent HTTP/2 peer and Python `websockets==16.0`
for the secure messaging test. The HTTP/2 peer verifies both anonymous
and credentialed exchanges. It inspects the HPACK never-indexed flag on
CONNECT and the cookie order on a later page.
Run `python3 tools/verify.py hosted` for the recorded profile. It checks
that both siblings are clean Git checkouts at the exact revisions before
building and running the following commands. This check detects revision
drift. Use trusted worktrees and trusted system libraries.

```sh
omega build build.omg </dev/null
omega build --build-dir build/targets/hosted targets/hosted/build.omg </dev/null
python3 tests/hosted.py -v
omega build --build-dir build/targets/origin targets/origin/build.omg </dev/null
python3 tests/origin.py -v
python3 tests/origin_cors.py -v
python3 tests/origin_transfer.py -v
python3 tests/event_source.py -v
```

The last five commands exercise [live origin sessions](origin.md) in a separate process.
That target can opt into [live linked styles](origin.md#linked-stylesheets)
without a precomputed list of fixture digests.
For local validation of a DNSSEC answer against an independently
granted numeric peer, use the [DNSSEC origin profile](origin.md#dnssec).

The suite needs Node 24 for the [named-fixture agent test](../tools/automation/README.md#trusted-https-fixtures).
It creates an ephemeral certificate and loopback HTTPS server. It
checks the actual requested paths, including fragment removal and relative
redirects, and compares the final PNG byte for byte against offline output.
It also checks refusal without a PNG for an unrelated trust anchor,
failed HTTP status, wrong content type or digest, malformed UTF-8 and a
response one byte above the decoded body limit. A persistent HTTP/1.1 peer
returning 421 must see exactly one request. Hosted navigation treats this
as a transport failure and produces no output. The pinned Network version
also disables automatic authentication for 401 and 407 responses.

For a known fixture, supply the canonical permitted HTTPS origin without
a trailing slash, initial URL, absolute PEM trust bundle path and lowercase
SHA-256 of the expected decoded document. Obtain that digest independently
from the trusted fixture before navigation.

```sh
timeout 45 build/targets/hosted/chromatic_hosted "$ORIGIN" "$URL" "$CA_FILE" "$SHA256" >page.png
```

For an offline consumer, append `document` as the final argument to
obtain the verified HTML before newline normalization. The binary
response consists of the following fields, in order.

| Bytes | Field |
| --- | --- |
| 4 | ASCII `CHD1` |
| 1 | Number of redirects, 0 through 5 |
| 4 | Final request URL byte length, unsigned big-endian, 1 through 8,192 |
| variable | Canonical final request URL, without fragment |
| 1 | Reserved zero |
| 4 | Body byte length, unsigned big-endian, at most 262,144 |
| variable | Exact pinned body bytes |

Require a successful process exit and one complete frame with no
trailing bytes. Discard the entire output on failure. Request URLs
can contain sensitive query data. Protect the arguments and output.
The response carries no network authority. Passing the bytes to the
offline session creates a fresh static document with no live origin or
subresource loading.

Only same-origin HTTPS is permitted, with at most five redirects and no
userinfo. A successful document must be UTF-8, exactly text/html, status
200, at most 256 KiB after decoding and match the supplied digest. The pin
protects the renderer input. It does not restrict IP ranges or replace
certificate verification. The host provider has a five-second socket
timeout. Supervise total time externally. The default PNG and document
modes have no cookie jar, subresource fetching or script execution.

### Per-hop timing

Append `timeline` in place of `document` to obtain an ordered trace and
the same verified document. This mode uses Network's streaming transport
and ClockObservation. Each GET allows 5 seconds to headers, 5 seconds
between reads and 10 seconds total. It permits 1 MiB of encoded body
and 256 KiB after decoding. The parent automation deadline still applies.
These limits can reject a document that the buffered mode accepts.

The frame starts with ASCII `CHN1`, a one-byte count from 1 to 6 and a
four-byte big-endian record size of 55. The records come first, in request
order. One complete `CHD1` document follows. Require the hop count to be
one more than its redirect count. Every record except the last must be a
redirect. The last must be a 200 with the exact decoded document size.

Each record contains eleven pairs of a one-byte tag and a four-byte
unsigned big-endian value.

| Pair | Tag | Value |
| --- | --- | --- |
| 1 | HTTP version 0, 1 or 2 for 1.0, 1.1 or 2 | HTTP status |
| 2 | GTlsProtocolVersion | Decoded body bytes |
| 3–5 | Zero | Request header, response header and response body bytes reported by libsoup |
| 6–11 | One if present, zero if missing | Total, DNS, TCP to TLS start, TLS to connect end, request to response start and response to end, in microseconds |

Missing intervals have value zero. A present interval can also be zero.
These monotonic durations can overlap. Provider byte counts can include
HTTP framing and omit TLS or link overhead. Protect timings, sizes and
the final request URL. The records omit intermediate URLs and all header
values. Discard all bytes on nonzero exit or invalid framing.

The local five-redirect test checks every status, the compressed length,
the decoded size and the exact final document. An additional redirect,
a wrong pin, a cross-origin hop or a trust failure withholds the frame.

### Linked stylesheet fixture

Use this separate PNG mode for a trusted page that links one to eight stylesheets.
Supply the document SHA-256 digest followed by the mode and one SHA-256
digest per stylesheet, in DOM order. Each digest covers the decoded UTF-8
bytes of one resource. Repeat a digest for repeated links.

```sh
timeout 75 build/targets/hosted/chromatic_hosted "$ORIGIN" "$URL" "$CA_FILE" "$SHA256" stylesheet "$CSS_SHA256" "$SECOND_CSS_SHA256" >styled.png
```

This mode uses Network's strict URL and IDNA handling and one fresh private
navigation session per invocation. The grant covers the entire origin.
Each resource is limited to 64 KiB and five same-origin HTTPS redirects.
Cookies can flow between permitted requests, including redirects. Session
state is discarded at process exit. Use only a dedicated fixture origin.

The document pin must match before parsing and link discovery. Use
`<!doctype html>` and attached `<link rel="stylesheet" href="…">` elements.
The hosted renderer checks the parsed document mode before requesting
stylesheets. Quirks and limited-quirks documents fail with exit 65.
An optional `integrity` attribute may accompany these two attributes in
any order. Before sending any stylesheet request, check all metadata,
check the link count against the digest count and
resolve every href against the final document URL. Reject any forbidden
origin at this stage. The `stylesheet` mode loads sheets serially. Each must have status 200,
exactly text/css and its own matching digest. A failed check stops further
requests. Each verified sheet joins the cascade at its link's position.
CSS bytes never pass through the HTML tokenizer. A caller should bound the
whole run as shown above, including all redirects.

Use `parallel` in place of `stylesheet` to authorize concurrent GETs to the
same origin. All initial requests can reach the peer before any stylesheet
pin is checked. Choose this only when the resources are independent and
you permit that disclosure. Requests share one cookie snapshot. Apply
response cookie changes in document order. Follow allowed redirects
individually after the batch, checking the grant again at each hop.
These requests bypass the resource cache. A failed check produces no PNG.
The profile allows up to 128 KiB encoded and 64 KiB decoded per sheet.
The initial group and each redirected fetch have a ten-second deadline.
Set an external deadline for the entire render.

With HTTP/2 the provider can multiplex the initial requests. The hosted
test waits for both stylesheet requests on one connection before sending
gzip responses in reverse order. It checks pixels against inline CSS and
checks that a failed caller pin withholds the entire image. HTTP/1.1
connections are also allowed.

For a link with `integrity="sha384-…"`, supply the standard padded
base64 digest of the decoded stylesheet. Generate it locally with
`openssl dgst -sha384 -binary style.css | openssl base64 -A`. This strict
profile accepts one to eight ASCII whitespace-separated sha256, sha384
or sha512 tokens in up to 1024 bytes. Reject unknown algorithms, malformed
base64, missing padding and options before contacting any stylesheet
endpoint. One digest at the strongest listed algorithm must match. A
weaker match cannot override it. The caller's SHA-256 pin is always
checked independently. The profile supports same-origin responses only.

The fixture rejects base elements, other links, media conditions, foreign
elements and nested imports. These restrictions leave the offline renderer
and the named-fixture document format unchanged.

Exit 64 indicates usage, 77 indicates an origin or URL refusal, 69 indicates
fetch failure (including certificate validation and response limits), and
65 indicates a rejected response, redirect or document. Renderer errors
propagate to the caller.

## HTTP/3 loopback fixtures

<a id="http3"></a>

The QUIC profile builds both the [live browser target](origin.md#live-http3)
and the pinned target below. Live tests use Node 24, GLib,
libidn2, libbrotlidec, libzstd and nginx with HTTP/3 and the HTTPS proxy module.
The [binary transfer tests](origin.md#single-use-binary-transfers)
use an isolated nginx QUIC listener and a local TLS service that checks
the uploaded bytes and controls response timing.
Set `NGINX_BIN` to the absolute executable path if nginx is outside PATH.

The separate [QUIC target](../targets/quic/build.omg) renders an HTTPS
document and up to eight same-origin stylesheets on Linux x86-64.
It contacts only the selected loopback address. The trusted caller
supplies the origin, initial URL, absolute CA bundle path, a lowercase
SHA-256 document pin, the address family and one lowercase SHA-256 pin
per stylesheet in document order. Use a DNS name in the HTTPS origin.
The name selects the TLS identity. This target has no DNS lookup or
TCP fallback. The bundle extends the native provider's trust roots.

Use the same pinned siblings as above. Follow the
[Network instructions](https://github.com/CathedralOS/Network/tree/401e7e14dd0dbfdbcee52f0bfe4c6dd0c07c9061/hosted/http3)
to build the verified quiche 0.30.2 FFI release. Install OpenSSL 3
and put gtlsserver from Debian 13 ngtcp2-server on PATH. Use only
trusted native code and private test inputs.

```sh
export LD_LIBRARY_PATH="$PWD/../Network/build/quiche/quiche-0.30.2/target/release"
python3 tools/verify.py quic
timeout 30 build/targets/quic/chromatic_quic "$ORIGIN" "$URL" "$CA_FILE" "$SHA256" ipv6 "$CSS_PIN" >page.png
```

Use ipv4 for 127.0.0.1 or ipv6 for ::1. Omit the last pin for a document
without linked CSS. The [peer test](../tests/quic.py) verifies the actual
request paths and HTTP/3 stream IDs and compares the PNG to the offline
layout renderer. The QUIC profile uses a five-second document budget and
a ten-second stylesheet budget on a second connection. All stylesheets
share that connection. The [shared fixture package](../targets/fixture/)
checks digest pins, UTF-8, link targets and optional CSS integrity metadata
and attaches accepted sheets in DOM order. A failed check withholds the PNG.

Each response requires status 200, a single exact text/html or text/css
media type as appropriate, no Content-Encoding and at most 65536 body
bytes. No redirects, cookies, alternate services, ambient credentials,
JavaScript fetching or arbitrary web browsing are supported here. This
target uses the same restricted layout renderer as the hosted fixtures.
Neither the ordinary hosted profile nor the offline executable loads quiche.

### HTTP/3 profile event tests

Run `python3 tools/verify.py quic-events` with quiche, Node 24,
OpenSSL and aioquic 1.2 on isolated IPv4 and IPv6 loopbacks. The
[peer](../tests/events_http3.py) checks the same [browser callback](../tests/profile_events.mjs)
as the TCP test. It verifies cookie changes across a compressed stream,
reconnect and 204, omitted credentials, an unfinished event ID, a refused
redirect and an abort while a Unicode event stream is still live.
The client rejects raw profile subscription commands before navigation.

The [independent feed test](../tests/event_source.mjs) blocks a response
until a credentialed page visit releases it. It checks that the feed omits
cookies on every retry, then holds four feeds open, refuses a fifth and
verifies release by rebinding the four client ports. Pending reads and
an abandoned subscription are cancelled separately.

### HTTP/3 profile socket tests

Run `python3 tools/verify.py quic-socket` with the same quiche and browser
dependencies, Node 24, OpenSSL and Python with aioquic 1.2 and wsproto 1.2.
The [peer](../tests/socket_http3.py) serves pages and a WebSocket over
IPv4 and IPv6 loopback. It constrains stream credit to 256 bytes, checks
the exact CONNECT headers and verifies that a later navigation uses a new
connection. Run every case with and without cookies. In the private
exchange a page-only cookie skips CONNECT, the HttpOnly session cookie
rotates, and the next page receives both in path order.
The [same callback](../tests/extended_socket.mjs) runs against
HTTP/2 in the hosted suite. No external server or nginx is needed for the
socket tests.

### Inspect HTTP/3 fixture timing

Use `timeline4` or `timeline6` in the family position to request a
`CHQ1` prefix followed by the same PNG. The worker checks every grant,
digest and attachment before writing the prefix. Discard all output if
the child fails, including render or write failures. Keep the binary
output private. Timings and resource counts can reveal page structure.

```sh
timeout 30 build/targets/quic/chromatic_quic "$ORIGIN" "$URL" "$CA_FILE" "$SHA256" timeline6 "$CSS_PIN" >page.chq &&
node --input-type=module <<'JS'
import {readFileSync, writeFileSync} from 'node:fs';
import {decodeQuicTimeline} from './tools/automation/quic.mjs';
const {png, timeline} = decodeQuicTimeline(readFileSync('page.chq'), 1);
writeFileSync('page.png', png);
console.log(timeline.flatMap(batch => batch.streams.map(stream => ({
  resource: batch.kind, position: stream.resourceIndex, stream: stream.streamId,
  waitingUs: stream.headersUs - stream.submittedUs,
  receivingUs: stream.completeUs - stream.headersUs
}))));
JS
```

Pass the exact number of expected stylesheets to the
[decoder](../tools/automation/quic.mjs), including zero.
The two connections each start a fresh monotonic clock before binding
UDP. Elapsed microseconds mark provider observations and include local
scheduling. Compare intervals within each connection. The worker sends
no URL, certificate, pin, header value or wall clock in these records.

The magic is followed by one byte for connection count and a four-byte
big-endian stream record size of 15. Each subsequent pair uses a one-byte
tag followed by a four-byte big-endian time in microseconds.

| Record | First pair | Second pair | Third pair |
| --- | --- | --- | --- |
| Connection | stream count, ready | kind (1 document, 2 stylesheets), total | |
| Stream | stream ID, submitted | Network phase ID (4 complete), headers | resource position, complete |

Each connection is immediately followed by its streams in request order.
Positions start at zero. IDs start at zero on each connection and advance
by four. The [worker](../targets/quic/timeline.omg) reads the phase ID
using Omega reflection. A single connection carries just the document.
