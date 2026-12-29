import {writeFile} from 'node:fs/promises';
import {parseArgs} from 'node:util';
import {withChromium} from './session.mjs';

const {values: {screenshot}} = parseArgs({
  options: {screenshot: {type: 'string'}},
});
const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const html = new TextDecoder('utf-8', {fatal: true}).decode(Buffer.concat(chunks));

async function capture({version, revision, createPage}) {
  const {page} = await createPage(html);
  const {result, exceptionDetails} = await page('Runtime.evaluate', {
    expression: `(() => {
      const comments = [];
      const instructions = [];
      const elements = [];
      const walker = document.createTreeWalker(document,
        NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_COMMENT | NodeFilter.SHOW_PROCESSING_INSTRUCTION);
      while (walker.nextNode()) {
        const node = walker.currentNode;
        if (node.nodeType === Node.ELEMENT_NODE) {
          elements.push({
            name: node.localName,
            attributes: Array.from(node.attributes, attr => [attr.name, attr.value]),
          });
        } else if (node.nodeType === Node.COMMENT_NODE) {
          comments.push(node.data);
        } else {
          instructions.push({target: node.target, data: node.data});
        }
      }
      const type = document.doctype;
      const doctype = type && {name: type.name, publicId: type.publicId, systemId: type.systemId};
      return {title: document.title, bodyText: document.body?.textContent ?? null,
              comments, instructions, doctype, elements};
    })()`,
    returnByValue: true,
  });
  if (exceptionDetails) throw new Error(exceptionDetails.text);
  const {nodes} = await page('Accessibility.getFullAXTree');
  const accessibility = nodes.filter(node => !node.ignored).map(node => ({
    role: node.role?.value,
    name: node.name?.value,
  }));
  if (screenshot) {
    const {data} = await page('Page.captureScreenshot', {format: 'png'});
    await writeFile(screenshot, Buffer.from(data, 'base64'));
  }
  return {backend: 'chromium', version, revision, ...result.value, accessibility};
}

console.log(JSON.stringify(await withChromium(capture)));
