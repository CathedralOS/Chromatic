// No processes, certificates or network. Exercise the same policy used by withOrigin.
import assert from 'node:assert/strict';
import {authorizeOrigin} from '../tools/automation/origin-grant.mjs';

const direct = {backend: 'native', origin: 'https://page.invalid', peer: '192.0.2.11', caFile: '/origin.pem'};
const proxy = {peer: undefined, connectProxy: 'http://192.0.2.12:8080'};
const http3 = {http3Source: '192.0.2.13'};
const resolver = {peer: '192.0.2.14', port: 853, identity: 'dns.invalid', caFile: '/resolver.pem'};
const dnssec = {dnssec: {...resolver, anchorFile: '/zone.key'}};
const doq = {doq: {...resolver, source: '192.0.2.15'}};
const signedArgs = [resolver.peer, '853', resolver.identity, resolver.caFile, dnssec.dnssec.anchorFile];
const signedQuic = [...signedArgs, http3.http3Source];
const pageCache = {pageCache: true};
const styles = {stylesheets: true};
const site = {origin: 'https://next.invalid', peer: '192.0.2.16'};
const sites = {navigationOrigins: [site]};
const cors = {url: 'https://api.invalid/value', peer: '192.0.2.17', allowOptions: true};
const stream = {cors: {...cors, stream: true}};
const transfer = {transfer: {url: direct.origin + '/data', method: 'GET'}};
const profile = {profileSocket: 'wss://page.invalid/socket'};
const socket = {...profile, profileSocketTransport: 'h2'};
const events = {profileEventSource: direct.origin + '/events'};

function grant(options, worker, suffix, protocol = 'CHO1', pool = false, ordered = false) {
  const plan = authorizeOrigin({...direct, ...options});
  assert.equal(plan.worker, worker);
  assert.equal(plan.protocol, protocol);
  assert.deepEqual(plan.args, [direct.origin, options.connectProxy ?? direct.peer, direct.caFile, options.credentials ?? 'omit', ...suffix]);
  assert.equal(plan.allowPagePool, pool);
  assert.equal(plan.allowLinkedPool, suffix.includes('cached-styles') || suffix.includes('private-styles'));
  assert.equal(plan.allowOrderedPages, ordered);
  return plan;
}

grant({}, 'https', [], 'CHO1', true, true);
grant(proxy, 'https', ['proxy'], 'CHO1', false, true);
grant({...proxy, ...styles}, 'https', ['proxy-styles'], 'CHO2');
grant(http3, 'quic', [http3.http3Source], 'CHO1', true, true);
grant({...http3, http3AlternativePort: 8443}, 'quic', [http3.http3Source, 'alt=8443']);
grant(dnssec, 'validated', signedArgs, 'CHO1', true);
grant({...dnssec, ...http3}, 'quicValidated', signedQuic, 'CHO1', true);
grant({...doq, ...http3}, 'quicConfirmed', [
  resolver.peer, '853', resolver.identity, resolver.caFile, doq.doq.source, http3.http3Source,
]);
grant({...styles, ...pageCache}, 'https', ['cached-styles'], 'CHC2');
const personal = {...styles, ...pageCache, credentials: 'same-origin'};
grant(personal, 'https', ['private-styles'], 'CHC2');
grant({...personal, ...http3}, 'quic', [http3.http3Source, 'private-styles'], 'CHC2');
grant({...dnssec, ...pageCache}, 'validated', [...signedArgs, 'signed-cache'], 'CHC1');
grant({...dnssec, ...http3, ...styles, ...pageCache}, 'quicValidated', [...signedQuic, 'signed-styles'], 'CHC2');
grant({...sites, ...pageCache}, 'https', ['sites', site.origin, site.peer], 'CHC1');
grant({...sites, ...styles}, 'https', ['site-styles', site.origin, site.peer], 'CHO2');
const cachedSites = {...sites, ...styles, ...pageCache};
grant(cachedSites, 'https', ['site-cache-css', site.origin, site.peer], 'CHC2');
grant({...cachedSites, ...http3}, 'quic', [http3.http3Source, 'site-cache-css', site.origin, site.peer], 'CHC2');
grant({...sites, ...pageCache, ...http3}, 'quic', [http3.http3Source, 'site-cache', site.origin, site.peer], 'CHC1');
grant({...dnssec, ...stream}, 'validated', [...signedArgs, 'signed-cors']);
grant({...dnssec, ...http3, cors: {...stream.cors, revalidate: true}}, 'quicValidated', [...signedQuic, 'signed-refresh']);
grant({...http3, transfer: {...transfer.transfer, decode: true}}, 'quic', [http3.http3Source, 'decoded-get']);

function address(setup) {
  return setup.toString('utf8', 4, 4 + setup.readUInt32BE(0));
}
const fallback = {...http3, http3Fallback: 'tcp'};
const selected = grant(fallback, 'quicSelection', [http3.http3Source, 'quic-first']);
assert(selected.tcpFallback && !selected.allowProfileSocket && !selected.allowProfileEvents);
for (const denied of [styles, pageCache, stream, transfer, sites, doq, dnssec, profile, events,
  {credentials: 'same-origin'}, {http3Source: undefined}, {http3AlternativePort: 444},
  {http3Fallback: true}, {http3Fallback: 'system'}, {http3Fallback: undefined}]) {
  assert.throws(() => authorizeOrigin({...direct, ...fallback, ...denied}), TypeError);
}
const quicSocket = {...profile, ...http3, profileSocketTransport: 'h3'};
const extended = grant(quicSocket, 'quic', [http3.http3Source, 'profile-h3']);
assert(extended.extendedSocket && extended.allowProfileSocket && !extended.allowProfileEvents);
assert.equal(address(extended.setup), profile.profileSocket);
const privateSocket = grant({...quicSocket, credentials: 'same-origin'}, 'quic', [http3.http3Source, 'private-h3']);
assert(privateSocket.extendedSocket && privateSocket.allowProfileSocket && !privateSocket.allowProfileEvents);
assert.equal(address(privateSocket.setup), profile.profileSocket);
const profileGrant = grant(socket, 'https', ['profile-h2']);
assert(profileGrant.allowProfileSocket && !profileGrant.allowProfileEvents);
assert.equal(address(profileGrant.setup), socket.profileSocket);
const privateHttp2 = grant({...socket, credentials: 'same-origin'}, 'https', ['private-h2']);
assert(privateHttp2.extendedSocket && privateHttp2.allowProfileSocket && !privateHttp2.allowProfileEvents);
assert.equal(address(privateHttp2.setup), socket.profileSocket);
const namedHttp2 = grant({...socket, webSocketProtocol: 'chat.v2'}, 'https', ['profile-h2-sub']);
const namedHttp3 = grant({...quicSocket, credentials: 'same-origin', webSocketProtocol: 'chat.v2'},
  'quic', [http3.http3Source, 'private-h3-sub']);
for (const request of [namedHttp2, namedHttp3]) {
  assert.equal(request.webSocketProtocol, 'chat.v2');
  assert.equal(address(request.setup), profile.profileSocket);
  assert.equal(address(request.setup.subarray(4 + request.setup.readUInt32BE(0))), 'chat.v2');
}
for (const options of [socket, quicSocket]) {
  for (const webSocketProtocol of ['', 'chat, mqtt', 'bad\n', '💬', 'x'.repeat(129), 4]) {
    assert.throws(() => authorizeOrigin({...direct, ...options, webSocketProtocol}), TypeError);
  }
}
assert.throws(() => authorizeOrigin({...direct, ...profile, webSocketProtocol: 'chat.v2'}), TypeError);
const standalone = {serverEvents: true};
for (const credentials of ['same-origin', 'omit']) {
  const plan = grant({...standalone, ...http3, credentials}, 'quic', [http3.http3Source], 'CHO1', true, true);
  assert(plan.serverEvents && !plan.allowProfileEvents && plan.http3Source === http3.http3Source);
}
for (const denied of [dnssec, doq, events, profile, sites, pageCache, transfer, stream, proxy,
  {http3AlternativePort: 8443}, {http3Fallback: 'tcp'}]) {
  assert.throws(() => authorizeOrigin({...direct, ...http3, ...standalone, ...denied}), TypeError);
}
const eventGrant = grant(events, 'https', ['profile-events']);
assert(eventGrant.allowProfileEvents && !eventGrant.allowProfileSocket);
assert.equal(address(eventGrant.setup), events.profileEventSource);
for (const credentials of ['omit', 'same-origin']) {
  const quicEvents = grant({...events, ...http3, credentials}, 'quic', [http3.http3Source, 'profile-events']);
  assert(quicEvents.allowProfileEvents && !quicEvents.allowProfileSocket && !quicEvents.serverEvents);
  assert.deepEqual(quicEvents.setup, eventGrant.setup);
}
for (const denied of [dnssec, doq, proxy, sites, pageCache, stream, transfer, styles, profile, quicSocket,
  {serverEvents: true}, {webSockets: true}, {http3Fallback: 'tcp'}, {http3AlternativePort: 8443}]) {
  assert.throws(() => authorizeOrigin({...direct, ...events, ...http3, ...denied}), TypeError);
}
assert.equal(address(grant({...styles, ...profile}, 'https', ['profile-styles'], 'CHO2').setup), profile.profileSocket);

const stylesheetAsset = {
  url: 'https://static.invalid/style.css', peer: '192.0.2.25',
  integrity: 'sha256-' + Buffer.alloc(32, 25).toString('base64'),
};
const styled = {...styles, ...pageCache, stylesheetAsset};
const asset = grant(styled, 'https', ['asset-styles'], 'CHC2');
assert.equal(address(asset.setup), stylesheetAsset.url);
assert.deepEqual(asset.setup.subarray(-32), Buffer.alloc(32, 25));
grant({...styled, ...http3}, 'quic', [http3.http3Source, 'asset-styles'], 'CHC2');
const conditional = {...styled, stylesheetAsset: {...stylesheetAsset, revalidate: true}};
assert.deepEqual(grant(conditional, 'https', ['refresh-asset'], 'CHC2').setup, asset.setup);
grant({...conditional, ...http3}, 'quic', [http3.http3Source, 'refresh-asset'], 'CHC2');
grant({...styled, stylesheetAsset: {...stylesheetAsset, revalidate: false}}, 'https', ['asset-styles'], 'CHC2');
const mixed = {...styled, stylesheetAsset: {...stylesheetAsset, allowLocalSheets: true}};
const mixedRefresh = {...styled, stylesheetAsset: {...mixed.stylesheetAsset, revalidate: true}};
for (const [selection, mode] of [[mixed, 'mixed-asset'], [mixedRefresh, 'mixed-refresh']]) {
  assert.deepEqual(grant(selection, 'https', [mode], 'CHC2').setup, asset.setup);
  assert.deepEqual(grant({...selection, ...http3}, 'quic', [http3.http3Source, mode], 'CHC2').setup, asset.setup);
}
grant({...styled, stylesheetAsset: {...stylesheetAsset, allowLocalSheets: false}}, 'https', ['asset-styles'], 'CHC2');

for (const invalid of [
  {...mixed, credentials: 'same-origin'}, {...mixed, ...sites}, {...mixed, ...dnssec}, {...mixed, ...proxy},
  {...styled, stylesheetAsset: {...stylesheetAsset, allowLocalSheets: 1}},
  {...styled, stylesheetAsset: {...stylesheetAsset, allowLocalSheets: undefined}},
  {...personal, ...dnssec}, {...personal, ...sites}, {...personal, ...proxy},
  {...personal, ...http3, ...doq}, {...personal, ...http3, http3AlternativePort: 8443},
  {...conditional, ...dnssec}, {...conditional, ...stream}, {...conditional, credentials: 'same-origin'},
  {...styled, stylesheetAsset: {...stylesheetAsset, revalidate: undefined}},
  {...styled, stylesheetAsset: {...stylesheetAsset, revalidate: 1}},
  {stylesheetAsset}, {...styles, stylesheetAsset}, {...pageCache, stylesheetAsset},
  {...styled, ...dnssec}, {...styled, ...proxy}, {...styled, ...sites}, {...styled, ...stream},
  {...styled, credentials: 'same-origin'}, {...styled, ...http3, stylesheetAsset: {...stylesheetAsset, peer: '::1'}},
  {...styled, stylesheetAsset: {...stylesheetAsset, integrity: 'sha256-' + 'A'.repeat(42) + 'B='}},
  {peer: 'localhost'}, {caFile: 'ca.pem'}, {origin: direct.origin + '/'}, {http3Source: '::1'},
  {dnssec: {...dnssec.dnssec, anchorFile: undefined}}, {...doq, ...http3, ...dnssec}, doq,
  {...dnssec, ...proxy}, {...http3, ...proxy}, {...dnssec, ...sites}, {...cachedSites, ...dnssec},
  {...cachedSites, ...proxy}, {...cachedSites, ...http3, ...doq}, {...cachedSites, ...http3, ...conditional},
  {...http3, ...doq, ...pageCache}, {...dnssec, ...pageCache, credentials: 'same-origin'},
  {...quicSocket, ...doq}, {...quicSocket, ...dnssec}, {...quicSocket, ...sites}, {...quicSocket, ...stream},
  {...quicSocket, ...transfer}, {...quicSocket, http3AlternativePort: 4433}, {...quicSocket, http3Source: undefined},
  {...quicSocket, profileSocketTransport: 'h2'}, {...quicSocket, profileSocketTransport: 'quic'},
  {...http3, ...profile}, {...socket, ...events}, {...socket, ...styles}, {...socket, credentials: 'include'},
  {...transfer, ...stream}, {...transfer, ...pageCache}, {...transfer, ...proxy}, {...transfer, ...dnssec},
  {...events, ...stream}, {...stream, ...sites}, {...stream, ...styles}, {...stream, ...profile},
]) {
  assert.throws(() => authorizeOrigin({...direct, ...invalid}), TypeError);
}

// Changes to caller-owned permission records after launch cannot change destinations.
const redirected = grant({...sites, ...pageCache}, 'https', ['sites', site.origin, site.peer], 'CHC1');
const validated = grant(dnssec, 'validated', signedArgs, 'CHO1', true);
const anonymous = grant(stream, 'https', ['cors-stream']);
const download = grant(transfer, 'https', ['transfer']);
site.origin = stream.cors.url = transfer.transfer.url = 'https://other.invalid/';
dnssec.dnssec.peer = '192.0.2.99';
assert.equal(redirected.args.at(-2), 'https://next.invalid');
assert.deepEqual([...redirected.sites.approved], [direct.origin, 'https://next.invalid']);
assert.equal(validated.args[4], resolver.peer);
assert.equal(address(anonymous.setup), cors.url);
assert.equal(address(download.setup), direct.origin + '/data');
