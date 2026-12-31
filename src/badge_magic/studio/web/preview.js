/* Drawing the LEDs, the preview of the badge and playing the show, and the color of the LEDs. */
import {W, H, blank, gw, gridKey} from './model.js';
import {$, $$, blocks, fps, fpsText, scheduleSave, selIndices, selSegment, show, state} from './state.js';
import {plan} from './compile.js';
import {blockSpan, lookFrames, movePlayhead, view} from './timeline.js';
import {renderTiming} from './timing.js';
import {renderAll} from './app.js';

/* ================================================================ LED rendering */
export const ledSprites = {};
export function ledSprite(color, size) {
  const key = `${color}-${size}`;
  if (ledSprites[key]) return ledSprites[key];
  const c = document.createElement('canvas');
  c.width = c.height = size * 2;
  const x = c.getContext('2d'), grd = x.createRadialGradient(size, size, 0, size, size, size);
  grd.addColorStop(0, '#fff'); grd.addColorStop(0.18, color); grd.addColorStop(0.42, color + 'aa'); grd.addColorStop(1, color + '00');
  x.fillStyle = grd; x.fillRect(0, 0, size * 2, size * 2);
  return (ledSprites[key] = c);
}
export function drawLeds(canvas, g) {
  const dpr = window.devicePixelRatio || 1, cssW = canvas.clientWidth || 704;
  const pitch = (cssW * dpr) / W, wpx = Math.round(pitch * W), hpx = Math.round(pitch * H);
  if (canvas.width !== wpx || canvas.height !== hpx) { canvas.width = wpx; canvas.height = hpx; }
  const ctx = canvas.getContext('2d'), r = pitch * 0.32;
  ctx.fillStyle = '#07080a'; ctx.fillRect(0, 0, wpx, hpx);
  ctx.fillStyle = '#1b1d22';
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (g[y][x]) continue;
    ctx.beginPath(); ctx.arc((x + 0.5) * pitch, (y + 0.5) * pitch, r, 0, Math.PI * 2); ctx.fill();
  }
  const spr = ledSprite(state.project.ledColor, Math.ceil(pitch));
  ctx.globalCompositeOperation = 'lighter';
  ctx.globalAlpha = 0.4 + 0.6 * show().brightness / 100;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (g[y][x]) ctx.drawImage(spr, x * pitch - pitch / 2, y * pitch - pitch / 2, pitch * 2, pitch * 2);
  }
  ctx.globalCompositeOperation = 'source-over';
  ctx.globalAlpha = 1;
}
export function drawThumb(canvas, g, scale = 2) {
  const w = gw(g);
  if (canvas.width !== w * scale) { canvas.width = w * scale; canvas.height = H * scale; }
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = state.project.ledColor;
  for (let y = 0; y < H; y++) for (let x = 0; x < w; x++) if (g[y][x]) ctx.fillRect(x * scale, y * scale, scale, scale);
}

/* ================================================================ preview */
export const pv = {t0: performance.now(), lastKey: '', idx: 0, at: null}; // at: the place of the playhead
export let playlist = {items: [], total: 0}; // badge messages in playback order, with durations

export function rebuildPlaylist() {
  let t = 0;
  const items = (plan?.parts || []).map(p => {
    const it = {...p, dur: p.length / fps(), t0: t};
    t += it.dur;
    return it;
  });
  playlist = {items, total: t};
}
/** The frames of the selection, as ranges {start, length}: blocks, or where a look segment lies. */
export function selectedRanges() {
  const list = state.sel.kind === 'look' ? [lookFrames(selSegment())] : selIndices().map(blockSpan), out = [];
  for (const r of list) {
    if (!r?.length) continue;
    if (out.at(-1)?.start + out.at(-1)?.length === r.start) out.at(-1).length += r.length;
    else out.push({start: r.start, length: r.length});
  }
  return out;
}
/** What the preview plays: the show, or only the selected part. */
export function nowPlaying() {
  const ranges = state.rehearse ? selectedRanges() : [];
  if (!ranges.length) return playlist;
  let total = 0;
  const items = ranges.map(r => { const it = {...r, dur: r.length / fps(), t0: total}; total += it.dur; return it; });
  return {items, total};
}
/** Continue the preview at a frame. */
export function seek(frame) {
  const it = nowPlaying().items.find(x => frame >= x.start && frame < x.start + x.length);
  const at = !it ? 0 : it.t0 + (frame - it.start) / fps() + 0.001;
  pv.t0 = performance.now() - at * 1000;
  if (!state.playing && frame >= 0) state.pausedFrame = frame;
  view.jumped = true;
  pv.lastKey = '';
}
export function seekSelection() {
  const [r] = selectedRanges();
  if (r) seek(r.start);
}
export function toggleRehearse() {
  state.rehearse = !state.rehearse;
  if (state.rehearse && !state.playing) state.playing = true;
  seekSelection();
  updatePreviewInfo();
}
export function previewTick(now) {
  const t = Math.max(0, now - pv.t0) / 1000, frames = plan?.frames || [], list = nowPlaying();
  let g = blank(), idx = -1, share = 0.5; // share of the frame that is over
  if (!state.playing) {
    idx = Math.min(state.pausedFrame ?? 0, frames.length - 1);
    if (idx >= 0) g = frames[idx];
  } else if (list.total > 0) {
    const tt = t % list.total;
    const it = list.items.find(x => tt < x.t0 + x.dur) || list.items[list.items.length - 1];
    const over = (tt - it.t0) * fps();
    idx = it.start + Math.min(it.length - 1, Math.floor(over));
    share = Math.min(1, over - (idx - it.start));
    g = frames[idx] || blank();
  }
  if (idx >= 0) pv.idx = idx;
  const key = `${state.project.ledColor}|${$('#previewCanvas').clientWidth}|${gridKey(g)}|${idx}`;
  if (key !== pv.lastKey) {
    drawLeds($('#previewCanvas'), g);
    pv.lastKey = key;
    updateNow();
    $$('#track .playing').forEach(e => e.classList.remove('playing'));
    if (idx >= 0) {
      $(`.film[data-i="${idx}"]`)?.classList.add('playing');
      const seg = (plan?.spans || []).find(x => idx >= x.start && idx < x.start + x.length);
      if (seg) $(`#track [data-block="${seg.index}"]`)?.classList.add('playing');
    }
  }
  movePlayhead(idx >= 0 ? {frame: idx, share} : null);
  requestAnimationFrame(previewTick);
}
/** What plays now, in the corner of the timeline. */
export function updateNow() {
  const parts = state.rehearse ? selectedRanges() : [], n = plan?.frames.length || 0;
  $('#nowText').textContent = !n ? '' : !state.playing ? `Paused at ${Math.min((state.pausedFrame ?? 0) + 1, n)}`
    : parts.length ? `Looping ${parts.map(r => `${r.start + 1}–${r.start + r.length}`).slice(0, 3).join(', ')}${parts.length > 3 ? ', …' : ''}` : `Frame ${pv.idx + 1}`;
}
export function updatePreviewInfo() {
  renderTiming(); // depends on the number of frames, too
  updateNow();
  $('#rateText').textContent = `${playlist.total.toFixed(1)} s at ${fpsText()} frames/s`;
  const play = $('#playBtn'), action = state.playing ? 'Pause' : 'Play';
  if (play.getAttribute('aria-label') !== action) {
    play.setAttribute('aria-label', action);
    play.title = `${action} (Space)`;
  }
  $('#rehearseBtn').classList.toggle('active', state.rehearse);
  $('#rehearseBtn').setAttribute('aria-pressed', state.rehearse);
}
export function togglePlay(forceFrame) {
  if (forceFrame !== undefined) { state.playing = false; state.pausedFrame = forceFrame; }
  else {
    state.playing = !state.playing;
    if (state.playing) seek(state.pausedFrame ?? 0); // go on from there
    else state.pausedFrame = pv.idx;
  }
  pv.lastKey = '';
  updatePreviewInfo();
}

/** The interface has the color of the LEDs. */
export function applyAccent() {
  const color = state.project.ledColor, style = document.documentElement.style;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16));
  style.setProperty('--accent', color);
  style.setProperty('--on-accent', 0.299 * r + 0.587 * g + 0.114 * b > 140 ? '#000' : '#fff'); // readable on bright colors
  $$('#colorMenu button').forEach(el => el.classList.toggle('active', el.dataset.color === color));
}
/** A menu that a button opens; it closes with Escape or a click elsewhere. Returns a function to open or close it. */
export function setupPopup(btn, menu) {
  const open = on => { menu.hidden = !on; btn.setAttribute('aria-expanded', on); };
  btn.addEventListener('click', () => open(menu.hidden));
  document.addEventListener('pointerdown', e => { if (!menu.contains(e.target) && !btn.contains(e.target)) open(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !menu.hidden) { open(false); btn.focus(); } });
  return open;
}
export function setupColor() {
  const btn = $('#colorBtn'), menu = $('#colorMenu');
  const open = setupPopup(btn, menu);
  $$('button', menu).forEach(el => $('.brand-dot', el).style.setProperty('--accent', el.dataset.color));
  menu.addEventListener('click', e => {
    const el = e.target.closest('button');
    if (!el) return;
    state.project.ledColor = el.dataset.color;
    open(false);
    applyAccent(); renderAll(); scheduleSave();
  });
}
