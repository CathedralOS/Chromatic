// One fresh Node worker per trial. Only the trusted, fixed fixtures in measure.py.
import {readFileSync, readdirSync} from 'node:fs';
import {cpus} from 'node:os';
import {withBrowser} from '../../tools/automation/agent.mjs';

// Linux proc_pid_stat(5), fields 3, 4 and 24. The parenthesized command
// field can contain spaces and ')'. Exclude this worker and skip zombies.
function descendants() {
  try {
    const children = new Map();
    for (const dir of readdirSync('/proc')) {
      if (!/^\d+$/.test(dir)) continue;
      let stat;
      try {
        stat = readFileSync('/proc/' + dir + '/stat', 'utf8');
      } catch (error) {
        if (error.code === 'ENOENT' || error.code === 'ESRCH') continue;
        throw error;
      }
      const fields = stat.slice(stat.lastIndexOf(')') + 2).split(' ');
      if (fields[0] === 'Z' || fields[0] === 'X') continue;
      const parent = Number(fields[1]);
      if (!children.has(parent)) children.set(parent, []);
      children.get(parent).push({pid: Number(dir), pages: Number(fields[21])});
    }
    const live = new Set([process.pid]);
    let pages = 0;
    for (const pid of live) {
      for (const child of children.get(pid) ?? []) {
        if (live.has(child.pid)) throw new Error('Inconsistent process tree');
        live.add(child.pid);
        pages += child.pages;
      }
    }
    if (live.size === 1 || !Number.isSafeInteger(pages) || pages <= 0) {
      throw new Error('No measurable live descendants');
    }
    return {processes: live.size - 1, pages};
  } catch (error) {
    return {processes: null, pages: null, unavailable: error.code ?? error.message};
  }
}

const backend = process.argv[2];
const html = readFileSync(0, 'utf8');
const start = performance.now();
const sample = await withBrowser({backend}, async browser => {
  const opening = performance.now();
  const page = await browser.open(html);
  const frames = [await page.screenshot()];
  const first = performance.now();
  const warm_ms = [];
  for (let i = 0; i < 2; i++) {
    const before = performance.now();
    const png = await page.screenshot();
    warm_ms.push(performance.now() - before);
    frames.push(png);
  }
  const rss = descendants();
  await page.close();
  return {
    backend: browser.backend, version: browser.version, revision: browser.revision,
    setup_ms: opening - start, open_to_png_ms: first - opening, total_to_png_ms: first - start,
    warm_ms, rss, frames,
  };
});
const frames = sample.frames.map(png => png.toString('base64'));
console.log(JSON.stringify({...sample, frames, node: process.version, cpu: cpus()[0]?.model}));
