// The native suite runs without a Chromium installation.
import './native/sessions.mjs';
import './native/bindings.mjs';

import {test} from 'node:test';
import {checkControlNames} from './agent/names.mjs';
import {checkFill} from './agent/fill.mjs';

test('fill replaces and clears native fields', () => checkFill({backend: 'native'}));
test('native fallback names survive fill and activation', () => checkControlNames('native'));
