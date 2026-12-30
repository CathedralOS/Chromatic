// Static, script-disabled WPT pages. Selectors are data and each node
// reference is a literal document ID.
import {readFileSync} from 'node:fs';
import {withBrowser} from '../../tools/automation/agent.mjs';

const {backend, fixtures} = JSON.parse(readFileSync(0, 'utf8'));

async function observe(page, {method, id, selector}) {
  const node = await page.getElementById(id);
  if (!node) throw new Error('Missing WPT element ' + JSON.stringify(id));
  const handle = node.handle;
  const scoped = method === 'selector_all' || method === 'selector';
  const refusal = scoped ? 'Unsupported native selector, document or query limit'
    : 'Unsupported native selector or element';
  let result;
  try {
    switch (method) {
      case 'selector_all': result = (await page.queryAllWithin(handle, selector)).nodes; break;
      case 'selector': result = await page.queryWithin(handle, selector); break;
      case 'closest': result = await page.closest(handle, selector); break;
      case 'matches': return await page.matches(handle, selector);
      default: throw new Error('Unknown WPT method');
    }
  } catch (error) {
    if (backend === 'native' && error.message === refusal) return null;
    throw error;
  }
  const ids = [];
  for (const element of Array.isArray(result) ? result : result ? [result] : []) {
    ids.push(await page.getAttribute(element.handle, 'id'));
  }
  return ids;
}

await withBrowser({backend}, async browser => {
  const observations = {};
  for (const [name, {html, cases}] of Object.entries(fixtures)) {
    const page = await browser.open(html);
    const rows = [];
    for (const item of cases) rows.push(await observe(page, item));
    observations[name] = rows;
    await page.close();
  }
  const {version, revision} = browser;
  process.stdout.write(JSON.stringify({backend, version, revision, observations}));
});
