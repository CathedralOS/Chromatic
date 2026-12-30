# Trusted HTTPS origin sessions

The optional Linux x86-64 [origin target](../targets/origin/origin.omg)
lets a caller open changing documents and follow their links. Use it
for a trusted application such as a local documentation server. It
does not authenticate a specific version of a page. For immutable
fixtures keep using [named, pinned HTTPS loads](hosted.md).

Use the sibling revisions and system libraries in [the verification
inventory](inventory.json). Run `python3 tools/verify.py hosted` to build
the offline renderer and both optional HTTPS targets and to exercise them
on loopback. See the [automation example](../tools/automation/README.md#live-pages-from-a-trusted-origin).

## Grant and lifetime

Pass a canonical ASCII HTTPS origin with a DNS hostname, no slash, an
independently chosen IPv4 or IPv6 literal in `peer`, and an absolute PEM
bundle path in `caFile`. The origin determines the port. The original
hostname remains the HTTP authority, TLS server name and certificate
identity. Direct HTTPS connections use the numeric peer. The default
profile performs no name lookup. The optional [DNSSEC profile](#dnssec)
adds an independent resolver grant. The [DoQ profile](#confirm-a-site-with-dns-over-quic)
requires a matching HTTP/3 binding and address. These profiles request no proxy or
an alternative service. Keep the trust file and
executables stable for the session. The native code, its dependencies
and the server must be trusted. Never take the grant from a document.

One `withOrigin` invocation owns one navigation process, one private
Network Browser and one serialized request queue. Pages share HSTS
rules. Credentials default to `omit`. Set `credentials: 'same-origin'`
to let the private cookie jar observe and send cookies, including on
redirects. The process ends with the callback. Use a new invocation
when changing identity, peer or trust. A supplied AbortSignal revokes the
whole network session, including pending I/O. Already sent requests
cannot be undone. Session state is held in memory only.

`openURL` and `navigateURL` accept absolute URLs. Network normalizes text,
applies HSTS and checks the grant at every hop. A cleartext URL can only
proceed if a learned rule upgrades it to the granted HTTPS origin. At
most five redirects are followed. By default, all stay on one origin. Fragments do not reach the
server. `follow` resolves a link handle against the current document.
Edits to the returned link metadata cannot change its destination.
Replacing the content locally removes the navigation base. Offline
documents have no URL-loading methods.

Only a complete HTTP/1.1, HTTP/2 or HTTP/3 200 response with one
`text/html` Content-Type and valid UTF-8 replaces the current page.
The [transport check](../targets/navigation/media.omg) ignores ASCII
case in the type and accepts one optional charset parameter. The label
can be an unquoted or quoted token. It must resolve to UTF-8 using
[the same six labels as the engine](../source/subsystems/encoding/labels.omg).
For example, `Text/HTML;charset="UTF-8"` works. Extra parameters, duplicate
fields and unsupported encodings fail before linked requests start.
The consumer does no MIME sniffing or transcoding. On rejection the
old document and its handles survive. Network may have already processed
cookies or HSTS from a response. A successful replacement invalidates prior handles.
`navigation()` returns a session-local ID, final request URL, redirect count, HTTP version
(1, 2 or 3) and the observed SHA-256 of the decoded bytes. That digest is
computed after receipt. Treat URLs, digests and page contents as private.

The prototype uses the existing static HTML backend. It does not execute
scripts or submit forms. Subresource loading is off by default. Ordinary visits open a fresh HTTP pool
per hop. Limits include 1,024 navigations per profile, 4,363 URL bytes,
256 KiB encoded and 64 KiB decoded per response, five seconds per hop
and a 35-second transport watchdog per navigation once dequeued.

### How the launcher chooses a worker

[Startup policy](../tools/automation/origin-grant.mjs) validates the
grant and copies its destinations before the launcher reads a binary.
It chooses the worker, arguments, initial frame and expected reply.
Each worker independently checks its startup arguments and subsequent
commands. The [offline grant tests](../tests/origin_grant.mjs) exercise
these decisions with `node tests/origin_grant.mjs`.

| Route | Required options in addition to origin and trust | Page pool | Ordered pages |
| --- | --- | --- | --- |
| Direct HTTPS | `peer` | Yes | Yes |
| CONNECT | `connectProxy` instead of `peer` | No | Yes |
| Validated HTTPS | `peer`, `dnssec` | Yes | No |
| HTTP/3 | `peer`, `http3Source` | Yes | Yes |
| Validated HTTP/3 | `peer`, `http3Source`, `dnssec` | Yes | No |
| DoQ-confirmed HTTP/3 | `peer`, `http3Source`, `doq` | No | No |

The last two columns describe plain page loads. Selecting linked styles,
additional origins, the private page cache, an alternative service, CORS,
a transfer or a shared profile stream disables both operations. The sections
below describe the extra permissions each of these choices requires.

## Private page cache

Add `pageCache: true` to a direct numeric HTTPS grant to share up to
four decoded responses across pages in one origin session. Include
`http3Source` to use the same cache policy over HTTP/3. Each visit
checks the active profile, peer, partition, HSTS and normalized URL.
The key includes the path and query after IDNA and URL processing.
Fragments do not distinguish entries. Nothing survives the session.

Both transports accept the optional anonymous navigation grants below.
Only the active origin keeps stored responses. The QUIC cache uses
one source interface, with no Alt-Svc, DNS or TCP fallback. A
direct grant can also [cache linked stylesheets](#cache-linked-stylesheets).
The [signed cache](#validated-cache) checks DNSSEC on every read.
The cache excludes proxies, DoQ, page groups and optional origin services.

`page.navigation()` and each successful journal response include
`cacheStatus` for the final hop. A fresh hit reports the HTTP version
that supplied the stored representation.

| Value | What happened |
| --- | --- |
| `network` | The peer supplied the body |
| `fresh` | Network reused a fresh entry without contacting the peer |
| `revalidated` | The peer confirmed the stored representation with HTTP 304 |

Reload requests validation even when the entry is fresh. Responses
with `no-store` stay out of the cache. A response may vary on
`Accept-Encoding` alone. Network combines all Vary lines and matches
the exact coding preference used by both workers. A wildcard, another
selector or a changed selection on 304 prevents reuse. A selected
cookie bypasses reuse. Neither worker accepts an Authorization field.
An accepted cookie change invalidates stored bodies. A failed validation
cannot authorize stale data. A full 200 replacement uses the new
response metadata when the page is visited again. Each network hop
has a five-second provider I/O timeout. The launcher limits the whole
navigation to 35 seconds.

## Additional navigation origins

For anonymous top-level pages, leave credentials at `omit` and pass
`navigationOrigins` as one to seven extra pairs of canonical HTTPS origin
and numeric peer. Each entry authorizes **all paths** on that origin.
The entire list shares one CA file. Only grant trusted content, including
all destinations reached by following links.

* For [TCP](../targets/origin/destinations.omg) enable `pageCache`,
  `stylesheets` or both. With just `stylesheets: true`, the final
  document and its sheets share a connection pool. Discovery and
  transfer share the final hop's five-second deadline.
* For [QUIC](../targets/origin_quic/destinations.omg) supply `http3Source`.
  Enable either flag, both or neither.
  Every peer must match the source address family. Each network hop
  uses a new connection. Alt-Svc, DNS resolution and TCP fallback are
  disabled.

Switching to a granted origin drops previous bodies and validators
before contact. A subsequent TLS failure cannot restore them. An
ungranted target never becomes active. No validator is sent to
another origin, even when the two URLs share a path and query.

On either transport, `stylesheets: true` permits up to eight sheets
on the final document's own origin. A top-level grant for another
origin never authorizes its sheets. An invalid URL in the group
prevents every stylesheet request.

Combine `pageCache: true` with `stylesheets: true` to keep up to
four responses at the active origin. Each successful final HTML hop
must match the selected grant before discovery. Child lookups run
in order under a separate five-second budget. All child requests in
the group share one pool at the active origin. Reload requests
validation for the final document and the sheets it still references.
These permissions cannot be combined with `stylesheetAsset`.
The [paired check](../tests/site_sheets.mjs) visits the same page and
sheet paths on two origins. The [peers](../tests/site_sheets.py)
check every request, including validator values and all 17 contacts.
Run `python3 tests/origin.py Origin.test_cached_site_sheets` for TLS,
`python3 tests/site_sheets.py` for HTTP/2 and
`python3 tests/quic.py Quic.test_cached_site_sheets` for HTTP/3.

Both processes take a snapshot at startup. The worker checks each typed
URL, link and redirect, then the adapter checks the reported final origin.
The initial URL must use HTTPS. A redirect must resolve to HTTPS after
HSTS processing. Cookies are disabled, including on same-origin hops.
History and relative links use the final URL. Other profile services
remain unavailable. See the [examples](../tools/automation/README.md#follow-links-across-approved-origins).

On the private command line, append `sites` and the extra origin and peer
pairs after the usual credentials (TCP) or source address (QUIC).
The `sites` mode includes caching on TCP. On QUIC use `site-cache`
instead to opt in. For stylesheet discovery use `site-styles` without
caching or `site-cache-css` with caching. The workers
share the [pair parser](../targets/navigation/grants.omg). Only the
cached forms accept reload flags. Both reject commands for other services.
The [QUIC peer](../tests/destinations_quic.conf) serves two names on
distinct IPs and ports. The [navigation check](../tests/quic.py) compares
the rendering with inline CSS and confirms the absence of credentials.
With a debug build of nginx it also verifies QUIC connection and stream IDs.

## Explicit CONNECT proxy

For a trusted HTTP proxy, omit `peer` and set `connectProxy` to a
canonical HTTP origin with a numeric IPv4 or bracketed IPv6 address.
No credentials, path, query or fragment are allowed on this origin.
The proxy sees the destination hostname and port in plaintext. It
resolves the hostname and selects the destination address, so only
use this mode when the proxy is trusted to enforce address policy.
TLS still authenticates the granted HTTPS name with the supplied CA.

The [worker](../targets/origin/worker.omg) checks the proxy grant at
startup and uses [one private proxy profile](../targets/origin/tunnel.omg).
The launcher never reads proxy settings from the environment. Each `openURL`
or approved redirect opens a new tunnel. [Ordered pages](#ordered-pages)
share a connection pool for one command. Cookie
and HSTS updates apply to the next hop. Credentials default to omit.
A refusal ends that request without a direct retry. A new proxy needs
a new `withOrigin` scope. The proxy profile supports HTML navigation,
history and optional linked CSS. It rejects DNSSEC, HTTP/3,
WebSockets and event subscriptions. No proxy authentication is attempted.

Set `stylesheets: true` for the [same discovery checks](../targets/origin/links.omg)
as direct HTTPS. Each document and its admitted sheets share one CONNECT
and a five-second transport deadline. Linked GETs run in order. A foreign
link prevents the entire group from being sent. A closed tunnel or failed
integrity check leaves the previous rendering in place. Cookie changes
already applied to the profile can survive a rendering failure.

The [loopback test](../tests/origin.py) accepts exactly one synthetic
authority and connects only to its local TLS peer. It checks a redirect,
link navigation, HttpOnly cookie scope, a refused cross-origin redirect
and a 407. Two further groups exercise ten GETs through two tunnels.
Six further tunnels cover styled pages, a forbidden link and a bad
digest with and without credentials. Screenshots must match the inline
equivalent and survive both failures unchanged. All thirteen CONNECT
requests omit Cookie, Authorization and Proxy-Authorization. Twelve
TLS handshakes reach the origin.

## DNSSEC

Use the [validated worker](../targets/origin/validated.omg) to require
that the explicitly granted address also appears in a locally validated
DNS answer. Supply both the ordinary HTTPS grant and a `dnssec` object.

```js
await withOrigin({
  backend: 'native',
  origin: 'https://app.signed.example.net',
  peer: '127.0.0.1',
  caFile: '/trusted/app.pem',
  dnssec: {
    peer: '127.0.0.2',
    port: 853,
    identity: 'resolver.fixture.test',
    caFile: '/trusted/resolver.pem',
    anchorFile: '/trusted/zone.key'
  }
}, async browser => {
  const page = await browser.openURL('https://app.signed.example.net/start');
  await page.close();
});
```

All five resolver fields are required. Use an unscoped numeric address,
a TCP port from 1 through 65535 and a lowercase ASCII resolver name
without a trailing dot. The resolver CA bundle replaces default TLS
roots. The separate static DNSKEY or DS file uses libunbound text
format. Supply absolute paths. Keep files, system time and native
dependencies trusted. The caller owns anchor selection and rollover.

This grants the named resolver access to the origin question, aliases
and supporting validation queries over authenticated DNS over TLS.
[Network](https://github.com/CathedralOS/Network/tree/401e7e14dd0dbfdbcee52f0bfe4c6dd0c07c9061/hosted/validated_navigation)
checks the origin before lookup and again before HTTPS. Each ordinary navigation
hop and each stylesheet group independently requests A for IPv4 or AAAA
for IPv6. A [response-driven pool](#keep-a-connection-while-choosing-the-next-url)
checks one signed answer for its entire scope. Only a secure answer containing the original granted peer
permits HTTPS. Aliases never change the origin TLS identity or authority.
There is no fallback to system DNS, another answer or direct HTTPS.
You can add `http3Source` to select [validated QUIC](#validated-quic).
WebSockets require a separate session.

The [shared command loop](../targets/origin/worker.omg) retains the same
credential, redirect, header and output policy. Lookup and HTTPS share
the five-second budget for each hop or group. The worker observes
launcher disconnects while polling the resolver. Aborting the session
terminates the worker, including queued operations. Local file loading
and native provider cleanup can add latency.

Install the [hosted prerequisites](hosted.md#opt-in-https-fixture-rendering)
plus Debian 13 `libunbound8`, `unbound` and `ldnsutils`. Run
`python3 tools/verify.py dnssec`. This builds the renderer and the
dedicated worker with `--profile dnssec`. The [loopback test](../tests/origin_dnssec.py)
signs a temporary zone and serves it over TLS from an independent
Unbound process. It checks both IP families, CNAME resolution, changed
signed data, a valid address outside the grant, separate TLS trust,
private cookies, stylesheet requests and cancellation during lookup.
A second TLS peer withholds its reply after reading a complete DNS
question. Both browser transports interrupt a pending navigation and
a pool submission on IPv4 and IPv6. The tests check resolver closure
and a passive origin socket for any TCP connection or QUIC datagram.

### Validated cache

Combine `pageCache: true` and the `dnssec` settings above to retain up
to four responses for one anonymous endpoint over TCP or HTTP/3.
Omit credentials, multiple origins and service grants. Both workers
accept `signed-cache` after the resolver and any QUIC source arguments.
They use the same CHC1 framing as `page-cache`.

A fresh hit still costs a signed lookup. Every visit checks the URL and
numeric peer against a new secure answer before reading any stored bytes
or sending validators. A zero TTL cannot authorize reuse. The earliest
signed expiry bounds all four slots, including during a conditional
reload. If the old lifetime lapses during validation, a new secure match
can authorize only an unconditional GET. Refusal, cancellation or timeout
clears the cache. The cancellation tests relay the first signed lookup,
then withhold the second answer. Aborting the session prevents both the
fresh hit and the next queued URL from being delivered. A previously
rendered page keeps its snapshot on failed navigation. For a change
in trust material or grants, close the session and start a new one.

Add `stylesheets: true` to [cache linked sheets](#cache-linked-stylesheets).
Both native workers use `signed-styles` with CHC2. The page and its
sheets share the same four entries. Each sheet must match the final
page origin. The worker checks the entire list before making one new
signed lookup for the group, even if every sheet is fresh. An expired
page cannot authorize a group.

The first miss or conditional GET opens a pool for that group only.
Later GETs in source order can share a connection. A fresh sheet takes
no stream. The pool closes before another signed lookup. Its deadline
cannot pass the page or the new answer expiry.

The [HTTP/1.1 peer](../tests/origin_dnssec.py) serves 19 requests in a
sequence covering a repeat visit, reload, rejected target, missing
sheet, recovery and a two-second alias. With keep-alive and the selected
representation length on each 304 it receives 13 TLS handshakes.
Without Content-Length on a 304, libsoup can retire that connection.
The same journey took 14 handshakes here. Forcing a close after every
response requires 19. The
[HTTP/3 peer](../tests/origin_quic_dnssec.py) checks that each of the
six pairs of CSS requests arrives from one UDP port. Both profiles
require the same 15 signed address lookups, including the fresh visit.

A network or HTTP failure partway through clears all four
entries, including the page, validators and successful earlier sheets.
The next page needs a new signed answer and an unconditional load.
Expiry between calls also discards old entries on the next attempt.
The loader always checks MIME, text and integrity before applying the
group. A local content refusal can leave HTTP representations in the
cache. They must pass those checks again on any later read.

### Read a second signed origin

A page with a separate API can use [streamed CORS](#stream-a-shared-response)
on either signed transport. Give the launcher the same `dnssec` settings
and an exact `cors` grant with `stream: true`. The API has its own
numeric peer, TLS identity and URL. The page may use same-origin
credentials. The API never receives them. This option permits GET and
explicit OPTIONS only. Leave stylesheets, redirects on the API request,
preflight caching, byte ranges, events and PUT disabled.

A successful page visit retains the signed address expiry. Before each
read, the worker requires that page grant to be live and validates
the API peer through a fresh DNSSEC lookup using the approved resolver.
A page with zero TTL can load but cannot authorize a subsequent read.
A changed or unsigned API address never reaches TLS. Revisit the page
to refresh an expired grant. There is no renewal or transport fallback
during a read.

One 30-second budget covers validation, preflight and decoded body
delivery. Both signed lifetimes cap that budget, including elapsed
lookup time. A failed or cancelled lookup cannot expose a response.
The [dashboard test](../tests/signed_dashboard.py) uses a separately
signed graph API, filters headers and verifies the page cookie stays
private. It also pauses its local resolver during the second lookup
and holds a preflight past the API expiry.

A [conditional read](#revalidate-a-shared-result) can retain one strong
ETag while both signed answers remain valid. The previous operation's
30-second deadline also bounds retention. The worker checks this limit
after the new DNSSEC lookup. On expiry it forgets the tag and sends
an unconditional GET only if the new lookup succeeded and the page
grant is still live. A failed lookup cannot fall back to a cached tag,
an unchecked address or another transport. Clearing the validator skips
DNS and HTTP entirely. See the [sensor example](../tests/signed_refresh.mjs).

### Validated QUIC

Combining `dnssec` with `http3Source` selects the dedicated
[validated QUIC worker](../targets/origin_quic/validated.omg). For
the preceding loopback example, add `http3Source: '127.0.0.1'` at the
same level as `dnssec`. Supply the UDP port in the HTTPS origin as
usual. Both workers use the [same resolver grant parser and disconnect
monitor](../targets/navigation/grants.omg). Only the validated profile
grants services to the resolver.

The QUIC worker checks the entire request and the local and remote
addresses before starting DNS, then requires the granted address in a
secure answer before opening UDP. Its resolver CA replaces default
roots. Its origin CA extends quiche's roots as in [live HTTP/3](#live-http3).
Redirects and concurrent stylesheet groups recheck DNS and the destination.
The original TLS name and HTTP authority survive aliases and HSTS
upgrades. Neither Alt-Svc nor a failed handshake can change the route.

Install both the DNSSEC and [QUIC prerequisites](hosted.md#http3-loopback-fixtures).
Run `python3 tools/verify.py quic-dnssec` for the validated profile. The
[peer tests](../tests/origin_quic_dnssec.py) exercise both address families,
wrong trust, cancellation and signed address mismatches. A redirect
upgrades through HSTS. Two compressed stylesheets share one connection.
The rendered PNG must match the inline CSS fixture after a subsequent
navigation fails.

## Confirm a site with DNS over QUIC

Set `doq` on a single-site HTTP/3 grant to require the trusted resolver to
confirm service and address before every page and redirect hop.

```js
await withOrigin({
  backend: 'native',
  origin: 'https://page.example.test:8443',
  peer: '127.0.0.1',
  http3Source: '127.0.0.1',
  caFile: '/run/example/site.pem',
  doq: {
    identity: 'resolver.test',
    source: '127.0.0.1',
    peer: '127.0.0.1',
    port: 853,
    caFile: '/run/example/resolver.pem'
  }
}, async browser => {
  const page = await browser.openURL('https://page.example.test:8443/news');
  await page.close();
});
```

The [DoQ worker](../targets/origin_quic/doq.omg) receives separate numeric
grants for DNS and the original site. It asks for an HTTPS binding with
explicit `h3` on the approved host and port, then checks the site address
against A or AAAA records on another stream of the same resolver connection.
For this example the owner is `_8443._https.page.example.test` and the
record must name the target `page.example.test.`. A missing binding, an
incompatible offer or a changed address refuses the load. Hints cannot
authorize a peer. Each lookup and GET share a five-second budget.

The resolver can observe the requested site. Both PEM files extend
provider roots. This profile trusts the resolver's answers and performs
no local DNSSEC validation. Use the [signed profile](#validated-quic) when
local verification is required. Credentials can be omitted or same-origin.
The DoQ worker accepts individual document loads only. Linked CSS,
alternate ports, cross-origin grants, page groups, pooling and other
optional exchanges are unavailable. An AbortSignal terminates the worker.

Run `python3 tools/verify.py quic-doq` with the [HTTP/3 prerequisites](hosted.md#http3-loopback-fixtures)
and Knot DNS 3.4.6. Set `KNOTD` and `KNOTC` for nonstandard executable
locations. The isolated loopback test updates both address families while
a session is open and checks that refused navigation preserves the document,
history and rendered pixels.

## Select HTTPS after initial UDP silence

Use `http3Fallback: 'tcp'` with a numeric peer, `http3Source` and
`credentials: 'omit'` to permit **both** transports to the HTTPS origin
port. The [selection worker](../targets/origin_quic/selection.omg) accepts
only the fixed arguments `origin peer caFile omit source quic-first` and
the ordinary CHO1 page format. It refuses pooled and ordered page groups,
stylesheets, DNS workers, proxies, alternate ports, cache, WebSockets,
CORS, transfers and subscriptions. A Web page cannot enable this grant.

Authorize both trust models. The QUIC source is fixed. TCP uses the
OS-selected source address and the same numeric destination. Quiche
extends its roots and TCP replaces its roots with the supplied file.
The first QUIC flight has a 350 ms receive budget within the five-second
hop deadline. Network can select TCP only after a silent wait with no
datagram, HTTP session or request and after closing UDP. A failed
certificate, unusable datagram, stalled response or abort never authorizes
another transport. A blocked native call can outlast its budget.

The first decision applies across the redirect chain and later navigations.
Each hop has its own connection. Inspect `navigation().version` after
awaiting the navigation to see the final negotiated version. Transport
failure closes the Network profile. Start a new grant to select again.

Run `python3 tools/verify.py quic-selection` with the
[HTTP/3 socket prerequisites](hosted.md#http3-profile-socket-tests).
[Loopback peers](../tests/quic_selection.py) verify paths, rendered
pixels, cancellation and the absence of a second request on failure.

## Live HTTP/3

Pass `http3Source` to `withOrigin` to select the separate
[QUIC executable](../targets/origin_quic/origin.omg). Supply a numeric
local address in the same family as the numeric peer. The service binds
that source and contacts the granted origin port over UDP. It checks the
original DNS name for TLS and HTTP authority. The ordinary grant enables neither
TCP fallback nor WebSockets. For a shared anonymous WebSocket, use the
separate [HTTP/3 socket permission](#http3-profile-sockets).

To authorize one additional UDP port on that same numeric peer, set
`http3AlternativePort` to a different integer from 1 through 65535.
The ordinary worker accepts `alt=PORT` as its final option using canonical
decimal. This option is limited to individual page navigations with no
DNSSEC, stylesheets, CORS, uploads, page batches or pooling. The first
request uses the origin. Only a matching, authenticated, unexpired
same-host Alt-Svc advertisement can select the extra port. Each new
GET checks the hint and its Age again. Alt-Used identifies the chosen
service. The URL, cookie scope and TLS name retain the origin identity.

An alternate 421 retires the hint and fails that navigation. Its cookies,
body and replacement advertisement are discarded. A later command may use
the origin again. Nothing automatically retries the request. The
[IPv4 and IPv6 test](../tests/origin_alternative.mjs) compares the
ordered server logs including cookies, SNI, Alt-Used, active port, clear,
stale Age and a 421 without replay.

**Trust differs by provider.** The QUIC CA file extends quiche's roots.
The HTTPS provider replaces the default trust database. Each session
has its own process, HSTS rules and cookie jar. Never reuse session state
across these trust configurations. Only use trusted provider directories
in `LD_LIBRARY_PATH`, which the automation adapter forwards to the QUIC
process. It does not forward that variable to the offline renderer.

For ordinary numeric navigation, each page or redirect opens a fresh connection.
The page uses stream 0. With `stylesheets: true`, the worker discovers
and checks up to eight links, then sends the whole group on streams 4
through 32 on that same connection. The page, discovery and CSS share
one five-second deadline. A closed connection ends the operation without
retrying. [Validated QUIC](#validated-quic) instead opens a new connection
for the group after rechecking DNS.

HTTP/3 page navigation accepts identity, gzip, deflate, Brotli and Zstandard responses. Both encoded
and decoded size are capped at 64 KiB. A malformed or oversized coded
response cannot update the browser's credential or HSTS state. The
[shared exchange](../targets/navigation/exchange.omg) checks redirects,
MIME, styles and output framing for both transports. Separate
[binary transfer grants](#single-use-binary-transfers) can opt into
HTTP/3 content negotiation for GET.

Follow the [provider setup](hosted.md#http3-loopback-fixtures) and run
`python3 tools/verify.py quic`. The [test](../tests/origin_quic.mjs)
checks both loopback families, wrong trust, source validation, navigation
after a refused page, an integrity mismatch and parallel styles. The
independent peer records request paths and stream IDs. The final PNG
must match the inline stylesheet rendering.

The [nginx fixture](../tests/origin_coding.conf) checks an HSTS upgrade
during a redirect, cookie propagation, gzip documents and deflate and
gzip styles. It sends truncated and over-limit gzip responses with new
cookie and HSTS headers. The next successful request must still be
upgraded and carry the previous cookie.

## Ordered pages

Use [`browser.navigatePages(urls)`](../tools/automation/README.md#open-ordered-pages)
to load one to eight HTML documents in order. This method is available
for direct numeric HTTPS, an explicit CONNECT proxy or numeric HTTP/3.
It is unavailable with DNSSEC, linked styles or a profile socket.
The [HTTPS](../targets/origin/worker.omg) and [HTTP/3](../targets/origin_quic/batch.omg)
workers read the entire command and check every URL before opening a
connection. A refused URL in the list prevents contact for the entire command. Credentials and HSTS are
checked again for each request after the preceding response.

The HTTPS worker uses one private connection pool per batch. On a
persistent peer, eight pages use one HTTP/1.1 connection or HTTP/2
streams 1 through 15 (odd IDs). A peer can force reconnection.
HTTP/3 uses streams 0, 4, ..., 28 under one five-second deadline.
A subsequent command uses a fresh pool or QUIC connection. A redirect
stops execution without following the target. Expiry, provider failure
and HTTP/3 GOAWAY also stop the sequence. A completed response can still be unsuitable for rendering,
for example because of its media type or text encoding.

Results retain input order. A successful entry includes a normal Page
with its own navigation history. Check every status before accessing
a page. Earlier accepted pages and profile updates can survive a later
failure. Each URL counts against the 1,024-command budget and has its
own journal ID. Events measure the elapsed batch time through receipt
of all frames. A skipped entry reports a failure event even though its
request was never sent.

## Keep a connection while choosing the next URL

With direct numeric HTTPS or HTTP/3, use [withPagePool](../tools/automation/README.md#choose-the-next-batch-from-a-response)
when a document determines which pages come next. The callback has
exclusive use of the profile. Await each submission, inspect the results
and close each rendered page when finished. Ordinary profile commands
become available again when the callback returns successfully. A saved
pool cannot submit later. An uncaught callback error, an outstanding
submission at return or an aborted worker ends the origin session.

The [TCP worker](../targets/origin/pool.omg) keeps a private HTTP/1.1 or
HTTP/2 pool. With an explicit `http3Source`, the
[QUIC worker](../targets/origin_quic/batch.omg) keeps one authenticated
HTTP/3 connection. Stream numbers continue across submissions. A GOAWAY
preserves completed pages and skips any outstanding tail. Each call
uses the same credential and HSTS profile, with no new origin grants.
The same ordered-page limits and grant checks apply to each group. A refused or interrupted group ends reuse. A successful
group can include a page unsuitable for rendering. The host has a
35-second watchdog over the callback. The worker checks a shared
30-second deadline starting at the first group and including time
spent waiting for the next one. Each URL consumes profile budget.
The ordered batch form is unavailable with linked styles, a transfer
or CORS grant, a shared socket or CONNECT. For a cached linked page,
see [the separate callback contract](#share-a-connection-with-stylesheets).

For either transport, add a [DNSSEC grant](#dnssec) to require fresh
validation of the numeric peer before opening each pool. The worker
rejects zero TTL and caps reuse at the earlier of the 30-second deadline
and the signed answer expiry measured from the start of lookup. An
alias with a shorter TTL shortens the scope too. The worker checks
elapsed time when the callback submits more pages. If authorization
expired, no request is sent. The pending group reports a failed entry
and a skipped tail. Start a fresh pool to revalidate. There is no
automatic retry. Only the callback exposes ordered page submissions in
this profile. See the [signed TCP](../tests/origin_dnssec.py) and
[QUIC tests](../tests/origin_quic_dnssec.py) for the same expiry and
credential cases on independent peers.

The [shared channel](../targets/navigation/pool.omg) uses word 65531 followed by the batch count and
ordinary URL frames. After each group of response frames, byte 1
accepts another count and byte 0 ends the pool. Send count zero for
normal release and wait for byte 0 before resuming ordinary commands.
Truncated input, over-budget counts and output failure terminate the
worker. The callback receives no socket or profile handle.

## Linked stylesheets

Set `stylesheets: true` in the grant to load up to eight linked stylesheets
per document. Supply standards-mode HTML without foreign elements or a
base tag. The origin process resolves every stylesheet against the final
document URL and checks the entire list before starting any CSS requests.
A bad destination stops the batch, even on an inactive link.

Use one `rel=stylesheet`, a nonempty `href` and optional `integrity`.
The static screen renderer also accepts these presentation hints.

| Attribute | Live behavior |
| --- | --- |
| `type` | Absent, empty or `text/css`. The response still needs the correct Content-Type. |
| `media` | Absent, empty, `all` or `screen` selects the sheet. `print` skips it. |
| `disabled` | Bare, empty or `disabled` skips the sheet. Other values fail. |

Compare relation, media and type keywords without ASCII case or surrounding
ASCII whitespace. Skipped links use no request or stylesheet slot. This
screen-only projection omits speculative loads, including print styles
that other browsers may fetch. Media lists, conditions, unknown keys,
mixed preload and stylesheet relations and duplicate link attributes
fail the group. The HTML parser keeps its normal first value for repeated
keys and reports the conflict separately to the live loader.

```html
<link rel="StyleSheet" type="text/css" media="screen" href="base.css">
<link rel="stylesheet" media="print" href="print.css">
<link rel="stylesheet" disabled href="spare.css">
```

All three URLs must pass the same HTTPS grant. Only `base.css` loads.

The live worker and offline renderer [ignore](../source/subsystems/html/navigation/relations.omg)
the metadata relations `canonical`, `icon`, `shortcut icon`, `author`,
`help`, `match` and `mismatch`. Comparison ignores surrounding ASCII
whitespace and letter case. A metadata link never contributes an
address, transfer or stylesheet slot. Mixed relations, preloads and
connection hints fail before the first sheet request. The separate
[digest-pinned fixtures](hosted.md#linked-stylesheet-fixture) still
require every link to select a stylesheet with the original exact
relation, href and optional integrity fields.

By default one concurrent group uses the same peer, trust, origin
and credentials policy as the document. Each sheet must return 200, UTF-8 and a
`text/css` Content-Type under the same charset and byte limits as HTML.
Redirects for CSS fail. With a numeric HTTPS grant, the page and
its sheets share one pool and one five-second deadline, including link
discovery. On TCP the peer can close a connection and force a new one.
On QUIC the group requires the original connection. Each redirect starts
a fresh pool. DNSSEC still validates each group before
contact and starts a separate five-second budget for styles. The
navigation watchdog extends to 40 seconds. If integrity metadata is present, the
strongest supported digest must match the decoded sheet. Without a pin
the caller trusts the origin for the content. There are no recursive
loads, images, fonts or scripts.

Only a successful group reaches the offline renderer. That process checks
the link node identifiers against its own parse and applies sheets in
document order, interleaved with inline styles. It retains the bytes for
subsequent screenshots. Local content replacement drops the attachments.
Navigation metadata includes the number of linked `stylesheets`. The
digest and response event byte count still cover only HTML. Event timing
includes the group. History revisits normally fetch the page and its
links again.

### Cache linked stylesheets

For repeated visits, set both `stylesheets: true` and `pageCache: true`
on a direct numeric grant. The same options work on HTTP/3 with
`http3Source`. With [extra top-level grants](#additional-navigation-origins),
only the active origin keeps entries.

The worker checks the entire list before the first child lookup. It
reads sheets in document order, sharing the four cache slots with
the page. Every hit still passes byte, MIME, UTF-8 and integrity
checks. The journal's `cacheStatus` describes HTML only. A fresh
document can reference an expired sheet. Reload requests validation
of the document and every sheet it still references. Failure preserves
the last displayed document. Earlier reads can already have updated
the cache. A session abort also stops pending and queued work.

The first miss or conditional read opens a separate pool for this
stylesheet list. Later reads can reuse its connection. Local hits
between network reads consume no stream IDs. A TCP server close can
require a new connection to the same pinned peer. A QUIC GOAWAY
that prevents the next GET ends the group. There is no TCP fallback
for QUIC. An all-fresh list opens no connection.

The pool closes before the next navigation. The default uncached
path still lets the page and its children share a connection and
overlaps independent requests. Prefer that path on cold visits,
especially if the working set exceeds four entries. The cache path
has a separate five-second group budget. Native setup can outlast
the budget. The launcher keeps its 40-second watchdog over the
whole navigation. Signed DNS grants retain their separate
[lease checks](#validated-cache).

The [measurement](../tests/cached_styles.mjs) opens a document with two
Zstandard-compressed sheets, revisits it and reloads it. Both transports
advertise `gzip, deflate, br, zstd`. Accept just one standard Zstandard
frame with at most 8 MiB of history. Integrity pins cover decoded bytes.
The damaged sheet has the correct digest but fails its frame checksum.
Two consecutive attempts must each fetch that sheet and leave the
previous page and screenshot intact. The peer logs for the valid page require
three 200 responses, zero requests for the fresh visit, and three 304
responses. The timings below are medians in ms from five runs per transport
on isolated loopback with this Zstandard fixture. Other builds ran during some trials.
The Python peer invokes the zstd CLI per 200 response and requests
a connection close after every reply. The nginx peer serves
precompressed files and keeps the connection open. Use the numbers
to compare visits within a row.

| Peer | Cold | Fresh | Conditional reload |
| --- | ---: | ---: | ---: |
| Python HTTP/1.1 on IPv4 | 36.6 | 0.8 | 6.2 |
| nginx HTTP/3 on IPv4 | 27.7 | 4.3 | 15.5 |
| nginx HTTP/3 on IPv6 | 17.3 | 3.5 | 9.8 |

These timings depend on host load, TLS initialization and peer software.
Tests enforce contacts and rendered results. To repeat after building
the hosted and QUIC targets, run `python3 tests/origin.py Origin.test_cached_styles`
and `python3 tests/quic.py Quic.test_cached_styles` five times each.
The interval ends before rendering and screenshots.

### Reusing styles across pages

The [dashboard fixture](../tests/cache_journey.py) serves two pages with
`Cache-Control: no-store` for their HTML. Both reference four shared
sheets. The last one always needs validation. The activity page inserts
a fifth sheet ahead of them. While the browser reads an authorized group
in document order, Network protects entries needed later in the group.
If every slot is needed later, the new sheet renders without entering the
cache. Each pending read must still pass the normal security and expiry
checks. A cookie change can still invalidate the entire cache.

Each cell counts requests seen by nginx. HTTP/1.1, HTTP/2 and HTTP/3
produced identical counts and validators on the local direct grants.
The [automation client](../tests/cache_journey.mjs) compares each
screenshot with an inline rendering and checks URL history.

| Consumer | Dashboard | Activity | Back | Forward | Reload | Full replies | 304 replies |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Chromatic with Network c25c40e | 5 | 6 | 2 | 6 | 6 | 24 | 1 |
| Chromatic with pending entries protected | 5 | 3 | 2 | 3 | 6 | 12 | 7 |
| Chromium 156.0.8078.79 over HTTP/2 | 5 | 3 | 2 | 2 | — | 9 | 3 |

The five visits used 19 connections with a separate connection per
network read. Pooling the same 19 requests used 10 connections on
each transport. Each visit opened one connection for the document
and one for its child reads. The five groups sent 4, 2, 1, 2 and 5
sheet requests. Their URLs, validators, response counts and rendered
pixels stayed the same. The fixture checks TCP connection IDs and QUIC
client ports. An nginx build with `--with-debug` also checks the QUIC
connection and stream numbers. The last reload uses request streams
0, 4, 8, 12 and 16.

Opting into the [linked page scope](#share-a-connection-with-stylesheets)
kept all 19 requests on **one connection** on each transport. nginx
observed HTTP/3 stream IDs 0 through 72 in steps of four. The same
19 ordered targets, seven validators and screenshots were required for
both modes. This result measures opportunities for reuse on a cooperative
loopback peer. It provides no latency guarantee for a remote site.

For five paired trials, the median summed time spent in the five
navigation requests was as follows. Each trial starts a fresh browser
profile. `networkEvents()` includes the worker and verified sheet reads,
excluding renderer setup, screenshots and application waits. Runs on
the shared host varied with load. Whole-process timings also include key
generation and peer setup, and did not consistently improve.

| Transport | Independent groups | Linked scope |
| --- | ---: | ---: |
| HTTP/1.1 | 46.9 ms | 33.7 ms |
| HTTP/2 | 44.3 ms | 28.4 ms |
| HTTP/3 | 47.3 ms | 23.7 ms |

Run `python3 tests/cache_journey.py Journey.test_reuse` five times to
compare these totals. Alternate the order of the two modes for paired
measurements. The tests assert request and rendering evidence only,
with no timing threshold.

[Chromium](../tests/cache_reference.py) loads the four URLs in order
in one same-origin frame, avoiding a back/forward snapshot. It has room
for the fifth sheet and repeats no explicit reload. Its totals exclude
the local test harness. The comparison checks the chart height on each
visit. In five runs Chromium kept one HTTP/2 connection for all 12
requests. Over those same four visits Chromatic used 13 requests
and eight connections with independent document and child groups.
The linked scope reduced that to one connection. The four-entry cache
still misses the fifth sheet. Neither dashboard run sends credentials
or contacts a public service.

After building both direct workers and the engine, run
`python3 tests/cache_journey.py -v` with OpenSSL and an nginx build
supporting HTTP/2 and HTTP/3. The QUIC suite also runs its own row.
For the optional live reference, run `python3 tests/cache_reference.py -v`
with Chromium and Node. It uses a temporary profile, numeric loopback,
a freshly generated TLS key pin and a CDP pipe. The regular static
reference runner stays offline.

### Share a connection with stylesheets

With both `pageCache: true` and `stylesheets: true`, the direct numeric
[page pool](../tools/automation/README.md#keep-a-page-and-its-styles-on-the-same-connection)
provides `pool.openURL`. It accepts one same-origin URL at a time and
supports history navigation and reload inside the callback. The
[worker](../targets/navigation/sheet_pool.omg) discovers and validates
the entire group of up to eight children from each document. No child
URL comes from the pipe. A redirect or failed child ends the profile
without delivering the new page or trying another route. The existing
page remains readable. Successful responses may already have updated
the private cache and cookie jar. Closing the profile discards both.

This scope is limited to one numeric grant, one trust file and one
credentials mode. Anonymous and same-origin cookie profiles are
supported. A second navigation origin, an asset exception, DNSSEC, DoQ,
a proxy, transport fallback or an alternate service disallows it.
The worker rechecks policy and cache eligibility at every stage and
uses one pinned transport pool. Reuse on TCP depends on the server
keeping the connection open. HTTP/3 does not reconnect on GOAWAY.
The profile budget counts documents, with a maximum of 1024 including
history visits. Each page and each group of stylesheets has up to five
seconds. A monotonic 30-second deadline includes callback waits. The
launcher closes a blocked worker on timeout or abort. Synchronous
application code cannot be interrupted while it blocks Node's event loop.
A late refill is rejected before another send.

On the wire the direct CHC2 worker accepts control word 65529 followed
by its usual URL and reload frames. Zero after a completed visit ends
the scope. A zero byte acknowledges release. An invalid command or
transport failure ends the worker. The [peer checks](../tests/cache_scope.mjs)
exercise session changes during stylesheet selection, expired reads,
wrong media types and denial of redirects and origin changes. To verify
the 30-second watchdog with a caller paused after a complete page,
run `python3 tests/cache_journey.py Journey.test_callback_deadline`.
Each independent server should see only the five initial requests.

### Private stylesheets

Add `credentials: 'same-origin'` for a login session at one origin
with both cache and stylesheet flags. Use a direct numeric peer,
optionally with `http3Source`. Leave out other origins, signed or
confirmed DNS, a separate `stylesheetAsset`, proxies and other services.
The default remains anonymous.

The worker selects cookies for each URL. When a Cookie header is
selected, it bypasses cached bodies, sends no validator and retains
no new entry. A Secure, HttpOnly login cookie scoped to `/account`
can accompany `/account/theme.css`. The shared `/styles/first.css`
outside that path can still be fresh. Any accepted cookie change
invalidates all four slots before the next request. Earlier cookie
updates survive a later load failure. Use a new session for a new
principal or trust policy.

The [paired test](../tests/private_styles.mjs) compares each page
with an inline rendering for the expected account. The
[HTTP/1.1 transcript](../tests/private_styles.py) and
[HTTP/3 peer](../tests/origin_quic_cache.conf) check login, repeat,
reload, rotation, deletion, another login, a cookie set by the first
stylesheet and a new anonymous session. Only the public base sends
a validator, on explicit reload.

### One stylesheet on a separate origin

Select `stylesheetAsset: {url, peer, integrity}` on a direct numeric
grant with `stylesheets: true`, `pageCache: true` and credentials omitted.
It works over TCP or HTTP/3. Choose the permission before navigation.
For example, a status dashboard can serve its versioned CSS from a
different hostname. The permission grants no top-level navigation.

* `url` is one canonical absolute HTTPS URL, including any exact query.
  Use a different DNS origin and no fragment, up to 4096 bytes.
* `peer` is an independent numeric address. The page and asset use the
  same trust bundle. HTTP/3 requires the selected local address family.
* `integrity` is exactly `sha256-` followed by the canonical padded
  base64 of the expected digest of the **decoded** CSS.

Use the absolute URL literally in the document with
`crossorigin="anonymous"` and that exact integrity token. By default it
must be the only active stylesheet if selected. An unauthorized combination,
duplicate attribute, changed path or query, or mismatched metadata fails
before any child request. A page containing only ordinary same-origin sheets
still uses the original batch. No new fetch command is exposed.

The worker requires an explicit sharing response naming the exact
page origin, HTTP 200 and one `Content-Type: text/css` without
parameters. By default it sends one anonymous GET without cookies,
validators, OPTIONS or redirect handling. Encoded and decoded size are capped
separately at 65,536 bytes. Header and idle budgets are three seconds
each with a five-second total. A digest failure leaves the current
document visible.

One separate in-memory slot holds the body within the current session.
Every hit rechecks authorization, metadata and integrity. The maximum
age is 600 seconds and requires explicit max-age. Only Origin and
Accept-Encoding can select variants. Unsupported caching policy,
Set-Cookie and no-store prevent reuse. By default, reload or expiry
issues a new full GET. Start a new session when rotating the trust bundle or pin.

#### Place the pinned stylesheet between local sheets

Choose `stylesheetAsset.allowLocalSheets: true` to include the single
approved anonymous sheet before, between or after local sheets. A status
dashboard can use its own layout, a shared release theme and a local
override in that order. The total remains eight active links. The grant
does not authorize a second external sheet, another URL or any cookies.

The worker resolves and checks the complete list before starting the
first request. In order, it reads each contiguous local group through
the page cache and the one external row through its separate CORS cache.
A media, digest or transport error in one stage prevents contact with the
next stage. All stages together have five seconds on a monotonic clock.
Successful earlier reads can still populate their own caches. The renderer
only receives the complete verified group. An unsuccessful navigation
leaves the previous document visible.

`allowLocalSheets` grants no conditional CORS request by itself.
Combine it with `revalidate: true` to permit the checks below. The
direct workers accept `mixed-asset` or `mixed-refresh` with the same
three setup fields as the corresponding single-asset modes.

The [wire fixture](../tests/stylesheet_asset.py) checks exact request
order, Origin, OPTIONS and validator isolation for TCP and QUIC. The
[renderer](../tests/stylesheet_asset.mjs) compares each cascade with its
inline equivalent. Run `python3 tests/stylesheet_reference.py -v` for an
independent Chromium comparison using two loopback hosts and an ephemeral
pinned TLS certificate. Chromium 156 measured chart heights of 15, 41
and 23 pixels with the shared sheet first, middle and last. With a wrong
integrity token on the last sheet, Chromium rendered the new page using
the 15-pixel local layout alone. Chromatic refused the page before any
child request and kept its previous 23-pixel rendering. A digest failure
on fetched bytes also leaves the previous document and pixels unchanged.

#### Conditional access to the same asset

Use `stylesheetAsset: {url, peer, integrity, revalidate: true}` to grant
OPTIONS and conditional GET for this one URL. Keep the flag absent or
false for the ordinary GET-only grant. Only the trusted launcher can
select this permission.

The first GET and any fresh hit still check the digest. A strong,
CORS-exposed ETag on a cacheable representation allows a conditional
GET after expiry or on reload. The worker checks the stored digest
again and sends a fresh OPTIONS request for If-None-Match before
each conditional GET. Both requests share the five-second deadline.
The worker drops a validator after ten minutes of staleness.

A 304 must again allow the exact page origin and expose the identical
strong tag. Inconsistent variant or media metadata fails. A replacement
200 goes through the original media, sharing and digest checks.
A failure clears the candidate and leaves the previous page visible.
A denied preflight stops before GET. Only a later navigation can
request a new body.

[Cancellation tests](../tests/stylesheet_expiry.py) interrupt OPTIONS
and a 304 before the browser can accept the reply. The TCP fixture
holds the last header delimiter. For HTTP/3, a local relay withholds
the encrypted response after nginx logs its status. An abort ends
the profile and rejects queued work. A deadline failure leaves the
profile active. The next navigation must perform an unconditional
GET. Neither failure can replace the current document or publish a
successful network event.

Direct worker options `asset-styles` and `refresh-asset` consume three
length-prefixed fields before CHC2. Send URL, numeric address and 32
raw digest bytes in order. See the [two-origin peer](../tests/stylesheet_asset.py)
and [consumer](../tests/stylesheet_asset.mjs).

## Local protocol and tests

The [adapter](../tools/automation/origin.mjs) passes origin, peer, CA path
and credentials to the child. Validated workers then take resolver peer,
port, identity, resolver CA path and anchor path. Both QUIC workers take
the source address next. By default the adapter expects CHO1 on startup.
Each request is
a four-byte big-endian length followed by UTF-8 URL bytes. Zero closes
the profile. Each response has a status byte and a four-byte length.
Nonzero status with zero length reports a refusal (1), transport or
redirect failure (2), or unsupported document (3). A success contains
one byte each for HTTP version and redirect count, four bytes of URL
length, the final ASCII request URL and the remaining HTML bytes.
Malformed or truncated framing terminates the channel.

The numeric TCP and QUIC `page-cache` workers announce CHC1. A reload sets bit 16
in the request length word. The remaining length is still 1–4,363.
The four bytes for the final URL length now contain one status byte
(0 network, 1 fresh, 2 revalidated), one reserved zero byte and a
two-byte big-endian URL length. Other workers keep their original
framing. The [same navigation sequence](../tests/page_cache.mjs)
runs against [HTTP/1.1](../tests/page_cache.py) and [HTTP/3](../tests/origin_quic_cache.conf).
Both peers record each network request, validator and cookie.

The direct startup options `cached-styles` and `private-styles`
announce CHC2. Use `omit` for the first and `same-origin` for the second.
Both use the CHC1 reload and cache fields and append the same stylesheet
attachments as CHO2. The worker refuses extra modes or mismatched
credentials before opening the channel.

The numeric QUIC worker in CHO1 accepts command word 65,534 followed
by a four-byte count and that many ordinary URL frames. The [shared
batch helper](../targets/navigation/batch.omg) reads all frames before
contact. It returns exactly one reply per URL. Status 4 with zero length
marks a skipped tail. Status 3 includes redirects in this command. The
[automation reader](../tools/automation/batch.mjs) requires zero redirect
hops on success. A malformed count, oversized URL or truncated tail ends
the worker.

For `cors`, `cors-stream`, `cors-follow`, `cors-follow-tag`, `cors-permit`, `cors-refresh`, `cors-events`, `cors-range` or `cors-put` startup,
send four length-prefixed fields before the CHO1
greeting. They contain the URL, numeric peer, one raw byte granting
OPTIONS (0 or 1) and the X-Requested-With value or empty bytes. Command
word 65,533 takes an action for `cors-refresh` and `cors-follow-tag`.
Other GET reads use the control word alone.
A buffered reply begins with four-byte
status and header length values, followed by at most 8,192 bytes of
exposed CRLF header lines and up to 65,536 body bytes. A refused read
has envelope status 1 and zero payload. Invalid command scope or framing
ends the session.

For a [signed API read](#read-a-second-signed-origin), use startup
argument `signed-cors` or `signed-refresh` on the DNSSEC worker. Append
it after the resolver arguments and any HTTP/3 interface. Use the same
four fields and runtime commands as `cors-stream` or `cors-refresh`,
respectively. The worker rejects ungranted preflight
and invalid header bytes before DNS contact.

For `cors-follow` and `cors-follow-tag`, append a four-byte big-endian count from 1 to 5.
Each entry has three length-prefixed fields in order. Send the exact
canonical HTTPS URL, numeric peer and a single raw OPTIONS byte (0 or
1). The launcher supplies the entire list once, before the greeting.
A read starts at the initial URL.

For `cors-put`, use OPTIONS permission 1 and an empty X-Requested-With
field. Append a four-byte big-endian maximum body size from 1 to 65,536
at startup. At runtime follow word 65,533 with one length-prefixed
nonempty body within the maximum. A second command, truncated body
or invalid size ends the worker before another preflight can begin.

For `cors-range`, leave X-Requested-With empty. Append the inclusive
first and last offsets as two unsigned eight-byte big-endian integers,
then a four-byte big-endian part size. The [worker](../targets/navigation/ranges.omg)
validates the [interval limits](#resume-a-byte-range) and requires
OPTIONS permission 1 if multiple parts are possible. Command 65,533
requests the next part and carries no offset or validator.

For `cors-stream`, `cors-follow`, `cors-follow-tag`, `cors-permit`, `cors-refresh`, `cors-range` and `cors-put`, each frame has a one-byte tag and a two-byte
big-endian payload length. Tag 1 carries the four-byte status and up to
8,192 filtered CRLF bytes. Tag 2 carries 1 to 2,048 decoded bytes. Reply
to each of these frames with one raw byte, 1 to continue or 0 to stop.
Empty terminal frames signal complete (4), failure (5) or cancelled
(6). Only a range response may end with tag 7. This commits one
part and permits a continuation. A refusal sends only the failure frame. An invalid or missing
acknowledgement terminates the worker.

Select `cors-refresh` only with OPTIONS permission 1 and an empty
X-Requested-With field. For `cors-follow-tag`, leave X-Requested-With
empty and grant OPTIONS on the last URL. The initial URL and all
redirects must have the same API origin. In both modes append one
four-byte big-endian action to command 65,533. Action 1 reads the API. A valid 304
sends tag 1 then, after acknowledgement, tag 4. Returning 0 after the
header cancels the read and forgets the validator. Action 2 forgets it
without any peer contact and replies with tag 4. Any other action stops
the worker. The caller cannot supply a validator.

Select `cors-permit` only with OPTIONS permission 1 and a nonempty
X-Requested-With value. This [enables one preflight entry](#reuse-a-preflight)
for the worker lifetime. The command and framing stay the same.

For `cors-events`, send OPTIONS permission 0 and an empty author field.
Command 65,533 now starts an anonymous EventSource subscription. Each
event uses three frames with a one-byte tag and two-byte big-endian
length. Tag 1 is the UTF-8 event ID, 2 the type and 3 the data. The
limits are 1,024, 256 and 8,192 bytes. Only a shared terminal 204
produces the empty tag 0 frame. A failed subscription ends the worker
so a partial event cannot be mistaken for a page reply.

The optional final argument `styles` selects CHO2. Success now includes a
four-byte HTML length before the HTML and a four-byte stylesheet count
after it. Each attachment has a four-byte node ID and four-byte length
followed by decoded CSS bytes. All integers are big-endian. The renderer's
`linked` command takes the length-prefixed HTML and one to eight attachments
including the count. A zero count selects a normal offline session instead.

[Peer tests](../tests/origin.py) verify SNI, authority, wrong-name
rejection before HTTP, path-scoped cookies, fresh profiles, gzip,
redirects, stale links, MIME and UTF-8 failures, IPv6, HTTP/2 HSTS
upgrade with a Unicode path, and socket closure on active cancellation.
The HTTP/2 stylesheet test requires the document on stream 1 and both
CSS requests on streams 3 and 5 of that connection. It answers the sheets
in reverse order and compares screenshots to an inline reference.
The cancellation test waits for the peer to receive a request before
aborting it and checks the next queued request never reaches the peer.

## History and network events

Each page retains up to 64 final request URLs, including the current one.
`await page.history()` returns a frozen snapshot with `index` and `urls`.
`back()`, `forward()` and `reload()` repeat the same authorization
checks. By default each issues a new GET. They replace the selected URL with the new final destination on
success. Failed requests leave the history position unchanged. A new
navigation after back discards the forward entries. Local replacement
clears the list. History retains no DOM, scroll or form state. The optional
[page cache](#private-page-cache) has a separate lifetime.
History may contain sensitive query parameters.

Use `const events = browser.networkEvents()` before opening the first URL.
One async reader per session receives navigation attempts across all
pages. Each start has an `id` scoped to the session. Terminal events are
`response`, `failure` or `abort` with the same ID and elapsed `durationMs`.
Response events include the final HTTP version, redirects and decoded
byte count. Match the ID to the document's navigation result. A response
records delivery to the adapter. Opening the document can still fail.
Events omit URLs, payloads, hashes, headers and credentials.

Only a dequeued, well-formed request begins a measurement. Events cover
the whole redirect chain. Up to 128 events wait for the reader. A slow
reader loses the oldest events and sees the loss count as `missed` on
the next event. Call `await events.return()` to unsubscribe. Session exit
drops unread events and completes a pending read.

## Anonymous CORS reads

The [TCP worker](../targets/origin/cors.omg) and [HTTP/3 worker](../targets/origin_quic/cors.omg)
allow a trusted application to read or [write once](#write-once) to one exact resource on a second
HTTPS origin. Configure it on a direct numeric profile with ordinary,
unstyled navigation. Plain or conditional streamed GET can also use a
[signed profile](#read-a-second-signed-origin). The workers share the [startup grant and response
framing](../targets/navigation/cors.omg).
The [launcher](../tools/automation/cors.mjs) snapshots the fixed `cors`
grant at startup. Never derive this grant from page content.

| Input | Permission |
| --- | --- |
| `url` | One canonical HTTPS URL including the exact path and query, on a different origin with a DNS hostname |
| `peer` | The independent numeric IPv4 or IPv6 destination for that URL |
| `allowOptions` | Explicit boolean permission for an OPTIONS preflight when required |
| `requestedWith` | Optional X-Requested-With value of up to 256 printable ASCII bytes without surrounding spaces. A nonempty value requires preflight. |
| `stream` | Optional literal `true` selects acknowledged streaming in place of the buffered call. |
| `preflightCache` | Optional literal `true` selects [preflight reuse](#reuse-a-preflight) for streamed GET with `requestedWith` and OPTIONS permission. |
| `revalidate` | Optional literal `true` selects [conditional GET](#revalidate-a-shared-result). Requires `stream: true` and OPTIONS permission on the resource being validated. Can combine with [same-origin API redirects](#revalidate-the-final-resource) on direct numeric profiles. |
| `redirects` | Optional list of [one to five exact GET grants](#authorize-a-redirect-chain), each with `url`, `peer` and `allowOptions`. Requires `stream: true`. |
| `range` | Optional `{first, last, partSize}` grants [ordered byte ranges](#resume-a-byte-range). Omit all other optional fields. |
| `putLimit` | Optional integer from 1 to 65,536 grants [one PUT](#write-once). Requires `allowOptions: true` and excludes all read options. |
| `events` | Optional literal `true` selects [anonymous EventSource](#receive-cross-origin-events). Omit `stream` and `requestedWith`. Set `allowOptions` to false. |

To use HTTP/3, add the same `http3Source` used for page navigation.
Both peers must match its address family. The destination uses that
interface with a fresh authenticated connection per method. Buffered preflight
and GET share a five-second budget. OPTIONS requires identity coding.
A buffered GET can use gzip, zlib-wrapped deflate, Brotli or Zstandard. The HTTP/3
worker limits both encoded and decoded bodies to 65,536 bytes. It
returns decoded bytes with the original exposed response fields, so
use `body.byteLength` for the decoded length. Truncated, trailing,
stacked or oversized encodings fail without returning any bytes. The
worker never switches to TCP, DNS, a proxy or an alternate service.
A cancelled UDP worker may leave the peer waiting until its own timeout.

For a buffered read after a successful source visit, call `await browser.fetchCors(url)`.
The URL must equal the startup string. The native command carries no
new address or header. It counts toward the profile's 1,024 operations
and shares the navigation queue and cancellation signal. Start a new
profile to change the grant.

[Network](https://github.com/CathedralOS/Network/tree/401e7e14dd0dbfdbcee52f0bfe4c6dd0c07c9061/hosted/cors)
checks the source partition and HSTS policy and applies the profile CA
bundle to the destination's TLS identity. Both the optional OPTIONS and
the GET reach the approved numeric peer with the source Origin and
without credentials. A malformed Allow-Methods or Allow-Headers list
stops the request after OPTIONS, even if the list starts with the
requested method or field. Buffered reads refuse redirects. Neither response
updates the source jar, HSTS rules or cache.

The result contains the HTTP `status`, ordered `headers` pairs with
lowercase names, and a `Uint8Array` body. Only CORS-exposed fields can
reach the caller. Repeated fields stay separate. A shared HTTP error
such as 403 can be read. Transport, sharing and preflight failures return
a generic rejection with no response bytes. The adapter records no
cross-origin response in page history or the navigation event journal.
See the [automation example](../tools/automation/README.md#read-a-cross-origin-resource)
and [two-peer isolation tests](../tests/origin_cors.py). The [QUIC suite](../tests/quic.py)
repeats these cases through two independent nginx UDP listeners.

### Stream a shared response

Set `cors.stream` to `true` and call
`browser.withCorsStream(url, async ({status, headers, body}) => …)` after
the source visit. Both transports apply the same grant and sharing checks
before the callback. A refusal yields a generic rejection without a
callback. For permitted responses, status and filtered fields accompany
an async iterator of decoded `Uint8Array` spans. This mode reserves the
profile until the callback settles. Finish reading before reusing the
profile. The iterator expires on return.

Both transports accept identity, gzip, zlib-wrapped deflate, Brotli and Zstandard.
The encoded and decoded GET bodies each have a 16 MiB limit. OPTIONS
must finish first with identity coding and a 16 KiB limit. Header and
idle waits each have a five-second budget. One 30-second total covers
OPTIONS and GET, including time spent waiting for the consumer. The
worker waits at most five seconds per acknowledgement. The launcher
terminates a stalled worker after 35 seconds.

Read through the end and await the operation before committing any
result that requires a complete body. Malformed endings and timeouts
can follow earlier delivery. Breaking iteration or returning early
cancels the read and drains its terminal frame, leaving the profile
available. An uncaught callback error, aborted signal or interrupted
body closes the private profile. The peer test withholds the tail
until the consumer confirms its first span.

### Authorize a redirect chain

The default rejects redirects. To allow selected GET redirects, give
the launcher a [list of destinations](../tools/automation/README.md#read-a-cross-origin-resource)
in `cors.redirects` with `stream: true`. Each entry grants one
`url`, `peer` and `allowOptions`. All URLs must differ from one another
and from the initial URL. No URL can share the page origin. HTTP/3
peers must match the local interface's address family throughout.
Preflight caching, ranges, EventSource and PUT are separate modes.

Only a shared GET with status 301, 302, 303, 307 or 308 can advance.
A single ASCII Location of 1 to 2,048 bytes must resolve to the next
approved HTTPS URL, including path and query. The worker can finish
early. It cannot skip entries, revisit a URL or follow an OPTIONS
redirect. Every hop checks its own peer certificate and CORS response.
Credentials stay out of every request. If you grant `requestedWith`,
its value goes to every destination, so use a public value and permit
OPTIONS for all of them. Each URL gets a fresh preflight when required.
The first change between remote origins sets `Origin: null` on that
and all subsequent requests, including preflights.

The same 30-second total applies to the whole chain. A redirect
exposes neither fields nor body bytes. Only the final permitted
response reaches the callback. Aborting the profile during a hop
stops the chain before any subsequent request.

### Reuse a preflight

For repeated calls to `withCorsStream`, the trusted launcher can add
`preflightCache: true` to a `cors` grant with `stream: true`,
`allowOptions: true` and a nonempty `requestedWith`. This enables one
private Network permit inside the numeric worker. The default sends
a fresh OPTIONS before each request that requires one.

A permit covers the exact source and destination, query, numeric peer,
interface, trust profile and author fields. The first OPTIONS and GET
must both finish successfully. A hit skips OPTIONS only. Every GET
still authenticates the peer, omits credentials and checks sharing
before the callback. A failure, cancellation or end of the worker
clears the entry. The monotonic lifetime starts before OPTIONS and
follows Access-Control-Max-Age, capped at two hours. An absent field
allows five seconds and zero disables reuse. No response is cached.

### Revalidate a shared result

For a dashboard that refreshes one API result, start a direct numeric
or [signed](#read-a-second-signed-origin) profile with `stream: true`, `allowOptions: true` and `revalidate: true`.
Use [withCorsStream](../tools/automation/README.md#refresh-a-dashboard)
with the exact startup URL every time. The initial anonymous GET sends
no condition. After a successful, completely consumed 200, Network can
retain one exposed strong ETag in that worker. Every conditional GET
uses a fresh OPTIONS for If-None-Match, including when the server
permits preflight reuse.

On 200, read and validate the new data. On 304, read through the empty
body and keep the previous result. Commit only after the promise resolves.
A 304 must be shared, expose the same strong ETag and preserve the
selected representation. An inconsistent or unsolicited 304 fails before
the callback. Changed data must arrive as a new response.

The worker stores no response bytes. A hidden or weak tag, no-store,
Set-Cookie, unsupported metadata or Vary on fields other than Origin and
Accept-Encoding prevents retention. An early return, failure or profile
shutdown clears the validator. A new page load also clears it. If the
application discards its result, call `await browser.clearCorsValidator(url)`
to clear the worker state without contacting the API. The next read
starts unconditionally. The URL must match the grant exactly.
The [dashboard tests](../tests/origin_refresh.mjs) check both TCP and
HTTP/3 with a separate page cookie and a compressed API response.

### Revalidate the final resource

For a versioned API on a direct numeric profile, grant both
`revalidate: true` and an ordered `redirects` list. Every URL must
share the **API** origin, including its port. Each requires a separate
numeric peer grant. Grant OPTIONS on the last URL and omit
`requestedWith`. The page origin remains distinct throughout.
This mode is unavailable with DNSSEC or DNS over QUIC.

Use the initial URL for both `withCorsStream` and `clearCorsValidator`.
Each read starts again at that URL. Every intermediate GET must pass
sharing and redirect to the next exact URL. An early success, changed
query or unapproved redirect fails before any callback. Intermediate
requests never carry validators. Only the final resource can receive
an If-None-Match after OPTIONS, under the same total deadline. A
redirect from that URL also fails. The [peer tests](../tests/origin_final_validator.mjs)
cover both TCP and HTTP/3.

### Resume a byte range

Set `cors.range` to a trusted window of inclusive byte offsets and a
maximum part size. Supply nonnegative safe integer offsets in ascending
order, including equal endpoints for one byte. Authorize at most
268,435,456 bytes. Set `partSize` to 1 through 16,777,216 bytes with
at most 1,023 parts. Each part uses one of the profile's remaining
operations. Grant OPTIONS if the interval spans multiple parts.

After a source visit use `browser.withCorsRange(url, callback)` once
per part. Both direct transports deliver the same filtered headers and
async byte iterator as [streaming](#stream-a-shared-response), with
independent limits per call. The first GET sends a single Range without
preflight. It requests identity coding and a shared 206. The server
must expose Content-Range and a strong ASCII ETag. Each continuation
uses fresh OPTIONS permission for If-Range. The worker supplies the
prior validator and next offset. Only the approved URL can be used.

The returned object contains the callback's `value`, `complete` for
the current part and `more` for another authorized part. Only commit
bytes after a complete result. A final interval may end early at the
representation size. Support ends at the last authorized byte even
when more data exists. Returning early cancels the sequence. A new
navigation after the first part, a failed exchange or a closed worker
also revokes the continuation.

A full 200, unsatisfied 416, multipart body, coding change, missing
or mismatched validator, changed complete size or loss of sharing
prevents delivery of that response. A truncated body can fail after
delivering a prefix. The worker never restarts or requests an alternate
representation automatically.

### Write once

Use `cors.putLimit` to authorize one anonymous PUT after visiting the
source page. Call `browser.withCorsPut(url, bytes, callback)` with a
nonempty `Uint8Array` no larger than the startup limit. The launcher
copies the bytes before queuing the operation. Omit `stream`, `events`,
`requestedWith` and `preflightCache`. As for reads, select direct numeric
peers for both origins. DNSSEC and Alt-Svc are separate profiles.

Both transports require fresh permission for PUT and Content-Type via
OPTIONS. The upload uses `application/octet-stream` and carries the
source Origin without cookies or other credentials. Sharing checks,
response coding, budgets, acknowledgement and cancellation follow
[streamed reads](#stream-a-shared-response). Only the filtered response
enters the callback. A refusal before sharing skips the callback.

The worker spends the grant before OPTIONS, even if the preflight fails.
Navigating again never renews it. The worker never follows redirects or
replays a PUT after 307, 308 or 421. Cancellation and failure can occur
after the server has already applied a write. Verify the outcome before
authorizing another worker to submit it.

### Receive cross-origin events

Use `cors.events: true` on a direct numeric profile. Once the first
page loads, call `browser.withCorsEvents(url, async events => …)`.
The URL must exactly match the startup string. The callback receives
an async iterator after the first permitted event or a shared terminal
204. Each frozen record contains `lastEventId`, `type`, `data` and
the destination `origin`. The caller receives no raw headers, status
or unshared data.

Each GET sends the page Origin, requests text/event-stream and omits
credentials. A valid 200 stream can reconnect on clean EOF or a
retryable interruption. Each fresh request rechecks the browser
profile, numeric grant and exact target. Only a committed event ID
can become Last-Event-ID. Each response must authorize sharing again.
A redirect, lost permission or invalid MIME type ends the feed.

The worker holds the profile exclusively for up to five minutes and
16 attempts, delivering up to 1,024 events. Retry delays are clamped
to 100 ms through 30 seconds, with a three-second default. Each attempt
has a five-second header deadline, a 30-second idle limit, 4 MiB encoded
and 16 MiB decoded. The launcher supervises the worker for 305 seconds.
As with profile events, consume promptly. An early return, callback
error, abort or stream failure closes the worker and rejects the
operation. A shared 204 ends iteration normally and releases the
profile for further navigation.

## Single-use binary transfers

Use a trusted `transfer` grant to stream one resource at the same
origin as the active page. Select [direct HTTPS](../targets/origin/transfer.omg)
with a numeric peer. Add `http3Source` to use the
[HTTP/3 worker](../targets/origin_quic/transfer.omg) and bind the source
interface explicitly. This is an exclusive operation on the unstyled
profile. Additional CORS, DNSSEC, CONNECT, WSS and event grants are
excluded. The offline renderer has no transfer commands.

Choose the method and canonical HTTPS URL including its exact path and
query before starting the session. A GET takes no body settings.
To enable decoded spans on HTTP/3, add `decode: true` to the GET grant.
Omit this field for all other methods and for HTTPS over TCP, which
already negotiates response coding.

For a POST or PUT, independently approve the content and pass its exact positive
length up to 16 MiB and a trusted `provide(offset, capacity)` function.
It may return a promise and must supply a nonempty Uint8Array up to the
requested size. The worker requests sequential windows of at most
8 KiB over TCP and 4 KiB over QUIC. Writes set Content-Type to application/octet-stream and derive
Origin from the authorized page origin.

Each transfer uses its active profile’s peer, trust
file, partition, HSTS rules and credential selection as page navigation.
After a successful source visit, `browser.withTransfer(url, callback)`
consumes the grant before submitting the request. The callback receives
a verified 2xx status, Content-Type or null, and an async byte iterator.
Each yielded array owns its bytes. Raw headers and credentials stay
private. The operation neither follows redirects nor retries. A write
can reach the server even if the response fails.

Consume the full body before trusting the result. A late failure can
follow previously delivered bytes. Leaving the loop or returning from
the callback early cancels delivery. Only a completed transfer can
update cookies and HSTS. Exceptions escaping a callback, malformed
frames, transport errors and profile abort close the worker. A callback
cannot issue a nested navigation or use its iterator after its scope.
The [automation example](../tools/automation/README.md#stream-a-binary-resource)
shows both read and write grants.

The total deadline is 30 seconds. Each blocking wait for a local
acknowledgment or upload reply is bounded to 5 seconds. The launcher's
35-second watchdog also applies. Keep the JavaScript event loop responsive.

| Transfer profile | Response limits | Additional deadline |
| --- | --- | --- |
| Numeric HTTPS over TCP | 16 MiB encoded and 16 MiB decoded | 15 seconds for the head and 5 seconds for idle reads |
| Numeric HTTP/3 | 16 MiB encoded and 16 MiB decoded | 25 seconds from request submission, including upload |

An HTTP/3 transfer uses a fresh connection to the exact origin port. It
requests identity coding by default and rejects any Content-Encoding
before invoking the response callback. A decoded GET accepts an
unencoded response, gzip, zlib-wrapped deflate, Brotli or Zstandard. The same
deadline applies while decoding. Truncated streams, invalid checksums,
stacked encodings and trailing bytes fail the transfer. Treat spans as
provisional until the iterator finishes successfully. No alternate
endpoint or TCP fallback is attempted.

For `transfer` startup, append `transfer` after the credentials mode
or after the HTTP/3 source address. Use `decoded-get` after the source
address for a negotiated HTTP/3 read. This option requires GET and a
zero upload length. The [shared worker code](../targets/navigation/transfer.omg)
reads one length-prefixed URL, a method byte
(1 GET, 2 POST, 3 PUT) and a four-byte upload length before CHO1.
Command word 65,532 starts the operation. The [adapter](../tools/automation/transfer.mjs)
reads a tag byte, a two-byte length and the payload, all big-endian.

| Tag | Payload | Local reply |
| --- | --- | --- |
| 1 | Four-byte status and up to 2,048 media type bytes | 1 for more or 0 to cancel |
| 2 | Up to 2,048 decoded body bytes | 1 for more or 0 to cancel |
| 3 | Four-byte upload offset and four-byte capacity | Two-byte size and that many bytes |
| 4, 5 or 6 | Empty success, failure or cancellation | None |

[Independent TLS tests](../tests/origin_transfer.py) withhold the tail
until the consumer sees the first span, compare both uploaded bodies
byte for byte and exercise cancellation, grant mismatch and refusal of
replay after 307 and 421. The [HTTP/3 cases](../tests/quic.py) repeat
the checks through a [loopback nginx QUIC peer](../tests/origin_quic_transfer.conf)
with its own method count and authenticated upstream. For a zlib
response the peer waits for the first decoded span before releasing
the rest of the stream. The tests also check cancellation, cookie
updates and refusal of malformed endings.

## Server-sent events

Set `serverEvents: true` on a numeric HTTPS grant to enable
[`browser.eventSource(url, {signal})`](../tools/automation/README.md#subscribe-to-server-sent-events).
The returned async iterator yields complete UTF-8 records with
`origin`, `type`, `lastEventId` and `data`. Its default type is
`message`. Use `networkEvents()` separately for navigation history.

The [TCP worker](../targets/origin/events.omg) pins the same IP, CA and TLS
name and has no cookie jar. It sends no page credentials, ignores
Set-Cookie and refuses redirects. Each retry stays on the original path.
A partial event at EOF cannot advance Last-Event-ID. HTTP 204 ends the
iterator normally. TLS, header, decoding, framing and limit failures
reject a read. An event already delivered remains visible if the response
later fails.

For [direct HTTP/3](../targets/origin_quic/events.omg), add `http3Source`
in the same family as the numeric peer. Supply an exact canonical HTTPS
URL including any query. The independent worker requires credentials
`omit` even on a credentialed page. It receives the origin, peer, CA,
`omit`, source and `events` arguments and reads one length-prefixed URL.
Its response starts with event frames. No navigation or profile commands
are accepted. Each retry uses a new connection to the same peer. The
normal HTTP/3 trust model applies. DNSSEC, DoQ, alternate ports, fallback,
proxies, page caching and multiple origins exclude this option.

Each subscription has its own child, independent of navigation. Allow
up to four at a time, one pending read each. Break from the loop, call
`return()` or abort the signal to close a subscription. Ending the
origin session also stops its children. Read promptly. The launcher
pulls one record at a time and the child stops on a short or blocked
local write. No unbounded application queue accumulates. Cancellation
stops the feed process and releases its socket. On QUIC this abrupt stop
does not guarantee delivery of a CONNECTION_CLOSE frame to the server.

The total lifetime is five minutes with up to 16 attempts and 1,024
events. Each attempt limits encoded input to 4 MiB, decoded input to
16 MiB, headers to five seconds and idle time to 30 seconds. A retry
starts at three seconds with server hints clamped to 100–30,000 ms.
ID, type and payload limits are 1,024, 256 and 8,192 bytes.

The worker reads a length-prefixed URL. Each output field uses one tag
and a two-byte big-endian length. Tags 1, 2 and 3 carry ID, type and
payload in order. Only a complete triple reaches the iterator. Tag 0
with length zero marks HTTP 204. The [live peer](../tests/event_source.py)
waits for another page request before finishing its first response and
checks both resume IDs, cookie isolation, cancellation and early exit.

### Grant one stream access to the profile

Use `profileEventSource` to approve a single canonical HTTPS URL on
the granted origin. Include the exact path and query, omit fragments
and limit the URL to 4,363 bytes. Keep this trusted address independent
of page content. Use a numeric peer. For direct HTTP/3, include the
local `http3Source` address in the same family as the peer. Leave all
other optional services disabled. After visiting a page, call
`browser.withProfileEvents(callback)`.
Only the callback can read that subscription.

The worker applies the active profile's HSTS and credential policy on
each connection. With `credentials: 'same-origin'`, a matching cookie
set by a page can reach the stream. Accepted cookie changes on the
stream can reach the next connection and subsequent page requests.
The default `omit` keeps cookies out of the exchange. The stream
refuses redirects and uses the same retry, size and time limits as an
anonymous subscription.

This operation reserves the navigation worker until the callback
returns. Read through HTTP 204 to resume navigation. Returning early,
breaking out of the loop, aborting the origin or encountering a stream
failure closes the session so unread event frames cannot reach a page.
For concurrent navigation or independently cancellable feeds on either
transport, use `serverEvents`.

Both transports use [the same event framing](../targets/navigation/event_pipe.omg)
and subscription command 65,530. The HTTP/3 worker accepts the startup
word `profile-events` after the local address. It binds the URL once and
rechecks the origin, credential mode, source, peer and path on each retry.
A completed 200 can change cookies for the retry. The authenticated 204
stop can change them for subsequent page loads. The event permission
does not include Alt-Svc, TCP fallback, DNS or cross-origin destinations.
As with other direct HTTP/3 requests, the supplied trust file extends the
native roots. See the [dual-stack test](../tests/events_http3.py).

## Profile WebSockets

To share the page's cookie policy, supply a single canonical WSS URL
as `profileSocket` on a numeric HTTPS grant. Include the exact slash,
path and query. Limit the URL to 4,361 UTF-8 bytes and exclude fragments.
Use a trusted configuration value independent of page content. Only
the HTTPS authority of the active first-party page is eligible. This
option is unavailable with HTTP/3 and DNSSEC.

After a successful navigation, `browser.withProfileSocket(callback)`
uses that address exclusively. With `credentials: 'same-origin'`, the
upgrade sends matching Secure and HttpOnly cookies and applies accepted
Set-Cookie fields on the verified 101 response. The default `omit`
sends and stores none. Navigation and another profile socket reject
during the callback. A clean close returns the channel to navigation.
An aborted, failed or incomplete upgrade or callback ends the origin
session. The independent `withSocket` API below retains its original
credential-free behavior.

The numeric worker accepts `profile` or `profile-styles` in the fifth
argument. It reads one length-prefixed address before startup. A command
word of 65,535, outside the URL length range, selects that fixed grant.
The socket protocol below applies until the worker confirms a clean
close with tag 4 and an empty payload. A command cannot choose a new
address. This mode counts against the 1,024-command budget.

### Require an application protocol

With `profileSocketTransport` set to `h2` or `h3`, an optional
`webSocketProtocol` names one exact protocol, for example `chat.v2`.
Use 1–128 ASCII HTTP token characters. The browser verifies the
server's single, case-sensitive selection before the callback and
before updating the cookie jar. `socket.protocol` reports the agreed
name. Without a grant the client sends no offer, rejects unsolicited
selections and reports an empty string. A different selection, an
omission when required, repeated selection or extension fails the
opening. The profile cannot resume on a weaker protocol.

The worker names below gain a `-sub` suffix when this option is set.
After the URL write another 32-bit big-endian length and the token
bytes once at startup. The application cannot provide a new token in
a later command. Workers repeat validation before emitting their
startup banner.

### HTTP/2 profile sockets

Select `profileSocketTransport: 'h2'` together with `profileSocket` for
RFC 8441 extended CONNECT on a direct numeric HTTPS grant. The worker
requires `profile-h2` for the default `omit` credentials or `private-h2`
for `credentials: 'same-origin'`. Send the same fixed address
and command word described above. This choice excludes linked styles,
other sockets, caching, proxies, DNSSEC, transfers, CORS and event streams.
Without this option the original profile socket uses HTTP/1.1 Upgrade.

A successful page navigation must come first. Each socket opens a separate
TLS 1.3 connection to the same approved IP and port. It verifies the HTTPS
identity, requires `h2` and waits for SETTINGS_ENABLE_CONNECT_PROTOCOL before
sending CONNECT. It sends the active Origin. By default it ignores cookies.
Same-origin mode selects Secure and HttpOnly cookies for the socket path
using the same jar as the page. The cookie uses never-indexed HPACK and
must fit in 4,096 bytes and the full 5,120-byte encoded opening. A valid
opening commits response metadata before application messages. Neither
request cookies nor response headers reach the callback.

Missing permission, another ALPN protocol,
an unsuccessful response or an invalid certificate ends the session without
a redirect, an HTTP/1.1 retry or a new destination.

Each text or binary message can contain up to 4,096 bytes including all
fragments. The provider accounts for up to 16 MiB of HTTP/2 DATA and
32 MiB of encrypted traffic per direction, 65,536 inbound HTTP/2 frames
and 4,096 outbound masks including control frames. It can split a masked
frame across peer grants. `socket.send` waits for all of its bytes to reach
the local TLS transport. While waiting for credit, the worker can hold
one incoming message. Another message or a required control reply at
that point can end the session. An abort rejects pending sends.
The [HTTP/2 peer](../tests/socket_http2.py) checks more than 1 MiB in each
direction under a 1024-byte stream window and cancellation after a single
byte of a masked frame. Compression is unavailable.
The provider has a five-minute deadline. Blocking callbacks
or local I/O can delay releasing it. Only a clean close with code 1000
returns the channel to the page. Abort the origin to stop a waiting receive.

### HTTP/3 profile sockets

Use `profileSocketTransport: 'h3'` with a fixed `profileSocket` and
a numeric `http3Source` of the same address
family as `peer`. The default `omit` grant supplies `profile-h3` after the
source address. Explicit `credentials: 'same-origin'` supplies
`private-h3`. The worker refuses either word in the other mode.
Pass the same address and command as for HTTP/2. Visit a page
successfully before calling `browser.withProfileSocket`. The grant
excludes other socket modes, linked styles, caches, proxies, alternate
ports, resolver workers, transfers, CORS and event streams.

Each operation spends one command and opens a fresh QUIC connection to
the approved IP and HTTPS port. It checks the original trust file and
origin, requires ALPN `h3` and waits for the server to permit extended
CONNECT. Stream zero carries RFC 9220 messages. The default sends no
cookies and discards response metadata. Same-origin mode selects up to
4 KiB of cookies for the socket path, including HttpOnly cookies, and
applies the validated opening response before invoking the callback.
JavaScript cannot read those fields. The next navigation sees accepted
cookie changes. No compression, redirects or retries. A missing
setting, failed callback, abort or bad reply ends the profile.

The 4,096-byte message limit applies across fragments. Network permits
4,096 delivered messages and 4,096 outgoing frames including controls.
The provider checks a five-minute deadline. Only a local close confirmed
by the server with code 1000 restores the navigation channel. See the
[loopback test](hosted.md#http3-profile-socket-tests).

## Secure WebSockets

Only `webSockets: true` adds `browser.withSocket(url, callback)`. Use
an absolute `wss://` URL with the exact granted authority, an explicit
path, no whitespace or fragment, and at most 4,606 encoded bytes.
Each call uses a separate child process with the same numeric peer,
port, CA file and TLS hostname. The upgrade sends the HTTPS Origin.
Independent sockets disable redirects, cookies and proxies. This
API belongs to the automation caller. The page and its scripts cannot
open a socket. Navigation events cover documents only.

Set `webSocketProtocol` alongside `webSockets: true` to require one
case-sensitive application protocol on every independent socket. Use
1 to 128 ASCII HTTP token characters. A missing, duplicate or changed
selection rejects the operation before the callback. Read the selected
value from `socket.protocol`. It is empty when the grant omits a token
and on shared profile sockets.

Compression is off by default. Set `webSocketDeflate: true` with
`webSockets: true` and omitted credentials for trusted peers exchanging
non-secret data. `socket.deflate` is true after Network verifies a single
permessage-deflate negotiation with both no-context-takeover flags. This
works with or without an exact subprotocol. Any other negotiation fails
before the callback. Shared profile sockets cannot request compression.
Resetting compression between messages still allows length disclosure
within a message. The 16 KiB delivery limit applies after inflation.
The provider may allocate a larger buffer inside the child. Use a
resource-limited worker.

The callback begins after the upgrade. Send a well-formed string or
Uint8Array and receive a string or Buffer. Await each send before starting
another. Its promise confirms submission to Network, not delivery to
the other endpoint. One send and one receive can be pending together.
Finish both before returning. Returning closes normally and waits up to
2.5 seconds for shutdown. A failed upgrade, unexpected connection loss,
session exit or AbortSignal cancels pending work. Never reuse a socket
after the callback. The service cannot interrupt user callback code.

The independent worker group permits four live sockets. Each socket permits 1,024
messages per direction, 16 KiB per message, 16 queued messages in the
adapter and five minutes of network time. Overflow or a stalled local
write terminates the session. Network checks local commands on incoming
events and 50 ms idle ticks. This adapter is suitable for low-rate
automation. It gives no real-time latency guarantee.

The [socket child](../targets/origin/socket.omg) uses Node's Linux Unix
stream socket pairs as standard input and output. Argument four is
`socket`. A required protocol adds a four-byte big-endian word containing
8192 plus the token length, then the token bytes. The range 8193 through
8320 is disjoint from URL lengths. A compression grant uses 16384 plus
zero to 128 token bytes in place of 8192 plus the length. It always
includes the word even without a token. For all grants, send a four-byte
big-endian URL length and the URL on stdin after any protocol prefix.
Then each local frame carries a tag, a two-byte big-endian payload size
and the payload. Text (1) and binary (2) work in both directions. Open
(0) and send confirmation (3) come from the child. Close (4) comes from
the caller. Each control frame has zero payload. Reject partial output.
The independent TLS test checks a fragmented greeting, Unicode, binary,
empty and maximum-size messages, a concurrent page reload, cookie isolation,
four simultaneous sockets, the fifth refusal and cancellation.
It also checks compressed frames on the wire, fragmented compressed
replies, a refused 16,385-byte expansion and missing negotiation.
