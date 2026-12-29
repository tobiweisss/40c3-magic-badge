/* The show model of Badge Studio, without the page: grids, new clips, saving and loading,
 * undo, and timing. Everything it knows about the badge comes from the server (/api/info,
 * badge_magic/catalogue.py) through init(); it keeps no copies of it. Tested with node --test. */

export let INFO = null;
export let W = 44, H = 11;

/** Call once with the server's /api/info before using anything else. */
export function init(info) {
  INFO = info;
  W = info.width;
  H = info.height;
}

/* ================================================================ grids */
export const blank = (w = W, h = H) => Array.from({length: h}, () => new Array(w).fill(0));
export const clone = g => g.map(r => r.slice());
export const gw = g => g[0].length;
export const toRows = g => g.map(r => r.join(''));
export const fromRows = rows => rows.map(r => [...r].map(c => (c === '1' ? 1 : 0)));
export const gridKey = g => g.map(r => r.join('')).join('|');
export const uid = () => Math.random().toString(36).slice(2, 10);
export const randSeed = () => Math.floor(Math.random() * 1e9);
export const patternFromRows = rows => rows.map(r => [...r].map(c => (c === '#' ? 1 : 0)));
export const flipH = g => g.map(r => r.slice().reverse());
export const flipV = g => g.slice().reverse().map(r => r.slice());

export function resize(g, w) {
  return g.map(r => (r.length >= w ? r.slice(0, w) : r.concat(new Array(w - r.length).fill(0))));
}
export function centerInto(src, width = W) {
  const out = blank(width, H), off = Math.floor((width - gw(src)) / 2);
  for (let y = 0; y < Math.min(H, src.length); y++) {
    for (let x = 0; x < gw(src); x++) if (src[y][x] && x + off >= 0 && x + off < width) out[y][x + off] = 1;
  }
  return out;
}
export function viewport(img, x0) {
  return Array.from({length: H}, (_, y) => Array.from({length: W}, (_, c) => {
    const sx = x0 + c;
    return sx >= 0 && sx < gw(img) ? img[y][sx] : 0;
  }));
}
export function rotateCW(p) {
  const h = p.length, w = gw(p);
  return Array.from({length: w}, (_, y) => Array.from({length: h}, (_, x) => p[h - 1 - x][y]));
}
export function validGrid(g, w = W) {
  return Array.isArray(g) && g.length === H && g[0]?.length > 0 && g.every(r => r.length === (w ?? g[0].length));
}

/* ================================================================ clips and shows */
/** Border and inversion of a clip with all their settings. */
export const lookOf = c => Object.fromEntries(Object.entries(INFO.lookDefaults).map(([k, standard]) => [k, c?.[k] ?? standard]));
export const showsNext = c => c?.type === 'hold' && c.show === 'next';
export const isTicker = c => c?.type === 'ticker';
export const transName = type => (type.startsWith('rise_') ? 'Rise: ' : '') + INFO.transitionInfo[type][1];

export function newTransition(type = 'cut') {
  return {type, direction: 'left', frames: INFO.transitionFrames[type] || 4, seed: randSeed()};
}
export function newClip(type) {
  const c = {id: uid(), type, transition: newTransition('cut'), ...INFO.lookDefaults, ...structuredClone(INFO.clipDefaults[type])};
  if (type === 'drawing') c.frames = [blank()];
  if (type === 'life') c.grid = blank();
  if (type === 'ticker') c.image = blank(1, H);
  if (['pong', 'snake', 'generator'].includes(type)) c.seed = String(randSeed()); // every new one plays differently
  return c;
}
export function newShow(clips, loop = null, speed = 4) {
  return {speed, brightness: 100, blink: false, messages: 'auto', timeline: {clips, loop}};
}
export function newProject() {
  return {version: 4, ledColor: '#ff3b30', show: newShow([newClip('text')])};
}

/* ================================================================ saving and loading: grids <-> row strings */
export function clipToJSON(c) {
  const j = {...c};
  if (c.type === 'drawing') j.frames = c.frames.map(toRows);
  if (c.type === 'life') j.grid = toRows(c.grid);
  if (c.type === 'ticker') { if (c.custom) j.image = toRows(c.image); else delete j.image; }
  return j;
}
export function clipFromJSON(c) {
  if (!c || !INFO.clipInfo[c.type]) return null;
  const preset = INFO.borderPresets[c.border]; // the server knows these names, too, but the editor shows their settings
  const clip = Object.assign(newClip(c.type), preset?.settings, c, preset && {border: 'dashes'}, {id: c.id || uid()});
  if (c.type === 'hold') { // from before a pause could choose whether it has the look of the clip that it shows
    for (const k of ['border', 'invert']) if (!(`follow_${k}` in c)) clip[`follow_${k}`] = showsNext(c) && !c[`own_${k}`];
    if (showsNext(c) && c.inverted === false) Object.assign(clip, {follow_invert: false, invert: 'none'});
    delete clip.inverted; delete clip.own_border; delete clip.own_invert;
  }
  if (c.type === 'drawing') {
    clip.frames = (c.frames || []).map(fromRows).filter(g => validGrid(g));
    if (!clip.frames.length) clip.frames = [blank()];
  }
  if (c.type === 'life') {
    clip.grid = c.grid ? fromRows(c.grid) : blank();
    if (!validGrid(clip.grid)) clip.grid = blank();
  }
  if (c.type === 'ticker') {
    clip.image = c.image ? fromRows(c.image) : blank(1, H);
    if (!validGrid(clip.image, null)) { clip.image = blank(1, H); clip.custom = false; }
  }
  return clip;
}
export function showToJSON(s) {
  return {speed: s.speed, brightness: s.brightness, blink: s.blink, messages: s.messages,
    timeline: {clips: s.timeline.clips.map(clipToJSON), loop: s.timeline.loop}};
}
export function showFromJSON(o = {}) {
  const [lo, hi] = INFO.ranges.speed;
  const s = newShow([], o.timeline?.loop || null, Math.min(hi, Math.max(lo, Number(o.speed) || 4)));
  s.brightness = INFO.brightness.includes(o.brightness) ? o.brightness : 100;
  s.blink = !!o.blink;
  s.messages = o.messages === 'manual' ? 'manual' : 'auto';
  s.timeline.clips = (o.timeline?.clips || []).map(clipFromJSON).filter(Boolean).slice(0, INFO.maxClips);
  if (!s.timeline.clips.length) s.timeline.clips.push(newClip('text'));
  return s;
}
export function serialize(p) {
  return JSON.stringify({version: 4, ledColor: p.ledColor, show: showToJSON(p.show)});
}
/** A saved project, a show exported for the command line, or a bare timeline. */
export function deserialize(text) {
  const raw = JSON.parse(text);
  let s;
  if (raw?.show) s = showFromJSON(raw.show);
  else if (raw?.timeline) s = showFromJSON(raw);
  else if (Array.isArray(raw?.clips)) s = showFromJSON({timeline: raw});
  else throw new Error('not a Badge Studio project');
  return {version: 4, ledColor: raw.ledColor || '#ff3b30', show: s};
}

/* ================================================================ moving through the frames */
/** The frame `step` frames further; after the last one comes the first. */
export const stepFrame = (frame, step, count) => (count ? (((frame + step) % count) + count) % count : 0);
/** Where the next clip or transition begins; backwards the current one, or the one before if its first frame is shown. */
export function stepSegment(segments, frame, dir) {
  const starts = segments.filter(s => s.length).map(s => s.start);
  if (!starts.length) return 0;
  return dir > 0 ? starts.find(s => s > frame) ?? starts[0] : starts.findLast(s => s < frame) ?? starts.at(-1);
}

/* ================================================================ undo */
export class History {
  constructor(max = 100) { this.max = max; this.undo = []; this.redo = []; }
  /** Remember a state before a change; the same state twice in a row counts once. */
  push(snap) {
    if (this.undo.at(-1) === snap) return;
    this.undo.push(snap);
    if (this.undo.length > this.max) this.undo.shift();
    this.redo = [];
  }
  /** The state to go back to, given the current one; null if there is none. States for which
   * `unchanged` is true are skipped (for example when only the selection changed). */
  back(current, unchanged = () => false) {
    while (this.undo.length && unchanged(this.undo.at(-1))) this.undo.pop();
    if (!this.undo.length) return null;
    this.redo.push(current);
    return this.undo.pop();
  }
  forward(current) {
    if (!this.redo.length) return null;
    this.undo.push(current);
    return this.redo.pop();
  }
}

/* ================================================================ timing */
/** Frames per second at a speed: timed on the user's badge, or else the published value, corrected by
 * the factor by which the timed speeds were off. */
export function fpsAt(speed, timed = {}) {
  if (timed[speed]) return timed[speed];
  const factors = Object.entries(timed).map(([s, value]) => Math.log(value / INFO.animationFps[s - 1]));
  return INFO.animationFps[speed - 1] * Math.exp(factors.reduce((a, b) => a + b, 0) / (factors.length || 1));
}
/** Seconds a scrolling text needs to run through once at its speed. */
export const tickerSeconds = c => (gw(c.image) + W) / INFO.scrollPps[c.speed - 1];
