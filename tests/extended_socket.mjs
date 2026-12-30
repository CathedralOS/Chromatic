import assert from 'node:assert/strict';
import {withOrigin} from '../tools/automation/origin.mjs';

const [origin, peer, caFile, mode, transport = 'h2', credentials = 'omit'] = process.argv.slice(2);
const quic = transport === 'h3';
const version = quic ? 3 : 2;
const protocol = ['negotiated', 'mismatch', 'missing'].includes(mode) ? 'chat.v2' : '';
const controller = new AbortController();
const grant = {
  backend: 'native', credentials, origin, peer, caFile, signal: controller.signal,
  profileSocket: 'wss://' + origin.slice(8) + '/chat?id=1', profileSocketTransport: transport,
  ...(protocol ? {webSocketProtocol: protocol} : {}),
  ...(quic ? {http3Source: peer} : {}),
};

for (const invalid of [
  {credentials: 'include'}, {profileSocket: undefined}, {profileSocketTransport: quic ? 'h2' : 'h3'},
  {profileSocket: 'wss://wrong.invalid/chat'}, {stylesheets: true}, {webSockets: true},
  {webSocketDeflate: true}, {pageCache: true}, {serverEvents: true}, {http3Source: quic ? undefined : peer},
]) {
  await assert.rejects(withOrigin({...grant, ...invalid}, assert.fail), /grant/);
}

await withOrigin(grant, async browser => {
  assert.equal(browser.withPagePool, undefined);
  assert.equal(browser.navigatePages, undefined);
  await assert.rejects(browser.withProfileSocket(assert.fail), /Visit a page/);
  const page = await browser.openURL(origin + '/seed');
  assert.equal((await page.navigation()).version, version);
  if (mode === 'echo' || mode === 'sustained' || mode === 'negotiated') {
    let expired;
    const result = await browser.withProfileSocket(async socket => {
      expired = socket;
      assert.equal(socket.protocol, protocol);
      assert.equal(socket.deflate, false);
      await assert.rejects(browser.withProfileSocket(assert.fail), /active/);
      await assert.rejects(browser.openURL(origin + '/nested'), /active/);
      await assert.rejects(socket.send('🎨'.repeat(1025)), /4 KiB/);
      await socket.send('héllo 🎨');
      assert.equal(await socket.receive(), 'héllo 🎨');
      const bytes = Buffer.alloc(4096, 0x5a);
      await socket.send(bytes);
      assert.deepEqual(await socket.receive(), bytes);
      if (mode === 'sustained') {
        for (let messageIndex = 0; messageIndex < 256; messageIndex++) {
          bytes.writeUInt32BE(messageIndex);
          await socket.send(bytes);
          assert.deepEqual(await socket.receive(), bytes);
        }
      }
      return 12;
    });
    assert.equal(result, 12);
    await assert.rejects(expired.send('late'), /session ended/);
    assert.equal((await page.navigateURL(origin + '/check')).version, version);
  } else {
    let opened = false;
    await assert.rejects(browser.withProfileSocket(async socket => {
      opened = true;
      if (mode === 'throw') throw new Error('WebSocket callback refused');
      if (mode === 'stalled') {
        const waiting = assert.rejects(socket.send('blocked'), /failed or stopped/);
        await new Promise(resolve => setTimeout(resolve, 200));
        controller.abort();
        await waiting;
      } else if (mode === 'abort') {
        await socket.send('pending');
        assert.equal(await socket.receive(), 'pending');
        const blocked = assert.rejects(socket.receive(), /failed or stopped/);
        controller.abort();
        await blocked;
      } else if (mode === 'oversize') {
        await socket.send('large');
        await assert.rejects(socket.receive(), /failed or stopped/);
      }
    }), /WebSocket/);
    assert.equal(opened, ['abort', 'stalled', 'oversize', 'throw', 'going-away'].includes(mode));
    await assert.rejects(browser.openURL(origin + '/never'), /session ended/);
  }
  await page.close();
});
