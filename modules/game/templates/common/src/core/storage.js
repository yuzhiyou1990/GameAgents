// Local save data with a version number. Private windows may refuse storage, so every call is guarded.
const VERSION = 1;
const KEY = `game:${location.pathname}`;
const read = () => {
  try {
    const doc = JSON.parse(localStorage.getItem(KEY));
    return doc?.version === VERSION ? doc.data : {};
  } catch { return {}; }
};
export const load = (name, fallback) => read()[name] ?? fallback;
export function save(name, value) {
  try { localStorage.setItem(KEY, JSON.stringify({ version: VERSION, data: { ...read(), [name]: value } })); } catch { /* storage unavailable */ }
}
