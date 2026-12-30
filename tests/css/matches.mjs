// Replay the in-document Element.matches assertions through agent handles.
// IDs and selectors arrive as data. The original page has scripts disabled.
import {readFileSync} from 'node:fs';
import {withBrowser} from '../../tools/automation/agent.mjs';

const {backend, html, cases, invalid} = JSON.parse(readFileSync(0, 'utf8'));
await withBrowser({backend}, async browser => {
  const page = await browser.open(html);
  await page.setFragment('target');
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
  const observations = [];
  for (const {id, selector} of cases) {
    observations.push(await check(await element(id), selector));
  }
  const root = await element('root');
  const refusals = [];
  for (const selector of invalid) refusals.push(await check(root, selector) === null);
  if (!await page.matches(root, '#root')) throw new Error('Element lost after invalid selectors');
  await page.close();
  const {version, revision} = browser;
  process.stdout.write(JSON.stringify({backend, version, revision, observations, refusals}));
});
