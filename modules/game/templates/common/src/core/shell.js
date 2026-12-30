import { installContract } from './contract.js';
import { createInput } from './input.js';
import { createLoop } from './loop.js';

export async function loadJSON(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(url + ' HTTP ' + response.status);
  return response.json();
}

export async function boot(mount) {
  const host = document.querySelector('#game');
  const [meta, text] = await Promise.all([loadJSON('./game.json'), loadJSON('./data/text.json')]);
  const input = createInput(host);
  const hooks = await mount({ host, input, meta, text, loadJSON }) || {};
  const game = {
    scene: 'menu', paused: false, seed: meta.seed,
    start() { this.reset(this.seed); },
    reset(seed = meta.seed) {
      this.seed = seed;
      this.scene = 'play';
      this.paused = false;
      hooks.reset?.(seed);
    },
    pause() { if (this.scene === 'play') this.paused = true; },
    resume() { this.paused = false; },
    snapshot() {
      return {scene: this.scene, paused: this.paused, seed: this.seed, ...hooks.snapshot?.()};
    },
  };
  const contract = installContract(game, meta);
  if (hooks.update || hooks.render) {
    createLoop({
      update(dt) { if (game.scene === 'play' && !game.paused) hooks.update?.(dt, game); },
      render(alpha) { hooks.render?.(alpha, game); },
    }).start();
  }
  contract.markReady();
}
