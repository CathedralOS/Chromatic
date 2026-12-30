// Keep the reference checks in one Node test worker. Each document
// still uses the explicitly selected backend and its own page scope.
import './agent/controls.mjs';
import './agent/focus.mjs';
import './agent/text.mjs';
import './agent/documents.mjs';
import './agent/queries.mjs';
import './agent/elements.mjs';
import './agent/collections.mjs';

import {test} from 'node:test';
import {checkControlNames} from './agent/names.mjs';
import {checkTabIndex, checkTraversal} from './agent/traversal.mjs';
import {checkExtension, checkRanges, checkSelection} from './agent/selection.mjs';
import {checkFill} from './agent/fill.mjs';

test('fill replaces and clears Chromium fields', () => checkFill({backend: 'chromium'}));
test('chromium fallback names survive fill and activation', () => checkControlNames('chromium'));

test('Shift keys extend Chromium selections', () => checkExtension({backend: 'chromium'}));
test('selectText preserves and replaces Chromium fields', () => checkSelection({backend: 'chromium'}));
test('selectText validates and replaces Chromium ranges', () => checkRanges({backend: 'chromium'}));

test('Tab and Shift+Tab traverse chromium controls', () => checkTraversal({backend: 'chromium'}));
test('tabindex orders chromium controls without changing DOM order', () => checkTabIndex({backend: 'chromium'}));
