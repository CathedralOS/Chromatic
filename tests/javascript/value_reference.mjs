// Only expressions from these fixed lists reach Runtime.evaluate.
// No command-line input, external scripts, Test262 sources or page data.
import {withChromium} from '../../tools/reference/session.mjs';

const atoms = [
  'null', 'true', 'false', '(void 0)', '0', '(-0)', '1', '(-2)', '3',
  '(1 / 3)', '(1 / 0)', '(-1 / 0)', '(0 / 0)', '9_007_199_254_740_991',
];
const operators = [
  '+', '-', '*', '/', '%', '==', '===', '!=', '!==', '<', '<=', '>', '>=', '&&', '||', '??',
  '&', '|', '^', '<<', '>>', '>>>',
];
const rows = [];
for (const left of atoms) {
  rows.push(['atom', left]);
  for (const prefix of ['+', '-', '!', '~', 'void']) rows.push(['prefix', prefix + ' ' + left]);
  for (const op of operators) {
    for (const right of atoms) rows.push(['binary', [left, op, right].join(' ')]);
  }
}
for (const a of operators) {
  for (const b of operators) {
    // The grammar excludes unparenthesized mixing of ?? with && or ||.
    const mixed = [a, b].includes('??') && [a, b].some(op => op === '||' || op === '&&');
    if (!mixed) rows.push(['chain', ['3', a, '2', b, '1'].join(' ')]);
    rows.push(['group', '(3 ' + a + ' 2) ' + b + ' 1']);
    rows.push(['group', '3 ' + a + ' (2 ' + b + ' 1)']);
  }
}

// Use BigInt only to generate the Number spellings. Cover both tie
// directions, carries, a distant sticky bit and the overflow midpoint.
const magnitudes = new Set([0n, 1n, 7n, 8n, 15n, 16n, (1n << 53n) - 1n]);
for (const power of [53n, 54n, 63n, 64n, 127n, 511n, 1023n]) {
  const base = 1n << power;
  const half = 1n << (power - 53n);
  for (const delta of [0n, half - 1n, half, half + 1n, 3n * half, 3n * half + 1n, base - 1n]) {
    magnitudes.add(base + delta);
  }
}
const overflow = 1n << 1024n;
for (const delta of [0n, 1n, (1n << 970n) - 1n, 1n << 970n, (1n << 970n) + 1n, 1n << 971n]) {
  magnitudes.add(overflow - delta);
}
for (const [prefix, base] of [['0b', 2], ['0o', 8], ['0x', 16]]) {
  for (const magnitude of magnitudes) rows.push(['radix', prefix + magnitude.toString(base)]);
}
for (const source of ['0B10_01', '0O7_7', '0Xf_F', '-0x00', '0b00001', '0o000012']) {
  rows.push(['radix', source]);
}

// Exact binary64 coefficients and exact powers of ten. Vary the
// exponent sign and test the final rounding at each supported scale.
for (const coefficient of ['1', '1234567', '9007199254740991', '9007199254740992']) {
  for (let scale = -22; scale <= 22; ++scale) {
    rows.push(['decimal', coefficient + 'e' + scale]);
  }
}
for (const source of [
  '.1', '1.', '-.0', '.125e+1', '12.e-1', '1_2.3_4E+0_2', '0.1 + 0.2',
  '0.1 + 0.2 === 0.3', '0.00000000000000000000001e23', '-0.00e+99999',
  '0.05e-20', '.000_000_000_000_000_000_000_1', '1.000000000000001',
  '1.5 / .25', '0.3 - 0.2 - 0.1', '1.23e-20', '10e+22', '.1E+23',
]) rows.push(['decimal', source]);

// Decimal halfway cases are exact rational numbers. Construct their
// integer numerators without using Number conversion as an oracle.
const wide = new Set([
  '1e23', '1e-23', '1.23e-21', '9007199254740993', '18446744073709551615',
  '123456789012345678901234567890.125', '0.000123_456_789_012_345_678e+27',
  '1.7976931348623157e308', '1.7976931348623159e308', '1e309', '-1e309',
  '1e-323', '5e-324', '2e-324', '-1e-324', '1e-325', '2.2250738585072014e-308',
  '1e99999999999999999999999', '-9e-99999999999999999999999',
  '0.' + '0'.repeat(1100) + '25e1102', '1' + '0'.repeat(1200) + 'e-1200',
]);
for (const coefficient of [1n, 3n, (1n << 53n) - 1n]) {
  const half = coefficient * 5n ** 1075n;
  for (const change of [-1n, 0n, 1n]) wide.add((half + change).toString() + 'e-1075');
}
for (const delta of [-1n, 0n, 1n]) wide.add((overflow - (1n << 970n) + delta).toString());
for (const n of [53n, 63n, 120n, 256n, 512n, 1023n]) {
  const half = (1n << n) + (1n << (n - 53n));
  for (const delta of [-1n, 0n, 1n]) wide.add((half + delta).toString());
}
const halfway = '1.00000000000000011102230246251565404236316680908203125';
wide.add(halfway);
wide.add(halfway + '0'.repeat(1200) + '1');
for (const source of wide) rows.push(['wide', source]);

// Truncation, sign changes, discarded high words and masked counts.
for (const operand of [
  '-0.9999', '1.9', '-1.9', '2147483647', '2147483648', '4294967295',
  '4294967296', '-4294967295.75', '0x10000000000000801',
  '0xfffffffffffff80000000', '0x1000000000000000000000',
]) {
  rows.push(['word', '~(' + operand + ')']);
  for (const op of ['<<', '>>', '>>>']) {
    for (const count of [-33, -1.5, 0, 1, 30, 31, 32, 33, 4294967297]) {
      rows.push(['word', '(' + operand + ') ' + op + ' ' + count]);
    }
  }
}

// Cross signs and exponent gaps, including scaled divisors near
// overflow and tiny residues at the normal/subnormal boundary.
for (const left of [
  '1.7976931348623157e308', '9.99e307', '9007199254740993', '7.75',
  '1.0', '0.3', '2.2250738585072014e-308', '1e-323', '5e-324',
]) {
  for (const right of [
    '1e308', '9007199254740991', '3.25', '0.1', '1e-100',
    '2.225073858507201e-308', '1.5e-323', '5e-324',
  ]) {
    rows.push(['remainder', left + ' % ' + right]);
    rows.push(['remainder', '-' + left + ' % -' + right]);
  }
}

// Preserve UTF-16 code units in the result, including NUL and lone
// surrogates. No browser-provided value reaches the source generator.
const strings = [
  "''", "'0'", "'A'", "'AB'", "'a'", "'\\0'", "'\\x41'", "'\\u0041'",
  "'\\ud800'", "'\\udfff'", "'\\u{1f600}'", "'\\ud83d\\ude00'", "'\\ue000'",
];
for (const left of strings) {
  rows.push(['string', left], ['string', '!' + left], ['string', 'void ' + left]);
  for (const right of strings) {
    rows.push(['concat', left + ' + ' + right]);
    for (const op of ['==', '===', '!=', '!==', '<', '<=', '>', '>=', '&&', '||', '??']) {
      rows.push(['string', [left, op, right].join(' ')]);
    }
  }
  for (const other of ['null', '(void 0)', 'false', '0']) {
    for (const op of ['===', '!==', '&&', '||', '??']) {
      rows.push(['string', [left, op, other].join(' ')], ['string', [other, op, left].join(' ')]);
    }
  }
}

for (const branch of [
  "'discarded' && 'b'", "void 'discarded' ?? 'b'", "('a' > 'z') || 'b'",
  "'b' || 'skip'", "'b' ?? 'skip'", "'b' + ('discarded' && 'c')",
  "('a' === 'a') && ('x' || 'skip')", "!'a' || ('x' && 'b')",
]) {
  rows.push(['concat', "'a' + (" + branch + ") + 'z'"]);
  rows.push(['concat', "'a' + ((" + branch + ") + 'z')"]);
}

// Cross every falsy primitive in this subset with truthy controls.
// Put the nested operator in each arm and in the test position.
const conditions = [
  'null', 'void 0', 'false', '0', '-0', '0 / 0', "''",
  'true', '1', '-1', '1 / 0', '5e-324', "'0'", "'\\0'",
];
for (const a of conditions) {
  rows.push(['conditional', a + " ? -0 : '\\ud800'"]);
  rows.push(['conditional', "'a' + (" + a + " ? 'b' : 'c') + 'd'"]);
  for (const b of conditions) {
    rows.push(['conditional', a + ' ? ' + b + ' ? 1 : 2 : 3']);
    rows.push(['conditional', a + ' ? 1 : ' + b + ' ? 2 : 3']);
    rows.push(['conditional', '(' + a + ' ? ' + b + ' : true) ? 1 : 2']);
  }
}

// Apply typeof only to closed operands. An unbound name needs a
// separate environment and reference-resolution test.
for (const operand of [...atoms, ...strings]) {
  const name = 'typeof ' + operand;
  rows.push(['typeof', name], ['typeof', 'typeof ' + name]);
  rows.push(['typeof', "'[' + " + name + " + ']'"]);
  rows.push(['typeof', 'typeof (' + operand + ' ? null : void 0)']);
}

// StringNumericLiteral accepts signed decimal, Infinity and unsigned
// radix prefixes. It does not use the source scanner's legacy octal.
for (const text of [
  '', ' ', '0', '-0', '+1', '010', '0008', '00e+9', '000.005', '.5',
  '-1.e2', '5e-324', '-1e-325', '1e309', '9007199254740993',
  'Infinity', '-Infinity', '+Infinity', 'infinity', 'NaN',
  '0x10', '0o11', '0B101', '0x20000000000003', '0b', '0X',
  '+0x10', '-0b1', '00o1', '1n', '1_2', '0xf_f', '1e+', '+', '.',
  '--0', '+ 1', '0 1', '2.3.4', '2\\x00', '\\ud800', '\\uFF11',
]) {
  const source = "'" + text + "'";
  for (const prefix of ['+', '-', '~']) rows.push(['numericString', prefix + source]);
  for (const [left, op, right] of [
    [source, '==', '0'], ['true', '!=', source], [source, '<', '3'],
    ['0', '>=', source], [source, '-', "'2'"], ['1', '*', source],
    [source, '/', '2'], [source, '%', '3'], [source, '>>>', '1'],
  ]) rows.push(['numericString', [left, op, right].join(' ')]);
}

for (const point of [
  9, 10, 11, 12, 13, 32, 0xa0, 0x1680, 0x2000, 0x2001, 0x2002, 0x2003,
  0x2004, 0x2005, 0x2006, 0x2007, 0x2008, 0x2009, 0x200a, 0x2028,
  0x2029, 0x202f, 0x205f, 0x3000, 0xfeff, 0x85, 0x180e, 0x200b,
]) {
  const unit = '\\u' + point.toString(16).padStart(4, '0');
  rows.push(['numericSpace', "+'" + unit + "42" + unit + "'"]);
  rows.push(['numericSpace', "+'4" + unit + "2'"]);
}

for (const scalar of ['null', '(void 0)', 'true', 'false']) {
  for (const text of strings) {
    rows.push(['mixed', scalar + ' + ' + text], ['mixed', text + ' + ' + scalar]);
  }
  for (const part of ["'abcdefghij'", "typeof 1", "('discard' && 'b')", "('' + !1 + !1)"]) {
    rows.push(['mixed', "'a' + (" + scalar + " + " + part + ")"]);
    rows.push(['mixed', "(" + part + " + " + scalar + ") + 'z'"]);
  }
}

// The result is a string, so compare every digit and the notation.
// Include both carry directions around powers of ten and the two
// fixed/scientific thresholds, plus asymmetric rounding intervals.
for (const number of [
  '0', '-0', '1', '-1', '0 / 0', '1 / 0', '-1 / 0', '1 / 3', '0.1 + 0.2',
  '1e-7', '9.999999999999997e-7', '1e-6', '1.0000000000000002e-6',
  '-1.2345678901234567e-6', '1e-5', '-0.125', '0.1', '0.5', '0.9999999999999999',
  '1.0000000000000002', '123.456', '1e15', '1e16', '1e17', '1e18', '1e19',
  '1e20', '999999999999999900000', '1e21', '1.0000000000000001e21',
  '1e22', '1e23', '1e24', '9007199254740991', '9007199254740992',
  '9007199254740994', '1000000000000000128', '-0xffffffffffffffff',
  '0x200000000000000', '0x8000000000000000', '5e-324', '-1e-323',
  '1.5e-323', '2.225073858507201e-308', '2.2250738585072014e-308',
  '2.225073858507202e-308', '1e-100', '1e100', '1e308', '-1.7976931348623157e308',
  '1e309', '-1e-325',
]) {
  rows.push(['numberText', "'' + (" + number + ")"]);
  rows.push(['numberText', "(" + number + ") + 'abcdefghij'"]);
}

// Comma binds below the conditional and logical operators. An inner
// group can discard a string while its surrounding addition stays live.
for (const value of [...atoms, ...strings]) {
  rows.push(['comma', "1 ? 'selected' : 0, " + value]);
  rows.push(['comma', "0, " + value + " ? 'yes' : 'no'"]);
  rows.push(['comma', "'left' + ('discard', " + value + ") + 'right'"]);
  rows.push(['comma', "null ?? 1, " + value + " || 0"]);
  rows.push(['comma', "false ? 0 : (1, 2, " + value + ")"]);
  rows.push(['comma', "typeof (" + value + ", 'text')"]);
}

// The probe selects a fresh scope with only these global values.
// Exercise each UTF-16 position with both IdentifierName escape forms.
for (const name of ['undefined', 'NaN', 'Infinity']) {
  const names = [name];
  for (let i = 0; i < name.length; i++) {
    const hex = name.charCodeAt(i).toString(16);
    for (const escape of ['\\u00' + hex, '\\u{00000000' + hex + '}']) {
      names.push(name.slice(0, i) + escape + name.slice(i + 1));
    }
  }
  for (const spelling of names) {
    rows.push(['global', spelling], ['global', 'typeof ' + spelling]);
    rows.push(['global', spelling + ' === ' + name], ['global', spelling + ' ?? 7']);
    rows.push(['global', "'' + " + spelling], ['global', '1 / ' + spelling]);
  }
}

function encode(value) {
  if (value === undefined) return 'undefined';
  if (value === null || typeof value === 'boolean') return String(value);
  if (typeof value === 'string') {
    let hex = 's:';
    for (let i = 0; i < value.length; ++i) hex += value.charCodeAt(i).toString(16).padStart(4, '0');
    return hex;
  }
  if (typeof value !== 'number') throw new TypeError('Unexpected expression type');
  if (Number.isNaN(value)) return 'NaN';
  const bits = new DataView(new ArrayBuffer(8));
  bits.setFloat64(0, value);
  return bits.getBigUint64(0).toString(16).padStart(16, '0');
}

// Generate once, independently of either browser's results. Both
// reference engines run the same reviewed, closed expression list.
const batches = [];
for (let i = 0; i < rows.length; i += 128) {
  const elements = rows.slice(i, i + 128).map(([, source]) => '(' + source + ')');
  batches.push('() => [' + elements.join(',') + '].map(' + encode.toString() + ')');
}

async function capture({version, revision, createPage}) {
  const {page, close} = await createPage('');
  const outcomes = [];
  try {
    for (const batch of batches) {
      const {result, exceptionDetails} = await page('Runtime.evaluate', {
        expression: '(' + batch + ')()', returnByValue: true,
      });
      if (exceptionDetails || !Array.isArray(result.value)) throw new Error('Value capture failed');
      outcomes.push(...result.value);
    }
    return {version, revision, outcomes};
  } finally {
    await close();
  }
}

const chromium = await withChromium(capture);
console.log(JSON.stringify({rows, batches, chromium}));
