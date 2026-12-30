// Replay the in-document Element.matches and Element.closest assertions through agent handles.
// IDs and selectors arrive as data. The original page has scripts disabled.
import {readFileSync} from 'node:fs';
import {withBrowser} from '../../tools/automation/agent.mjs';

const {backend, html, cases, invalid, closest} = JSON.parse(readFileSync(0, 'utf8'));
await withBrowser({backend}, async browser => {
  const page = await browser.open(html);
  const handles = new Map();
  async function element(id) {
    if (!handles.has(id)) {
      const node = await page.getElementById(id);
      if (!node) throw new Error('Missing WPT element ' + JSON.stringify(id));
      handles.set(id, node.handle);
    }
    return handles.get(id);
  }
  const refusal = backend === 'native' ? 'Unsupported native selector or element' : 'Could not match selector';
  const observations = [];
  const {version, revision} = browser;
  if (closest) {
    for (const {selector, id, expected} of closest) {
      const handle = await element(id);
      const target = expected ? await element(expected) : null;
      let node;
      try {
        node = await page.closest(handle, selector);
      } catch (error) {
        if (error.message !== refusal) throw error;
        observations.push(null);
        continue;
      }
      const actual = node === null ? null : node.handle;
      observations.push(actual === target ? true : {id: node && await page.getAttribute(actual, 'id')});
    }
    await page.close();
    process.stdout.write(JSON.stringify({backend, version, revision, observations}));
    return;
  }

  await page.setFragment('target');
  async function check(handle, selector) {
    try {
      const value = await page.matches(handle, selector);
      if (typeof value !== 'boolean') throw new Error('Invalid matches response');
      return value;
    } catch (error) {
      if (error.message === refusal) return null;
      throw error;
    }
  }
  for (const {id, selector} of cases) {
    observations.push(await check(await element(id), selector));
  }
  const root = await element('root');
  const refusals = [];
  for (const selector of invalid) refusals.push(await check(root, selector) === null);
  if (!await page.matches(root, '#root')) throw new Error('Element lost after invalid selectors');
  await page.close();
  process.stdout.write(JSON.stringify({backend, version, revision, observations, refusals}));
});
