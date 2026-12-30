// CDP framing only. The launcher chooses a browser and its permissions.
export function connect(browser) {
  // CDP pipe uses NUL-terminated UTF-8 JSON on descriptors 3 and 4.
  const [, , , input, output] = browser.stdio;
  const pending = new Map();
  let serial = 0;
  let buffer = '';
  let failure;
  function fail(error) {
    failure = error;
    for (const {reject} of pending.values()) reject(error);
    pending.clear();
  }
  browser.on('error', fail);
  input.on('error', fail);
  output.on('error', fail);
  output.on('end', () => fail(new Error('Chromium closed CDP pipe')));
  output.setEncoding('utf8');
  output.on('data', chunk => {
    buffer += chunk;
    let end;
    while ((end = buffer.indexOf('\0')) !== -1) {
      let reply;
      try {
        reply = JSON.parse(buffer.slice(0, end));
      } catch (error) {
        return fail(error);
      }
      const {id, result, error} = reply;
      buffer = buffer.slice(end + 1);
      const request = pending.get(id);
      if (request) {
        pending.delete(id);
        if (error) request.reject(new Error(request.method + ': ' + error.message));
        else request.resolve(result);
      }
    }
  });
  return (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    if (failure) return reject(failure);
    const id = ++serial;
    pending.set(id, {method, resolve, reject});
    input.write(JSON.stringify({id, method, params, sessionId}) + '\0');
  });
}
