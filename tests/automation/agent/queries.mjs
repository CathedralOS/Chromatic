import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser, delta} from '../../../tools/automation/agent.mjs';
import {find} from './roles.mjs';

test('offline fragment changes preserve query handles and obey document order', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<!doctype html><base href="https://example.invalid/">' +
        '<a name=x></a><template><p id=x></p></template><main id=x><i></i></main>' +
        '<p id=x></p><a name=Legend></a><p id="A B"></p><p id="雪"></p><p id="%E9%9B%AA"></p>');
      const main = await page.query('main');
      assert.equal(await page.query(':target'), null);
      const [, first, all] = await Promise.all([
        page.setFragment('x'), page.query(':target'), page.queryAll(':TARGET'),
      ]);
      assert.deepEqual(first, main);
      assert.deepEqual(all.nodes, [main]);
      assert.deepEqual(await page.query(':target > i'), await page.query('i'));
      assert.equal(await page.query('main:not(:target)'), null);
      await assert.rejects(page.setFragment(null), /fragment/);
      await assert.rejects(page.setFragment('\ud800'), /fragment/);
      await assert.rejects(page.setFragment('é'.repeat(513)), /1024/);
      assert.deepEqual(await page.query(':target'), main);
      for (const [text, selector] of [
        ['legend', null], ['Legend', 'a[name=Legend]'], ['A B', '[id="A B"]'],
        ['雪', '[id="%E9%9B%AA"]'], ['%E9%9B%AA', '[id="%E9%9B%AA"]'],
        ['https://example.invalid/#x', null], ['é'.repeat(512), null], ['x', 'main'], ['', null],
      ]) {
        await page.setFragment(text);
        const expected = selector ? await page.query(selector) : null;
        if (selector) assert.ok(expected);
        assert.deepEqual(await page.query(':target'), expected, backend + ' ' + text);
      }
      assert.equal(await page.getAttribute(main.handle, 'id'), 'x');
      await page.setFragment('x');
      await page.replaceContent('<main id=x></main><a name=Legend></a>');
      assert.equal(await page.query(':target'), null);
      await page.setFragment('legend');
      assert.deepEqual(await page.query(':target'), await page.query('a'));
      await page.close();
      await assert.rejects(page.setFragment('x'), /Closed/);
    });
  }
});

test('checked queries observe live input without rewriting HTML', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<input type=checkbox aria-label="Done">');
      assert.equal(await page.query(':checked'), null);
      const input = await page.query('input');
      const box = find(await page.snapshot(), 'checkbox', 'Done');
      await page.click(box.handle);
      assert.deepEqual(await page.query(':checked'), input);
      assert.deepEqual((await page.queryAll('input:checked')).nodes, [input]);
      assert.equal(await page.getAttribute(input.handle, 'checked'), null);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'true');
      await page.press(box.handle, 'Space');
      assert.equal(await page.query(':checked'), null);
      assert.deepEqual(await page.query('input:not(:checked)'), input);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'false');
      await page.close();
    });
  }
});

test('first match shares query identity above the snapshot limit', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const html = '<table><div id=x>First</div></table>' + '<br>'.repeat(257);
      const page = await browser.open(html);
      const node = await page.query('table, div');
      assert.equal(node.ordinal, 3);
      assert.equal(await page.textContent(node.handle), 'First');
      assert.deepEqual(node, (await page.queryAll('#x')).nodes[0]);
      assert.equal(await page.query('#missing'), null);
      assert.equal((await page.query('*')).ordinal, 0);
      await assert.rejects(page.queryAll('br'));
      assert.equal((await page.query('br')).ordinal, 5);
      await assert.rejects(page.query('div, ['));
      await assert.rejects(page.query('\ud800'), /selector/);
      await assert.rejects(page.query('雪'.repeat(342)), /1024/);
      const [before, , after] = await Promise.all([
        page.query('#x'), page.replaceContent('<p id=x>Second'), page.query('#x'),
      ]);
      assert.deepEqual(before, node);
      assert.notEqual(after.handle, node.handle);
      await assert.rejects(page.textContent(node.handle), /stale/);
      assert.equal(await page.textContent(after.handle), 'Second');
      await page.close();
      await assert.rejects(page.query('p'), /Closed document/);
    });
  }
});

test('document query handles are read-only, stable and scoped on both backends', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const html = '<table><div id=A></div><td><template><div></div></template></table><p>';
      const page = await browser.open(html);
      const first = await page.queryAll('td, #a, div');
      assert.equal(first.backend, backend);
      assert.equal(first.projection, 'document-elements');
      assert.deepEqual(first.nodes.map(n => n.ordinal), [3, 7]);
      const one = await page.queryAll('div');
      assert.deepEqual(delta(first, one), {added: [], changed: [],
        removed: [first.nodes[1].handle], order: [first.nodes[0].handle]});
      assert.deepEqual((await page.queryAll('#absent')).nodes, []);
      assert.deepEqual(await page.queryAll('div, td'), first);
      assert.deepEqual(await page.queryAll(':scope > body > div:first-child'), one);
      assert.deepEqual(await page.queryAll('div:first-child, :root tr > td:only-child'), first);
      await assert.rejects(page.queryAll('div, :first-child()'));
      await assert.rejects(page.queryAll(null), /selector/);
      await assert.rejects(page.queryAll('\ud800'), /selector/);
      await assert.rejects(page.queryAll('雪'.repeat(342)), /1024/);
      await assert.rejects(page.queryAll('['));
      const [before, , after] = await Promise.all([
        page.queryAll('div'), page.replaceContent(html), page.queryAll('div'),
      ]);
      assert.deepEqual(before, one);
      assert.notEqual(before.nodes[0].handle, after.nodes[0].handle);
      assert.throws(() => delta(before, after), /scope/);
      await page.replaceContent('<!doctype html><input type=checkbox id=A>');
      assert.deepEqual((await page.queryAll('#a')).nodes, []);
      const checkbox = await page.queryAll('input');
      const controls = await page.snapshot();
      assert.throws(() => delta(checkbox, controls), /scope/);
      await assert.rejects(page.click(checkbox.nodes[0].handle), /stale|Unknown/);
      assert.deepEqual(await page.queryAll('#A'), checkbox);
      await page.replaceContent('<br>'.repeat(256));
      await assert.rejects(page.queryAll('*'));
      assert.equal((await page.queryAll('br')).nodes.length, 256);
      await page.close();
      await assert.rejects(page.queryAll('br'), /Closed document/);
    });
  }
});

test('element text follows the static DOM and respects document and handle scopes', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const html = '<div>\uFEFF a&amp;\r\n<span hidden>雪</span><!--skip--><br>' +
        '<template>inert</template><script>1<2</script><style>.a{}</style> end </div>' +
        '<form>next<input name=textContent value=initial></form>';
      const page = await browser.open(html);
      const [div, template, form, input] = (await page.queryAll('div, template, form, input')).nodes;
      assert.equal(await page.textContent(div.handle), '\uFEFF a&\n雪1<2.a{} end ');
      assert.equal(await page.textContent(template.handle), '');
      assert.equal(await page.textContent(form.handle), 'next');
      assert.equal(await page.textContent(input.handle), '');
      const other = await browser.open(html);
      await other.queryAll('div');
      await assert.rejects(other.textContent(div.handle), /stale/);
      await other.close();
      await assert.rejects(page.textContent(4), /stale/);
      const [last] = await Promise.all([page.textContent(form.handle), page.replaceContent('<input>')]);
      assert.equal(last, 'next');
      await page.queryAll('input');
      await assert.rejects(page.textContent(input.handle), /stale/);
      const controls = await page.snapshot();
      await assert.rejects(page.textContent(controls.nodes[0].handle), /stale/);
      await page.close();
      await assert.rejects(page.textContent(div.handle), /Closed document/);
    });
  }
});

test('element text rejects whole oversized UTF-8 replies and keeps the document usable', async () => {
  const full = 'é'.repeat(32768);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<div><span>' + full + '</span>!</div><p>ok');
      const [div, span, p] = (await page.queryAll('div, span, p')).nodes;
      await assert.rejects(page.textContent(div.handle), /65536/);
      assert.equal(await page.textContent(span.handle), full);
      assert.equal(await page.textContent(p.handle), 'ok');
      await page.close();
    });
  }
});

test('attribute reads preserve absent, empty and decoded values on both backends', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<form DATA-q="\uFEFF雪&amp;Q" data-Q=second id=f novalidate data-Ä=X>' +
        '<input name=getAttribute><a href="../p?q=1&amp;r">link</a></form>');
      const [form, anchor] = (await page.queryAll('form,a')).nodes;
      assert.equal(await page.getAttribute(form.handle, 'daTA-Q'), '\uFEFF雪&Q');
      assert.equal(await page.getAttribute(form.handle, 'noValidate'), '');
      assert.equal(await page.getAttribute(form.handle, 'data-Ä'), 'X');
      assert.equal(await page.getAttribute(form.handle, 'data-ä'), null);
      assert.equal(await page.getAttribute(form.handle, ''), null);
      assert.equal(await page.getAttribute(form.handle, 'id\0Q'), null);
      assert.equal(await page.getAttribute(form.handle, "';throw 0;//"), null);
      assert.equal(await page.getAttribute(anchor.handle, 'HREF'), '../p?q=1&r');
      assert.deepEqual((await page.queryAll('a[HREF]')).nodes, [anchor]);
      await assert.rejects(page.getAttribute(form.handle, null), /name/);
      await assert.rejects(page.getAttribute(form.handle, '\ud800'), /name/);
      await assert.rejects(page.getAttribute(form.handle, 'é'.repeat(513)), /1024/);
      assert.equal(await page.getAttribute(form.handle, 'é'.repeat(512)), null);
      assert.equal(await page.textContent(form.handle), 'link');
      await page.replaceContent('<form id=new>');
      await page.queryAll('form');
      await assert.rejects(page.getAttribute(form.handle, 'id'), /stale/);
      await page.close();
    });
  }
});

test('attribute reads enforce the UTF-8 limit before publishing a value', async () => {
  const value = 'é'.repeat(32768);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(`<div title="${value}" data-over="${value}!">`);
      const [{handle}] = (await page.queryAll('div')).nodes;
      await assert.rejects(page.getAttribute(handle, 'data-over'), /65536/);
      assert.equal(await page.getAttribute(handle, 'title'), value);
      await page.close();
    });
  }
});

test('getElementById returns a literal, scoped first match across namespaces', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      // Quirks CSS matching folds case. The DOM ID operation never does.
      const key = '1. a"]#☃, *';
      const large = 'é'.repeat(512);
      const page = await browser.open('<body><template><p id=x></p></template>' +
        '<a name=x></a><span id=X></span><!-- a --><table id=x><div id=x>first</div></table>' +
        '<form name=getElementById></form><p id=\'' + key + '\'></p><b id=""></b>' +
        '<i id="' + large + '"></i>' + '<br>'.repeat(257) + '<hr id=end>');
      const [hit, first, all] = await Promise.all([
        page.getElementById('x'), page.query('div'), page.queryAll('[id="x"]'),
      ]);
      assert.deepEqual(hit, first);
      assert.deepEqual(hit, all.nodes[0]);
      assert.equal(await page.textContent(hit.handle), 'first');
      assert.deepEqual(await page.getElementById('X'), await page.query('span'));
      assert.deepEqual(await page.getElementById(key), await page.query('p'));
      assert.deepEqual(await page.getElementById(large), await page.query('i'));
      assert.deepEqual(await page.getElementById('end'), await page.query('hr'));
      for (const id of ['', 'missing', 'x\0', '#x', ' x ', '*']) {
        assert.equal(await page.getElementById(id), null);
      }
      await assert.rejects(page.getElementById(0), /well-formed ID/);
      await assert.rejects(page.getElementById('\ud800'), /well-formed ID/);
      await assert.rejects(page.getElementById(large + 'a'), /1024/);
      await assert.rejects(page.click(hit.handle), /handle/);
      assert.deepEqual(await page.getElementById('x'), hit);
      await page.replaceContent('<svg id=x viewBox="0 0 8 8"><a xlink:href="#x">text</a></svg>' +
        '<math id=eq definitionURL="equation"></math><p id=y>after</p><p id=x>later</p>');
      await assert.rejects(page.textContent(hit.handle), /stale/);
      const svg = await page.getElementById('x');
      assert.equal(svg.ordinal, 3);
      assert.equal(await page.textContent(svg.handle), 'text');
      assert.equal(await page.getAttribute(svg.handle, 'viewBox'), '0 0 8 8');
      assert.equal(await page.getAttribute(svg.handle, 'viewbox'), null);
      const math = await page.getElementById('eq');
      assert.equal(math.ordinal, 5);
      assert.equal(await page.getAttribute(math.handle, 'definitionURL'), 'equation');
      assert.equal(await page.getAttribute(math.handle, 'definitionurl'), null);
      const after = await page.getElementById('y');
      assert.equal(after.ordinal, 6);
      assert.equal(await page.getAttribute(after.handle, 'ID'), 'y');
      await page.close();
      await assert.rejects(page.getElementById('x'), /Closed document/);
    });
  }
});
