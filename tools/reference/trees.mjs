// Fixed DOM serialization for trusted WPT fixtures in isolated offline contexts.
// HTML crosses CDP as a data value, never as part of JavaScript source.
import {withChromium} from './session.mjs';

function dumpTree(fragment, context) {
  let root = this;
  if (fragment !== undefined) {
    const [prefix, local] = context.split(' ');
    if (local) {
      const namespace = prefix === 'svg' ? 'http://www.w3.org/2000/svg' : 'http://www.w3.org/1998/Math/MathML';
      root = this.createElementNS(namespace, local);
    } else {
      root = this.createElement(context);
    }
    root.innerHTML = fragment;
    if (context === 'template') root = root.content;
  }
  const lines = [];
  const spaces = new Map([
    [null, ''],
    ['http://www.w3.org/1999/xhtml', ''],
    ['http://www.w3.org/2000/svg', 'svg '],
    ['http://www.w3.org/1998/Math/MathML', 'math '],
    ['http://www.w3.org/1999/xlink', 'xlink '],
    ['http://www.w3.org/XML/1998/namespace', 'xml '],
    ['http://www.w3.org/2000/xmlns/', 'xmlns '],
  ]);
  function name(node) {
    if (!spaces.has(node.namespaceURI)) throw new Error('Unknown namespace');
    return spaces.get(node.namespaceURI) + node.localName;
  }
  function children(parent, indent) {
    for (const node of parent.childNodes) {
      switch (node.nodeType) {
        case Node.ELEMENT_NODE: {
          lines.push(indent + '<' + name(node) + '>');
          const attributes = Array.from(node.attributes, attr => [name(attr), attr.value]);
          attributes.sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0);
          for (const [key, value] of attributes) lines.push(indent + '  ' + key + '="' + value + '"');
          if (node instanceof HTMLTemplateElement) {
            lines.push(indent + '  content');
            children(node.content, indent + '    ');
          } else {
            children(node, indent + '  ');
          }
          break;
        }
        case Node.TEXT_NODE:
          lines.push(indent + '"' + node.data + '"');
          break;
        case Node.COMMENT_NODE:
          lines.push(indent + '<!-- ' + node.data + ' -->');
          break;
        case Node.DOCUMENT_TYPE_NODE: {
          const ids = node.publicId || node.systemId ? ' "' + node.publicId + '" "' + node.systemId + '"' : '';
          lines.push(indent + '<!DOCTYPE ' + node.name + ids + '>');
          break;
        }
        case Node.PROCESSING_INSTRUCTION_NODE:
          lines.push(indent + '<?' + node.target + ' ' + node.data + '?>');
          break;
        default:
          throw new Error('Unsupported node type');
      }
    }
  }
  children(root, '| ');
  return lines.join('\n');
}

const contexts = new Set([
  'body', 'html', 'frameset', 'select', 'template', 'div', 'textarea', 'title', 'style', 'xmp', 'script', 'plaintext',
  'table', 'caption', 'colgroup', 'thead', 'tbody', 'tfoot', 'tr', 'td', 'th',
  'svg svg', 'svg path', 'svg desc', 'svg title', 'svg foreignObject',
  'math math', 'math mfenced', 'math malignmark', 'math annotation-xml',
  'math mi', 'math mn', 'math mo', 'math ms', 'math mtext',
]);

function validInput(input) {
  if (typeof input === 'string') return true;
  return input !== null && typeof input === 'object' && !Array.isArray(input)
    && Object.keys(input).length === 2 && contexts.has(input.context) && typeof input.html === 'string';
}

async function capture(createPage, input) {
  const fragment = typeof input !== 'string';
  // Fragment parsing inherits the document mode of the context element.
  const {page, close} = await createPage(fragment ? '<!doctype html>' : input);
  try {
    const doc = await page('Runtime.evaluate', {expression: 'document'});
    if (doc.exceptionDetails || !doc.result.objectId) throw new Error('Missing document');
    const {result, exceptionDetails} = await page('Runtime.callFunctionOn', {
      objectId: doc.result.objectId,
      functionDeclaration: dumpTree.toString(),
      arguments: fragment ? [{value: input.html}, {value: input.context}] : [],
      returnByValue: true,
    });
    if (exceptionDetails || typeof result.value !== 'string') throw new Error('Tree capture failed');
    return result.value;
  } finally {
    await close();
  }
}

const inputs = JSON.parse(await new Response(process.stdin).text());
if (!Array.isArray(inputs) || !inputs.length || !inputs.every(validInput)) {
  throw new Error('Expected a nonempty array of HTML strings or supported fragment records');
}
const output = await withChromium(async ({version, revision, createPage}) => {
  const trees = [];
  for (let start = 0; start < inputs.length; start += 3) {
    const batch = inputs.slice(start, start + 3);
    trees.push(...await Promise.all(batch.map(input => capture(createPage, input))));
  }
  return {backend: 'chromium', version, revision, trees};
}, {timeoutMs: 60000});
console.log(JSON.stringify(output));
