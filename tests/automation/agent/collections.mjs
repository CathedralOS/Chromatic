import assert from 'node:assert/strict';
import {test} from 'node:test';
import {withBrowser} from '../../../tools/automation/agent.mjs';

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

test('class snapshots require every literal token across document modes', async () => {
  const source = '<div id=d class="Blue&#13;red red a:b *"></div>' +
    '<svg><g class="blue red"></g></svg><math><mi class="blue"></mi></math>' +
    '<template><p class="blue red"></p></template>' +
    '<p class="a\u00a0b c\u000bd É"></p><form name=getElementsByClassName></form>';
  const modes = [
    ['<!doctype html>', false],
    ['<!DOCTYPE HTML PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" ' +
      '"http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">', false],
    ['', true],
  ];
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(modes[0][0] + source);
      const find = page.getElementsByClassName;
      let old;
      for (const [doctype, quirks] of modes) {
        if (old) {
          await page.replaceContent(doctype + source);
          await assert.rejects(page.textContent(old), /stale/);
        }
        const div = await page.getElementById('d');
        old = div.handle;
        const [g] = (await page.getElementsByTagName('g')).nodes;
        const [mi] = (await page.getElementsByTagName('mi')).nodes;
        const [p] = (await page.getElementsByTagName('p')).nodes;
        const both = [div, g];
        for (const [key, expected] of [
          ['red', both], [' red\n\tred\f', both], ['\tblue red\r', quirks ? both : [g]],
          ['Blue', quirks ? [...both, mi] : [div]], ['blue', quirks ? [...both, mi] : [g, mi]],
          ['BLUE RED', quirks ? both : []], ['a:b *', [div]], ['*', [div]],
          ['a\u00a0b', [p]], ['c\u000bd', [p]], ['É', [p]], ['é', []], ['b', []], ['c', []],
          ['red blue green', []], ['.red', []], ['red\u0000', []], ['', []], [' \t\f\r\n', []],
          ['red '.repeat(256), both],
        ]) {
          const snapshot = await find(key);
          assert.equal(snapshot.backend, backend);
          assert.equal(snapshot.projection, 'document-elements');
          assert.deepEqual(snapshot.nodes, expected, backend + ' ' + JSON.stringify(key));
        }
      }
      for (const invalid of [null, 1, {}, undefined, '\ud800']) await assert.rejects(find(invalid), TypeError);
      await assert.rejects(find('é'.repeat(513)), RangeError);
      await page.replaceContent('<i class=a></i>' + '<br class="a b">'.repeat(256));
      await assert.rejects(find('a'), /256/);
      assert.deepEqual(await find('b a'), await page.queryAll('.a.b'));
      await page.close();
      await assert.rejects(find('a'), /Closed/);
    });
  }
});
