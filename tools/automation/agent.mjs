// Bounded automation of trusted, offline fixtures. The callback never gets
// a debugger connection or an interface for executing page-provided code.
import {chromiumControls} from './controls/chromium.mjs';
import {chromiumQueries} from './queries.mjs';
import {accessibilityLinks, linkSnapshots} from './links.mjs';
import {openPage} from './page.mjs';
import {isDeepStrictEqual} from 'node:util';
import {checkDocument, installChromiumFace, loadTextProfile} from './text.mjs';
import {withNative, withUnicodeInput} from './native.mjs';
import {withChromium} from '../reference/session.mjs';

export async function withBrowser({backend, textProfile, inputProfile}, run) {
  if (inputProfile !== undefined) {
    if (inputProfile !== 'unicode' || backend !== 'native' || textProfile !== undefined) {
      throw new TypeError('Expected native Unicode input without a text profile');
    }
    return withUnicodeInput(run);
  }
  const profile = textProfile === undefined ? undefined : await loadTextProfile(textProfile);
  if (backend === 'native') return withNative(run, undefined, profile);
  if (backend !== 'chromium') throw new Error('Select native or chromium explicitly');
  return withChromium(async ({version, revision, createPage}) => {
    let active = true;
    const assertActive = () => {
      if (!active) throw new Error('Browser session ended');
    };
    async function create(html) {
      assertActive();
      if (typeof html !== 'string') throw new TypeError('Expected a static HTML string');
      if (profile) checkDocument(html);
      const session = await createPage(html);
      try {
        if (profile) await installChromiumFace(session, profile);
        return documentSession(session);
      } catch (error) {
        await session.close();
        throw error;
      }
    }
    try {
      return await run({
        ...(profile && {textProfile: profile.name, fontSha256: profile.digest}),
        backend, version, revision, open: html => openPage(create, assertActive, html),
      });
    } finally {
      active = false;
    }
  }, {timeoutMs: 60000});
}

function documentSession({page, close}) {
  const queries = chromiumQueries(page);
  const links = linkSnapshots('chromium');
  let enabled = false;
  async function tree() {
    if (!enabled) {
      await page('Accessibility.enable');
      enabled = true;
    }
    const {nodes} = await page('Accessibility.getFullAXTree');
    return nodes;
  }

  const controls = chromiumControls(page, tree);

  return {
    title: queries.title,
    async setFragment(text) {
      // Keep the sealed URL independent of the page's base and links.
      // DOM.getDocument would invalidate the frontend IDs in query handles.
      const frame = async () => (await page('Page.getFrameTree')).frameTree.frame;
      const before = await frame();
      const result = await page('Page.navigate', {url: 'about:blank#' + encodeURIComponent(text)});
      const after = await frame();
      if (result.errorText || result.loaderId || before.id !== after.id ||
          !before.loaderId || before.loaderId !== after.loaderId) {
        await close();
        throw new Error('Fragment did not preserve the offline document');
      }
    },
    getElementsByClassName: queries.getElementsByClassName,
    getElementsByTagName: queries.getElementsByTagName,
    getElementsByTagNameNS: queries.getElementsByTagNameNS,
    getElementById: queries.getElementById,
    query: queries.query,
    queryAll: queries.queryAll,
    queryWithin: queries.queryWithin,
    queryAllWithin: queries.queryAllWithin,
    matches: queries.matches,
    closest: queries.closest,
    textContent: queries.textContent,
    getAttribute: queries.getAttribute,
    getAttributeNS: queries.getAttributeNS,
    links: async () => links.project(accessibilityLinks(await tree())),
    ...controls.actions,
    async screenshot() {
      const {data} = await page('Page.captureScreenshot', {format: 'png'});
      return Buffer.from(data, 'base64');
    },
    async close() {
      controls.clear();
      links.clear();
      queries.clear();
      await close();
    },
  };
}

export function delta(before, after) {
  if (!before.scope || before.scope !== after.scope || before.backend !== after.backend) {
    throw new Error('Snapshots must share a document scope');
  }
  const old = new Map(before.nodes.map(node => [node.handle, node]));
  const added = [];
  const changed = [];
  const order = [];
  for (const node of after.nodes) {
    order.push(node.handle);
    if (!old.has(node.handle)) added.push(node);
    else if (!isDeepStrictEqual(node, old.get(node.handle))) changed.push(node);
    old.delete(node.handle);
  }
  return {added, changed, removed: [...old.keys()], order};
}
