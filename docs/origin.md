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
identity. The numeric peer is used for every connection. No name lookup,
proxy or alternative service is requested. Keep the trust file and
executables stable for the session. The native code, its dependencies
and the server must be trusted. Never take the grant from a document.

One `withOrigin` invocation owns one transport process, one private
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
most five same-origin redirects are followed. Fragments do not reach the
server. `follow` resolves a link handle against the current document.
Edits to the returned link metadata cannot change its destination.
Replacing the content locally removes the navigation base. Offline
documents have no URL-loading methods.

Only a complete HTTP/1.1 or HTTP/2 200 response of type `text/html` or
`text/html; charset=utf-8` with valid UTF-8 replaces the current page.
These MIME spellings are exact. On rejection the old document and its
handles survive. Network may have already processed cookies or HSTS
from a response. A successful replacement invalidates prior handles.
`navigation()` returns a session-local ID, final request URL, redirect count, HTTP version
(1 or 2) and the observed SHA-256 of the decoded bytes. That digest is
computed after receipt. Treat URLs, digests and page contents as private.

The prototype uses the existing static HTML backend. It does not execute
scripts, submit forms or fetch subresources. It opens a fresh HTTP pool
per hop. Limits include 1,024 navigations per profile, 4,363 URL bytes,
256 KiB encoded and 64 KiB decoded per response, five seconds per hop
and a 35-second transport watchdog per navigation once dequeued.

## Local protocol and tests

The [adapter](../tools/automation/origin.mjs) passes origin, peer, CA path
and credentials to the child. It expects CHO1 on startup. Each request is
a four-byte big-endian length followed by UTF-8 URL bytes. Zero closes
the profile. Each response has a status byte and a four-byte length.
Nonzero status with zero length reports a refusal (1), transport or
redirect failure (2), or unsupported document (3). A success contains
one byte each for HTTP version and redirect count, four bytes of URL
length, the final ASCII request URL and the remaining HTML bytes.
Malformed or truncated framing terminates the channel.

[Peer tests](../tests/origin.py) verify SNI, authority, wrong-name
rejection before HTTP, path-scoped cookies, fresh profiles, gzip,
redirects, stale links, MIME and UTF-8 failures, IPv6, HTTP/2 HSTS
upgrade with a Unicode path, and socket closure on active cancellation.
The cancellation test waits for the peer to receive a request before
aborting it and checks the next queued request never reaches the peer.

## History and network events

Each page retains up to 64 final request URLs, including the current one.
`await page.history()` returns a frozen snapshot with `index` and `urls`.
`back()`, `forward()` and `reload()` issue a fresh GET through the same
checks. They replace the selected URL with the new final destination on
success. Failed requests leave the history position unchanged. A new
navigation after back discards the forward entries. Local replacement
clears the list. There is no saved DOM, scroll, form or response cache.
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
