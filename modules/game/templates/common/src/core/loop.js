// Fixed time step: the simulation behaves the same at 30, 60 and 120 fps.
export function createLoop({ step = 1 / 60, update, render }) {
  let last = 0, acc = 0, id = 0, running = false;
  const frame = (now) => {
    if (!running) return;
    acc += Math.min(0.1, (now - last) / 1000);
    last = now;
    while (acc >= step) { update(step); acc -= step; }
    render(acc / step);
    id = requestAnimationFrame(frame);
  };
  return {
    start() { if (running) return; running = true; last = performance.now(); acc = 0; id = requestAnimationFrame(frame); },
    stop() { running = false; cancelAnimationFrame(id); },
  };
}
