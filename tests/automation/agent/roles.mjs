import assert from 'node:assert/strict';

export function find(snapshot, role, name) {
  const matches = snapshot.nodes.filter(node => node.role === role && node.name === name);
  assert.equal(matches.length, 1, JSON.stringify(snapshot));
  return matches[0];
}
