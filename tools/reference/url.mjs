// Only construct URL objects. Never navigate, fetch or interpolate fixture
// strings into executable source. CDP transfers the inputs as one value.
import {withChromium} from './session.mjs';

function parseBatch(inputs, node) {
  return inputs.map(([input, base]) => {
    let url;
    try {
      url = base === null ? new URL(input) : new URL(input, base);
    } catch (error) {
      if (!(error instanceof TypeError) || (node && error.code !== 'ERR_INVALID_URL')) throw error;
      return {failure: true};
    }
    return {
      href: url.href, origin: url.origin, protocol: url.protocol,
      username: url.username, password: url.password, host: url.host,
      hostname: url.hostname, port: url.port, pathname: url.pathname,
      search: url.search, hash: url.hash, searchParams: url.searchParams.toString(),
    };
  });
}

const inputs = JSON.parse(await new Response(process.stdin).text());
if (!Array.isArray(inputs) || inputs.length === 0 ||
    !inputs.every(pair => Array.isArray(pair) && pair.length === 2 &&
      typeof pair[0] === 'string' && (pair[1] === null || typeof pair[1] === 'string'))) {
  throw new Error('Expected [input, base] pairs');
}
const backend = process.argv[2];
if (backend === 'node') {
  const {node, ada, icu, unicode} = process.versions;
  console.log(JSON.stringify({backend, node, ada, icu, unicode, rows: parseBatch(inputs, true)}));
} else if (backend === 'chromium') {
  const data = await withChromium(async ({createPage, version, revision}) => {
    const {page, close} = await createPage('<!doctype html>');
    try {
      const doc = await page('Runtime.evaluate', {expression: 'document'});
      if (doc.exceptionDetails || !doc.result.objectId) throw new Error('Missing document');
      const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
        objectId: doc.result.objectId, functionDeclaration: parseBatch.toString(),
        arguments: [{value: inputs}, {value: false}], returnByValue: true,
      });
      if (exceptionDetails || !Array.isArray(result.value)) throw new Error('URL capture failed');
      return {backend, version, revision, rows: result.value};
    } finally {
      await close();
    }
  });
  console.log(JSON.stringify(data));
} else {
  throw new Error('Select node or chromium');
}
