// The page API accepts DOM codes and fixed Shift chords. Each has one native
// session opcode and one CDP windowsVirtualKeyCode. Keep both mappings
// private so callers cannot supply protocol fields.
const keys = new Map([
  ['ArrowLeft', {native: 'L', virtual: 37}],
  ['ArrowRight', {native: 'R', virtual: 39}],
  ['Home', {native: 'H', virtual: 36}],
  ['End', {native: 'E', virtual: 35}],
  ['Backspace', {native: 'A', virtual: 8}],
  ['Delete', {native: 'D', virtual: 46}],
  ['Shift+ArrowLeft', {native: '1', virtual: 37}],
  ['Shift+ArrowRight', {native: '2', virtual: 39}],
  ['Shift+Home', {native: '3', virtual: 36}],
  ['Shift+End', {native: '4', virtual: 35}],
  ['Tab', {native: 'j', virtual: 9}],
  ['Shift+Tab', {native: 'k', virtual: 9}],
  ['Space', {native: 'K', virtual: 32}],
]);

function lookup(code) {
  const entry = keys.get(code);
  if (!entry) throw new TypeError('Unsupported key');
  return entry;
}

export const nativeKey = code => lookup(code).native;
export const virtualKey = code => lookup(code).virtual;
