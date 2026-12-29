/* Small animations on canvases: the block picker and the ready-made shows. All run in one loop, which ends when
 * none of them is on the page any more. Whoever prefers less motion sees a still picture until they point at one. */
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const playing = new Map(); // canvas -> {frames, draw, shown}
const FPS = 9;
let running = false;

export function play(canvas, frames, draw) {
  playing.set(canvas, {frames, draw, shown: -1});
  if (running) return;
  running = true;
  requestAnimationFrame(tick);
}
function tick(now) {
  for (const [canvas, p] of playing) {
    if (!canvas.isConnected) { playing.delete(canvas); continue; }
    const moves = !calm.matches || canvas.closest('[data-thumb]')?.matches(':hover, :focus, :focus-within');
    const i = moves ? Math.floor((now / 1000) * FPS) % p.frames.length : Math.floor(p.frames.length / 2);
    if (i !== p.shown) { p.shown = i; p.draw(canvas, p.frames[i]); }
  }
  running = playing.size > 0;
  if (running) requestAnimationFrame(tick);
}
