'use strict';
/* Badge Studio: editor, generators and uploader for 11x44 Badge Magic LED badges. */

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const W = 44, H = 11;
const STORAGE_KEY = 'badge-studio-project-v1';
const ADDRESS_KEY = 'badge-studio-address';
const MAX_UNDO = 100;
const ANIM_MODE = 5;
// Rough scroll speed (px/s) per badge speed for the preview of text messages.
const SCROLL_PPS = [4, 6, 8, 11, 15, 20, 26, 32];
const MODE_NAMES = {0: 'Scroll left', 1: 'Scroll right', 2: 'Scroll up', 3: 'Scroll down', 4: 'Fixed', 6: 'Snowflake', 7: 'Picture', 8: 'Laser'};

let INFO = null;

/* ================================================================ grids */
const blank = (w = W, h = H) => Array.from({length: h}, () => new Array(w).fill(0));
const clone = g => g.map(r => r.slice());
const gw = g => g[0].length;
const toRows = g => g.map(r => r.join(''));
const fromRows = rows => rows.map(r => [...r].map(c => (c === '1' ? 1 : 0)));
const gridKey = g => g.map(r => r.join('')).join('|');
const isEmpty = g => g.every(r => r.every(v => !v));

function resize(g, w) {
  return g.map(r => (r.length >= w ? r.slice(0, w) : r.concat(new Array(w - r.length).fill(0))));
}

/** Place `src` into a W-wide frame, centered horizontally, shifted up by `raise`. */
function centerInto(src, width = W, raise = 0) {
  const out = blank(width, H);
  const off = Math.floor((width - gw(src)) / 2);
  for (let y = 0; y < H; y++) {
    const sy = y + raise;
    if (sy < 0 || sy >= src.length) continue;
    for (let x = 0; x < gw(src); x++) {
      const tx = x + off;
      if (tx >= 0 && tx < width && src[sy][x]) out[y][tx] = 1;
    }
  }
  return out;
}

function shiftVert(g, raise) {
  if (!raise) return g;
  const out = blank(gw(g), H);
  for (let y = 0; y < H; y++) {
    const sy = y + raise;
    if (sy >= 0 && sy < H) out[y] = g[sy].slice();
  }
  return out;
}

function rotateCW(p) {
  const h = p.length, w = gw(p);
  return Array.from({length: w}, (_, y) => Array.from({length: h}, (_, x) => p[h - 1 - x][y]));
}
const flipH = g => g.map(r => r.slice().reverse());
const flipV = g => g.slice().reverse().map(r => r.slice());

function patternFromRows(rows) {
  return rows.map(r => [...r].map(c => (c === '#' ? 1 : 0)));
}

/* ================================================================ RNG */
function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function seedFrom(text) {
  const s = String(text ?? '').trim();
  if (!s) return (Math.random() * 2 ** 32) >>> 0;
  if (/^-?\d+$/.test(s)) return Number(s) >>> 0;
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.codePointAt(0), 16777619);
  return h >>> 0;
}
function shuffle(arr, rng) {
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

/* ================================================================ font */
function renderText(text, bold = false) {
  const F = INFO.font;
  const cols = [];
  [...text].forEach((ch, i) => {
    const g = F.glyphs[ch] || F.glyphs['?'];
    if (i) for (let s = 0; s < F.spacing; s++) cols.push(new Array(H).fill(0));
    for (let x = 0; x < g.rows[0].length; x++) {
      const col = new Array(H).fill(0);
      g.rows.forEach((row, r) => {
        const y = F.capTop - g.top + r;
        if (y >= 0 && y < H && row[x] === '#') col[y] = 1;
      });
      cols.push(col);
    }
  });
  if (!cols.length) return blank(1, H);
  let grid = Array.from({length: H}, (_, y) => cols.map(c => c[y]));
  if (bold) grid = grid.map(r => r.concat([0]).map((v, x) => v | (x > 0 ? r[x - 1] : 0)));
  return grid;
}

/* ================================================================ Game of Life */
function lifeStep(g, wrap) {
  const h = g.length, w = gw(g), out = blank(w, h);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      let n = 0;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          if (!dx && !dy) continue;
          let yy = y + dy, xx = x + dx;
          if (wrap) { yy = (yy + h) % h; xx = (xx + w) % w; }
          else if (yy < 0 || yy >= h || xx < 0 || xx >= w) continue;
          n += g[yy][xx];
        }
      }
      out[y][x] = n === 3 || (n === 2 && g[y][x]) ? 1 : 0;
    }
  }
  return out;
}

/** Simulate from `start`. Open edges use a hidden border so patterns can leave the view. */
function simulateLife(start, {gens, skip = 0, wrap = true, stopOnRepeat = true}) {
  const P = wrap ? 0 : 60;
  let grid;
  if (wrap) grid = clone(start);
  else {
    grid = blank(W + 2 * P, H + 2 * P);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) grid[y + P][x + P] = start[y][x];
  }
  const view = () => (wrap ? clone(grid) : grid.slice(P, P + H).map(r => r.slice(P, P + W)));
  const frames = [], seen = new Set();
  let repeated = false;
  for (let gen = 0; frames.length < gens; gen++) {
    if (gen >= skip) {
      const v = view(), k = gridKey(v);
      if (stopOnRepeat && seen.has(k)) { repeated = true; break; }
      seen.add(k);
      frames.push(v);
    }
    grid = lifeStep(grid, wrap);
  }
  return {frames, repeated};
}

const PATTERNS = [
  {name: 'Glider', rows: ['.#.', '..#', '###']},
  {name: 'Spaceship', rows: ['.#..#', '#....', '#...#', '####.']},
  {name: 'Blinker', rows: ['###']},
  {name: 'Toad', rows: ['.###', '###.']},
  {name: 'Beacon', rows: ['##..', '##..', '..##', '..##']},
  {name: 'Pentadecathlon', rows: ['..#....#..', '##.####.##', '..#....#..']},
  {name: 'R-pentomino', rows: ['.##', '##.', '.#.']},
  {name: 'Acorn', rows: ['.#.....', '...#...', '##..###']},
  {name: 'Diehard', rows: ['......#.', '##......', '.#...###']},
  {name: 'Beehive', rows: ['.##.', '#..#', '.##.']},
  {name: 'Glider gun', rows: [
    '........................#...........',
    '......................#.#...........',
    '............##......##............##',
    '...........#...#....##............##',
    '##........#.....#...##..............',
    '##........#...#.##....#.#...........',
    '..........#.....#.......#...........',
    '...........#...#....................',
    '............##......................',
  ]},
];

/* ================================================================ sand */
function sandStep(g, rng) {
  const w = gw(g), n = clone(g);
  let moved = false;
  for (let y = H - 2; y >= 0; y--) {
    for (const x of shuffle([...Array(w).keys()], rng)) {
      if (!n[y][x]) continue;
      let tx;
      if (!n[y + 1][x]) tx = x;
      else {
        const opts = [x - 1, x + 1].filter(d => d >= 0 && d < w && !n[y + 1][d]);
        if (!opts.length) continue;
        tx = opts[Math.floor(rng() * opts.length)];
      }
      n[y][x] = 0; n[y + 1][tx] = 1; moved = true;
    }
  }
  return moved ? n : null;
}

/** Sand animation; hold phases are shortened if needed to stay within maxFrames. */
function sandFrames(start, {speed, hold, pile, rewind, seed, maxFrames}) {
  const fps = INFO.animationFps[speed - 1];
  const rng = mulberry32(seed);
  let g = start;
  const fall = [];
  for (let next; (next = sandStep(g, rng)); ) { g = next; fall.push(g); }
  let holdN = Math.max(1, Math.round(hold * fps)), pileN = Math.max(1, Math.round(pile * fps));
  const wanted = holdN + pileN;
  const budget = Math.max(2, maxFrames - fall.length * (rewind ? 2 : 1));
  if (wanted > budget) {
    holdN = Math.max(1, Math.floor((budget * holdN) / wanted));
    pileN = Math.max(1, budget - holdN);
  }
  const frames = [...new Array(holdN).fill(start), ...fall, ...new Array(pileN).fill(g)];
  if (rewind) frames.push(...fall.slice().reverse());
  return {frames: frames.slice(0, maxFrames).map(clone), shortened: wanted > holdN + pileN};
}

/* ================================================================ state */
const state = {
  project: null,
  slot: 0,
  frame: 0,
  tool: 'pen',
  stamp: null,
  stampLabel: '',
  onion: true,
  playing: true,
  clipboard: null,
  history: [],
  uploading: false,
};

function newSlot(i, kind = 'animation') {
  return {
    name: `Message ${i + 1}`, kind,
    speed: 4, mode: 0, blink: false, marquee: false,
    frames: [blank()], image: blank(W, H),
  };
}
function newProject() {
  return {version: 2, ledColor: '#ff3b30', slots: [newSlot(0)]};
}
const cur = () => state.project.slots[state.slot];
const curGrid = () => (cur().kind === 'animation' ? cur().frames[state.frame] : cur().image);
function setCurGrid(g) {
  if (cur().kind === 'animation') cur().frames[state.frame] = g;
  else cur().image = g;
}

/* ---------- persistence */
function serialize(p) {
  return JSON.stringify({
    ...p,
    slots: p.slots.map(s => ({...s, frames: s.frames.map(toRows), image: toRows(s.image)})),
  });
}
function deserialize(text) {
  const raw = JSON.parse(text);
  if (!raw || !Array.isArray(raw.slots)) throw new Error('not a Badge Studio project');
  const base = newProject();
  // v1 projects had 8 fixed slots with an "enabled" flag: keep only the enabled ones.
  const kept = raw.slots.filter(s => s.enabled !== false).slice(0, INFO.maxMessages);
  base.slots = [];
  (kept.length ? kept : raw.slots.slice(0, 1)).forEach((s, i) => {
    const slot = Object.assign(newSlot(i), s);
    delete slot.enabled;
    slot.frames = (s.frames || []).map(fromRows).filter(g => g.length === H && gw(g) === W);
    if (!slot.frames.length) slot.frames = [blank()];
    slot.image = s.image ? fromRows(s.image) : blank();
    if (slot.image.length !== H || !gw(slot.image)) slot.image = blank();
    slot.speed = Math.min(8, Math.max(1, Number(slot.speed) || 4));
    base.slots[i] = slot;
  });
  base.ledColor = raw.ledColor || base.ledColor;
  return base;
}
let saveTimer = null;
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try { localStorage.setItem(STORAGE_KEY, serialize(state.project)); } catch { /* quota: ignore */ }
  }, 300);
}

/* ---------- undo / redo (per slot) */
function hist() { return (state.history[state.slot] ||= {undo: [], redo: []}); }
function snapshot() {
  const s = cur();
  return JSON.stringify({kind: s.kind, frames: s.frames.map(toRows), image: toRows(s.image), frame: state.frame});
}
function restore(snap) {
  const d = JSON.parse(snap), s = cur();
  s.kind = d.kind; s.frames = d.frames.map(fromRows); s.image = fromRows(d.image);
  state.frame = Math.min(d.frame, s.frames.length - 1);
}
function pushUndo() {
  const h = hist();
  h.undo.push(snapshot());
  if (h.undo.length > MAX_UNDO) h.undo.shift();
  h.redo = [];
}
function undo() {
  const h = hist();
  if (!h.undo.length) return;
  h.redo.push(snapshot()); restore(h.undo.pop()); changed(true);
}
function redo() {
  const h = hist();
  if (!h.redo.length) return;
  h.undo.push(snapshot()); restore(h.redo.pop()); changed(true);
}

/** Apply a content mutation with undo support. */
function edit(fn, structural = false) {
  pushUndo();
  fn();
  changed(structural);
}

/* ================================================================ memory */
function slotBytes(s) {
  if (s.kind === 'animation') return s.frames.length * (INFO.frameWidth / 8) * H;
  return Math.ceil(gw(s.image) / 8) * H;
}
function usedBytes() {
  const raw = 64 + state.project.slots.reduce((a, s) => a + slotBytes(s), 0);
  return Math.ceil(raw / 64) * 64;
}
function framesThatFit() {
  const others = state.project.slots.filter((s, i) => i !== state.slot).reduce((a, s) => a + slotBytes(s), 0);
  const byMemory = Math.floor((INFO.maxBytes - 64 - others) / ((INFO.frameWidth / 8) * H));
  return Math.max(1, Math.min(INFO.maxAnimationFrames, byMemory));
}
function updateMemory() {
  const used = usedBytes();
  const tooLong = state.project.slots.findIndex(s => s.kind === 'animation' && s.frames.length > INFO.maxAnimationFrames);
  const over = used > INFO.maxBytes || tooLong >= 0;
  $('#memFill').style.width = `${Math.min(100, (used / INFO.maxBytes) * 100)}%`;
  $('#memText').textContent = `${used} / ${INFO.maxBytes} B`;
  $('.memory').classList.toggle('over', over);
  $('#uploadBtn').disabled = state.uploading || over;
  $('#uploadBtn').title = tooLong >= 0
    ? `Message ${tooLong + 1} has more than ${INFO.maxAnimationFrames} frames: the badge cannot play that. Remove frames first.`
    : over ? 'Too much for the badge memory: delete messages or remove frames'
    : `Upload all ${state.project.slots.length} message(s) to the badge`;
}

/* ================================================================ LED rendering */
const ledSprites = {};
function ledSprite(color, size) {
  const key = `${color}-${size}`;
  if (ledSprites[key]) return ledSprites[key];
  const c = document.createElement('canvas');
  c.width = c.height = size * 2;
  const x = c.getContext('2d');
  const grd = x.createRadialGradient(size, size, 0, size, size, size);
  grd.addColorStop(0, '#fff');
  grd.addColorStop(0.18, color);
  grd.addColorStop(0.42, color + 'aa');
  grd.addColorStop(1, color + '00');
  x.fillStyle = grd;
  x.fillRect(0, 0, size * 2, size * 2);
  return (ledSprites[key] = c);
}

function drawLeds(canvas, g) {
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 704;
  const pitch = (cssW * dpr) / W;
  const wpx = Math.round(pitch * W), hpx = Math.round(pitch * H);
  if (canvas.width !== wpx || canvas.height !== hpx) { canvas.width = wpx; canvas.height = hpx; }
  const ctx = canvas.getContext('2d');
  const color = state.project.ledColor;
  ctx.fillStyle = '#07080a';
  ctx.fillRect(0, 0, wpx, hpx);
  const r = pitch * 0.32;
  ctx.fillStyle = '#1b1d22';
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (g[y][x]) continue;
    ctx.beginPath(); ctx.arc((x + 0.5) * pitch, (y + 0.5) * pitch, r, 0, Math.PI * 2); ctx.fill();
  }
  const spr = ledSprite(color, Math.ceil(pitch));
  ctx.globalCompositeOperation = 'lighter';
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (g[y][x]) ctx.drawImage(spr, (x + 0.5) * pitch - pitch, (y + 0.5) * pitch - pitch, pitch * 2, pitch * 2);
  }
  ctx.globalCompositeOperation = 'source-over';
}

function drawThumb(canvas, g, scale = 2) {
  const w = gw(g);
  if (canvas.width !== w * scale) { canvas.width = w * scale; canvas.height = H * scale; }
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#000';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = state.project.ledColor;
  for (let y = 0; y < H; y++) for (let x = 0; x < w; x++) if (g[y][x]) ctx.fillRect(x * scale, y * scale, scale, scale);
}

/* ================================================================ preview */
const pv = {t0: performance.now(), lastKey: '', idx: 0};

function viewport(img, x0) {
  return Array.from({length: H}, (_, y) => Array.from({length: W}, (_, c) => {
    const sx = x0 + c;
    return sx >= 0 && sx < gw(img) ? img[y][sx] : 0;
  }));
}

function imageFrame(s, t) {
  const img = s.image, iw = gw(img), pps = SCROLL_PPS[s.speed - 1];
  const step = Math.floor(t * pps);
  const fixed = () => (iw <= W ? centerInto(img) : viewport(img, 0));
  switch (s.mode) {
    case 0: { const total = iw + W; return viewport(img, (step % total) - W); }
    case 1: { const total = iw + W; return viewport(img, iw - 1 - (step % total)); }
    case 2: case 3: {
      const base = fixed(), o = Math.floor(step / 2) % (2 * H + 1);
      const shift = s.mode === 2 ? H - o : o - H;
      return Array.from({length: H}, (_, y) => (y + shift >= 0 && y + shift < H ? base[y + shift] : new Array(W).fill(0)).slice());
    }
    default: return fixed();
  }
}

function applyMarquee(g, t) {
  const out = clone(g), per = [];
  for (let x = 0; x < W; x++) per.push([x, 0]);
  for (let y = 1; y < H; y++) per.push([W - 1, y]);
  for (let x = W - 2; x >= 0; x--) per.push([x, H - 1]);
  for (let y = H - 2; y > 0; y--) per.push([0, y]);
  const step = Math.floor(t * 8);
  per.forEach(([x, y], i) => { if ((i + step) % 4 < 2) out[y][x] = 1; });
  return out;
}

function previewTick(now) {
  const s = cur();
  const t = (now - pv.t0) / 1000;
  let g;
  if (s.kind === 'animation') {
    const fps = INFO.animationFps[s.speed - 1];
    pv.idx = state.playing ? Math.floor(t * fps) % s.frames.length : state.frame;
    g = s.frames[pv.idx] || blank();
  } else {
    g = state.playing ? imageFrame(s, t) : (gw(s.image) <= W ? centerInto(s.image) : viewport(s.image, 0));
  }
  if (state.playing && s.blink && Math.floor(t * 2) % 2) g = blank();
  if (s.marquee) g = applyMarquee(g, state.playing ? t : 0);
  const key = `${state.project.ledColor}|${$('#previewCanvas').clientWidth}|${gridKey(g)}`;
  if (key !== pv.lastKey) {
    drawLeds($('#previewCanvas'), g);
    pv.lastKey = key;
    if (s.kind === 'animation') {
      $$('.frame-thumb.playing').forEach(e => e.classList.remove('playing'));
      $(`.frame-thumb[data-i="${pv.idx}"]`)?.classList.add('playing');
    }
  }
  requestAnimationFrame(previewTick);
}

function updatePreviewInfo() {
  const s = cur();
  let txt;
  if (s.kind === 'animation') {
    const fps = INFO.animationFps[s.speed - 1];
    const secs = (s.frames.length / fps).toFixed(1);
    txt = `${s.frames.length} frame${s.frames.length > 1 ? 's' : ''} · ${fps} fps · loop ${secs} s`;
  } else {
    txt = `${MODE_NAMES[s.mode]} · ${gw(s.image)} px wide · scroll speed approximated`;
    if ([6, 7, 8].includes(s.mode)) txt = `${MODE_NAMES[s.mode]} (shown as fixed in the preview) · ${gw(s.image)} px wide`;
  }
  $('#previewInfo').textContent = txt;
  $('#playBtn').textContent = state.playing ? '❚❚ Pause' : '▶ Play';
}

/* ================================================================ editor canvas */
const ed = {cs: 16, drawing: false, value: 1, start: null, hover: null, lastCell: null};

function cellSize(w) {
  const avail = $('#canvasWrap').clientWidth - 4;
  return Math.max(8, Math.min(26, Math.floor(avail / w)));
}

function overlayCells() {
  const cells = new Map();
  const g = curGrid();
  if (state.tool === 'stamp' && state.stamp && ed.hover) {
    const [hx, hy] = ed.hover, p = state.stamp;
    const ox = hx - Math.floor(gw(p) / 2), oy = hy - Math.floor(p.length / 2);
    p.forEach((row, y) => row.forEach((v, x) => { if (v) cells.set(`${ox + x},${oy + y}`, 1); }));
  } else if (ed.drawing && ed.start && ed.hover && (state.tool === 'line' || state.tool === 'rect')) {
    const pts = state.tool === 'line' ? linePoints(ed.start, ed.hover) : rectPoints(ed.start, ed.hover, ed.shift);
    pts.forEach(([x, y]) => cells.set(`${x},${y}`, ed.value));
  }
  return [...cells].map(([k, v]) => [...k.split(',').map(Number), v]).filter(([x, y]) => x >= 0 && y >= 0 && x < gw(g) && y < H);
}

function renderEditor() {
  const g = curGrid(), w = gw(g);
  const cs = (ed.cs = cellSize(w));
  const cv = $('#editorCanvas'), dpr = window.devicePixelRatio || 1;
  cv.style.width = `${w * cs}px`; cv.style.height = `${H * cs}px`;
  cv.width = Math.round(w * cs * dpr); cv.height = Math.round(H * cs * dpr);
  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = '#08090b';
  ctx.fillRect(0, 0, w * cs, H * cs);
  const color = state.project.ledColor;
  const onion = state.onion && cur().kind === 'animation' && state.frame > 0 ? cur().frames[state.frame - 1] : null;
  const pad = Math.max(1, Math.round(cs * 0.08));
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < w; x++) {
      if (g[y][x]) { ctx.fillStyle = color; ctx.globalAlpha = 1; }
      else if (onion && onion[y][x]) { ctx.fillStyle = color; ctx.globalAlpha = 0.22; }
      else { ctx.fillStyle = '#1c1f26'; ctx.globalAlpha = 1; }
      ctx.beginPath();
      ctx.roundRect(x * cs + pad, y * cs + pad, cs - 2 * pad, cs - 2 * pad, cs * 0.22);
      ctx.fill();
    }
  }
  ctx.globalAlpha = 1;
  for (const [x, y, v] of overlayCells()) {
    ctx.fillStyle = v ? '#ffffff' : '#000000';
    ctx.globalAlpha = 0.55;
    ctx.fillRect(x * cs + pad, y * cs + pad, cs - 2 * pad, cs - 2 * pad);
  }
  ctx.globalAlpha = 1;
  if (cur().kind === 'image' && w > W) {
    ctx.strokeStyle = '#ffffff55'; ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(W * cs + 0.5, 0); ctx.lineTo(W * cs + 0.5, H * cs); ctx.stroke();
    ctx.setLineDash([]);
  }
  updateFoot();
}

function updateFoot() {
  const on = curGrid().reduce((a, r) => a + r.reduce((b, v) => b + v, 0), 0);
  const pos = ed.hover ? `x ${ed.hover[0]}, y ${ed.hover[1]} · ` : '';
  const stamp = state.tool === 'stamp' && state.stamp ? ` · placing ${state.stampLabel}` : '';
  $('#editorFoot').textContent = `${pos}${on} LEDs on${stamp}`;
}

function cellAt(ev) {
  const r = $('#editorCanvas').getBoundingClientRect();
  return [Math.floor((ev.clientX - r.left) / ed.cs), Math.floor((ev.clientY - r.top) / ed.cs)];
}
const inGrid = ([x, y]) => x >= 0 && y >= 0 && x < gw(curGrid()) && y < H;

function linePoints([x0, y0], [x1, y1]) {
  const pts = [], dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0);
  const sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
  let err = dx + dy;
  for (;;) {
    pts.push([x0, y0]);
    if (x0 === x1 && y0 === y1) break;
    const e2 = 2 * err;
    if (e2 >= dy) { err += dy; x0 += sx; }
    if (e2 <= dx) { err += dx; y0 += sy; }
  }
  return pts;
}
function rectPoints([x0, y0], [x1, y1], filled) {
  const pts = [];
  const [ax, bx] = [Math.min(x0, x1), Math.max(x0, x1)], [ay, by] = [Math.min(y0, y1), Math.max(y0, y1)];
  for (let y = ay; y <= by; y++) for (let x = ax; x <= bx; x++) {
    if (filled || x === ax || x === bx || y === ay || y === by) pts.push([x, y]);
  }
  return pts;
}
function floodFill(g, x, y, val) {
  const old = g[y][x];
  if (old === val) return;
  const stack = [[x, y]];
  while (stack.length) {
    const [cx, cy] = stack.pop();
    if (cx < 0 || cy < 0 || cx >= gw(g) || cy >= H || g[cy][cx] !== old) continue;
    g[cy][cx] = val;
    stack.push([cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]);
  }
}
function setCells(pts, v) {
  const g = curGrid();
  for (const [x, y] of pts) if (inGrid([x, y])) g[y][x] = v;
}

function placeStamp([hx, hy], erase) {
  const p = state.stamp, g = curGrid();
  const ox = hx - Math.floor(gw(p) / 2), oy = hy - Math.floor(p.length / 2);
  edit(() => p.forEach((row, y) => row.forEach((v, x) => {
    if (v && inGrid([ox + x, oy + y])) g[oy + y][ox + x] = erase ? 0 : 1;
  })));
}

function onPointerDown(ev) {
  ev.preventDefault();
  const c = cellAt(ev);
  if (!inGrid(c)) return;
  const erase = ev.button === 2;
  if (state.tool === 'stamp' && state.stamp) return placeStamp(c, erase);
  if (state.tool === 'fill') {
    const g = curGrid();
    return edit(() => floodFill(g, c[0], c[1], erase ? 0 : 1 - g[c[1]][c[0]]));
  }
  $('#editorCanvas').setPointerCapture(ev.pointerId);
  pushUndo();
  ed.drawing = true;
  ed.start = c;
  ed.hover = c;
  ed.shift = ev.shiftKey;
  ed.value = state.tool === 'eraser' || erase ? 0 : 1;
  if (state.tool === 'pen' || state.tool === 'eraser') {
    // A click on a lit pixel with the pen toggles it off.
    if (state.tool === 'pen' && !erase && curGrid()[c[1]][c[0]]) ed.value = 0;
    setCells([c], ed.value);
    ed.lastCell = c;
    changedLight();
  } else renderEditor();
}

function onPointerMove(ev) {
  const c = cellAt(ev);
  const moved = !ed.hover || c[0] !== ed.hover[0] || c[1] !== ed.hover[1];
  ed.hover = inGrid(c) ? c : ed.drawing ? c : null;
  ed.shift = ev.shiftKey;
  if (ed.drawing && (state.tool === 'pen' || state.tool === 'eraser')) {
    if (moved && ed.lastCell) { setCells(linePoints(ed.lastCell, c), ed.value); ed.lastCell = c; changedLight(); }
  } else if (moved) renderEditor();
}

function onPointerUp() {
  if (!ed.drawing) return;
  if ((state.tool === 'line' || state.tool === 'rect') && ed.start && ed.hover) {
    const pts = state.tool === 'line' ? linePoints(ed.start, ed.hover) : rectPoints(ed.start, ed.hover, ed.shift);
    setCells(pts, ed.value);
  }
  ed.drawing = false; ed.start = null; ed.lastCell = null;
  changed(false);
}

/* ================================================================ timeline */
function renderTimeline() {
  const s = cur(), box = $('#frames');
  $('#timelinePanel').hidden = s.kind !== 'animation';
  if (s.kind !== 'animation') return;
  box.textContent = '';
  s.frames.forEach((g, i) => {
    const el = document.createElement('div');
    el.className = 'frame-thumb' + (i === state.frame ? ' selected' : '');
    el.dataset.i = i;
    el.draggable = true;
    const cv = document.createElement('canvas');
    drawThumb(cv, g);
    el.append(cv, String(i + 1));
    box.append(el);
  });
  $('#frameCounter').textContent = `Frame ${state.frame + 1} / ${s.frames.length}`;
  const fit = framesThatFit();
  $('#framesInfo').textContent = s.frames.length > fit
    ? `⚠ Too many frames: the badge plays at most ${fit}. Delete ${s.frames.length - fit} to upload.`
    : `${s.frames.length} of max. ${fit} frames`;
  $('.frame-thumb.selected')?.scrollIntoView({block: 'nearest', inline: 'nearest'});
}

function refreshCurrentThumb() {
  const el = $(`.frame-thumb[data-i="${state.frame}"] canvas`);
  if (el && cur().kind === 'animation') drawThumb(el, curGrid());
}

function selectFrame(i) {
  const n = cur().frames.length;
  state.frame = Math.max(0, Math.min(n - 1, i));
  $$('.frame-thumb').forEach(e => e.classList.toggle('selected', Number(e.dataset.i) === state.frame));
  $('#frameCounter').textContent = `Frame ${state.frame + 1} / ${n}`;
  $('.frame-thumb.selected')?.scrollIntoView({block: 'nearest', inline: 'nearest'});
  renderEditor();
}

function setupTimeline() {
  const box = $('#frames');
  let dragFrom = null;
  box.addEventListener('click', e => {
    const t = e.target.closest('.frame-thumb');
    if (t) selectFrame(Number(t.dataset.i));
  });
  box.addEventListener('dragstart', e => {
    const t = e.target.closest('.frame-thumb');
    if (!t) return;
    dragFrom = Number(t.dataset.i);
    e.dataTransfer.effectAllowed = 'move';
  });
  box.addEventListener('dragover', e => {
    const t = e.target.closest('.frame-thumb');
    if (!t || dragFrom === null) return;
    e.preventDefault();
    $$('.frame-thumb.drop-target').forEach(x => x.classList.remove('drop-target'));
    t.classList.add('drop-target');
  });
  box.addEventListener('drop', e => {
    const t = e.target.closest('.frame-thumb');
    if (!t || dragFrom === null) return;
    e.preventDefault();
    const to = Number(t.dataset.i), from = dragFrom;
    dragFrom = null;
    if (to === from) return renderTimeline();
    edit(() => {
      const f = cur().frames, [moved] = f.splice(from, 1);
      f.splice(to, 0, moved);
      state.frame = to;
    }, true);
  });
  box.addEventListener('dragend', () => { dragFrom = null; $$('.frame-thumb.drop-target').forEach(x => x.classList.remove('drop-target')); });
}

/* ================================================================ slots */
function slotSummary(s) {
  if (s.kind === 'animation') return `Animation · ${s.frames.length} frame${s.frames.length > 1 ? 's' : ''}`;
  return `Text / picture · ${MODE_NAMES[s.mode].toLowerCase()}`;
}

function renderSlots() {
  const list = $('#slotList'), slots = state.project.slots;
  list.textContent = '';
  slots.forEach((s, i) => {
    const li = document.createElement('li');
    li.className = 'slot' + (i === state.slot ? ' selected' : '');
    li.dataset.i = i;
    li.innerHTML = `
      <span class="slot-num">${i + 1}</span>
      <span class="slot-name"></span>
      <span class="slot-move">
        <button title="Move up" data-move="-1" ${i === 0 ? 'disabled' : ''}>▲</button>
        <button title="Move down" data-move="1" ${i === slots.length - 1 ? 'disabled' : ''}>▼</button>
        <button title="Delete message" class="slot-del" data-del ${slots.length === 1 ? 'disabled' : ''}>✕</button>
      </span>
      <canvas class="slot-thumb"></canvas>
      <span class="slot-meta">${slotSummary(s)}</span>`;
    $('.slot-name', li).textContent = s.name;
    const preview = s.kind === 'animation' ? s.frames[0] : (gw(s.image) > W ? viewport(s.image, 0) : centerInto(s.image));
    drawThumb($('.slot-thumb', li), preview, 2);
    list.append(li);
  });
  $('#slotCount').textContent = `(${slots.length} of ${INFO.maxMessages})`;
  $('#addSlotBtn').disabled = slots.length >= INFO.maxMessages;
  $('#addSlotBtn').title = slots.length >= INFO.maxMessages ? 'The badge holds at most 8 messages' : '';
}

function deleteSlot(i) {
  const slots = state.project.slots;
  if (slots.length === 1) return;
  if (!confirm(`Delete message ${i + 1} "${slots[i].name}"? This cannot be undone.`)) return;
  slots.splice(i, 1);
  state.history.splice(i, 1);
  selectSlot(Math.min(state.slot > i ? state.slot - 1 : state.slot, slots.length - 1));
  scheduleSave();
}

function showTab(name) {
  $$('.tabs button').forEach(x => x.classList.toggle('active', x.dataset.tab === name));
  $$('[data-tab-body]').forEach(sec => { sec.hidden = sec.dataset.tabBody !== name; });
}

function addSlot(type) {
  const slots = state.project.slots;
  if (slots.length >= INFO.maxMessages) return;
  const slot = newSlot(slots.length, type === 'text' ? 'image' : 'animation');
  slot.name = {text: 'Text', sand: 'Text → sand', life: 'Game of Life', draw: 'Drawing'}[type];
  const only = slots.length === 1 && slots[0];
  const untouched = only && only.name === 'Message 1' && only.frames.length === 1 && isEmpty(only.frames[0]) && isEmpty(only.image);
  if (untouched) { slots[0] = slot; state.history = []; selectSlot(0); }
  else { slots.push(slot); selectSlot(slots.length - 1); }
  scheduleSave();
  if (type === 'text' || type === 'sand') {
    showTab('text');
    $(type === 'sand' ? '#sandBtn' : '#textScrollBtn').scrollIntoView({block: 'center'});
    $('#textInput').focus();
    $('#textInput').select();
  } else if (type === 'life') showTab('life');
  else { showTab('message'); setTool('pen'); }
}

function setupSlots() {
  $('#slotList').addEventListener('click', e => {
    const li = e.target.closest('.slot');
    if (!li) return;
    const i = Number(li.dataset.i);
    if (e.target.closest('[data-del]')) return deleteSlot(i);
    const mv = e.target.closest('[data-move]');
    if (mv) {
      const j = i + Number(mv.dataset.move), slots = state.project.slots;
      [slots[i], slots[j]] = [slots[j], slots[i]];
      [state.history[i], state.history[j]] = [state.history[j], state.history[i]];
      if (state.slot === i) state.slot = j; else if (state.slot === j) state.slot = i;
      return changed(true, false);
    }
    selectSlot(i);
  });
  $('#addSlotBtn').addEventListener('click', () => {
    $('#addMenu').hidden = false;
    $('#addSlotBtn').hidden = true;
  });
  $('#addMenu').addEventListener('click', e => {
    const b = e.target.closest('[data-add]');
    if (!b) return;
    $('#addMenu').hidden = true;
    $('#addSlotBtn').hidden = false;
    if (b.dataset.add !== 'cancel') addSlot(b.dataset.add);
  });
}

function selectSlot(i) {
  state.slot = i;
  state.frame = 0;
  pv.t0 = performance.now();
  renderAll();
}

/* ================================================================ inspector */
function renderInspector() {
  const s = cur();
  $('#slotName').value = s.name;
  $$('#kindSeg button').forEach(b => b.classList.toggle('active', b.dataset.kind === s.kind));
  $('#modeField').hidden = s.kind !== 'image';
  $('#slotMode').value = String(s.mode);
  $('#slotSpeed').value = s.speed;
  $('#speedLabel').textContent = s.kind === 'animation'
    ? `${s.speed} (${INFO.animationFps[s.speed - 1]} fps)` : `${s.speed} of 8`;
  $('#slotBlink').checked = s.blink;
  $('#slotMarquee').checked = s.marquee;
  $('#kindHint').textContent = s.kind === 'animation'
    ? 'A list of 44×11 pictures (frames) played in a loop. Draw them below, or generate them in the Text and Life tabs.'
    : 'One picture, usually text, that can be wider than the display. The badge moves it with the chosen effect.';
  $('#deleteSlotBtn').disabled = state.project.slots.length === 1;
  $('#imageWidthWrap').hidden = s.kind !== 'image';
  $('#imageWidth').value = gw(s.image);
  $('#lifeGens').max = framesThatFit();
}

function setupInspector() {
  $$('.tabs button').forEach(b => b.addEventListener('click', () => showTab(b.dataset.tab)));
  $('#slotName').addEventListener('input', e => { cur().name = e.target.value || `Message ${state.slot + 1}`; renderSlots(); scheduleSave(); });
  $('#deleteSlotBtn').addEventListener('click', () => deleteSlot(state.slot));
  $$('#kindSeg button').forEach(b => b.addEventListener('click', () => {
    const s = cur();
    if (s.kind === b.dataset.kind) return;
    edit(() => {
      if (b.dataset.kind === 'image' && isEmpty(s.image)) s.image = clone(s.frames[state.frame]);
      s.kind = b.dataset.kind;
      state.frame = 0;
    }, true);
  }));
  $('#slotMode').addEventListener('change', e => { cur().mode = Number(e.target.value); pv.t0 = performance.now(); changed(false, false); });
  $('#slotSpeed').addEventListener('input', e => { cur().speed = Number(e.target.value); pv.t0 = performance.now(); changed(false, false); });
  $('#slotBlink').addEventListener('change', e => { cur().blink = e.target.checked; changed(false, false); });
  $('#slotMarquee').addEventListener('change', e => { cur().marquee = e.target.checked; changed(false, false); });
  $('#imageWidth').addEventListener('change', e => {
    const w = Math.max(1, Math.min(1000, Number(e.target.value) || W));
    edit(() => { cur().image = resize(cur().image, w); }, true);
  });
}

/* ---------- Life tab */
function setStamp(grid, label) {
  state.stamp = grid;
  state.stampLabel = label;
  $('#stampToolBtn').disabled = false;
  setTool('stamp');
}

function setupLife() {
  const box = $('#patternGrid');
  PATTERNS.forEach(p => {
    const b = document.createElement('button');
    const cv = document.createElement('canvas');
    const g = patternFromRows(p.rows);
    const sc = Math.max(2, Math.min(6, Math.floor(60 / Math.max(gw(g), g.length))));
    cv.width = gw(g) * sc; cv.height = g.length * sc;
    const ctx = cv.getContext('2d');
    ctx.fillStyle = state.project.ledColor;
    g.forEach((row, y) => row.forEach((v, x) => { if (v) ctx.fillRect(x * sc, y * sc, sc - 1, sc - 1); }));
    b.append(cv, p.name);
    b.className = 'ghost';
    b.addEventListener('click', () => setStamp(g, p.name));
    box.append(b);
  });
  $('#stampRotate').addEventListener('click', () => { if (state.stamp) { state.stamp = rotateCW(state.stamp); renderEditor(); } });
  $('#stampFlip').addEventListener('click', () => { if (state.stamp) { state.stamp = flipH(state.stamp); renderEditor(); } });

  const dl = () => { $('#densityLabel').textContent = Number($('#lifeDensity').value).toFixed(2); };
  $('#lifeDensity').addEventListener('input', dl); dl();

  $('#randomFillBtn').addEventListener('click', () => {
    requireAnimation();
    const rng = mulberry32(seedFrom($('#lifeSeed').value)), d = Number($('#lifeDensity').value);
    edit(() => setCurGrid(Array.from({length: H}, () => Array.from({length: W}, () => (rng() < d ? 1 : 0)))));
  });

  $('#simulateBtn').addEventListener('click', runSimulation);
  $('#gunPresetBtn').addEventListener('click', () => {
    requireAnimation();
    const gun = patternFromRows(PATTERNS.find(p => p.name === 'Glider gun').rows);
    const start = blank();
    gun.forEach((row, y) => row.forEach((v, x) => { start[y][x + 1] = v; }));
    $('#lifeEdges').value = 'open';
    $('#lifeSkip').value = 120;
    $('#lifeGens').value = framesThatFit();
    $('#lifeStopRepeat').checked = true;
    $('#lifeTarget').value = 'replace';
    edit(() => { cur().frames = [start]; state.frame = 0; }, true);
    runSimulation(true);
  });
}

function requireAnimation() {
  if (cur().kind !== 'animation') {
    edit(() => { cur().kind = 'animation'; state.frame = 0; }, true);
  }
}

function runSimulation(skipUndo = false) {
  requireAnimation();
  const s = cur();
  const room = $('#lifeTarget').value === 'replace' ? framesThatFit()
    : $('#lifeTarget').value === 'after' ? framesThatFit() - state.frame
    : framesThatFit() - s.frames.length + 1;
  const gens = Math.max(1, Math.min(Number($('#lifeGens').value) || 1, room));
  const opts = {
    gens,
    skip: Math.max(0, Number($('#lifeSkip').value) || 0),
    wrap: $('#lifeEdges').value === 'wrap',
    stopOnRepeat: $('#lifeStopRepeat').checked,
  };
  const start = clone(curGrid());
  if (isEmpty(start)) {
    $('#lifeResult').textContent = 'The current frame is empty. Draw a start state or place a pattern first.';
    return;
  }
  const {frames, repeated} = simulateLife(start, opts);
  const apply = () => {
    const target = $('#lifeTarget').value;
    if (target === 'replace') { s.frames = frames; state.frame = 0; }
    else if (target === 'after') { s.frames = s.frames.slice(0, state.frame).concat(frames); }
    else { s.frames = s.frames.concat(frames.slice(1)); }
  };
  if (skipUndo === true) { apply(); changed(true); } else edit(apply, true);
  const fit = framesThatFit();
  $('#lifeResult').textContent = `${frames.length} generations` +
    (repeated ? ' – it repeats here, so the loop is seamless.' : '.') +
    (s.frames.length > fit ? ` ⚠ The badge plays at most ${fit} frames.` : '');
  pv.t0 = performance.now();
}

/* ---------- Text tab */
function currentTextGrid() {
  return shiftVert(renderText($('#textInput').value || ' ', $('#textBold').checked), Number($('#textRaise').value) || 0);
}
function updateTextPreview() {
  const g = currentTextGrid();
  drawThumb($('#textPreview'), g, 3);
  const w = gw(g);
  $('#textInfo').textContent = `${w} px wide` + (w > W ? ' – too wide to fit on one screen, best used as scrolling text.' : ' – fits on one screen.');
}
function setupText() {
  ['#textInput', '#textBold', '#textRaise'].forEach(id => $(id).addEventListener('input', updateTextPreview));
  $('#textScrollBtn').addEventListener('click', () => {
    const g = currentTextGrid();
    edit(() => {
      const s = cur();
      s.kind = 'image';
      s.image = g;
      if (s.mode === ANIM_MODE) s.mode = 0;
      if (s.name.startsWith('Message ')) s.name = $('#textInput').value.slice(0, 40) || s.name;
      state.frame = 0;
    }, true);
    pv.t0 = performance.now();
  });
  $('#textStampBtn').addEventListener('click', () => setStamp(currentTextGrid(), 'text'));
  $('#sandBtn').addEventListener('click', () => {
    const textGrid = currentTextGrid();
    const speed = Math.min(8, Math.max(1, Number($('#sandSpeed').value) || 6));
    const {frames, shortened} = sandFrames(centerInto(textGrid), {
      maxFrames: framesThatFit(),
      speed,
      hold: Math.max(0, Number($('#sandHold').value) || 0),
      pile: Math.max(0, Number($('#sandPile').value) || 0),
      rewind: $('#sandRewind').checked,
      seed: seedFrom($('#sandSeed').value),
    });
    edit(() => {
      const s = cur();
      s.kind = 'animation';
      s.frames = frames;
      s.speed = speed;
      state.frame = 0;
      if (s.name.startsWith('Message ')) s.name = `${$('#textInput').value.slice(0, 30)} (sand)`;
    }, true);
    const fit = framesThatFit();
    $('#sandResult').textContent = `${frames.length} of max. ${fit} frames` +
      (shortened ? ' · hold times were shortened to fit (lower speed = longer holds)' : '') +
      (gw(textGrid) > W ? ' · text is wider than the display and got cut off' : '');
    pv.t0 = performance.now();
  });
  updateTextPreview();
}

/* ---------- More tab: image import, colors, project */
let importedImage = null;
function setupMore() {
  const tl = () => { $('#thresholdLabel').textContent = $('#imageThreshold').value; };
  $('#imageThreshold').addEventListener('input', tl); tl();
  $('#imageFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    importedImage = await createImageBitmap(file);
    $('#imageApplyBtn').disabled = false;
  });
  $('#imageApplyBtn').addEventListener('click', () => {
    if (!importedImage) return;
    const img = importedImage, anim = cur().kind === 'animation';
    let w, h;
    if (anim) { const k = Math.min(W / img.width, H / img.height); w = Math.max(1, Math.round(img.width * k)); h = Math.max(1, Math.round(img.height * k)); }
    else { h = H; w = Math.max(1, Math.min(1000, Math.round((img.width * H) / img.height))); }
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const ctx = c.getContext('2d', {willReadFrequently: true});
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(img, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data;
    const thr = Number($('#imageThreshold').value), inv = $('#imageInvert').checked;
    const g = Array.from({length: h}, (_, y) => Array.from({length: w}, (_, x) => {
      const i = (y * w + x) * 4;
      const lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
      return (lum >= thr) !== inv ? 1 : 0;
    }));
    const vpad = Math.floor((H - h) / 2);
    const full = blank(w, H);
    g.forEach((row, y) => { full[y + vpad] = row; });
    edit(() => setCurGrid(anim ? centerInto(full) : full), true);
  });

  $('#ledColor').value = state.project.ledColor;
  $('#ledColor').addEventListener('change', e => {
    state.project.ledColor = e.target.value;
    applyAccent();
    renderAll();
    scheduleSave();
  });

  $('#exportBtn').addEventListener('click', () => {
    const blob = new Blob([serialize(state.project)], {type: 'application/json'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'badge-project.json';
    a.click();
    URL.revokeObjectURL(a.href);
  });
  $('#importFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      state.project = deserialize(await file.text());
      state.history = []; state.slot = 0; state.frame = 0;
      applyAccent(); renderAll(); scheduleSave();
      showStatus('Project imported.', 'ok');
    } catch (err) {
      showStatus(`Import failed: ${err.message}`, 'error');
    }
    e.target.value = '';
  });
  $('#resetBtn').addEventListener('click', () => {
    if (!confirm('Delete all messages and start over? Export first if you want to keep them.')) return;
    state.project = newProject();
    state.history = []; state.slot = 0; state.frame = 0;
    applyAccent(); renderAll(); scheduleSave();
  });
}

function applyAccent() {
  document.documentElement.style.setProperty('--accent', state.project.ledColor);
  $('#ledColor').value = state.project.ledColor;
}

/* ================================================================ toolbar / ops */
function setTool(t) {
  if (t === 'stamp' && !state.stamp) return;
  state.tool = t;
  $$('[data-tool]').forEach(b => b.classList.toggle('active', b.dataset.tool === t));
  renderEditor();
}

const OPS = {
  shiftLeft: () => edit(() => setCurGrid(curGrid().map(r => r.slice(1).concat(r[0])))),
  shiftRight: () => edit(() => setCurGrid(curGrid().map(r => [r[r.length - 1]].concat(r.slice(0, -1))))),
  shiftUp: () => edit(() => { const g = curGrid(); setCurGrid(g.slice(1).concat([g[0]]).map(r => r.slice())); }),
  shiftDown: () => edit(() => { const g = curGrid(); setCurGrid([g[H - 1]].concat(g.slice(0, -1)).map(r => r.slice())); }),
  flipH: () => edit(() => setCurGrid(flipH(curGrid()))),
  flipV: () => edit(() => setCurGrid(flipV(curGrid()))),
  invert: () => edit(() => setCurGrid(curGrid().map(r => r.map(v => 1 - v)))),
  clear: () => edit(() => setCurGrid(blank(gw(curGrid()), H))),
  undo, redo,
  copy: () => { state.clipboard = clone(curGrid()); showStatus('Frame copied.', 'ok', 1200); },
  paste: () => {
    if (!state.clipboard) return;
    edit(() => {
      const w = gw(curGrid());
      setCurGrid(cur().kind === 'animation' ? (gw(state.clipboard) === W ? clone(state.clipboard) : centerInto(state.clipboard)) : resize(clone(state.clipboard), Math.max(w, gw(state.clipboard))));
    }, true);
  },
  addFrame: () => edit(() => { cur().frames.splice(state.frame + 1, 0, blank()); state.frame++; }, true),
  dupFrame: () => edit(() => { cur().frames.splice(state.frame + 1, 0, clone(curGrid())); state.frame++; }, true),
  delFrame: () => edit(() => {
    const f = cur().frames;
    if (f.length === 1) f[0] = blank();
    else { f.splice(state.frame, 1); state.frame = Math.min(state.frame, f.length - 1); }
  }, true),
  delAllFrames: () => {
    const n = cur().frames.length;
    if (n === 1 && isEmpty(cur().frames[0])) return;
    edit(() => { cur().frames = [blank()]; state.frame = 0; }, true);
    showStatus(`Deleted ${n} frame${n > 1 ? 's' : ''}. Press Ctrl+Z to undo.`, 'ok', 5000);
  },
  moveFrameLeft: () => {
    if (state.frame === 0) return;
    edit(() => { const f = cur().frames, i = state.frame; [f[i - 1], f[i]] = [f[i], f[i - 1]]; state.frame--; }, true);
  },
  moveFrameRight: () => {
    const f = cur().frames;
    if (state.frame >= f.length - 1) return;
    edit(() => { const i = state.frame; [f[i + 1], f[i]] = [f[i], f[i + 1]]; state.frame++; }, true);
  },
  reverseFrames: () => edit(() => { cur().frames.reverse(); state.frame = cur().frames.length - 1 - state.frame; }, true),
  pingpong: () => edit(() => {
    const f = cur().frames;
    if (f.length > 2) cur().frames = f.concat(f.slice(1, -1).reverse().map(clone));
  }, true),
};

function setupToolbar() {
  $$('[data-tool]').forEach(b => b.addEventListener('click', () => setTool(b.dataset.tool)));
  $$('[data-op]').forEach(b => b.addEventListener('click', () => OPS[b.dataset.op]()));
  $('#onionToggle').addEventListener('change', e => { state.onion = e.target.checked; renderEditor(); });
  $('#playBtn').addEventListener('click', togglePlay);

  const cv = $('#editorCanvas');
  cv.addEventListener('pointerdown', onPointerDown);
  cv.addEventListener('pointermove', onPointerMove);
  cv.addEventListener('pointerup', onPointerUp);
  cv.addEventListener('pointercancel', onPointerUp);
  cv.addEventListener('pointerleave', () => { if (!ed.drawing) { ed.hover = null; renderEditor(); } });
  cv.addEventListener('contextmenu', e => e.preventDefault());
}

function togglePlay() {
  state.playing = !state.playing;
  pv.t0 = performance.now();
  if (!state.playing && cur().kind === 'animation') selectFrame(pv.idx);
  updatePreviewInfo();
}

function setupKeys() {
  document.addEventListener('keydown', e => {
    if (e.target.closest('input, select, textarea')) return;
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
    const anim = cur().kind === 'animation';
    let handled = true;
    if (ctrl && k === 'z') (e.shiftKey ? redo : undo)();
    else if (ctrl && k === 'y') redo();
    else if (ctrl && k === 'c') OPS.copy();
    else if (ctrl && k === 'v') OPS.paste();
    else if (ctrl) handled = false;
    else if (e.shiftKey && e.key.startsWith('Arrow')) OPS[{ArrowLeft: 'shiftLeft', ArrowRight: 'shiftRight', ArrowUp: 'shiftUp', ArrowDown: 'shiftDown'}[e.key]]();
    else if (k === 'b') setTool('pen');
    else if (k === 'e') setTool('eraser');
    else if (k === 'l') setTool('line');
    else if (k === 'r') setTool('rect');
    else if (k === 'f') setTool('fill');
    else if (k === 'q' && state.stamp) { state.stamp = rotateCW(state.stamp); renderEditor(); }
    else if (k === 'escape') setTool('pen');
    else if (k === 'i') OPS.invert();
    else if (e.key === 'Delete' && e.shiftKey && anim) OPS.delFrame();
    else if (e.key === 'Delete' || e.key === 'Backspace') OPS.clear();
    else if (k === ' ') togglePlay();
    else if (anim && (k === ',' || e.key === 'ArrowLeft')) selectFrame(state.frame - 1);
    else if (anim && (k === '.' || e.key === 'ArrowRight')) selectFrame(state.frame + 1);
    else if (anim && k === 'n') OPS.addFrame();
    else if (anim && k === 'd') OPS.dupFrame();
    else handled = false;
    if (handled) e.preventDefault();
  });
}

/* ================================================================ device & upload */
function showStatus(msg, kind = '', autoHideMs = 0, progress = null) {
  const bar = $('#statusBar');
  bar.hidden = false;
  bar.className = `statusbar ${kind}`;
  $('#statusText').textContent = msg;
  $('.status-progress').hidden = progress === null;
  if (progress !== null) $('#statusFill').style.width = `${progress * 100}%`;
  clearTimeout(showStatus.t);
  if (autoHideMs) showStatus.t = setTimeout(() => { bar.hidden = true; }, autoHideMs);
}

function renderDevices(devices = []) {
  const sel = $('#deviceSelect'), saved = localStorage.getItem(ADDRESS_KEY) || '';
  sel.textContent = '';
  const opts = [['', 'Auto: find the badge on upload']];
  const known = new Set();
  devices.forEach(d => { known.add(d.address); opts.push([d.address, `${d.name || 'Badge'} · ${d.address} · ${d.rssi} dBm`]); });
  if (saved && !known.has(saved)) opts.push([saved, `Saved badge · ${saved}`]);
  opts.push(['__manual', 'Enter address…']);
  for (const [v, t] of opts) sel.add(new Option(t, v));
  sel.value = saved;
}

function setupDevice() {
  renderDevices();
  $('#deviceSelect').addEventListener('change', e => {
    let v = e.target.value;
    if (v === '__manual') {
      v = (prompt('Badge Bluetooth address (e.g. AA:BB:CC:DD:EE:FF):', localStorage.getItem(ADDRESS_KEY) || '') || '').trim().toUpperCase();
      if (v && !/^([0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(v)) { alert('That does not look like a Bluetooth address.'); v = ''; }
    }
    if (v) localStorage.setItem(ADDRESS_KEY, v); else localStorage.removeItem(ADDRESS_KEY);
    renderDevices();
  });
  $('#scanBtn').addEventListener('click', async () => {
    const btn = $('#scanBtn');
    btn.disabled = true;
    showStatus('Scanning for 6 s… press the button on the badge so it becomes visible.', '', 0, null);
    try {
      const res = await fetch('/api/scan');
      if (!res.ok) throw new Error(await res.text());
      const devices = await res.json();
      if (devices.length && !localStorage.getItem(ADDRESS_KEY)) localStorage.setItem(ADDRESS_KEY, devices[0].address);
      renderDevices(devices);
      showStatus(devices.length ? `Found ${devices.length} badge${devices.length > 1 ? 's' : ''}.` : 'No badge found. Press its button and scan again.',
        devices.length ? 'ok' : 'error', devices.length ? 3000 : 0);
    } catch (err) {
      showStatus(`Scan failed: ${err.message}`, 'error');
    } finally {
      btn.disabled = false;
    }
  });
}

function buildMessages() {
  return state.project.slots.map(s => (s.kind === 'animation'
    ? {kind: 'animation', frames: s.frames.map(toRows), speed: s.speed, blink: s.blink, marquee: s.marquee}
    : {kind: 'image', image: toRows(s.image), mode: s.mode, speed: s.speed, blink: s.blink, marquee: s.marquee}));
}

const up = {ws: null, timer: null};

function uploadStep(step, failed = false) {
  const order = ['wait', 'send', 'done'], idx = order.indexOf(step);
  $$('.steps li').forEach(li => {
    const i = order.indexOf(li.dataset.step);
    li.className = i < idx ? 'done' : i === idx ? (failed ? 'failed' : step === 'done' ? 'done' : 'active') : '';
  });
}

function uploadFinished(kind, message = '') {
  clearInterval(up.timer);
  state.uploading = false;
  updateMemory();
  $('#uploadCancel').hidden = true;
  $('#uploadClose').hidden = false;
  $('#uploadRetry').hidden = kind !== 'error';
  $('#uploadError').hidden = kind !== 'error';
  $('#uploadError').textContent = message;
  if (up.ws) { up.ws.onclose = null; up.ws.close(); up.ws = null; }
}

function upload() {
  if (state.uploading) return;
  state.uploading = true;
  updateMemory();
  $('#uploadModal').hidden = false;
  $('#uploadError').hidden = true;
  $('#uploadCancel').hidden = false;
  $('#uploadRetry').hidden = true;
  $('#uploadClose').hidden = true;
  $('#uploadFill').style.width = '0';
  $('#sendText').textContent = 'Keep the badge close to the computer.';
  const n = state.project.slots.length;
  $('#doneText').textContent = n > 1
    ? `The badge now shows message 1. Press its button until "M1-8" appears to loop through all ${n} messages.`
    : 'The badge now shows your message.';
  uploadStep('wait');

  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = (up.ws = new WebSocket(`${proto}://${location.host}/api/ws`));
  ws.onopen = () => ws.send(JSON.stringify({type: 'upload', address: localStorage.getItem(ADDRESS_KEY) || null, messages: buildMessages()}));
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.type === 'waiting') {
      let left = m.seconds;
      const intro = m.reason ? `${m.reason} Wait until the badge shows its normal display, then press the button. (Attempt ${m.round} of 3)` : 'Hold it until the Bluetooth symbol appears.';
      uploadStep('wait');
      $('#uploadFill').style.width = '0';
      const tick = () => { $('#waitText').textContent = `${intro} Waiting for the badge… ${left--} s`; };
      tick();
      clearInterval(up.timer);
      up.timer = setInterval(() => { if (left >= 0) tick(); }, 1000);
    } else if (m.type === 'connecting') {
      clearInterval(up.timer);
      $('#waitText').textContent = `Badge found (${m.address}).`;
      if (!localStorage.getItem(ADDRESS_KEY)) { localStorage.setItem(ADDRESS_KEY, m.address); renderDevices(); }
      uploadStep('send');
      $('#sendText').textContent = 'Connecting… keep the badge close to the computer.';
    } else if (m.type === 'progress') {
      uploadStep('send');
      $('#uploadFill').style.width = `${(m.sent / m.total) * 100}%`;
      const secs = Math.ceil(((m.total - m.sent) / 16) * 0.13);
      $('#sendText').textContent = `${Math.round((m.sent / m.total) * 100)} % · about ${secs} s left`;
    } else if (m.type === 'done') {
      $('#uploadFill').style.width = '100%';
      uploadStep('done');
      uploadFinished('done');
    } else if (m.type === 'cancelled') {
      uploadFinished('cancelled');
      $('#uploadModal').hidden = true;
    } else if (m.type === 'error') {
      const step = $('.steps li.active')?.dataset.step || 'wait';
      uploadStep(step, true);
      uploadFinished('error', m.message);
    }
  };
  ws.onclose = () => {
    if (state.uploading) uploadFinished('error', 'Lost the connection to the Badge Studio server. Is it still running?');
  };
}

function setupUpload() {
  $('#uploadBtn').addEventListener('click', upload);
  $('#uploadCancel').addEventListener('click', () => {
    if (up.ws?.readyState === WebSocket.OPEN) up.ws.send(JSON.stringify({type: 'cancel'}));
    uploadFinished('cancelled');
    $('#uploadModal').hidden = true;
  });
  $('#uploadClose').addEventListener('click', () => { $('#uploadModal').hidden = true; });
  $('#uploadRetry').addEventListener('click', upload);
}

/* ================================================================ render orchestration */
function changedLight() {
  renderEditor();
  refreshCurrentThumb();
  scheduleSave();
}

/** Content or settings changed. structural: frame list or kind changed. */
function changed(structural = false, content = true) {
  if (content) renderEditor();
  if (structural) renderTimeline(); else refreshCurrentThumb();
  renderSlots();
  renderInspector();
  updateMemory();
  updatePreviewInfo();
  pv.lastKey = '';
  scheduleSave();
}

function renderAll() {
  renderEditor();
  renderTimeline();
  renderSlots();
  renderInspector();
  updateMemory();
  updatePreviewInfo();
  updateTextPreview();
  pv.lastKey = '';
}

/* ================================================================ boot */
async function boot() {
  INFO = await (await fetch('/api/info')).json();
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    state.project = saved ? deserialize(saved) : newProject();
    if (!saved) $('#explainer').open = true;
  } catch {
    state.project = newProject();
  }
  applyAccent();
  setupToolbar();
  setupTimeline();
  setupSlots();
  setupInspector();
  setupLife();
  setupText();
  setupMore();
  setupDevice();
  setupKeys();
  setupUpload();
  $('#statusClose').addEventListener('click', () => { $('#statusBar').hidden = true; });
  window.addEventListener('resize', () => { renderEditor(); pv.lastKey = ''; });
  setTool('pen');
  renderAll();
  requestAnimationFrame(previewTick);
}

boot().catch(err => {
  document.body.innerHTML = `<p style="padding:24px">Could not start Badge Studio: ${err.message}. Is the server running (<code>uv run badge-web</code>)?</p>`;
});
