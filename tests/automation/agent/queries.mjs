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
      const body = await page.query('body');
      assert.equal(await page.query('body:has(> :checked)'), null);
      const box = find(await page.snapshot(), 'checkbox', 'Done');
      await assert.rejects(page.matches(box.handle, ':checked'), /stale|Unknown/);
      assert.equal(await page.matches(input.handle, ':checked'), false);
      await page.click(box.handle);
      assert.equal(await page.matches(input.handle, 'input:scope:checked'), true);
      assert.deepEqual(await page.query(':checked'), input);
      assert.deepEqual(await page.query('body:has(> :checked)'), body);
      assert.deepEqual(await page.closest(input.handle, ':has(> :scope:checked)'), body);
      assert.deepEqual((await page.queryAll('input:checked')).nodes, [input]);
      assert.equal(await page.getAttribute(input.handle, 'checked'), null);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').checked, 'true');
      await page.press(box.handle, 'Space');
      assert.equal(await page.matches(input.handle, ':checked'), false);
      assert.equal(await page.query(':checked'), null);
      assert.deepEqual(await page.query('input:not(:checked)'), input);
      assert.equal(await page.query('body:has(:checked)'), null);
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

test('mixed document queries share identity with DOM lookups and fragment targets', async () => {
  const svg = 'http://www.w3.org/2000/svg';
  const source = '<!doctype html><a>HTML</a><svg><a id=mark class=blue xlink:href="#here">SVG</a>' +
    '<lineargradient/></svg><math><mi>x</mi></math>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const anchor = await page.query('svg > a.blue');
      assert.deepEqual(anchor, await page.getElementById('mark'));
      assert.deepEqual(await page.query(':link'), anchor);
      assert.deepEqual((await page.queryAll('svg a:any-link:not([href])')).nodes, [anchor]);
      assert.equal(await page.query(':visited'), null);
      assert.deepEqual((await page.getElementsByTagNameNS(svg, 'a')).nodes, [anchor]);
      assert.deepEqual(await page.queryAll('linearGradient'), await page.getElementsByTagName('linearGradient'));
      assert.equal(await page.textContent(anchor.handle), 'SVG');
      await page.setFragment('mark');
      assert.deepEqual(await page.query(':target'), anchor);
      assert.deepEqual(await page.queryAll('a'), await page.getElementsByTagName('a'));
      assert.equal(await page.textContent((await page.query('math > mi')).handle), 'x');
      await page.replaceContent(source);
      await assert.rejects(page.textContent(anchor.handle), /stale/);
      await page.close();
    });
  }
});

test('form queries keep HTML control state across SVG boundaries', async () => {
  const source = '<!doctype html><fieldset disabled><legend><svg><foreignObject>' +
    '<input id=first type=checkbox checked></foreignObject></svg></legend>' +
    '<svg><input type="checkbox" checked=""/><foreignObject>' +
    '<input id=last type=checkbox checked></foreignObject></svg></fieldset>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const first = await page.getElementById('first');
      const last = await page.getElementById('last');
      assert.ok(first && last);
      assert.deepEqual((await page.queryAll('input:checked')).nodes, [first, last]);
      assert.deepEqual(await page.query('input:enabled'), first);
      assert.deepEqual(await page.query('input:disabled'), last);
      assert.equal(await page.query('svg > input:checked'), null);
      await page.close();
    });
  }
});

test('element matches keeps scope, target and root distinct across queued operations', async () => {
  const html = '<!doctype html><main id=parent><form><input name=matches></form>' +
    '<p></p><i id=item></i><svg><a xlink:href="#target"/></svg></main>' + '<br>'.repeat(257);
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const {handle} = await page.getElementById('item');
      const form = await page.query('form');
      assert.equal(await page.matches(form.handle, 'form:scope'), true);
      assert.equal(await page.matches((await page.query(':root')).handle, ':scope:root'), true);
      assert.equal(await page.matches((await page.query('svg a')).handle, 'svg > :scope:any-link'), true);
      for (const [selector, expected] of [
        ['*', true], [':root', false], [':scope', true], ['main > p + :scope:nth-child(3)', true],
        [':scope > i, :scope + i', false], ['main :is(:scope, .missing)', true],
        ['p, i:not(:scope)', false], ['body > main > :scope', true], ['i::before', false],
      ]) assert.equal(await page.matches(handle, selector), expected, backend + ' ' + selector);
      const [before, , after, own] = await Promise.all([
        page.matches(handle, ':target > :scope'), page.setFragment('parent'),
        page.matches(handle, ':target > :scope'), page.matches(handle, ':target'),
      ]);
      assert.deepEqual([before, after, own], [false, true, false]);
      for (const invalid of [null, 1, '\ud800', '', '*, [', 'é'.repeat(513)]) {
        await assert.rejects(page.matches(handle, invalid));
      }
      assert.equal(await page.matches(handle, 'i'), true);
      await assert.rejects(page.matches('unissued', '*'), /stale|Unknown/);
      await page.replaceContent(html);
      await assert.rejects(page.matches(handle, '*'), /stale|Unknown/);
      const last = await page.query('br:last-child');
      assert.equal(await page.matches(last.handle, 'br'), true);
      await page.close();
      await assert.rejects(page.matches(last.handle, '*'), /Closed/);
    });
  }
});

test('element queries limit candidates to descendants and preserve document ordinals', async () => {
  const html = '<!doctype html><p></p><main id=root>text<!--gap--><i id=a></i>' +
    '<b><i id=b></i></b><svg><a xlink:href=""/></svg><template><i></i></template></main>' +
    '<i id=c></i><div>' + '<br>'.repeat(257) + '</div>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const {handle} = await page.getElementById('root');
      const a = await page.query('#a');
      const b = await page.query('#b');
      const inside = await page.queryAllWithin(handle, '*');
      assert.deepEqual(inside, await page.queryAll('main *'));
      assert.deepEqual(await page.queryWithin(handle, '*'), a);
      assert.deepEqual(await page.queryWithin(handle, 'body > :scope > i'), a);
      assert.deepEqual(await page.queryWithin(handle, 'p + main > b > i'), b);
      assert.deepEqual((await page.queryAllWithin(handle, 'body i')).nodes, [a, b]);
      assert.deepEqual(await page.queryWithin(handle, 'svg > :any-link'), await page.query('svg a'));
      assert.deepEqual(await page.queryWithin(b.handle, '*'), null);
      assert.equal(await page.queryWithin(handle, ':scope, :root, :scope + i'), null);
      assert.deepEqual((await page.queryAllWithin(handle, 'template > i')).nodes, []);
      await page.setFragment('b');
      assert.deepEqual(await page.queryWithin(handle, ':scope :target'), b);
      for (const invalid of [null, undefined, '', 'unknown']) {
        await assert.rejects(page.queryWithin(invalid, '*'), /stale|Unknown/);
        await assert.rejects(page.queryAllWithin(invalid, '*'), /stale|Unknown/);
      }
      await assert.rejects(page.queryWithin(handle, 'i, ['));
      await assert.rejects(page.queryAllWithin(handle, 'é'.repeat(513)), /1024/);
      const many = await page.query('div');
      await assert.rejects(page.queryAllWithin(many.handle, 'br'), /256|limit/);
      assert.deepEqual(await page.queryWithin(many.handle, 'br'), await page.query('br'));
      const [last] = await Promise.all([page.queryWithin(handle, 'i'), page.replaceContent(html)]);
      assert.deepEqual(last, a);
      await assert.rejects(page.queryWithin(handle, 'i'), /stale/);
      await assert.rejects(page.queryAllWithin(handle, '*'), /stale/);
      await page.close();
    });
  }
});

test('closest checks the subject first and keeps scope while climbing', async () => {
  const html = '<!doctype html><div></div><main id=root><div id=outer><form id=near>' +
    '<input name=closest><p><i id=leaf></i></p></form><svg><a id=link href=""/></svg></div></main>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const leaf = await page.getElementById('leaf');
      const form = await page.getElementById('near');
      assert.deepEqual(await page.closest(leaf.handle, ':scope'), leaf);
      assert.deepEqual(await page.closest(form.handle, 'form'), form);
      assert.deepEqual(await page.closest(leaf.handle, 'main, form'), form);
      assert.deepEqual(await page.closest(leaf.handle, 'div'), await page.query('#outer'));
      assert.deepEqual(await page.closest(leaf.handle, ':root'), await page.query('html'));
      assert.equal(await page.closest(leaf.handle, 'main > :scope'), null);
      assert.equal(await page.closest(leaf.handle, 'input'), null);
      const link = await page.getElementById('link');
      assert.deepEqual(await page.closest(link.handle, 'form + svg'), await page.query('svg'));
      await page.setFragment('near');
      assert.deepEqual(await page.closest(leaf.handle, ':target:not(:scope)'), form);
      await assert.rejects(page.closest(leaf.handle, '*, ['));
      await assert.rejects(page.closest(leaf.handle, 'é'.repeat(513)), /1024/);
      assert.deepEqual(await page.closest(leaf.handle, 'form'), form);
      await page.replaceContent(html);
      await assert.rejects(page.closest(leaf.handle, '*'), /stale/);
      await page.close();
    });
  }
});

test('relative selectors retain the original scope and the full active tree', async () => {
  const html = '<!doctype html><main><div id=a></div>gap<!--c--><div id=b><p id=leaf></p></div>' +
    '<template><p></p></template><svg><a href="ok"/></svg></main>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const first = await page.query('#a');
      const parent = await page.query('#b');
      const leaf = await page.query('#leaf');
      assert.deepEqual(await page.closest(leaf.handle, ':has(> :scope)'), parent);
      assert.deepEqual(await page.closest(leaf.handle, ':has(> :scope):has(+ template)'), parent);
      assert.equal(await page.closest(leaf.handle, ':has(> :scope):has(+ svg)'), null);
      assert.deepEqual(await page.closest(leaf.handle, 'main:has(:scope)'), await page.query('main'));
      assert.equal(await page.matches(parent.handle, 'div:has(:scope)'), false);
      assert.equal(await page.matches(first.handle, 'div:has(+ #b)'), true);
      assert.deepEqual(await page.closest(leaf.handle, ':has(> div > :scope)'), await page.query('main'));
      assert.deepEqual(await page.query('div:has(+ div > p, > a)'), first);
      assert.deepEqual(await page.query('div:has(> a, > p)'), parent);
      assert.deepEqual(await page.queryWithin(parent.handle, 'main:has(> #a) > :scope > p'), leaf);
      assert.equal(await page.query('template:has(p)'), null);
      await page.setFragment('b');
      assert.deepEqual(await page.query('div:has(~ :target)'), first);
      assert.deepEqual(await page.query('svg:has(> :link)'), await page.query('svg'));
      await assert.rejects(page.query('*, div:has(:has(p))'));
      assert.deepEqual(await page.query('div:has(p)'), parent);
      await page.close();
    });
  }
});

test('validity follows the form owner and fieldset ancestors independently', async () => {
  const html = '<!doctype html><form id=other></form><form id=outer><fieldset>' +
    '<input required form=other><select required><option selected>ok</option></select></fieldset></form>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const input = await page.query('input');
      const select = await page.query('select');
      const fieldset = await page.query('fieldset');
      const owner = await page.getElementById('other');
      const ancestor = await page.getElementById('outer');
      assert.deepEqual(await page.query('form:invalid'), owner);
      assert.deepEqual(await page.query('form:valid:has(:invalid)'), ancestor);
      assert.deepEqual(await page.closest(select.handle, ':invalid'), fieldset);
      assert.deepEqual(await page.closest(input.handle, ':invalid'), input);
      assert.equal(await page.matches(ancestor.handle, ':invalid'), false);
      assert.deepEqual((await page.queryAllWithin(ancestor.handle, ':invalid')).nodes, [fieldset, input]);
      await page.close();
    });
  }
});

test('a required radio outside the query scope affects the whole group', async () => {
  const html = '<!doctype html><form id=f><fieldset><input name=x type=radio></fieldset></form>' +
    '<input name=x type=radio required form=f><input name=x type=radio checked>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const form = await page.query('form');
      const input = await page.query('fieldset > input');
      const fieldset = await page.query('fieldset');
      assert.deepEqual((await page.queryAllWithin(form.handle, ':invalid')).nodes, [fieldset, input]);
      assert.deepEqual(await page.closest(input.handle, 'form:invalid'), form);
      assert.equal(await page.matches(input.handle, ':optional:invalid'), true);
      assert.deepEqual(await page.query('input:checked:valid'), await page.query('input:checked'));
      await page.close();
    });
  }
});

test('complex logical arguments keep query scope and inspect earlier siblings', async () => {
  const html = '<!doctype html><main><p></p><div><i></i></div><div><i></i></div></main>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(html);
      const div = await page.query('div');
      const i = await page.query('i');
      assert.deepEqual((await page.queryAllWithin(div.handle, ':is(p + :scope > i)')).nodes, [i]);
      assert.deepEqual(await page.query('div:has(:where(p + div i))'), div);
      assert.deepEqual(await page.closest(i.handle, 'div:has(:is(p + div > :scope))'), div);
      assert.equal(await page.matches(i.handle, ':not(p + div i)'), false);
      await page.close();
    });
  }
});

test('placeholder queries follow live edits and preserve the markup value', async () => {
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open('<!doctype html><input placeholder="Task" value="old" required>');
      const input = await page.query('input');
      const body = await page.query('body');
      const field = find(await page.snapshot(), 'textbox', 'Task');
      async function check(shown) {
        assert.equal(await page.matches(input.handle, ':scope:placeholder-shown'), shown);
        assert.deepEqual(await page.query('body:has(> :placeholder-shown)'), shown ? body : null);
        assert.deepEqual(await page.query(':is(body > :placeholder-shown)'), shown ? input : null);
        assert.deepEqual((await page.queryAll('input:placeholder-shown:invalid')).nodes, shown ? [input] : []);
        assert.equal(await page.getAttribute(input.handle, 'value'), 'old');
      }
      await check(false);
      await page.fill(field.handle, '');
      await check(true);
      await page.insertText(field.handle, ' ');
      await check(false);
      await page.press(field.handle, 'Backspace');
      await check(true);
      await page.fill(field.handle, '雪');
      await check(false);
      await page.close();
    });
  }
});

test('focus queries follow committed input and reset on document replacement', async () => {
  const source = '<!doctype html><input aria-label="Task"><input type="checkbox" aria-label="Done">' +
    '<input aria-label="Locked" disabled>';
  for (const backend of ['native', 'chromium']) {
    await withBrowser({backend}, async browser => {
      const page = await browser.open(source);
      const body = await page.query('body');
      const [task, done] = (await page.queryAll('input')).nodes;
      const before = await page.snapshot();
      const field = find(before, 'textbox', 'Task');
      const checkbox = find(before, 'checkbox', 'Done');
      const disabled = find(before, 'textbox', 'Locked');
      assert.equal(await page.query(':focus'), null);
      await page.fill(field.handle, 'first');
      assert.deepEqual(await page.query(':FOCUS'), task);
      const root = await page.query('html');
      assert.deepEqual((await page.queryAll(':focus-within')).nodes, [root, body, task]);
      assert.deepEqual(await page.closest(task.handle, ':focus-within:not(:focus)'), body);
      assert.deepEqual(await page.query('html:has(> body:focus-within)'), root);
      assert.deepEqual(await page.queryWithin(body.handle, ':scope:FOCUS-WITHIN > :focus-within'), task);
      assert.deepEqual((await page.queryAllWithin(body.handle, ':scope > :focus')).nodes, [task]);
      assert.equal(await page.matches(task.handle, ':scope:is(:focus)'), true);
      assert.deepEqual(await page.closest(task.handle, 'body:has(> :scope:focus)'), body);
      assert.deepEqual(await page.query(':focus + input'), done);
      await assert.rejects(page.fill(disabled.handle, 'no'), /Disabled/);
      assert.deepEqual(await page.query(':focus'), task);
      assert.equal(find(await page.snapshot(), 'textbox', 'Task').focused, true);

      await page.click(checkbox.handle);
      assert.equal(await page.matches(task.handle, 'input:not(:focus)'), true);
      assert.deepEqual(await page.queryWithin(body.handle, ':checked:focus'), done);
      assert.deepEqual((await page.queryAll(':focus')).nodes, [done]);
      assert.deepEqual((await page.queryAll(':focus-within')).nodes, [root, body, done]);
      assert.equal(await page.matches(task.handle, ':focus-within'), false);
      assert.equal(find(await page.snapshot(), 'checkbox', 'Done').focused, true);
      await page.press(field.handle, 'Home');
      assert.deepEqual(await page.query(':focus'), task);
      await page.replaceContent(source);
      assert.equal(await page.query(':focus'), null);
      assert.equal(await page.query(':focus-within'), null);
      await assert.rejects(page.matches(task.handle, ':focus'), /stale|Unknown/);
      await page.close();
    });
  }
});
