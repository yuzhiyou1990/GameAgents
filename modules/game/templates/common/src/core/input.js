// Projects define their own actions.
export function createInput(target) {
  const keys = new Set(), pointers = new Map();
  addEventListener('keydown', e => keys.add(e.code));
  addEventListener('keyup', e => keys.delete(e.code));
  addEventListener('blur', () => { keys.clear(); pointers.clear(); });
  const track = e => pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  target.addEventListener('pointerdown', track);
  target.addEventListener('pointermove', e => { if (pointers.has(e.pointerId)) track(e); });
  for (const type of ['pointerup', 'pointercancel']) {
    addEventListener(type, e => pointers.delete(e.pointerId));
  }
  return { keys, pointers, gamepads: () => navigator.getGamepads?.() || [] };
}
