'use strict';
/* Badge Studio: timeline editor and uploader for 11x44 Badge Magic LED badges.
 * Frames of animations are compiled by the server (/api/render, badge_magic/timeline.py). */

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const W = 44, H = 11;
const STORAGE_KEY = 'badge-studio-project-v1';
const ADDRESS_KEY = 'badge-studio-address';
const MAX_UNDO = 100;
const SCROLL_PPS = [4, 6, 8, 11, 15, 20, 26, 32]; // rough px/s of the badge's own scroll effects
const MODE_NAMES = {0: 'Scroll left', 1: 'Scroll right', 2: 'Scroll up', 3: 'Scroll down', 4: 'Fixed', 6: 'Snowflake', 7: 'Picture', 8: 'Laser'};
const CLIP_INFO = {
  text: {icon: 'Aa', name: 'Text', color: '#5e9eff'},
  drawing: {icon: '✎', name: 'Drawing', color: '#ff9f0a'},
  life: {icon: '✦', name: 'Game of Life', color: '#30d158'},
  hold: {icon: '⏸', name: 'Pause', color: '#8e8e93'},
};
const TRANS_INFO = {
  cut: ['✂', 'Cut', 'Switch instantly.'],
  wipe: ['▶', 'Wipe', 'The new picture wipes over the old one.'],
  push: ['⇥', 'Push', 'The old picture slides out, the new one slides in.'],
  dissolve: ['▒', 'Dissolve', 'Random pixels switch over.'],
  sand: ['⏳', 'Sand', 'The old picture falls down like sand.'],
  morph: ['⤳', 'Morph', 'Lit pixels travel to their place in the new picture.'],
  life: ['✦', 'Life', 'The old picture evolves as Game of Life, then cuts.'],
  blinds: ['☰', 'Blinds', 'Horizontal stripes switch over.'],
  iris: ['◎', 'Iris', 'A circle opens to the new picture.'],
  flash: ['✸', 'Flash', 'An inverted flash between the pictures.'],
};
const MOTIONS = {still: 'Still', scroll_in: 'Scroll in and stop', scroll_through: 'Scroll through', typewriter: 'Typewriter'};

let INFO = null;

/* ================================================================ grids & helpers */
const blank = (w = W, h = H) => Array.from({length: h}, () => new Array(w).fill(0));
const clone = g => g.map(r => r.slice());
const gw = g => g[0].length;
const toRows = g => g.map(r => r.join(''));
const fromRows = rows => rows.map(r => [...r].map(c => (c === '1' ? 1 : 0)));
const gridKey = g => g.map(r => r.join('')).join('|');
const isEmpty = g => g.every(r => r.every(v => !v));
const uid = () => Math.random().toString(36).slice(2, 10);
const randSeed = () => Math.floor(Math.random() * 1e9);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const fps = slot => INFO.animationFps[slot.speed - 1];

function resize(g, w) {
  return g.map(r => (r.length >= w ? r.slice(0, w) : r.concat(new Array(w - r.length).fill(0))));
}
function centerInto(src, width = W) {
  const out = blank(width, H), off = Math.floor((width - gw(src)) / 2);
  for (let y = 0; y < Math.min(H, src.length); y++) {
    for (let x = 0; x < gw(src); x++) if (src[y][x] && x + off >= 0 && x + off < width) out[y][x + off] = 1;
  }
  return out;
}
function viewport(img, x0) {
  return Array.from({length: H}, (_, y) => Array.from({length: W}, (_, c) => {
    const sx = x0 + c;
    return sx >= 0 && sx < gw(img) ? img[y][sx] : 0;
  }));
}
function rotateCW(p) {
  const h = p.length, w = gw(p);
  return Array.from({length: w}, (_, y) => Array.from({length: h}, (_, x) => p[h - 1 - x][y]));
}
const flipH = g => g.map(r => r.slice().reverse());
const flipV = g => g.slice().reverse().map(r => r.slice());
const patternFromRows = rows => rows.map(r => [...r].map(c => (c === '#' ? 1 : 0)));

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
  if (!s) return randSeed();
  if (/^-?\d+$/.test(s)) return Number(s) >>> 0;
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.codePointAt(0), 16777619);
  return h >>> 0;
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

/* ================================================================ model */
const state = {
  project: null,
  slot: 0,
  sel: {kind: 'clip', index: 0}, // clip | transition | loop
  drawFrame: 0,
  tool: 'pen', stamp: null, stampLabel: '',
  onion: true, playing: true, pausedFrame: null,
  clipboard: null, history: [], uploading: false,
};
const compiled = new WeakMap(); // slot -> {frames, segments, error}
const pending = new Map();      // slot -> {timer, seq, promise}

function newTransition(type = 'cut') {
  return {type, direction: 'left', frames: INFO.transitionFrames[type] || 4, seed: randSeed()};
}
function newClip(type) {
  const base = {id: uid(), type, transition: newTransition('cut')};
  if (type === 'text') return {...base, text: 'Hello', bold: false, raise: 0, motion: 'still', step: 3, hold: 8};
  if (type === 'drawing') return {...base, frames: [blank()]};
  if (type === 'life') return {...base, start: 'previous', grid: blank(), generations: 20, wrap: true, skip: 0, stop_on_repeat: true, density: 0.25, seed: ''};
  return {...base, frames: 6};
}
function newAnimation(name, clips, loop = null, speed = 4) {
  return {name, kind: 'animation', speed, blink: false, marquee: false, timeline: {clips, loop}};
}
function newTicker(name = 'Scrolling text') {
  return {name, kind: 'ticker', speed: 4, mode: 0, blink: false, marquee: false, text: 'Hello badge!', bold: false, raise: 0, image: blank(1, H), custom: false};
}
function randomGrid(density, seed) {
  const rng = mulberry32(seed);
  return Array.from({length: H}, () => Array.from({length: W}, () => (rng() < density ? 1 : 0)));
}
function template(type) {
  if (type === 'ticker') return newTicker();
  if (type === 'sand') {
    const text = Object.assign(newClip('text'), {text: 'Hello', hold: 12});
    const pile = Object.assign(newClip('hold'), {frames: 6, transition: {...newTransition('sand'), frames: 14}});
    return newAnimation('Text → sand', [text, pile], newTransition('morph'), 6);
  }
  if (type === 'life') {
    const life = Object.assign(newClip('life'), {start: 'own', grid: randomGrid(0.25, randSeed()), generations: 40});
    return newAnimation('Game of Life', [life], null, 5);
  }
  if (type === 'gun') {
    const gun = patternFromRows(PATTERNS.find(p => p.name === 'Glider gun').rows), grid = blank();
    gun.forEach((row, y) => row.forEach((v, x) => { grid[y][x + 1] = v; }));
    const life = Object.assign(newClip('life'), {start: 'own', grid, generations: 30, wrap: false, skip: 120});
    return newAnimation('Glider gun', [life], null, 3);
  }
  return newAnimation('Animation', [newClip('text')]);
}
function newProject() {
  return {version: 3, ledColor: '#ff3b30', slots: [newAnimation('Message 1', [newClip('text')])]};
}

const cur = () => state.project.slots[state.slot];
const clips = () => cur().timeline?.clips || [];
const selClip = () => (state.sel.kind === 'clip' ? clips()[state.sel.index] : null);

/* ---------- (de)serialization: grids <-> row strings */
function slotToJSON(s) {
  const o = JSON.parse(JSON.stringify(s, (k, v) => v));
  if (s.kind === 'ticker') o.image = toRows(s.image);
  else {
    o.timeline.clips = s.timeline.clips.map(c => {
      const j = {...c};
      if (c.type === 'drawing') j.frames = c.frames.map(toRows);
      if (c.type === 'life') j.grid = toRows(c.grid);
      return j;
    });
  }
  return o;
}
function validGrid(g, w = W) { return Array.isArray(g) && g.length === H && g.every(r => r.length === (w ?? r.length)); }
function slotFromJSON(o, i) {
  // v1/v2 projects: frames/image without a timeline
  if (o.kind === 'image') {
    const t = newTicker(o.name || `Message ${i + 1}`);
    const img = o.image ? fromRows(o.image) : null;
    return Object.assign(t, {speed: o.speed || 4, mode: o.mode ?? 0, blink: !!o.blink, marquee: !!o.marquee, text: '', custom: true, image: img && validGrid(img, null) ? img : blank()});
  }
  if (o.kind === 'animation' && !o.timeline) {
    const frames = (o.frames || []).map(fromRows).filter(g => validGrid(g));
    const c = Object.assign(newClip('drawing'), {frames: frames.length ? frames : [blank()]});
    return Object.assign(newAnimation(o.name || `Message ${i + 1}`, [c]), {speed: o.speed || 4, blink: !!o.blink, marquee: !!o.marquee});
  }
  if (o.kind === 'ticker') {
    const t = Object.assign(newTicker(), o);
    t.image = o.image ? fromRows(o.image) : blank(1, H);
    if (!validGrid(t.image, null)) t.image = blank(1, H);
    return t;
  }
  const s = Object.assign(newAnimation(`Message ${i + 1}`, []), o);
  s.timeline = {clips: [], loop: o.timeline?.loop || null};
  for (const c of o.timeline?.clips || []) {
    if (!CLIP_INFO[c.type]) continue;
    const clip = Object.assign(newClip(c.type), c, {id: c.id || uid()});
    if (c.type === 'drawing') {
      clip.frames = (c.frames || []).map(fromRows).filter(g => validGrid(g));
      if (!clip.frames.length) clip.frames = [blank()];
    }
    if (c.type === 'life') clip.grid = c.grid ? fromRows(c.grid) : blank();
    s.timeline.clips.push(clip);
  }
  if (!s.timeline.clips.length) s.timeline.clips.push(newClip('text'));
  s.speed = Math.min(8, Math.max(1, Number(s.speed) || 4));
  return s;
}
function serialize(p) {
  return JSON.stringify({version: 3, ledColor: p.ledColor, slots: p.slots.map(slotToJSON)});
}
function deserialize(text) {
  const raw = JSON.parse(text);
  if (!raw || !Array.isArray(raw.slots)) throw new Error('not a Badge Studio project');
  const kept = raw.slots.filter(s => s.enabled !== false).slice(0, INFO.maxMessages);
  const slots = (kept.length ? kept : raw.slots.slice(0, 1)).map(slotFromJSON);
  return {version: 3, ledColor: raw.ledColor || '#ff3b30', slots: slots.length ? slots : newProject().slots};
}
let saveTimer = null;
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try { localStorage.setItem(STORAGE_KEY, serialize(state.project)); } catch { /* quota */ }
  }, 300);
}

/* ---------- undo / redo (per message) */
function hist() { return (state.history[state.slot] ||= {undo: [], redo: []}); }
function snapshot() { return JSON.stringify({slot: slotToJSON(cur()), sel: state.sel, drawFrame: state.drawFrame}); }
function restore(snap) {
  const d = JSON.parse(snap), s = cur();
  const restored = slotFromJSON(d.slot, state.slot);
  for (const k of Object.keys(s)) delete s[k];
  Object.assign(s, restored); // keep object identity
  state.sel = d.sel;
  state.drawFrame = d.drawFrame;
  fixSelection();
}
function pushUndo() {
  const h = hist(), snap = snapshot();
  if (h.undo[h.undo.length - 1] === snap) return;
  h.undo.push(snap);
  if (h.undo.length > MAX_UNDO) h.undo.shift();
  h.redo = [];
}
function undo() { const h = hist(); if (!h.undo.length) return; h.redo.push(snapshot()); restore(h.undo.pop()); changed(); }
function redo() { const h = hist(); if (!h.redo.length) return; h.undo.push(snapshot()); restore(h.redo.pop()); changed(); }
function edit(fn) { pushUndo(); fn(); changed(); }

/* ================================================================ compile (server) */
function timelineJSON(s) { return slotToJSON(s).timeline; }

function scheduleCompile(s = cur(), delay = 120) {
  if (s.kind !== 'animation') return Promise.resolve();
  const p = pending.get(s) || {seq: 0};
  clearTimeout(p.timer);
  p.promise = new Promise(resolve => {
    p.timer = setTimeout(async () => {
      const seq = ++p.seq;
      if (s === cur()) $('#budgetText').textContent = 'Computing frames…';
      try {
        const res = await fetch('/api/render', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({timeline: timelineJSON(s)})});
        const data = await res.json();
        if (seq !== p.seq) return resolve();
        if (!res.ok) compiled.set(s, {frames: compiled.get(s)?.frames || [blank()], segments: compiled.get(s)?.segments || [], error: data.detail || 'error'});
        else compiled.set(s, {frames: data.frames.map(fromRows), segments: data.segments, error: null});
      } catch (err) {
        compiled.set(s, {frames: [blank()], segments: [], error: err.message});
      }
      if (s === cur()) { renderTimeline(); updatePreviewInfo(); pv.lastKey = ''; }
      renderSlots();
      updateMemory();
      resolve();
    }, delay);
  });
  pending.set(s, p);
  return p.promise;
}

const textImageTimers = new WeakMap();
function scheduleTextImage(s = cur()) {
  if (s.kind !== 'ticker' || s.custom) return;
  clearTimeout(textImageTimers.get(s));
  textImageTimers.set(s, setTimeout(async () => {
    const res = await fetch('/api/text-image', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: s.text || ' ', bold: s.bold, raise: s.raise})});
    s.image = fromRows((await res.json()).rows);
    if (s === cur()) { renderEditor(); pv.lastKey = ''; updatePreviewInfo(); }
    renderSlots(); updateMemory(); scheduleSave();
  }, 100));
}

/* ================================================================ memory & budget */
function slotFrames(s) { return compiled.get(s)?.frames || []; }
function slotBytes(s) {
  if (s.kind === 'animation') return slotFrames(s).length * (INFO.frameWidth / 8) * H;
  return Math.ceil(gw(s.image) / 8) * H;
}
function usedBytes() {
  return Math.ceil((64 + state.project.slots.reduce((a, s) => a + slotBytes(s), 0)) / 64) * 64;
}
function framesLimit() {
  const others = state.project.slots.filter(s => s !== cur()).reduce((a, s) => a + slotBytes(s), 0);
  return Math.max(1, Math.min(INFO.maxAnimationFrames, Math.floor((INFO.maxBytes - 64 - others) / ((INFO.frameWidth / 8) * H))));
}
function problems() {
  const out = [];
  state.project.slots.forEach((s, i) => {
    if (s.kind !== 'animation') return;
    const c = compiled.get(s);
    if (c?.error) out.push(`Message ${i + 1}: ${c.error}`);
    else if (slotFrames(s).length > INFO.maxAnimationFrames) out.push(`Message ${i + 1} has ${slotFrames(s).length} frames; the badge plays at most ${INFO.maxAnimationFrames}.`);
  });
  if (usedBytes() > INFO.maxBytes) out.push('All messages together are too large for the badge memory.');
  return out;
}
function updateMemory() {
  const used = usedBytes(), probs = problems();
  $('#memFill').style.width = `${Math.min(100, (used / INFO.maxBytes) * 100)}%`;
  $('#memText').textContent = `${used} / ${INFO.maxBytes} B`;
  $('.memory').classList.toggle('over', used > INFO.maxBytes);
  $('#uploadBtn').disabled = state.uploading || probs.length > 0;
  $('#uploadBtn').title = probs.length ? probs.join('\n') : `Upload all ${state.project.slots.length} message(s) to the badge`;
}

/* ================================================================ LED rendering */
const ledSprites = {};
function ledSprite(color, size) {
  const key = `${color}-${size}`;
  if (ledSprites[key]) return ledSprites[key];
  const c = document.createElement('canvas');
  c.width = c.height = size * 2;
  const x = c.getContext('2d'), grd = x.createRadialGradient(size, size, 0, size, size, size);
  grd.addColorStop(0, '#fff'); grd.addColorStop(0.18, color); grd.addColorStop(0.42, color + 'aa'); grd.addColorStop(1, color + '00');
  x.fillStyle = grd; x.fillRect(0, 0, size * 2, size * 2);
  return (ledSprites[key] = c);
}
function drawLeds(canvas, g) {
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
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (g[y][x]) ctx.drawImage(spr, x * pitch - pitch / 2, y * pitch - pitch / 2, pitch * 2, pitch * 2);
  }
  ctx.globalCompositeOperation = 'source-over';
}
function drawThumb(canvas, g, scale = 2) {
  const w = gw(g);
  if (canvas.width !== w * scale) { canvas.width = w * scale; canvas.height = H * scale; }
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#000'; ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = state.project.ledColor;
  for (let y = 0; y < H; y++) for (let x = 0; x < w; x++) if (g[y][x]) ctx.fillRect(x * scale, y * scale, scale, scale);
}

/* ================================================================ preview */
const pv = {t0: performance.now(), lastKey: '', idx: 0};

function tickerFrame(s, t) {
  const img = s.image, iw = gw(img), step = Math.floor(t * SCROLL_PPS[s.speed - 1]);
  const fixed = () => (iw <= W ? centerInto(img) : viewport(img, 0));
  switch (s.mode) {
    case 0: return viewport(img, (step % (iw + W)) - W);
    case 1: return viewport(img, iw - 1 - (step % (iw + W)));
    case 2: case 3: {
      const base = fixed(), o = Math.floor(step / 2) % (2 * H + 1), shift = s.mode === 2 ? H - o : o - H;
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
  const s = cur(), t = (now - pv.t0) / 1000;
  let g;
  if (s.kind === 'animation') {
    const frames = slotFrames(s);
    if (!frames.length) g = blank();
    else {
      pv.idx = state.playing ? Math.floor(t * fps(s)) % frames.length : Math.min(state.pausedFrame ?? 0, frames.length - 1);
      g = frames[pv.idx];
    }
  } else g = state.playing ? tickerFrame(s, t) : (gw(s.image) <= W ? centerInto(s.image) : viewport(s.image, 0));
  if (state.playing && s.blink && Math.floor(t * 2) % 2) g = blank();
  if (s.marquee) g = applyMarquee(g, state.playing ? t : 0);
  const key = `${state.project.ledColor}|${$('#previewCanvas').clientWidth}|${gridKey(g)}|${pv.idx}`;
  if (key !== pv.lastKey) {
    drawLeds($('#previewCanvas'), g);
    pv.lastKey = key;
    if (s.kind === 'animation') {
      $$('.film.playing').forEach(e => e.classList.remove('playing'));
      $(`.film[data-i="${pv.idx}"]`)?.classList.add('playing');
    }
  }
  requestAnimationFrame(previewTick);
}
function updatePreviewInfo() {
  const s = cur();
  let txt;
  if (s.kind === 'animation') {
    const n = slotFrames(s).length;
    txt = `${n} frame${n === 1 ? '' : 's'} · ${fps(s)} fps · loop ${(n / fps(s)).toFixed(1)} s`;
    if (!state.playing) txt = `Paused at frame ${(state.pausedFrame ?? 0) + 1} · ${txt}`;
  } else {
    txt = `${MODE_NAMES[s.mode]} · ${gw(s.image)} px wide · speed approximated`;
  }
  $('#previewInfo').textContent = txt;
  $('#playBtn').textContent = state.playing ? '❚❚ Pause' : '▶ Play';
}
function togglePlay(forceFrame) {
  if (forceFrame !== undefined) { state.playing = false; state.pausedFrame = forceFrame; }
  else {
    state.playing = !state.playing;
    if (!state.playing) state.pausedFrame = pv.idx;
  }
  pv.t0 = performance.now(); pv.lastKey = '';
  updatePreviewInfo();
}

/* ================================================================ timeline UI */
function segmentFor(kind, index) {
  return (compiled.get(cur())?.segments || []).filter(s => s.kind === kind && s.index === index);
}
function clipFrameCount(i) { return segmentFor('clip', i).reduce((a, s) => a + s.length, 0); }
function transFrameCount(i) { return segmentFor('transition', i).reduce((a, s) => a + s.length, 0); }

function clipLabel(c) {
  if (c.type === 'text') return `Aa “${c.text || ' '}”`;
  if (c.type === 'life') return `✦ Life${c.start === 'previous' ? ' (from previous)' : ''}`;
  return `${CLIP_INFO[c.type].icon} ${CLIP_INFO[c.type].name}`;
}
function transChip(t, attrs, selected, frames, loop = false) {
  const active = t && t.type !== 'cut';
  const [icon, name] = TRANS_INFO[active ? t.type : 'cut'];
  const label = active ? `<b>${loop ? '↺ ' : ''}${icon}</b><span>${name} · ${frames}</span>`
    : `<b>${loop ? '↺ ' : ''}＋</b><span>${loop ? 'Loop transition' : 'Transition'}</span>`;
  const title = loop ? 'Transition from the last clip back to the first' : 'Transition between these clips';
  return `<button class="trans ${active ? 'active-kind' : ''} ${selected ? 'selected' : ''}" ${attrs} title="${title}. Click to ${active ? 'change' : 'add'}.">${label}</button>`;
}

function renderTimeline() {
  const s = cur();
  $('#timelinePanel').hidden = s.kind !== 'animation';
  if (s.kind !== 'animation') return;
  const c = compiled.get(s), frames = slotFrames(s), limit = framesLimit();
  const strip = $('#clipStrip');
  let html = '';
  s.timeline.clips.forEach((clip, i) => {
    if (i > 0) html += transChip(clip.transition, `data-trans="${i}"`, state.sel.kind === 'transition' && state.sel.index === i, transFrameCount(i));
    const sel = state.sel.kind === 'clip' && state.sel.index === i;
    const del = s.timeline.clips.length > 1 ? `<button class="clip-del" data-del-clip="${i}" title="Delete this clip (Ctrl+Z undoes)">✕</button>` : '';
    html += `<div class="clip ${sel ? 'selected' : ''}" data-clip="${i}" data-type="${clip.type}" draggable="true">${del}
      <span class="clip-title">${esc(clipLabel(clip))}</span>
      <canvas></canvas>
      <span class="clip-meta">${clipFrameCount(i)} frames</span></div>`;
  });
  html += transChip(s.timeline.loop, 'data-loop="1"', state.sel.kind === 'loop', segmentFor('loop', -1).reduce((a, x) => a + x.length, 0), true);
  strip.innerHTML = html;
  $$('.clip', strip).forEach(el => {
    const seg = segmentFor('clip', Number(el.dataset.clip))[0];
    drawThumb($('canvas', el), seg ? frames[seg.start] : blank());
  });

  // budget
  const n = frames.length, over = n > limit;
  $('#budgetFill').style.width = `${Math.min(100, (n / limit) * 100)}%`;
  $('#budgetText').textContent = c?.error ? `⚠ ${c.error}` : over ? `${n} / ${limit} frames – too long for the badge` : `${n} / ${limit} frames`;
  $('#budget').classList.toggle('over', over || !!c?.error);

  // filmstrip
  const film = $('#filmstrip'), segs = c?.segments || [];
  film.textContent = '';
  frames.forEach((g, i) => {
    const seg = segs.find(x => i >= x.start && i < x.start + x.length);
    const el = document.createElement('div');
    el.className = 'film' + (i >= limit ? ' over' : '');
    el.dataset.i = i;
    const clipType = seg?.kind === 'clip' ? s.timeline.clips[seg.index]?.type : null; // segments may lag behind edits
    const color = !seg ? '' : clipType ? CLIP_INFO[clipType].color : '#555a66';
    el.style.setProperty('--seg', color);
    const cv = document.createElement('canvas');
    drawThumb(cv, g, 1);
    el.append(cv, String(i + 1));
    film.append(el);
  });
}

function setupTimeline() {
  const strip = $('#clipStrip');
  let dragFrom = null;
  strip.addEventListener('click', e => {
    const d = e.target.closest('[data-del-clip]');
    if (d) { e.stopPropagation(); return deleteClip(Number(d.dataset.delClip)); }
    const c = e.target.closest('[data-clip]'), t = e.target.closest('[data-trans]'), l = e.target.closest('[data-loop]');
    if (c) select({kind: 'clip', index: Number(c.dataset.clip)});
    else if (t) select({kind: 'transition', index: Number(t.dataset.trans)});
    else if (l) select({kind: 'loop', index: -1});
  });
  strip.addEventListener('dragstart', e => {
    const c = e.target.closest('[data-clip]');
    if (!c) return;
    dragFrom = Number(c.dataset.clip);
    e.dataTransfer.effectAllowed = 'move';
  });
  strip.addEventListener('dragover', e => {
    const c = e.target.closest('[data-clip]');
    if (!c || dragFrom === null) return;
    e.preventDefault();
    $$('.clip.drop-target').forEach(x => x.classList.remove('drop-target'));
    c.classList.add('drop-target');
  });
  strip.addEventListener('drop', e => {
    const c = e.target.closest('[data-clip]');
    if (!c || dragFrom === null) return;
    e.preventDefault();
    const to = Number(c.dataset.clip), from = dragFrom;
    dragFrom = null;
    if (to !== from) edit(() => moveClip(from, to));
    else renderTimeline();
  });
  strip.addEventListener('dragend', () => { dragFrom = null; $$('.clip.drop-target').forEach(x => x.classList.remove('drop-target')); });

  $('#addClipBtn').addEventListener('click', () => { $('#addClipMenu').hidden = !$('#addClipMenu').hidden; });
  $('#addClipMenu').addEventListener('click', e => {
    const b = e.target.closest('[data-clip]');
    if (!b) return;
    $('#addClipMenu').hidden = true;
    if (b.dataset.clip !== 'cancel') addClip(b.dataset.clip);
  });
  $('#filmstrip').addEventListener('click', e => {
    const f = e.target.closest('.film');
    if (!f) return;
    const i = Number(f.dataset.i);
    togglePlay(i);
    const seg = (compiled.get(cur())?.segments || []).find(x => i >= x.start && i < x.start + x.length);
    if (seg) {
      const sel = seg.kind === 'loop' ? {kind: 'loop', index: -1} : {kind: seg.kind, index: seg.index};
      if (seg.kind === 'clip' && clips()[seg.index]?.type === 'drawing') state.drawFrame = Math.min(i - seg.start, clips()[seg.index].frames.length - 1);
      select(sel, true);
    }
  });
}

function moveClip(from, to) {
  const list = clips(), [c] = list.splice(from, 1);
  list.splice(to, 0, c);
  state.sel = {kind: 'clip', index: to};
}
function addClip(type) {
  const at = state.sel.kind === 'loop' ? clips().length : state.sel.index + 1;
  edit(() => {
    const c = newClip(type);
    if (type === 'drawing') {
      const frames = slotFrames(cur()), seg = segmentFor('clip', at - 1).at(-1);
      if (seg) c.frames = [clone(frames[seg.start + seg.length - 1])]; // continue from the previous picture
    }
    clips().splice(at, 0, c);
    state.sel = {kind: 'clip', index: at};
    state.drawFrame = 0;
  });
}
function deleteClip(i) {
  if (clips().length === 1) return;
  edit(() => { clips().splice(i, 1); state.sel = {kind: 'clip', index: Math.min(i, clips().length - 1)}; });
}
function fixSelection() {
  const n = clips().length;
  if (cur().kind !== 'animation') { state.sel = {kind: 'clip', index: 0}; return; }
  if (state.sel.kind === 'transition' && (state.sel.index < 1 || state.sel.index >= n)) state.sel = {kind: 'clip', index: 0};
  if (state.sel.kind === 'clip' && state.sel.index >= n) state.sel = {kind: 'clip', index: n - 1};
  const c = selClip();
  if (c?.type === 'drawing') state.drawFrame = Math.max(0, Math.min(state.drawFrame, c.frames.length - 1));
}
function select(sel, keepPreview = false) {
  state.sel = sel;
  if (!keepPreview) state.drawFrame = 0;
  fixSelection();
  renderTimeline(); renderEditorPanel(); renderInspector();
}

/* ================================================================ editor */
/** The picture the pixel editor works on, or null. */
function editorTarget() {
  const s = cur();
  if (s.kind === 'ticker') return {get: () => s.image, set: g => { s.image = g; s.custom = true; }, wide: true};
  const c = selClip();
  if (c?.type === 'drawing') return {get: () => c.frames[state.drawFrame], set: g => { c.frames[state.drawFrame] = g; }};
  if (c?.type === 'life' && c.start === 'own') return {get: () => c.grid, set: g => { c.grid = g; }};
  return null;
}
const curGrid = () => editorTarget()?.get();
function setCurGrid(g) { editorTarget()?.set(g); }

const ed = {cs: 16, drawing: false, value: 1, start: null, hover: null, lastCell: null, shift: false};

function renderEditorPanel() {
  const s = cur(), target = editorTarget(), c = selClip();
  $('#editorPanel').hidden = !target;
  if (!target) return;
  const drawing = c?.type === 'drawing' && s.kind === 'animation';
  $('#drawingFrames').hidden = !drawing;
  $('#onionWrap').hidden = !drawing;
  if (s.kind === 'ticker') {
    $('#editorTitle').textContent = 'Scrolling text picture';
    $('#editorHint').textContent = s.custom ? 'Edited by hand. "Reset to text" in the clip settings undoes that.' : 'Generated from the text. Drawing here turns it into a custom picture.';
  } else if (drawing) {
    $('#editorTitle').textContent = 'Draw this clip';
    $('#editorHint').textContent = 'Each frame is one picture of the drawing clip.';
  } else {
    $('#editorTitle').textContent = 'Start picture for Game of Life';
    $('#editorHint').textContent = 'Draw cells or place patterns from "Stamp…". The simulation starts from this picture.';
  }
  renderEditor();
  if (drawing) renderDrawingFrames();
}
function cellSize(w) { return Math.max(8, Math.min(24, Math.floor(($('#canvasWrap').clientWidth - 4) / w))); }

function renderEditor() {
  const g = curGrid();
  if (!g) return;
  const w = gw(g), cs = (ed.cs = cellSize(w)), cv = $('#editorCanvas'), dpr = window.devicePixelRatio || 1;
  cv.style.width = `${w * cs}px`; cv.style.height = `${H * cs}px`;
  cv.width = Math.round(w * cs * dpr); cv.height = Math.round(H * cs * dpr);
  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = '#08090b'; ctx.fillRect(0, 0, w * cs, H * cs);
  const color = state.project.ledColor, c = selClip();
  const onion = state.onion && c?.type === 'drawing' && state.drawFrame > 0 ? c.frames[state.drawFrame - 1] : null;
  const pad = Math.max(1, Math.round(cs * 0.08));
  for (let y = 0; y < H; y++) for (let x = 0; x < w; x++) {
    if (g[y][x]) { ctx.fillStyle = color; ctx.globalAlpha = 1; }
    else if (onion && onion[y][x]) { ctx.fillStyle = color; ctx.globalAlpha = 0.22; }
    else { ctx.fillStyle = '#1c1f26'; ctx.globalAlpha = 1; }
    ctx.beginPath(); ctx.roundRect(x * cs + pad, y * cs + pad, cs - 2 * pad, cs - 2 * pad, cs * 0.22); ctx.fill();
  }
  ctx.globalAlpha = 0.55;
  for (const [x, y, v] of overlayCells()) {
    ctx.fillStyle = v ? '#fff' : '#000';
    ctx.fillRect(x * cs + pad, y * cs + pad, cs - 2 * pad, cs - 2 * pad);
  }
  ctx.globalAlpha = 1;
  if (w > W) {
    ctx.strokeStyle = '#ffffff55'; ctx.setLineDash([4, 4]);
    ctx.beginPath(); ctx.moveTo(W * cs + 0.5, 0); ctx.lineTo(W * cs + 0.5, H * cs); ctx.stroke(); ctx.setLineDash([]);
  }
  const on = g.reduce((a, r) => a + r.reduce((b, v) => b + v, 0), 0);
  const pos = ed.hover ? `x ${ed.hover[0]}, y ${ed.hover[1]} · ` : '';
  const stamp = state.tool === 'stamp' && state.stamp ? ` · placing ${state.stampLabel} (Q rotates, Esc cancels)` : '';
  $('#editorFoot').textContent = `${pos}${on} LEDs on${stamp}`;
}

function renderDrawingFrames() {
  const c = selClip(), box = $('#frames');
  box.textContent = '';
  c.frames.forEach((g, i) => {
    const el = document.createElement('div');
    el.className = 'frame-thumb' + (i === state.drawFrame ? ' selected' : '');
    el.dataset.i = i;
    const cv = document.createElement('canvas');
    drawThumb(cv, g);
    el.append(cv, String(i + 1));
    box.append(el);
  });
  $('#frameCounter').textContent = `Frame ${state.drawFrame + 1} / ${c.frames.length}`;
}
function selectDrawFrame(i) {
  const c = selClip();
  if (c?.type !== 'drawing') return;
  state.drawFrame = Math.max(0, Math.min(c.frames.length - 1, i));
  renderEditor(); renderDrawingFrames();
}

function overlayCells() {
  const cells = new Map(), g = curGrid();
  if (!g) return [];
  if (state.tool === 'stamp' && state.stamp && ed.hover) {
    const [hx, hy] = ed.hover, p = state.stamp, ox = hx - Math.floor(gw(p) / 2), oy = hy - Math.floor(p.length / 2);
    p.forEach((row, y) => row.forEach((v, x) => { if (v) cells.set(`${ox + x},${oy + y}`, 1); }));
  } else if (ed.drawing && ed.start && ed.hover && (state.tool === 'line' || state.tool === 'rect')) {
    (state.tool === 'line' ? linePoints(ed.start, ed.hover) : rectPoints(ed.start, ed.hover, ed.shift)).forEach(([x, y]) => cells.set(`${x},${y}`, ed.value));
  }
  return [...cells].map(([k, v]) => [...k.split(',').map(Number), v]).filter(([x, y]) => x >= 0 && y >= 0 && x < gw(g) && y < H);
}
function cellAt(ev) {
  const r = $('#editorCanvas').getBoundingClientRect();
  return [Math.floor((ev.clientX - r.left) / ed.cs), Math.floor((ev.clientY - r.top) / ed.cs)];
}
const inGrid = ([x, y]) => curGrid() && x >= 0 && y >= 0 && x < gw(curGrid()) && y < H;
function linePoints([x0, y0], [x1, y1]) {
  const pts = [], dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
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
  const pts = [], [ax, bx] = [Math.min(x0, x1), Math.max(x0, x1)], [ay, by] = [Math.min(y0, y1), Math.max(y0, y1)];
  for (let y = ay; y <= by; y++) for (let x = ax; x <= bx; x++) if (filled || x === ax || x === bx || y === ay || y === by) pts.push([x, y]);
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
function setCells(pts, v) { const g = curGrid(); for (const [x, y] of pts) if (inGrid([x, y])) g[y][x] = v; }
function pictureChanged() {
  if (cur().kind === 'ticker') cur().custom = true;
  renderEditor();
  if (selClip()?.type === 'drawing') {
    const el = $(`.frame-thumb[data-i="${state.drawFrame}"] canvas`);
    if (el) drawThumb(el, curGrid());
  }
  scheduleCompile(); scheduleSave(); updateMemory(); pv.lastKey = '';
}

function onPointerDown(ev) {
  ev.preventDefault();
  const c = cellAt(ev);
  if (!inGrid(c)) return;
  const erase = ev.button === 2, g = curGrid();
  if (state.tool === 'stamp' && state.stamp) {
    const p = state.stamp, ox = c[0] - Math.floor(gw(p) / 2), oy = c[1] - Math.floor(p.length / 2);
    pushUndo();
    p.forEach((row, y) => row.forEach((v, x) => { if (v && inGrid([ox + x, oy + y])) g[oy + y][ox + x] = erase ? 0 : 1; }));
    return pictureChanged();
  }
  if (state.tool === 'fill') { pushUndo(); floodFill(g, c[0], c[1], erase ? 0 : 1 - g[c[1]][c[0]]); return pictureChanged(); }
  $('#editorCanvas').setPointerCapture(ev.pointerId);
  pushUndo();
  Object.assign(ed, {drawing: true, start: c, hover: c, shift: ev.shiftKey, value: state.tool === 'eraser' || erase ? 0 : 1});
  if (state.tool === 'pen' || state.tool === 'eraser') {
    if (state.tool === 'pen' && !erase && g[c[1]][c[0]]) ed.value = 0; // clicking a lit pixel toggles it off
    setCells([c], ed.value);
    ed.lastCell = c;
    pictureChanged();
  } else renderEditor();
}
function onPointerMove(ev) {
  const c = cellAt(ev), moved = !ed.hover || c[0] !== ed.hover[0] || c[1] !== ed.hover[1];
  ed.hover = inGrid(c) || ed.drawing ? c : null;
  ed.shift = ev.shiftKey;
  if (ed.drawing && (state.tool === 'pen' || state.tool === 'eraser')) {
    if (moved && ed.lastCell) { setCells(linePoints(ed.lastCell, c), ed.value); ed.lastCell = c; pictureChanged(); }
  } else if (moved) renderEditor();
}
function onPointerUp() {
  if (!ed.drawing) return;
  if ((state.tool === 'line' || state.tool === 'rect') && ed.start && ed.hover) {
    setCells(state.tool === 'line' ? linePoints(ed.start, ed.hover) : rectPoints(ed.start, ed.hover, ed.shift), ed.value);
  }
  Object.assign(ed, {drawing: false, start: null, lastCell: null});
  pictureChanged();
}

function setTool(t) {
  if (t === 'stamp' && !state.stamp) return;
  state.tool = t;
  if (t !== 'stamp') $('#stampSelect').value = '';
  $$('[data-tool]').forEach(b => b.classList.toggle('active', b.dataset.tool === t));
  renderEditor();
}
function setStamp(grid, label) { state.stamp = grid; state.stampLabel = label; setTool('stamp'); }

function pictureOp(fn) {
  if (!editorTarget()) return;
  pushUndo(); setCurGrid(fn(curGrid())); pictureChanged();
}
function framesOp(fn) {
  const c = selClip();
  if (c?.type !== 'drawing') return;
  edit(() => fn(c));
}
const OPS = {
  shiftLeft: () => pictureOp(g => g.map(r => r.slice(1).concat(r[0]))),
  shiftRight: () => pictureOp(g => g.map(r => [r[r.length - 1]].concat(r.slice(0, -1)))),
  shiftUp: () => pictureOp(g => g.slice(1).concat([g[0]]).map(r => r.slice())),
  shiftDown: () => pictureOp(g => [g[H - 1]].concat(g.slice(0, -1)).map(r => r.slice())),
  flipH: () => pictureOp(flipH),
  flipV: () => pictureOp(flipV),
  invert: () => pictureOp(g => g.map(r => r.map(v => 1 - v))),
  clear: () => pictureOp(g => blank(gw(g), H)),
  undo, redo,
  copy: () => { if (curGrid()) { state.clipboard = clone(curGrid()); showStatus('Picture copied.', 'ok', 1200); } },
  paste: () => {
    if (!state.clipboard || !curGrid()) return;
    const wide = editorTarget().wide;
    pictureOp(g => (wide ? resize(clone(state.clipboard), Math.max(gw(g), gw(state.clipboard))) : gw(state.clipboard) === W ? clone(state.clipboard) : centerInto(state.clipboard)));
  },
  addFrame: () => framesOp(c => { c.frames.splice(state.drawFrame + 1, 0, blank()); state.drawFrame++; }),
  dupFrame: () => framesOp(c => { c.frames.splice(state.drawFrame + 1, 0, clone(c.frames[state.drawFrame])); state.drawFrame++; }),
  delFrame: () => framesOp(c => {
    if (c.frames.length === 1) c.frames[0] = blank();
    else { c.frames.splice(state.drawFrame, 1); state.drawFrame = Math.min(state.drawFrame, c.frames.length - 1); }
  }),
  delAllFrames: () => {
    const c = selClip();
    if (c?.type !== 'drawing') return;
    const n = c.frames.length;
    framesOp(cl => { cl.frames = [blank()]; state.drawFrame = 0; });
    showStatus(`Deleted ${n} frame${n > 1 ? 's' : ''}. Press Ctrl+Z to undo.`, 'ok', 5000);
  },
  moveFrameLeft: () => { if (state.drawFrame > 0) framesOp(c => { const f = c.frames, i = state.drawFrame; [f[i - 1], f[i]] = [f[i], f[i - 1]]; state.drawFrame--; }); },
  moveFrameRight: () => {
    const c = selClip();
    if (c?.type === 'drawing' && state.drawFrame < c.frames.length - 1) framesOp(cl => { const f = cl.frames, i = state.drawFrame; [f[i + 1], f[i]] = [f[i], f[i + 1]]; state.drawFrame++; });
  },
};

function setupEditor() {
  $$('[data-tool]').forEach(b => b.addEventListener('click', () => setTool(b.dataset.tool)));
  $$('[data-op]').forEach(b => b.addEventListener('click', () => OPS[b.dataset.op]()));
  $('#onionToggle').addEventListener('change', e => { state.onion = e.target.checked; renderEditor(); });
  const sel = $('#stampSelect');
  PATTERNS.forEach((p, i) => sel.add(new Option(p.name, String(i))));
  sel.add(new Option('Text…', 'text'));
  sel.addEventListener('change', () => {
    const v = sel.value;
    if (v === '') return setTool('pen');
    if (v === 'text') {
      const t = prompt('Text to place:', 'Hi');
      if (!t) { sel.value = ''; return; }
      fetch('/api/text-image', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: t})})
        .then(r => r.json()).then(d => setStamp(fromRows(d.rows), `“${t}”`));
      return;
    }
    const p = PATTERNS[Number(v)];
    setStamp(patternFromRows(p.rows), p.name);
  });
  const cv = $('#editorCanvas');
  cv.addEventListener('pointerdown', onPointerDown);
  cv.addEventListener('pointermove', onPointerMove);
  cv.addEventListener('pointerup', onPointerUp);
  cv.addEventListener('pointercancel', onPointerUp);
  cv.addEventListener('pointerleave', () => { if (!ed.drawing) { ed.hover = null; renderEditor(); } });
  cv.addEventListener('contextmenu', e => e.preventDefault());
  $('#frames').addEventListener('click', e => { const t = e.target.closest('.frame-thumb'); if (t) selectDrawFrame(Number(t.dataset.i)); });
}

/* ================================================================ inspector */
const num = (v, lo, hi, d) => Math.max(lo, Math.min(hi, Number.isFinite(Number(v)) && v !== '' ? Number(v) : d));
const secs = n => `≈ ${(n / fps(cur())).toFixed(1)} s`;

function inspectorForClip(c, i) {
  const n = clips().length;
  let body = '';
  if (c.type === 'text') {
    body = `
      <label class="field">Text <input type="text" data-k="text" value="${esc(c.text)}" maxlength="200"></label>
      <div class="row"><label class="check"><input type="checkbox" data-k="bold" ${c.bold ? 'checked' : ''}> Bold</label>
        <label class="check">Raise <input type="number" data-k="raise" min="-3" max="3" value="${c.raise}"></label></div>
      <label class="field">Motion <select data-k="motion">${Object.entries(MOTIONS).map(([k, v]) => `<option value="${k}" ${c.motion === k ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
      ${c.motion.startsWith('scroll') ? `<label class="field">Pixels per frame <span class="muted">(higher = faster, fewer frames)</span><input type="number" data-k="step" min="1" max="8" value="${c.step}"></label>` : ''}
      ${c.motion !== 'scroll_through' ? `<label class="field">${c.motion === 'still' ? 'Show for (frames)' : 'Hold at the end (frames)'} <span class="muted">${secs(c.hold)}</span><input type="number" data-k="hold" min="${c.motion === 'still' ? 1 : 0}" max="200" value="${c.hold}"></label>` : ''}
      <p class="hint">Long texts that scroll need many frames. For long texts use a <em>Scrolling text</em> message instead: it has no frame limit.</p>`;
  } else if (c.type === 'drawing') {
    body = `<div class="info-box">Draw the frames of this clip in the editor below. ${c.frames.length} frame${c.frames.length > 1 ? 's' : ''}.</div>`;
  } else if (c.type === 'life') {
    body = `
      <label class="field">Start from <select data-k="start">
        <option value="previous" ${c.start === 'previous' ? 'selected' : ''}>Last picture of the previous clip</option>
        <option value="own" ${c.start === 'own' ? 'selected' : ''}>Own picture (draw, stamp or random)</option></select></label>
      ${c.start === 'own' ? `
        <div class="row2"><label class="field">Density <input type="number" data-k="density" min="0.05" max="0.8" step="0.05" value="${c.density}"></label>
          <label class="field">Seed <input type="text" data-k="seed" value="${esc(c.seed)}" placeholder="random"></label></div>
        <button data-act="randomize">Fill start picture randomly</button>` : ''}
      <div class="row2"><label class="field">Generations <input type="number" data-k="generations" min="1" max="200" value="${c.generations}"></label>
        <label class="field">Skip first <input type="number" data-k="skip" min="0" max="2000" value="${c.skip}"></label></div>
      <label class="field">Edges <select data-k="wrap">
        <option value="1" ${c.wrap ? 'selected' : ''}>Wrap around (torus)</option>
        <option value="0" ${!c.wrap ? 'selected' : ''}>Open (patterns fly away)</option></select></label>
      <label class="check"><input type="checkbox" data-k="stop_on_repeat" ${c.stop_on_repeat ? 'checked' : ''}> Stop when it repeats</label>`;
  } else {
    body = `<label class="field">Pause for (frames) <span class="muted">${secs(c.frames)}</span><input type="number" data-k="frames" min="1" max="200" value="${c.frames}"></label>
      <p class="hint">Freezes the last picture. With a transition into this pause (e.g. sand), it freezes the end of that transition.</p>`;
  }
  return `${body}
    <div class="clip-actions">
      <button class="ghost small" data-act="left" ${i === 0 ? 'disabled' : ''}>◀ Earlier</button>
      <button class="ghost small" data-act="right" ${i === n - 1 ? 'disabled' : ''}>Later ▶</button>
      <button class="ghost small" data-act="duplicate">⧉ Duplicate</button>
      <button class="ghost small danger" data-act="delete" ${n === 1 ? 'disabled' : ''}>Delete clip</button>
    </div>`;
}

function inspectorForTransition(t, isLoop) {
  t ||= {type: 'cut'};
  const dir = ['wipe', 'push'].includes(t.type);
  const seeded = ['dissolve', 'sand'].includes(t.type);
  return `
    <p class="hint">${isLoop ? 'Plays after the last clip, back to the first frame, so the loop is smooth.' : 'Plays between the previous clip and this one.'}</p>
    <div class="type-grid">${Object.entries(TRANS_INFO).map(([k, [icon, name]]) =>
      `<button class="${t.type === k ? 'active' : 'ghost'}" data-trans-type="${k}" title="${TRANS_INFO[k][2]}">${icon} ${name}</button>`).join('')}</div>
    <p class="hint">${TRANS_INFO[t.type][2]}</p>
    ${dir ? `<label class="field">Direction <select data-tk="direction">${['left', 'right', 'up', 'down'].map(d => `<option ${t.direction === d ? 'selected' : ''}>${d}</option>`).join('')}</select></label>` : ''}
    ${t.type !== 'cut' ? `<label class="field">${t.type === 'sand' ? 'Max. frames (stops when settled)' : 'Frames'} <span class="muted">${secs(t.frames)}</span>
      <input type="number" data-tk="frames" min="1" max="60" value="${t.frames}"></label>` : ''}
    ${seeded ? '<button class="ghost" data-act="reseed">🎲 Shuffle randomness</button>' : ''}`;
}

function renderInspector() {
  const s = cur();
  $('#slotName').value = s.name;
  $('#modeField').hidden = s.kind !== 'ticker';
  $('#slotMode').value = String(s.mode ?? 0);
  $('#slotSpeed').value = s.speed;
  $('#speedLabel').textContent = s.kind === 'animation' ? `${s.speed} (${fps(s)} frames/s)` : `${s.speed} of 8`;
  $('#slotBlink').checked = s.blink;
  $('#slotMarquee').checked = s.marquee;
  $('#deleteSlotBtn').disabled = state.project.slots.length === 1;

  const body = $('#selBody');
  if (s.kind === 'ticker') {
    $('#selTitle').textContent = 'Scrolling text';
    body.innerHTML = `
      <label class="field">Text <input type="text" data-tick="text" value="${esc(s.text)}" maxlength="500"></label>
      <div class="row"><label class="check"><input type="checkbox" data-tick="bold" ${s.bold ? 'checked' : ''}> Bold</label>
        <label class="check">Raise <input type="number" data-tick="raise" min="-3" max="3" value="${s.raise}"></label></div>
      ${s.custom ? '<button class="ghost" data-act="resetTicker">Reset picture to text</button>' : ''}
      <p class="hint">The badge moves this picture with the effect chosen below. No frame limit, so long texts are fine.</p>`;
    return;
  }
  if (state.sel.kind === 'clip') {
    const c = selClip();
    $('#selTitle').textContent = `Clip ${state.sel.index + 1}: ${CLIP_INFO[c.type].name}`;
    body.innerHTML = inspectorForClip(c, state.sel.index);
  } else if (state.sel.kind === 'transition') {
    $('#selTitle').textContent = `Transition into clip ${state.sel.index + 1}`;
    body.innerHTML = inspectorForTransition(clips()[state.sel.index].transition, false);
  } else {
    $('#selTitle').textContent = 'Loop transition';
    body.innerHTML = inspectorForTransition(s.timeline.loop, true);
  }
}

function currentTransition(create) {
  const s = cur();
  if (state.sel.kind === 'loop') {
    if (!s.timeline.loop && create) s.timeline.loop = newTransition('cut');
    return s.timeline.loop;
  }
  const c = clips()[state.sel.index];
  if (!c.transition && create) c.transition = newTransition('cut');
  return c.transition;
}

function setupInspector() {
  const body = $('#selBody');
  body.addEventListener('focusin', () => pushUndo());
  const apply = (e, live) => {
    const el = e.target, s = cur();
    if (el.dataset.tick) {
      const k = el.dataset.tick;
      s[k] = el.type === 'checkbox' ? el.checked : k === 'raise' ? num(el.value, -3, 3, 0) : el.value;
      s.custom = false;
      scheduleTextImage();
      if (!live) renderInspector();
      return scheduleSave();
    }
    if (el.dataset.k) {
      const c = selClip(), k = el.dataset.k;
      const v = el.type === 'checkbox' ? el.checked
        : k === 'wrap' ? el.value === '1'
        : ['raise', 'step', 'hold', 'generations', 'skip', 'frames'].includes(k) ? num(el.value, Number(el.min), Number(el.max), c[k])
        : k === 'density' ? num(el.value, 0.05, 0.8, 0.25)
        : el.value;
      c[k] = v;
      changed({inspector: !live});
    } else if (el.dataset.tk) {
      const t = currentTransition(true), k = el.dataset.tk;
      t[k] = k === 'frames' ? num(el.value, 1, 60, t.frames) : el.value;
      changed({inspector: !live});
    }
  };
  body.addEventListener('input', e => { if (e.target.matches('input[type=text], input[type=number]')) apply(e, true); });
  body.addEventListener('change', e => apply(e, false));
  body.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.transType) {
      return edit(() => {
        const t = currentTransition(true), type = b.dataset.transType;
        Object.assign(t, {type, frames: INFO.transitionFrames[type] || t.frames});
      });
    }
    const i = state.sel.index, act = b.dataset.act;
    if (act === 'left') edit(() => moveClip(i, i - 1));
    else if (act === 'right') edit(() => moveClip(i, i + 1));
    else if (act === 'duplicate') edit(() => { const c = JSON.parse(JSON.stringify(slotToJSON(cur()).timeline.clips[i])); clips().splice(i + 1, 0, slotFromJSON({kind: 'animation', timeline: {clips: [c]}}, 0).timeline.clips[0]); state.sel.index = i + 1; });
    else if (act === 'delete') deleteClip(i);
    else if (act === 'reseed') edit(() => { currentTransition(true).seed = randSeed(); });
    else if (act === 'randomize') edit(() => { const c = selClip(); c.grid = randomGrid(c.density, seedFrom(c.seed)); });
    else if (act === 'resetTicker') { pushUndo(); cur().custom = false; scheduleTextImage(); renderInspector(); renderEditorPanel(); }
  });

  $('#slotName').addEventListener('focus', () => pushUndo());
  $('#slotName').addEventListener('input', e => { cur().name = e.target.value || `Message ${state.slot + 1}`; renderSlots(); scheduleSave(); });
  $('#slotMode').addEventListener('change', e => { cur().mode = Number(e.target.value); pv.t0 = performance.now(); changed({compile: false}); });
  $('#slotSpeed').addEventListener('input', e => { cur().speed = Number(e.target.value); pv.t0 = performance.now(); changed({compile: false}); });
  $('#slotBlink').addEventListener('change', e => { cur().blink = e.target.checked; changed({compile: false}); });
  $('#slotMarquee').addEventListener('change', e => { cur().marquee = e.target.checked; changed({compile: false}); });
  $('#deleteSlotBtn').addEventListener('click', () => deleteSlot(state.slot));
}

/* ================================================================ messages list */
function slotSummary(s) {
  if (s.kind === 'ticker') return `Scrolling text · ${MODE_NAMES[s.mode].toLowerCase()}`;
  const n = slotFrames(s).length, c = s.timeline.clips.length;
  return `Animation · ${c} clip${c > 1 ? 's' : ''} · ${n} frames`;
}
function renderSlots() {
  const list = $('#slotList'), slots = state.project.slots;
  list.textContent = '';
  slots.forEach((s, i) => {
    const li = document.createElement('li');
    li.className = 'slot' + (i === state.slot ? ' selected' : '');
    li.dataset.i = i;
    li.innerHTML = `
      <span class="slot-num">${i + 1}</span><span class="slot-name"></span>
      <span class="slot-move">
        <button title="Move up" data-move="-1" ${i === 0 ? 'disabled' : ''}>▲</button>
        <button title="Move down" data-move="1" ${i === slots.length - 1 ? 'disabled' : ''}>▼</button>
        <button title="Delete message" class="slot-del" data-del ${slots.length === 1 ? 'disabled' : ''}>✕</button>
      </span>
      <canvas class="slot-thumb"></canvas>
      <span class="slot-meta">${slotSummary(s)}</span>`;
    $('.slot-name', li).textContent = s.name;
    const frames = slotFrames(s);
    const preview = s.kind === 'animation' ? frames[Math.floor(frames.length / 3)] || blank() : (gw(s.image) > W ? viewport(s.image, 0) : centerInto(s.image));
    drawThumb($('.slot-thumb', li), preview, 2);
    list.append(li);
  });
  $('#slotCount').textContent = `(${slots.length} of ${INFO.maxMessages})`;
  $('#addSlotBtn').disabled = slots.length >= INFO.maxMessages;
}
function selectSlot(i) {
  state.slot = i;
  state.sel = {kind: 'clip', index: 0};
  state.drawFrame = 0;
  state.playing = true;
  pv.t0 = performance.now();
  renderAll();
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
function addSlot(type) {
  const slots = state.project.slots;
  if (slots.length >= INFO.maxMessages) return;
  const s = template(type);
  const only = slots.length === 1 && slots[0];
  const untouched = only && only.kind === 'animation' && only.name === 'Message 1' && only.timeline.clips.length === 1
    && only.timeline.clips[0].type === 'text' && only.timeline.clips[0].text === 'Hello' && !only.timeline.loop;
  if (untouched) { slots[0] = s; state.history = []; selectSlot(0); } else { slots.push(s); selectSlot(slots.length - 1); }
  scheduleCompile(s, 0);
  scheduleTextImage(s);
  scheduleSave();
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
      renderSlots(); scheduleSave();
      return;
    }
    if (i !== state.slot) selectSlot(i);
  });
  $('#addSlotBtn').addEventListener('click', () => { $('#addMenu').hidden = false; $('#addSlotBtn').hidden = true; });
  $('#addMenu').addEventListener('click', e => {
    const b = e.target.closest('[data-add]');
    if (!b) return;
    $('#addMenu').hidden = true; $('#addSlotBtn').hidden = false;
    if (b.dataset.add !== 'cancel') addSlot(b.dataset.add);
  });
}

/* ================================================================ extras */
let importedImage = null;
function setupExtras() {
  const tl = () => { $('#thresholdLabel').textContent = $('#imageThreshold').value; };
  $('#imageThreshold').addEventListener('input', tl); tl();
  $('#imageFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    importedImage = await createImageBitmap(file);
    $('#imageApplyBtn').disabled = false;
  });
  $('#imageApplyBtn').addEventListener('click', () => {
    const target = editorTarget();
    if (!importedImage) return;
    if (!target) return showStatus('Select a drawing clip, a Game of Life start picture or a scrolling text first.', 'error', 5000);
    const img = importedImage;
    let w, h;
    if (!target.wide) { const k = Math.min(W / img.width, H / img.height); w = Math.max(1, Math.round(img.width * k)); h = Math.max(1, Math.round(img.height * k)); }
    else { h = H; w = Math.max(1, Math.min(1000, Math.round((img.width * H) / img.height))); }
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const ctx = c.getContext('2d', {willReadFrequently: true});
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, w, h); ctx.drawImage(img, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data, thr = Number($('#imageThreshold').value), inv = $('#imageInvert').checked;
    const full = blank(w, H), vpad = Math.floor((H - h) / 2);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4, lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
      full[y + vpad][x] = (lum >= thr) !== inv ? 1 : 0;
    }
    pictureOp(() => (target.wide ? full : centerInto(full)));
  });
  $('#ledColor').addEventListener('change', e => { state.project.ledColor = e.target.value; applyAccent(); renderAll(); scheduleSave(); });
  const download = (data, name) => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([data], {type: 'application/json'}));
    a.download = name; a.click(); URL.revokeObjectURL(a.href);
  };
  $('#exportBtn').addEventListener('click', () => download(serialize(state.project), 'badge-project.json'));
  $('#exportTimelineBtn').addEventListener('click', () => {
    if (cur().kind !== 'animation') return showStatus('Select an animation message first.', 'error', 4000);
    download(JSON.stringify(timelineJSON(cur()), null, 1), 'badge-timeline.json');
    showStatus('Saved. Upload it with: uv run badge --pattern timeline --timeline badge-timeline.json', 'ok', 8000);
  });
  $('#importFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      state.project = deserialize(await file.text());
      state.history = [];
      state.project.slots.forEach(s => { scheduleCompile(s, 0); scheduleTextImage(s); });
      selectSlot(0); applyAccent(); scheduleSave();
      showStatus('Project imported.', 'ok', 3000);
    } catch (err) { showStatus(`Import failed: ${err.message}`, 'error'); }
    e.target.value = '';
  });
  $('#resetBtn').addEventListener('click', () => {
    if (!confirm('Delete all messages and start over? Export first if you want to keep them.')) return;
    state.project = newProject(); state.history = [];
    scheduleCompile(state.project.slots[0], 0);
    selectSlot(0); applyAccent(); scheduleSave();
  });
}
function applyAccent() {
  document.documentElement.style.setProperty('--accent', state.project.ledColor);
  $('#ledColor').value = state.project.ledColor;
}

/* ================================================================ keys */
function setupKeys() {
  document.addEventListener('keydown', e => {
    if (e.target.closest('input, select, textarea') || !$('#uploadModal').hidden) return;
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey, drawing = selClip()?.type === 'drawing' && cur().kind === 'animation';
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
    else if (e.key === 'Delete' && e.shiftKey && drawing) OPS.delFrame();
    else if (e.key === 'Delete') OPS.clear();
    else if (k === ' ') togglePlay();
    else if (drawing && (k === ',' || e.key === 'ArrowLeft')) selectDrawFrame(state.drawFrame - 1);
    else if (drawing && (k === '.' || e.key === 'ArrowRight')) selectDrawFrame(state.drawFrame + 1);
    else if (drawing && k === 'n') OPS.addFrame();
    else if (drawing && k === 'd') OPS.dupFrame();
    else handled = false;
    if (handled) e.preventDefault();
  });
}

/* ================================================================ device & upload */
function showStatus(msg, kind = '', autoHideMs = 0) {
  const bar = $('#statusBar');
  bar.hidden = false;
  bar.className = `statusbar ${kind}`;
  $('#statusText').textContent = msg;
  clearTimeout(showStatus.t);
  if (autoHideMs) showStatus.t = setTimeout(() => { bar.hidden = true; }, autoHideMs);
}
function renderDevices(devices = []) {
  const sel = $('#deviceSelect'), saved = localStorage.getItem(ADDRESS_KEY) || '';
  sel.textContent = '';
  const opts = [['', 'Auto: find the badge on upload']], known = new Set();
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
    showStatus('Scanning for 6 s… press the button on the badge so it becomes visible.');
    try {
      const res = await fetch('/api/scan');
      if (!res.ok) throw new Error(await res.text());
      const devices = await res.json();
      if (devices.length && !localStorage.getItem(ADDRESS_KEY)) localStorage.setItem(ADDRESS_KEY, devices[0].address);
      renderDevices(devices);
      showStatus(devices.length ? `Found ${devices.length} badge${devices.length > 1 ? 's' : ''}.` : 'No badge found. Press its button and scan again.', devices.length ? 'ok' : 'error', devices.length ? 3000 : 0);
    } catch (err) { showStatus(`Scan failed: ${err.message}`, 'error'); } finally { btn.disabled = false; }
  });
}

function buildMessages() {
  return state.project.slots.map(s => (s.kind === 'animation'
    ? {kind: 'animation', frames: slotFrames(s).map(toRows), speed: s.speed, blink: s.blink, marquee: s.marquee}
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
async function upload() {
  if (state.uploading) return;
  state.uploading = true;
  updateMemory();
  await Promise.all(state.project.slots.map(s => pending.get(s)?.promise)); // make sure frames are current
  const probs = problems();
  if (probs.length) { state.uploading = false; updateMemory(); return showStatus(probs.join(' '), 'error'); }
  $('#uploadModal').hidden = false;
  $('#uploadError').hidden = true;
  $('#uploadCancel').hidden = false; $('#uploadRetry').hidden = true; $('#uploadClose').hidden = true;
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
      $('#sendText').textContent = `${Math.round((m.sent / m.total) * 100)} % · about ${Math.ceil(((m.total - m.sent) / 16) * 0.13)} s left`;
    } else if (m.type === 'done') {
      $('#uploadFill').style.width = '100%';
      uploadStep('done'); uploadFinished('done');
    } else if (m.type === 'cancelled') {
      uploadFinished('cancelled'); $('#uploadModal').hidden = true;
    } else if (m.type === 'error') {
      uploadStep($('.steps li.active')?.dataset.step || 'wait', true);
      uploadFinished('error', m.message);
    }
  };
  ws.onclose = () => { if (state.uploading) uploadFinished('error', 'Lost the connection to the Badge Studio server. Is it still running?'); };
}
function setupUpload() {
  $('#uploadBtn').addEventListener('click', upload);
  $('#uploadCancel').addEventListener('click', () => {
    if (up.ws?.readyState === WebSocket.OPEN) up.ws.send(JSON.stringify({type: 'cancel'}));
    uploadFinished('cancelled'); $('#uploadModal').hidden = true;
  });
  $('#uploadClose').addEventListener('click', () => { $('#uploadModal').hidden = true; });
  $('#uploadRetry').addEventListener('click', upload);
}

/* ================================================================ orchestration */
/** Something in the current message changed. */
function changed({compile = true, inspector = true} = {}) {
  fixSelection();
  if (compile) scheduleCompile();
  if (cur().kind === 'ticker') scheduleTextImage();
  renderTimeline();
  renderEditorPanel();
  if (inspector) renderInspector();
  renderSlots();
  updateMemory();
  updatePreviewInfo();
  pv.lastKey = '';
  scheduleSave();
}
function renderAll() {
  fixSelection();
  renderSlots(); renderTimeline(); renderEditorPanel(); renderInspector(); updateMemory(); updatePreviewInfo();
  pv.lastKey = '';
}

async function boot() {
  INFO = await (await fetch('/api/info')).json();
  let saved = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
    state.project = saved ? deserialize(saved) : newProject();
  } catch { state.project = newProject(); }
  if (!saved) $('#explainer').open = true;
  applyAccent();
  setupTimeline(); setupEditor(); setupInspector(); setupSlots(); setupExtras(); setupDevice(); setupUpload(); setupKeys();
  $('#playBtn').addEventListener('click', () => togglePlay());
  $('#statusClose').addEventListener('click', () => { $('#statusBar').hidden = true; });
  window.addEventListener('resize', () => { renderEditor(); pv.lastKey = ''; });
  setTool('pen');
  state.project.slots.forEach(s => { scheduleCompile(s, 0); if (s.kind === 'ticker' && !s.custom) scheduleTextImage(s); });
  renderAll();
  requestAnimationFrame(previewTick);
}
boot().catch(err => {
  document.body.innerHTML = `<p style="padding:24px">Could not start Badge Studio: ${esc(err.message)}. Is the server running (<code>uv run badge-web</code>)?</p>`;
});
