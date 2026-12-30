// A page slot outlives one static document. Each replacement uses the
// selected backend's usual isolated open path. Never pass old bindings to
// the new document or resolve a queued operation before its predecessor.
export async function openPage(create, assertActive, html, loader, navigation = null, live = false) {
  let current = await create(html);
  let queue = Promise.resolve();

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
  async function replace(previous, source, info) {
    const replacement = await create(source);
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
    await replace(previous, next.html, next.navigation);
    return navigation;
  }

  return {
    links: () => enqueue(doc => doc.links(navigation?.requestURL ?? '')),
    snapshot: () => enqueue(doc => doc.snapshot()),
    click: handle => enqueue(doc => doc.click(handle)),
    press: (handle, code) => enqueue(doc => doc.press(handle, code)),
    insertText: (handle, text) => enqueue(doc => doc.insertText(handle, text)),
    screenshot: () => enqueue(doc => doc.screenshot()),
    replaceContent: html => enqueue(previous => replace(previous, html, null)),
    ...(live && {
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
      return doc.close();
    }),
  };
}
