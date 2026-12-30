// Read ordinary document queries through the public, explicitly selected
// agent backend. The page never receives test instructions as script.
import {readFileSync} from 'node:fs';
import {withBrowser} from '../../tools/automation/agent.mjs';

const {backend, html, selectors, targets = [], invalid} = JSON.parse(readFileSync(0, 'utf8'));

async function observe(page, selector, first) {
  try {
    if (first) {
      const node = await page.query(selector);
      return node === null ? [] : [node];
    }
    const snapshot = await page.queryAll(selector);
    if (snapshot.backend !== backend) throw new Error('Unexpected query backend');
    return snapshot.nodes;
  } catch (error) {
    // Only count known query refusals. A timeout, stale context or other
    // transport error fails the batch even on invalid syntax.
    const command = first ? 'DOM.querySelector' : 'DOM.querySelectorAll';
    const refusal = backend === 'native'
      ? 'Unsupported native selector, document or query limit'
      : command + ': DOM Error while querying';
    if (error.message !== refusal) throw error;
    return null;
  }
}

async function ids(page, nodes) {
  if (nodes === null) return null;
  const values = [];
  for (const {handle} of nodes) values.push(await page.getAttribute(handle, 'id'));
  return values;
}

async function observations(page, selectors) {
  const rows = [];
  for (const selector of selectors) {
    const first = await observe(page, selector, true);
    const all = await observe(page, selector, false);
    if (first?.length && all?.length &&
        (first[0].handle !== all[0].handle || first[0].ordinal !== all[0].ordinal)) {
      throw new Error('Inconsistent first element for ' + JSON.stringify(selector));
    }
    rows.push({first: await ids(page, first), all: await ids(page, all)});
  }
  return rows;
}

await withBrowser({backend}, async browser => {
  const page = await browser.open(html);
  const rows = await observations(page, selectors);
  const refusals = [];
  for (const selector of invalid) {
    refusals.push({first: (await observe(page, selector, true)) === null,
                   all: (await observe(page, selector, false)) === null});
  }
  // A closed or unusable document cannot pass the rejection checks.
  if ((await page.query('html'))?.ordinal !== 0 || (await page.queryAll('html')).nodes.length !== 1) {
    throw new Error('Document lost after query refusals');
  }
  const targetRows = [];
  if (targets.length) {
    await page.setFragment('target');
    targetRows.push(...await observations(page, targets));
  }
  await page.close();
  const {version, revision} = browser;
  process.stdout.write(JSON.stringify({backend, version, revision, rows, targetRows, refusals}));
});
