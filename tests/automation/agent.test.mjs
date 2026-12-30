// Keep the reference checks in one Node test worker. Each document
// still uses the explicitly selected backend and its own page scope.
import './agent/controls.mjs';
import './agent/documents.mjs';
import './agent/queries.mjs';
import './agent/elements.mjs';
import './agent/collections.mjs';
