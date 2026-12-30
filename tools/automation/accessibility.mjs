// getFullAXTree can list every shallow node before deeper descendants.
// Follow the explicit child order, including through ignored ancestors.
// Validate the whole response before either projection issues handles.
export function accessibilityOrder(nodes) {
  const remaining = new Map();
  const pending = [];
  for (const node of nodes) {
    if (typeof node?.nodeId !== 'string' || !node.nodeId || remaining.has(node.nodeId)) {
      throw new Error('Invalid AX node ID');
    }
    remaining.set(node.nodeId, node);
    if (node.parentId === undefined) pending.push(node);
  }
  if (pending.length !== 1) throw new Error('Invalid AX root');
  const ordered = [];
  while (pending.length) {
    const node = pending.pop();
    if (!remaining.delete(node.nodeId)) throw new Error('Repeated AX child');
    ordered.push(node);
    const children = node.childIds ?? [];
    if (!Array.isArray(children)) throw new Error('Invalid AX children');
    for (let i = children.length - 1; i >= 0; i--) {
      const child = remaining.get(children[i]);
      if (!child || child.parentId !== node.nodeId) throw new Error('Invalid AX child');
      pending.push(child);
    }
  }
  if (remaining.size) throw new Error('Incomplete AX tree');
  return ordered;
}
