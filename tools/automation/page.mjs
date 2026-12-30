// A page slot outlives one static document. Each replacement uses the
// selected backend's usual isolated open path. Never pass old bindings to
// the new document or resolve a queued operation before its predecessor.
export async function openPage(create, assertActive, html) {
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

  return {
    snapshot: () => enqueue(doc => doc.snapshot()),
    click: handle => enqueue(doc => doc.click(handle)),
    press: (handle, code) => enqueue(doc => doc.press(handle, code)),
    insertText: (handle, text) => enqueue(doc => doc.insertText(handle, text)),
    screenshot: () => enqueue(doc => doc.screenshot()),
    replaceContent: html => enqueue(async previous => {
      // Creation failure leaves the old document untouched. Once teardown
      // begins, a close failure invalidates the slot and both documents.
      const replacement = await create(html);
      current = null;
      try {
        await previous.close();
        assertActive();
        current = replacement;
      } catch (error) {
        await replacement.close().catch(() => {});
        throw error;
      }
    }),
    close: () => enqueue(doc => {
      current = null;
      return doc.close();
    }),
  };
}
