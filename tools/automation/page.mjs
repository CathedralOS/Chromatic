// A page slot outlives one static document. Each replacement uses the
// selected backend's usual isolated open path. Never pass old bindings to
// the new document or resolve a queued operation before its predecessor.
export async function openPage(create, assertActive, html, loader, navigation = null, live = false, linked) {
  let current = await create(html, linked);
  let queue = Promise.resolve();
  const entries = live ? [navigation.requestURL] : [];
  let cursor = entries.length - 1;

  function enqueue(task) {
    const result = queue.then(() => {
      assertActive();
      if (!current) throw new Error('Closed document');
      return task(current);
    });
    queue = result.catch(() => {});
    return result;
  }

  // Keep the previous document and metadata until load and creation
  // both succeed. A teardown failure invalidates both bindings.
  async function replace(previous, source, info, sheets) {
    const replacement = await create(source, sheets);
    current = null;
    try {
      await previous.close();
      assertActive();
      navigation = info;
      current = replacement;
    } catch (error) {
      await replacement.close().catch(() => {});
      throw error;
    }
  }

  async function navigate(previous, name, destination) {
    const next = await loader(name, destination);
    await replace(previous, next.html, next.navigation, next.linked);
    if (live) {
      entries.length = cursor + 1;
      entries.push(navigation.requestURL);
      if (entries.length > 64) entries.shift();
      cursor = entries.length - 1;
    }
    return navigation;
  }

  // History holds URLs only. The worker rechecks each entry under the
  // active grant. Explicit reload also requests cache validation.
  async function travel(previous, delta) {
    const entryIndex = cursor + delta;
    if (entryIndex < 0 || entryIndex >= entries.length) throw new Error('No history entry');
    const next = await loader(entries[entryIndex], undefined, delta === 0);
    await replace(previous, next.html, next.navigation, next.linked);
    entries[entryIndex] = navigation.requestURL;
    cursor = entryIndex;
    return navigation;
  }

  return {
    title: () => enqueue(doc => doc.title()),
    ...(!loader && !live && {
      setFragment: text => enqueue(doc => {
        if (typeof text !== 'string' || !text.isWellFormed()) {
          throw new TypeError('Expected well-formed fragment text');
        }
        if (Buffer.byteLength(text) > 1024) throw new RangeError('Fragment exceeds 1024 bytes');
        return doc.setFragment(text);
      }),
    }),
    getElementsByClassName: names => enqueue(doc => doc.getElementsByClassName(names)),
    getElementsByTagName: name => enqueue(doc => doc.getElementsByTagName(name)),
    getElementsByTagNameNS: (namespace, local) => enqueue(doc => doc.getElementsByTagNameNS(namespace, local)),
    getElementById: key => enqueue(doc => {
      if (typeof key !== 'string' || !key.isWellFormed()) throw new TypeError('Expected a well-formed ID');
      if (Buffer.byteLength(key) > 1024) throw new RangeError('ID exceeds 1024 bytes');
      return doc.getElementById(key);
    }),
    query: selector => enqueue(doc => doc.query(selector)),
    queryAll: selector => enqueue(doc => doc.queryAll(selector)),
    queryWithin: (handle, selector) => enqueue(doc => doc.queryWithin(handle, selector)),
    queryAllWithin: (handle, selector) => enqueue(doc => doc.queryAllWithin(handle, selector)),
    matches: (handle, selector) => enqueue(doc => doc.matches(handle, selector)),
    closest: (handle, selector) => enqueue(doc => doc.closest(handle, selector)),
    textContent: handle => enqueue(doc => doc.textContent(handle)),
    getAttribute: (handle, name) => enqueue(doc => doc.getAttribute(handle, name)),
    getAttributeNS: (handle, namespace, local) => enqueue(doc => doc.getAttributeNS(handle, namespace, local)),
    links: () => enqueue(doc => doc.links(navigation?.requestURL ?? '')),
    snapshot: () => enqueue(doc => doc.snapshot()),
    selection: handle => enqueue(doc => doc.selection(handle)),
    selectText(handle, range) {
      if (range === undefined) return enqueue(doc => doc.selectText(handle));
      const start = range?.start;
      const end = range?.end;
      return enqueue(doc => {
        if (!Number.isInteger(start) || !Number.isInteger(end) || start < 0 || start > end || end > 4096) {
          throw new RangeError('Expected an ordered selection range within 4096 UTF-16 units');
        }
        return doc.selectText(handle, {start, end});
      });
    },
    focus: handle => enqueue(doc => doc.focus(handle)),
    blur: handle => enqueue(doc => doc.blur(handle)),
    click: handle => enqueue(doc => doc.click(handle)),
    setChecked: (handle, checked) => enqueue(doc => {
      if (typeof checked !== 'boolean') throw new TypeError('Expected a boolean checked state');
      return doc.setChecked(handle, checked);
    }),
    press: (handle, code) => enqueue(doc => doc.press(handle, code)),
    fill: (handle, text) => enqueue(doc => {
      if (typeof text !== 'string' || !text.isWellFormed()) throw new TypeError('Expected well-formed text');
      if (/[\0\r\n]/u.test(text)) throw new TypeError('Expected single-line text without NUL');
      if (Buffer.byteLength(text) > 4096) throw new RangeError('Text exceeds 4096 bytes');
      return doc.fill(handle, text);
    }),
    insertText: (handle, text) => enqueue(doc => doc.insertText(handle, text)),
    screenshot: () => enqueue(doc => doc.screenshot()),
    replaceContent: html => enqueue(async previous => {
      await replace(previous, html, null);
      entries.length = 0;
      cursor = -1;
    }),
    ...(live && {
      history: () => enqueue(() => Object.freeze({index: cursor, urls: Object.freeze([...entries])})),
      back: () => enqueue(previous => travel(previous, -1)),
      forward: () => enqueue(previous => travel(previous, 1)),
      reload: () => enqueue(previous => travel(previous, 0)),
      navigation: () => enqueue(() => navigation),
      navigateURL: url => enqueue(previous => navigate(previous, url)),
      follow: handle => enqueue(previous => {
        if (!navigation) throw new Error('Expected an origin document');
        return navigate(previous, previous.linkDestination(handle));
      }),
    }),
    ...(loader && !live && {
      navigation: () => enqueue(() => navigation),
      navigateFixture: name => enqueue(previous => navigate(previous, name)),
      followFixture: (handle, name) => enqueue(previous => {
        if (!navigation) throw new Error('Expected a verified fixture document');
        return navigate(previous, name, previous.linkDestination(handle));
      }),
    }),
    close: () => enqueue(doc => {
      current = null;
      navigation = null;
      entries.length = 0;
      return doc.close();
    }),
  };
}
