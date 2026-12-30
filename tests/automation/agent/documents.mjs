import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser, delta} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

for (const backend of ['native', 'chromium']) {
  test(backend + ' replaces static content in order and revokes the old scope', async () => {
    let retained;
    await withBrowser({backend}, async ({open}) => {
      const html = '<input aria-label=Task><input type=checkbox aria-label=Done>';
      const page = await open(html);
      retained = page;
      const initial = await page.snapshot();
      const text = find(initial, 'textbox', 'Task');
      const box = find(initial, 'checkbox', 'Done');
      await page.insertText(text.handle, 'old');
      await assert.rejects(page.replaceContent({}), /HTML string/);
      assert.equal(find(await page.snapshot(), 'textbox', 'Task').value, 'old');

      const clicked = page.click(box.handle);
      const last = page.snapshot();
      const replacing = page.replaceContent(html);
      const next = page.snapshot();
      const expired = assert.rejects(page.click(box.handle), /stale handle/);
      await Promise.all([clicked, replacing, expired]);
      assert.equal(find(await last, 'checkbox', 'Done').checked, 'true');
      const fresh = await next;
      assert.throws(() => delta(initial, fresh), /document scope/);
      const second = find(fresh, 'checkbox', 'Done');
      assert.notEqual(second.handle, box.handle);
      assert.equal(second.checked, 'false');
      assert.equal(find(fresh, 'textbox', 'Task').value ?? '', '');
      await assert.rejects(page.insertText(text.handle, 'leaked'), /stale handle/);
      await page.press(second.handle, 'Space');
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'true');

      await page.replaceContent('<!doctype html><body style="background-color:teal">');
      assert.equal((await page.screenshot()).readUInt32BE(16), 800);
      await assert.rejects(page.press(second.handle, 'Space'), /stale handle/);
      await page.close();
      await assert.rejects(page.replaceContent(html), /Closed document/);
    });
    await assert.rejects(retained.replaceContent(''), /session ended/);
  });
}

test('link names and canonical destinations match AX in tree order', async () => {
  const fixtures = [
    '<nav><p><a href="HTTPS://H:443/./x">A &amp; B</a></p></nav>' +
      '<a href="http://0x7f.1:80/#frag">After</a>',
    '<!doctype html><meta charset="UTF-8"><main><p>Prefix</p>' +
      '<a aria-label="Read 雪" href="https://example.org/a b?x=1&amp;y=2">Label</a>' +
      '<a href="https://example.org/雪">雪</a></main>',
    '<section><a href="https://[::1]/">Same</a><a href="https://[::1]/">Same</a></section>',
    '<title>None</title><div>None</div>',
    '<meta charset="x-unicode20utf8"><a href="https://h/雪">雪</a>' +
      '<a href="https://h/tea">茶</a>',
    '<a href="https://h/first">First</a><template><template>' +
      '<a href="https://h/hidden">Hidden</a></template></template><a href="https://h/last">Last</a>',
  ];
  await withBrowser({backend: 'chromium'}, async reference => {
    await withBrowser({backend: 'native'}, async native => {
      for (const [index, html] of fixtures.entries()) {
        async function inspect(browser) {
          const page = await browser.open(html);
          const first = await page.links();
          assert.equal(first.backend, browser.backend);
          assert.equal(first.projection, 'static-links');
          assert.equal(first.nodes.length, index === 3 ? 0 : 2);
          assert.equal(new Set(first.nodes.map(n => n.handle)).size, first.nodes.length);
          assert.deepEqual(await page.links(), first);
          if (browser === reference) {
            const full = await page.snapshot();
            assert.throws(() => delta(first, full), /scope/);
            assert.deepEqual(await page.links(), first);
          }
          await page.close();
          return first.nodes.map(({handle, ...record}) => record);
        }
        assert.deepEqual(await inspect(native), await inspect(reference), html);
      }
    });
  });
});

test('document title follows the active document on both backends', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<title>First</title><title>Later</title>');
      const [first, , second] = await Promise.all([
        page.title(), page.replaceContent('<title> Second &amp;  final </title>'), page.title(),
      ]);
      assert.deepEqual([first, second], ['First', 'Second & final']);
      for (const [source, expected] of [
        ['<p>untitled', ''],
        ['<title></title><title>Later</title>', ''],
        ['<template><title>Detached</title></template><title>Live</title>', 'Live'],
        ['<svg><title>Vector</title></svg><title>HTML</title>', 'HTML'],
        ['<title>\t A\r\n B&#12;C&#13;D&nbsp;E \n </title>', 'A B C D\u00a0E'],
        ['<title>\ufeff雪 &lt;b&gt; 🌊</title><form name=title></form>', '\ufeff雪 <b> 🌊'],
        ['<title>raw <i>text</i> &amp; end', 'raw <i>text</i> & end'],
      ]) {
        await page.replaceContent(source);
        assert.equal(await page.title(), expected, backend + ' ' + source);
      }
      await page.close();
      await assert.rejects(page.title(), /Closed/);
    });
  }
});

test('document title limit counts UTF-8 bytes after whitespace collapse', async () => {
  const limit = 'é'.repeat(32768);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<title>  ' + limit + '  </title>');
      assert.equal(await page.title(), limit);
      await page.replaceContent('<title>' + limit + 'x</title><p>');
      await assert.rejects(page.title(), /65536/);
      assert.equal((await page.queryAll('p')).nodes.length, 1);
      await page.close();
    });
  }
});

test('AX snapshot and delta preserve nested controls before shallow siblings', async () => {
  const html = '<div><div><input aria-label=First></div></div><input aria-label=Second>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async ({open}) => {
      const page = await open(html);
      const first = await page.snapshot();
      const fields = first.nodes.filter(node => node.role === 'textbox');
      assert.deepEqual(fields.map(node => node.name), ['First', 'Second']);
      const again = await page.snapshot();
      assert.deepEqual(again, first);
      assert.deepEqual(delta(first, again).order, first.nodes.map(node => node.handle));
      await page.close();
    });
  }
});
