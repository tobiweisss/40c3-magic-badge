/* The show model of Badge Studio, without the page: grids, new blocks and look segments, saving and
 * loading, undo, and timing. Everything it knows about the badge comes from the server (/api/info,
 * badge_magic/catalogue.py) through init(); it keeps no copies of it. Tested with node --test.
 *
 * In the editor, each end of a look segment is attached to the start or end of a block by the block's id,
 * so it moves along when blocks are rearranged; saved shows use block numbers, as the server and the
 * command line do. Positions between blocks are "boundaries": boundary k is the start of block k and the
 * end of block k - 1, so a show of n blocks has n + 1 of them. */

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
export const randSeed = () => Math.floor(Math.random() * 1e6);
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
export function rotateCW(p) {
  const h = p.length, w = gw(p);
  return Array.from({length: w}, (_, y) => Array.from({length: h}, (_, x) => p[h - 1 - x][y]));
}
export function validGrid(g, w = W) {
  return Array.isArray(g) && g.length === H && g[0]?.length > 0 && g.every(r => r.length === (w ?? g[0].length));
}

/* ================================================================ blocks, looks and shows */
export const isTransition = b => INFO.transitions.includes(b?.type);
/** Whether the frames of a block depend on its seed. */
export const isRandom = b => (INFO.randomWhen[b.type] || []).some(when => Object.entries(when).every(([k, v]) => b[k] === v));
export const blockName = type => {
  const info = INFO.blockInfo[type];
  return type.startsWith('rise_') ? `Rise: ${info.name}` : info.group === 'Collapse' ? `Collapse: ${info.name}` : info.name;
};

export function newBlock(type) {
  const b = {id: uid(), type, ...structuredClone(INFO.blockDefaults[type])};
  if (type === 'drawing') b.frames = [blank()];
  if (type === 'life') b.grid = blank();
  if (['pong', 'snake', 'generator'].includes(type) || isTransition(b)) b.seed = String(randSeed()); // every new one is different
  return b;
}
/** The border presets are certain dashes; the editor shows their settings. */
function withPreset(seg) {
  const preset = INFO.borderPresets[seg.style];
  return preset ? {...seg, ...preset.settings, style: 'dashes'} : seg;
}
/** A look segment from the start of block `from` to the end of block `to` (ids); null means the start or
 * the end of the show. */
export function newSegment(lane, from = null, to = null) {
  return withPreset({id: uid(), ...structuredClone(INFO.laneDefaults[lane]),
    from: from && {id: from, edge: 'start', offset: 0}, to: to && {id: to, edge: 'end', offset: 0}});
}
export function newShow(blocks, speed = 4) {
  return {speed, brightness: 100, messages: 'auto', timeline: {blocks, looks: Object.fromEntries(Object.keys(INFO.lanes).map(l => [l, []]))}};
}
export function newProject() {
  return {version: 5, ledColor: '#ff3b30', show: newShow([newBlock('text')])};
}

/** The edge of its block that an end of a look is attached to. */
export const edgeOf = (end, side) => (end?.edge === 'start' || end?.edge === 'end' ? end.edge : side === 'from' ? 'start' : 'end');
/** Where a look begins and ends, as boundaries; -1 for an end on a block that is not there. */
export function segmentBounds(seg, blocks) {
  const at = (end, side) => {
    if (!end) return side === 'from' ? 0 : blocks.length;
    const i = blocks.findIndex(b => b.id === end.id);
    return i < 0 ? -1 : i + (edgeOf(end, side) === 'end' ? 1 : 0);
  };
  return {from: at(seg.from, 'from'), to: at(seg.to, 'to')};
}
/** An end of a look at boundary k, attached to the block inside the look: "from" to the start of the block
 * after the boundary, "to" to the end of the block before it; at the ends of the show, to the block there. */
export function endAt(blocks, k, side, offset = 0) {
  const n = blocks.length;
  if (side === 'from') return k < n ? {id: blocks[k].id, edge: 'start', offset} : {id: blocks[n - 1].id, edge: 'end', offset};
  return k > 0 ? {id: blocks[k - 1].id, edge: 'end', offset} : {id: blocks[0].id, edge: 'start', offset};
}
/** The first and last block under a look, or null if it covers none. */
export function coveredBlocks(seg, blocks) {
  const {from, to} = segmentBounds(seg, blocks);
  return from >= 0 && to > from ? {first: from, last: to - 1} : null;
}
/** Remove block i. Look ends on it move to where it was, so the looks keep their frames as far as possible;
 * a look that covered only this block goes, too. */
export function removeBlock(show, i) {
  const blocks = show.timeline.blocks, gone = blocks[i].id;
  const ends = Object.values(show.timeline.looks).flat().map(seg => [seg, segmentBounds(seg, blocks)]);
  blocks.splice(i, 1);
  for (const [seg, before] of ends) {
    for (const side of ['from', 'to']) {
      if (seg[side]?.id !== gone) continue;
      const k = before[side] > i ? before[side] - 1 : before[side]; // where the block was
      seg[side] = blocks.length ? endAt(blocks, k, side, seg[side].offset || 0) : null;
    }
  }
  for (const [lane, segments] of Object.entries(show.timeline.looks)) {
    show.timeline.looks[lane] = segments.filter(seg => {
      const {from, to} = segmentBounds(seg, blocks);
      return blocks.length > 0 && from >= 0 && to > from;
    });
  }
  return gone;
}

/* ================================================================ saving and loading */
export function blockToJSON(b) {
  const j = {...b};
  if (b.type === 'drawing') j.frames = b.frames.map(toRows);
  if (b.type === 'life') j.grid = toRows(b.grid);
  return j;
}
export function blockFromJSON(b) {
  if (!b || !INFO.blockInfo[b.type]) return null;
  const block = Object.assign(newBlock(b.type), b, {id: b.id || uid()});
  if (b.type === 'drawing') {
    block.frames = (b.frames || []).map(fromRows).filter(g => validGrid(g));
    if (!block.frames.length) block.frames = [blank()];
  }
  if (b.type === 'life') {
    block.grid = b.grid ? fromRows(b.grid) : blank();
    if (!validGrid(block.grid)) block.grid = blank();
  }
  return block;
}
export function showToJSON(s) {
  const blocks = s.timeline.blocks, number = (end, side) => {
    if (!end) return undefined;
    const i = blocks.findIndex(b => b.id === end.id);
    return i < 0 ? undefined : {block: i, edge: edgeOf(end, side), offset: end.offset || 0};
  };
  const looks = Object.fromEntries(Object.entries(s.timeline.looks).map(([lane, segments]) => [lane, segments.map(seg => {
    const {id, from, to, ...settings} = seg, j = {...settings};
    if (number(from, 'from')) j.from = number(from, 'from');
    if (number(to, 'to')) j.to = number(to, 'to');
    return j;
  })]));
  return {speed: s.speed, brightness: s.brightness, messages: s.messages, timeline: {blocks: blocks.map(blockToJSON), looks}};
}
export function showFromJSON(o = {}) {
  const [lo, hi] = INFO.ranges.speed;
  const s = newShow([], Math.min(hi, Math.max(lo, Number(o.speed) || 4)));
  s.brightness = INFO.brightness.includes(o.brightness) ? o.brightness : 100;
  s.messages = o.messages === 'manual' ? 'manual' : 'auto';
  const blocks = (o.timeline?.blocks || []).map(blockFromJSON).filter(Boolean).slice(0, INFO.maxBlocks);
  if (!blocks.length) blocks.push(newBlock('text'));
  s.timeline.blocks = blocks;
  const id = (end, side) => {
    const i = Number(end?.block);
    return Number.isInteger(i) && blocks[i] ? {id: blocks[i].id, edge: edgeOf(end, side), offset: Math.round(Number(end.offset)) || 0} : null;
  };
  for (const lane of Object.keys(INFO.lanes)) {
    const saved = o.timeline?.looks?.[lane];
    s.timeline.looks[lane] = (Array.isArray(saved) ? saved : []).filter(seg => seg && typeof seg === 'object')
      .map(seg => withPreset({...structuredClone(INFO.laneDefaults[lane]), ...seg, id: uid(), from: id(seg.from, 'from'), to: id(seg.to, 'to')}));
  }
  return s;
}
export function serialize(p) {
  return JSON.stringify({version: 5, ledColor: p.ledColor, show: showToJSON(p.show)});
}
/** A saved project, a show exported for the command line, or a bare timeline. */
export function deserialize(text) {
  const raw = JSON.parse(text);
  let s;
  if (raw?.show?.timeline?.blocks) s = showFromJSON(raw.show);
  else if (raw?.timeline?.blocks) s = showFromJSON(raw);
  else if (Array.isArray(raw?.blocks)) s = showFromJSON({timeline: raw});
  else throw new Error('not a Badge Studio project of this version');
  return {version: 5, ledColor: raw.ledColor || '#ff3b30', show: s};
}

/* ================================================================ moving through the frames */
/** The frame `step` frames further; after the last one comes the first. */
export const stepFrame = (frame, step, count) => (count ? (((frame + step) % count) + count) % count : 0);
/** Where the next block begins; backwards the current one, or the one before if its first frame is shown. */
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
