// Read ordinary document queries through the public, explicitly selected
// agent backend. The page never receives test instructions as script.
import {readFileSync} from 'node:fs';
import {withBrowser} from '../../tools/automation/agent.mjs';

const {backend, html, selectors, targets = [], invalid, svg, within = false} = JSON.parse(readFileSync(0, 'utf8'));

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

// The WPT fixtures are static input, including inert testharness scripts.
// Reproduce their assertions using the public API in fresh documents.
async function svgObservations(browser) {
  const root = await browser.open(svg.not_root);
  const expected = await root.getElementById('the-svg');
  if (!expected) throw new Error('Missing SVG fixture target');
  const first = await observe(root, 'svg:not(:root)', true);
  const notRoot = first === null ? null : first[0]?.handle === expected.handle;
  await root.close();

  const labeled = await browser.open(svg.class);
  const all = await observe(labeled, 'svg.test', false);
  const one = all === null ? null : all.length === 1;
  await labeled.close();

  const linked = await browser.open(svg.namespace);
  const target = await linked.getElementById('thesvg');
  if (!target) throw new Error('Missing SVG namespace target');
  const link = await observe(linked, '[*|href]', true);
  const links = await observe(linked, '[*|href]', false);
  const namespace = link === null || links === null ? null :
    link[0]?.handle === target.handle && links.length === 1 && links[0].handle === target.handle;
  await linked.close();
  return {not_root: notRoot, class: one, namespace};
}

// The two copies have identical IDs. Use document ordinals to exclude
// false positives in the copy, the parent itself and preceding elements.
async function searchRoot(page) {
  const pair = (await page.queryAll('#root')).nodes;
  if (pair.length !== 2) throw new Error('Missing duplicate search roots');
  const [parent, outside] = pair;
  function checked(node) {
    if (node && !(node.ordinal > parent.ordinal && node.ordinal < outside.ordinal)) {
      throw new Error('Query returned a node outside its search root');
    }
    return node;
  }
  return {
    query: async selector => checked(await page.queryWithin(parent.handle, selector)),
    queryAll: async selector => {
      const result = await page.queryAllWithin(parent.handle, selector);
      result.nodes.forEach(checked);
      return result;
    },
    getAttribute: (handle, name) => page.getAttribute(handle, name),
  };
}

await withBrowser({backend}, async browser => {
  const page = await browser.open(html);
  const root = within ? await searchRoot(page) : page;
  const rows = await observations(root, selectors);
  const refusals = [];
  for (const selector of invalid) {
    refusals.push({first: (await observe(root, selector, true)) === null,
                   all: (await observe(root, selector, false)) === null});
  }
  // A closed or unusable document cannot pass the rejection checks.
  const recovery = within ? '#target' : 'html';
  const first = await root.query(recovery);
  const all = await root.queryAll(recovery);
  if (!first || (!within && first.ordinal !== 0) || all.nodes.length !== 1 || all.nodes[0].handle !== first.handle) {
    throw new Error('Document lost after query refusals');
  }
  const targetRows = [];
  if (targets.length) {
    await page.setFragment('target');
    targetRows.push(...await observations(root, targets));
  }
  await page.close();
  const svgRows = within ? null : await svgObservations(browser);
  const {version, revision} = browser;
  process.stdout.write(JSON.stringify({backend, version, revision, rows, targetRows, refusals, svgRows}));
});
