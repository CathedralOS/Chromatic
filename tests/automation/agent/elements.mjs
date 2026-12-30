import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser} from '../../../tools/automation/agent.mjs';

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
      await assert.rejects(page.getAttributeNS(handle, null, 'data-over'), /65536/);
      assert.equal(await page.getAttributeNS(handle, '', 'title'), value);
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

test('namespace reads use the expanded name on the original element', async () => {
  const xlink = 'http://www.w3.org/1999/xlink';
  const xml = 'http://www.w3.org/XML/1998/namespace';
  const xmlns = 'http://www.w3.org/2000/xmlns/';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<svg id=s viewbox="0 0 8 8" href=plain xlink:href="A&amp;B" ' +
        'xmlns="other" xmlns:xlink="wrong" xml:lang="en" xml:base="literal" data-empty>' +
        '<foreignObject><form id=h xlink:href="html" XML:LANG="fr">' +
        '<input name=getAttributeNS></form></foreignObject></svg>' +
        '<math id=m xlink:href="math" definitionurl="def"></math>');
      const {handle: svg} = await page.getElementById('s');
      const {handle: form} = await page.getElementById('h');
      const {handle: math} = await page.getElementById('m');
      for (const [handle, uri, name, expected] of [
        [svg, null, 'href', 'plain'], [svg, '', 'href', 'plain'],
        [svg, xlink, 'href', 'A&B'], [svg, null, 'xlink:href', null],
        [svg, xlink, 'xlink:href', null], [svg, 'wrong', 'href', null],
        [svg, '*', 'href', null], [svg, xml, 'lang', 'en'], [svg, xml, 'base', null],
        [svg, null, 'xml:base', 'literal'], [svg, xmlns, 'xmlns', 'other'],
        [svg, xmlns, 'xlink', 'wrong'], [svg, null, 'data-empty', ''],
        [svg, null, 'viewBox', '0 0 8 8'], [svg, null, 'viewbox', null],
        [form, null, 'xlink:href', 'html'], [form, xlink, 'href', null],
        [form, null, 'xml:lang', 'fr'], [form, xml, 'lang', null],
        [form, null, 'ID', null], [form, null, 'id', 'h'],
        [math, xlink, 'href', 'math'], [math, null, 'definitionURL', 'def'],
        [svg, 'é'.repeat(512), 'href', null], [svg, null, 'href\0', null],
      ]) {
        assert.equal(await page.getAttributeNS(handle, uri, name), expected,
          JSON.stringify({backend, uri, name}));
      }
      assert.equal(await page.getAttribute(form, 'ID'), 'h');
      assert.equal(await page.getAttribute(svg, 'xlink:href'), 'A&B');
      for (const invalid of [false, undefined, '\ud800']) {
        await assert.rejects(page.getAttributeNS(svg, invalid, 'href'), /namespace/);
        await assert.rejects(page.getAttributeNS(svg, null, invalid), /name/);
      }
      await assert.rejects(page.getAttributeNS(svg, 'é'.repeat(513), 'x'), /1024/);
      await assert.rejects(page.getAttributeNS(svg, null, 'x'.repeat(1025)), /1024/);
      await page.replaceContent('<svg id=s />');
      await assert.rejects(page.getAttributeNS(svg, null, 'id'), /stale/);
      await page.close();
    });
  }
});

test('namespace collections share handles across HTML, SVG and MathML', async () => {
  const svg = 'http://www.w3.org/2000/svg';
  const math = 'http://www.w3.org/1998/Math/MathML';
  const html = 'http://www.w3.org/1999/xhtml';
  const source = '<!doctype html><a id=outer></a><svg><a id=inner>SVG</a>' +
    '<lineargradient/><foreignObject><a>HTML</a></foreignObject></svg>' +
    '<math><mi>x</mi></math><template><a>hidden</a></template>' +
    '<form name=getElementsByTagNameNS><input name=querySelectorAll></form>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const find = page.getElementsByTagNameNS;
      const anchors = await find('*', 'a');
      assert.equal(anchors.backend, backend);
      assert.equal(anchors.projection, 'document-elements');
      assert.deepEqual(anchors.nodes.map(node => node.ordinal), [3, 5, 8]);
      const [outer, inner, embedded] = anchors.nodes;
      assert.deepEqual(await page.getElementById('inner'), inner);
      assert.deepEqual((await find(svg, 'a')).nodes, [inner]);
      assert.deepEqual((await find(html, 'a')).nodes, [outer, embedded]);
      assert.deepEqual((await find(svg, '*')).nodes.map(node => node.ordinal), [4, 5, 6, 7]);
      assert.deepEqual((await find(math, '*')).nodes.map(node => node.ordinal), [9, 10]);
      assert.deepEqual((await find(svg, 'linearGradient')).nodes.map(node => node.ordinal), [6]);
      assert.equal(await page.textContent(inner.handle), 'SVG');
      assert.equal(await page.textContent(embedded.handle), 'HTML');
      for (const [ns, local] of [[null, '*'], ['', '*'], ['urn:other', 'a'],
        [svg, 'lineargradient'], [html, 'A'], ['*', ''], ['*', 'a, input'], [svg, 'a\u0000']]) {
        assert.deepEqual((await find(ns, local)).nodes, []);
      }
      for (const invalid of [4, {}, '\ud800', undefined]) {
        await assert.rejects(find(invalid, 'a'), TypeError);
        await assert.rejects(find(svg, invalid), TypeError);
      }
      await assert.rejects(find(null, null), TypeError);
      await assert.rejects(find('é'.repeat(513), '*'), RangeError);
      await assert.rejects(find('*', 'é'.repeat(513)), RangeError);
      await page.replaceContent('<table><div></div></table>' + '<br>'.repeat(256));
      await assert.rejects(page.textContent(inner.handle), /stale/);
      await assert.rejects(find('*', '*'), /256/);
      assert.deepEqual(await find(html, 'div'), await page.queryAll('div'));
      assert.equal((await find(html, 'div')).nodes[0].ordinal, 3);
      assert.deepEqual(await find('*', 'br'), await page.queryAll('br'));
      await page.close();
    });
  }
});

test('qualified tag snapshots fold ASCII only for HTML elements', async () => {
  const source = '<!doctype html><A id=outside></A><svg><a id=inside></a>' +
    '<lineargradient/><foreignObject><A></A></foreignObject></svg>' +
    '<math><mi>x</mi></math><template><a>hidden</a></template>' +
    '<form name=getElementsByTagName><input name=querySelectorAll></form>' +
    '<x-É></x-É><x:a></x:a>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const tags = page.getElementsByTagName;
      const anchors = await tags('a');
      assert.deepEqual(anchors, await page.getElementsByTagNameNS('*', 'a'));
      assert.deepEqual(anchors.nodes.map(node => node.ordinal), [3, 5, 8]);
      assert.deepEqual((await tags('A')).nodes, [anchors.nodes[0], anchors.nodes[2]]);
      assert.deepEqual(await page.getElementById('inside'), anchors.nodes[1]);
      assert.deepEqual(await tags('*'), await page.getElementsByTagNameNS('*', '*'));
      for (const name of ['linearGradient', 'foreignObject', 'mi', 'X-É', 'X:A', 'HtML']) {
        assert.equal((await tags(name)).nodes.length, 1, name);
      }
      for (const name of ['lineargradient', 'foreignobject', 'MI', 'SVG', '', 'x-é',
        'a, input', '*|a', 'a\u0000', 'é'.repeat(512)]) {
        assert.deepEqual((await tags(name)).nodes, [], name);
      }
      for (const invalid of [null, 4, {}, '\ud800', undefined]) {
        await assert.rejects(tags(invalid), TypeError);
      }
      await assert.rejects(tags('é'.repeat(513)), RangeError);
      await page.replaceContent('<table><div></div></table>' + '<br>'.repeat(256));
      await assert.rejects(page.textContent(anchors.nodes[0].handle), /stale/);
      await assert.rejects(tags('*'), /256/);
      assert.deepEqual(await tags('BR'), await page.queryAll('br'));
      assert.equal((await tags('Div')).nodes[0].ordinal, 3);
      await page.close();
    });
  }
});
