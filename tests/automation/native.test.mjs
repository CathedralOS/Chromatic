// The native suite runs without a Chromium installation.
import './native/sessions.mjs';
import './native/bindings.mjs';
import './agent/drivers.mjs';

import {test} from 'node:test';
import {checkControlNames} from './agent/names.mjs';
import {checkTraversal} from './agent/traversal.mjs';
import {checkRanges, checkSelection} from './agent/selection.mjs';
import {checkFill} from './agent/fill.mjs';

test('fill replaces and clears native fields', () => checkFill({backend: 'native'}));
test('native fallback names survive fill and activation', () => checkControlNames('native'));

test('selectText preserves and replaces native fields', () => checkSelection({backend: 'native'}));
test('selectText validates and replaces native ranges', () => checkRanges({backend: 'native'}));

test('Tab and Shift+Tab traverse native controls', () => checkTraversal({backend: 'native'}));
