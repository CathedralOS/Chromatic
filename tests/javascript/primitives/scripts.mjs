// Only this reviewed list reaches indirect eval. No Test262, file,
// command-line, browser or page input contributes to these Scripts.
import {encode, measure} from './capture.mjs';

const rows = [];
const atoms = [
  'undefined', 'null', 'true', 'false', '0', '-0', '0.1 + 0.2', '-Infinity',
  'NaN', "''", "'a\\x00;}'", "'\\ud800'", "'\\udfff'", "'\\ud83c\\udf10'",
  "'' + (1 / 3)", "(false ? missing : 'kept')", "(0, 7)", 'void 0',
];
for (const value of atoms) {
  rows.push(['last', "'discarded'; {" + value + '; {;} } ;']);
  rows.push(['block', value + '; {{};};']);
  rows.push(['strict', "'use strict';\n" + value + '; {}']);
  rows.push(['throw', 'throw ' + value]);
  rows.push(['abrupt', "'previous'; {throw /*gap*/ " + value + ";} missing;"]);
  rows.push(['comma', 'throw true, ' + value + '; throw false']);
  rows.push(['branch', 'throw false ? missing : ' + value + ';']);
}
for (const gap of ['\n', '\r', '\r\n', '\u2028', '\u2029', '/*\n*/', '//line\n']) {
  for (const tail of ['2', "'x'", '!false', '~1', '{3}', 'throw 2']) {
    rows.push(['insert', '1' + gap + tail]);
  }
  for (const tail of ['+ 1', '- 2', '/ 4', ', 2', '? 0 : 1']) {
    rows.push(['continue', '8' + gap + tail]);
  }
  rows.push(['reference', 'throw true ? 3 : missing' + gap + '4']);
}
for (const empty of ['', ';', '/*;}*/', '{}', ';;{{}}', '// end', '#! example\n{}']) {
  rows.push(['empty', empty]);
}

function completion(source, represent) {
  let value;
  try {
    value = (0, eval)(source);
  } catch (thrown) {
    return ['throw', represent(thrown)];
  }
  return represent(value);
}

const batches = [];
for (let i = 0; i < rows.length; i += 128) {
  const sources = rows.slice(i, i + 128).map(([, source]) => source);
  batches.push('() => ' + JSON.stringify(sources) +
    '.map(source => (' + completion.toString() + ')(source, ' + encode.toString() + '))');
}
console.log(JSON.stringify(await measure(rows, batches)));
