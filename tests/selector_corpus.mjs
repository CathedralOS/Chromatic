// Read ordinary document queries through the public, explicitly selected
// agent backend. The page never receives test instructions as script.
import {readFileSync} from 'node:fs';
import {withBrowser} from '../tools/automation/agent.mjs';

const {backend, html, selectors} = JSON.parse(readFileSync(0, 'utf8'));
await withBrowser({backend}, async browser => {
  const page = await browser.open(html);
  const rows = [];
  for (const selector of selectors) {
    let snapshot;
    try {
      snapshot = await page.queryAll(selector);
    } catch (error) {
      if (backend !== 'native' || error.message !== 'Unsupported native selector, document or query limit') {
        throw error;
      }
      rows.push(null);
      continue;
    }
    if (snapshot.backend !== backend) throw new Error('Unexpected query backend');
    const ids = [];
    for (const {handle} of snapshot.nodes) ids.push(await page.getAttribute(handle, 'id'));
    rows.push(ids);
  }
  await page.close();
  const {version, revision} = browser;
  process.stdout.write(JSON.stringify({backend, version, revision, rows}));
});
