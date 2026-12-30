// window.__GAME__: the contract used by the play page and the automated browser test.
// Keep every field; see docs/web_game.md.
export function installContract(game, { version }) {
  const api = {
    version,
    ready: false,
    get scene() { return game.scene; },
    get paused() { return game.paused; },
    state: () => game.snapshot(),
    start: () => game.start(),
    reset: (seed) => game.reset(seed),
    pause: () => game.pause(),
    resume: () => game.resume(),
  };
  window.__GAME__ = api;
  return { markReady() { api.ready = true; window.dispatchEvent(new Event('game-ready')); } };
}
