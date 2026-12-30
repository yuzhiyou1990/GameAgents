// Web Audio is created on the first user action because browsers block it before that.
import { load, save } from './storage.js';

export function createAudio() {
  let ctx = null, master = null, muted = load('muted', false);
  const buffers = new Map();
  const ensure = () => {
    if (!ctx) {
      ctx = new AudioContext();
      master = ctx.createGain();
      master.gain.value = muted ? 0 : 1;
      master.connect(ctx.destination);
    }
    if (ctx.state === 'suspended') ctx.resume();
    return ctx;
  };
  return {
    get muted() { return muted; },
    unlock: ensure,
    setMuted(value) { muted = value; save('muted', value); if (master) master.gain.value = value ? 0 : 1; },
    async load(id, url) {
      const data = await (await fetch(url)).arrayBuffer();
      buffers.set(id, await ensure().decodeAudioData(data));
    },
    play(id, { volume = 1, rate = 1, loop = false } = {}) {
      if (!ctx || !buffers.has(id)) return null;
      const src = ctx.createBufferSource(), gain = ctx.createGain();
      src.buffer = buffers.get(id); src.loop = loop; src.playbackRate.value = rate; gain.gain.value = volume;
      src.connect(gain).connect(master); src.start();
      return src;
    },
  };
}
