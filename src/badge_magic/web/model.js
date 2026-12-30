/* The show model of Badge Studio, without the page: grids, new blocks and look segments, saving and
 * loading, undo, and timing. Everything it knows about the badge comes from the server (/api/info,
 * badge_magic/catalogue.py) through init(); it keeps no copies of it. Tested with node --test.
 *
 * In the editor, each end of a look segment is attached to the start or end of a block by the block's id,
 * so it moves along when blocks are rearranged (`keep`: the user chose this block edge, so it stays the one); saved shows use block numbers, as the server and the
 * command line do. Positions between blocks are "boundaries": boundary k is the start of block k and the
 * end of block k - 1, so a show of n blocks has n + 1 of them. */

export let INFO = null;
export let W = 44, H = 11;

const LED_COLOR = '#ff3b30'; // the LED color a new project starts with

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
/** The pixels of a straight line from one pixel to another (Bresenham), both included. */
export function linePoints([x0, y0], [x1, y1]) {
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
/** The pixels of a rectangle between two corners: its outline, or with `filled` all of it. */
export function rectPoints([x0, y0], [x1, y1], filled) {
  const pts = [], [ax, bx] = [Math.min(x0, x1), Math.max(x0, x1)], [ay, by] = [Math.min(y0, y1), Math.max(y0, y1)];
  for (let y = ay; y <= by; y++) for (let x = ax; x <= bx; x++) if (filled || x === ax || x === bx || y === ay || y === by) pts.push([x, y]);
  return pts;
}
/** Set the area of equal pixels around (x, y) in g to val, in place. */
export function floodFill(g, x, y, val) {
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

export function validGrid(g, w = W) {
  return Array.isArray(g) && g.length === H && g[0]?.length > 0 && g.every(r => r.length === (w ?? g[0].length));
}

/* ================================================================ blocks, looks and shows */
export const isTransition = b => INFO.transitions.includes(b?.type);
/** Whether the frames of a block depend on its seed. */
const isCase = (cases, b) => (cases || []).some(when => Object.entries(when).every(([k, v]) => b[k] === v));
export const isRandom = b => isCase(INFO.randomWhen[b.type], b);
/** Whether a block takes a picture from the block on one side: "previous" or "next". */
export const takes = (b, side) => isCase(INFO.needsWhen[side][b.type], b);
export const blockName = b => {
  if (b.type === 'generator') return INFO.generators[b.effect]?.[0] ?? INFO.blockInfo[b.type].name;
  if (b.type !== 'grains') return INFO.blockInfo[b.type].name;
  const label = key => INFO.transitionOptionLabels[key][1][b[key]];
  return `${label('way')}: ${label('material')}`;
};
/** Whether a setting of a transition does something, given the other ones. */
export const optionMatters = (b, key) => isCase(INFO.optionWhen[b.type]?.[key] || [{}], b);

export function newBlock(type, settings = {}) {
  const b = {id: uid(), type, ...structuredClone(INFO.blockDefaults[type]), ...settings};
  if (type === 'generator') Object.assign(b, {...INFO.effectDefaults[b.effect], ...settings}); // the settings of its effect
  if (type === 'drawing') b.frames = [blank()];
  if (type === 'life') b.grid = blank();
  if (INFO.ownSeed.includes(type)) b.seed = String(randSeed()); // every new one is different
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
  return {ledColor: LED_COLOR, show: newShow([newBlock('text')])};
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

/* The compiled show tells where the blocks are: `spans` is a list of {start, length} in frames, one per block. */
/** The frame at boundary k. */
export const boundaryFrame = (spans, k) => (k < spans.length ? spans[k].start : spans.at(-1).start + spans.at(-1).length);
/** The frames of a look, as the server places it (see _anchor in timeline.py); null if it is on a missing block. */
export function lookSpan(seg, blocks, spans) {
  const total = boundaryFrame(spans, spans.length), at = (end, side) => {
    if (!end) return side === 'from' ? 0 : total;
    const i = blocks.findIndex(b => b.id === end.id);
    return i < 0 ? NaN : boundaryFrame(spans, edgeOf(end, side) === 'start' ? i : i + 1) + (end.offset || 0);
  };
  const a = at(seg.from, 'from'), b = at(seg.to, 'to');
  if (Number.isNaN(a + b)) return null;
  const start = Math.max(0, Math.min(total, a)), end = Math.max(0, Math.min(total, b));
  return {start, length: Math.max(0, end - start)};
}
/** An end of a look at any frame: attached to the nearest block edge, and shifted by the frames in between. */
export function endAtFrame(blocks, spans, frame, side) {
  let best = 0;
  for (let k = 1; k <= blocks.length; k++) {
    if (Math.abs(boundaryFrame(spans, k) - frame) < Math.abs(boundaryFrame(spans, best) - frame)) best = k;
  }
  return endAt(blocks, best, side, frame - boundaryFrame(spans, best));
}
/** The frame of the block edge that an end of a look is attached to; null if its block is not there. */
export function anchorFrame(end, side, blocks, spans) {
  const i = blocks.findIndex(b => b.id === end.id);
  return i < 0 ? null : boundaryFrame(spans, edgeOf(end, side) === 'start' ? i : i + 1);
}
/** An end of a look moved to a frame: attached to the edge that the user chose for it (`keep`), or else to the nearest one. */
export function endMoved(end, side, blocks, spans, frame) {
  const at = end?.keep ? anchorFrame(end, side, blocks, spans) : null;
  return at === null ? endAtFrame(blocks, spans, frame, side) : {...end, offset: frame - at};
}
/** The frames around `frame` that no other look of a lane covers, as [first, end); null if one covers it.
 * `spans` are those of the other looks. */
export function freeFrames(frame, spans, total) {
  let lo = 0, hi = total;
  for (const {start, length} of spans) {
    if (!length) continue;
    if (start <= frame && frame < start + length) return null;
    if (start > frame) hi = Math.min(hi, start);
    else lo = Math.max(lo, start + length);
  }
  return [lo, hi];
}

/** Settings that let a block last for about `target` frames, for dragging its end: {changes, frames, note, about};
 * `about` says that `frames` is only an estimate.
 * `now` is how long it is with its present settings. */
export function withLength(b, now, target) {
  const range = key => INFO.ranges[key], fit = (value, [lo, hi]) => Math.max(lo, Math.min(hi, Math.round(value)));
  target = Math.max(1, Math.round(target));
  const simple = (key, limits = range(key)) => {
    const value = fit(target, limits);
    return {changes: {[key]: value}, frames: value};
  };
  if (b.type === 'drawing') { // longer: the last picture stays; shorter: only pictures that repeat the one before go
    const frames = b.frames.slice(0), same = (x, y) => gridKey(x) === gridKey(y);
    while (frames.length < Math.min(target, range('frames')[1])) frames.push(clone(frames.at(-1)));
    while (frames.length > target && same(frames.at(-1), frames.at(-2))) frames.pop();
    return {changes: {frames}, frames: frames.length, note: frames.length > target ? 'Delete its pictures in the editor below' : ''};
  }
  if (b.type === 'life') {
    const full = b.backwards ? 2 * b.generations - 1 : b.generations;
    if (now < full && target > now) return {changes: {}, frames: now, note: 'It stops where it repeats'};
    const generations = fit(b.backwards ? (target + 1) / 2 : target, range('generations'));
    return {changes: {generations}, frames: b.backwards ? 2 * generations - 1 : generations};
  }
  if (b.type === 'text') {
    if (b.motion === 'scroll_through') { // its speed decides
      const step = fit((now * b.step) / target, range('step'));
      return {changes: {step}, frames: step === b.step ? now : Math.max(1, Math.round((now * b.step) / step)), about: true, note: `${step} pixel${step === 1 ? '' : 's'} per frame`};
    }
    // The time it stands gives way first, then the time it moves.
    const moves = INFO.moves.includes(b.motion), had = fit(b.hold, range('hold')), hold = fit(had + target - now, [['still', 'glitch'].includes(b.motion) ? 1 : 0, range('hold')[1]]);
    if (!moves) return {changes: {hold}, frames: Math.max(1, now + hold - had)};
    const move = had && hold ? b.move : fit(b.move + target - now + had, range('move'));
    const kept = had ? hold : 0;
    return {changes: {hold: kept, move}, frames: now + kept - had + move - b.move};
  }
  if (b.type === 'hold') return simple('frames');
  if (b.type === 'pong' && b.ending === 'plays_on') return {...simple('length'), about: true, note: 'whole rounds of the ball'};
  if ('length' in b) return simple('length');
  if (now < b.frames && target > now) return {changes: {}, frames: now, note: 'It is over as soon as everything has landed'};
  return simple('frames', [flashFrames(b), range('transition_frames')[1]]);
}
/** Frames that a flash needs at least. */
export const flashFrames = b => (b.type === 'flash' && Number(b.flashes) ? 2 * b.flashes - 1 : 1);

/** Remove several blocks. */
export function removeBlocks(show, indices, spans = null) {
  let lengths = spans && spans.map(s => s.length);
  for (const i of [...indices].sort((a, b) => b - a)) {
    let start = 0;
    removeBlock(show, i, lengths && lengths.map(length => ({start: (start += length) - length, length})));
    lengths = lengths && lengths.filter((_, k) => k !== i);
  }
}
/** Move several blocks to boundary k, next to each other. Returns their new places. */
export function moveBlocks(blocks, indices, k) {
  const picked = new Set(indices), moved = blocks.filter((_, i) => picked.has(i)), rest = blocks.filter((_, i) => !picked.has(i));
  const at = blocks.slice(0, k).filter((_, i) => !picked.has(i)).length;
  rest.splice(at, 0, ...moved);
  blocks.splice(0, blocks.length, ...rest);
  return moved.map((_, i) => at + i);
}
/** Copies of blocks, with the looks that lie on them alone: {blocks, looks: [{lane, seg}]}; seg.from and .to number the copies. */
export function copyBlocks(show, indices) {
  const sorted = [...indices].sort((a, b) => a - b), all = show.timeline.blocks, looks = [];
  const number = end => (end ? sorted.findIndex(i => all[i].id === end.id) : -1);
  for (const [lane, segments] of Object.entries(show.timeline.looks)) {
    for (const seg of segments) {
      if (number(seg.from) < 0 || number(seg.to) < 0) continue;
      looks.push({lane, seg: structuredClone({...seg, from: {...seg.from, id: number(seg.from)}, to: {...seg.to, id: number(seg.to)}})});
    }
  }
  return {blocks: sorted.map(i => structuredClone(all[i])), looks};
}
/** Insert copies at boundary k. Returns their places. Where a lane has a look that runs across k, it covers the copies already. */
export function pasteBlocks(show, {blocks, looks}, k) {
  const all = show.timeline.blocks, fresh = structuredClone(blocks).map(b => ({...b, id: uid()}));
  const covered = lane => show.timeline.looks[lane].some(seg => {
    const {from, to} = segmentBounds(seg, all);
    return (!seg.from || from < k) && (!seg.to || k < to);
  });
  const free = looks.filter(({lane}) => !covered(lane));
  all.splice(k, 0, ...fresh);
  for (const {lane, seg} of free) {
    show.timeline.looks[lane].push({...structuredClone(seg), id: uid(), from: {...seg.from, id: fresh[seg.from.id].id}, to: {...seg.to, id: fresh[seg.to.id].id}});
  }
  return fresh.map((_, i) => k + i);
}
/** Whether a block can be cut into two that show the same frames together. */
export const canSplit = b => b.type === 'hold' || (b.type === 'drawing' && b.frames.length > 1)
  || (b.type === 'text' && b.motion === 'still' && b.second !== 'alternate' && ['none', 'solid'].includes(b.outline || 'none'));
/** Cut block i after `n` of its frames. Looks keep their frames. */
export function splitBlock(show, i, n) {
  const blocks = show.timeline.blocks, a = blocks[i], b = {...structuredClone(a), id: uid(), new_message: false};
  const key = a.type === 'text' ? 'hold' : 'frames';
  [a[key], b[key]] = a.type === 'drawing' ? [a.frames.slice(0, n), b.frames.slice(n)] : [n, a[key] - n];
  blocks.splice(i + 1, 0, b);
  for (const seg of Object.values(show.timeline.looks).flat()) {
    for (const side of ['from', 'to']) if (seg[side]?.id === a.id && edgeOf(seg[side], side) === 'end') seg[side] = {...seg[side], edge: 'end', id: b.id};
  }
}

/* ---------- repairing shows that cannot be uploaded */
/** The blocks i that wait for the picture of the next one while it waits for theirs. */
export function conflicts(blocks) {
  const n = blocks.length, out = [];
  if (!n) return out;
  blocks.forEach((b, i) => { if (takes(b, 'next') && takes(blocks[(i + 1) % n], 'previous')) out.push(i); });
  if (!out.length && ['previous', 'next'].some(side => blocks.every(b => takes(b, side)))) out.push(n - 1); // once around
  return out;
}
/** Ways to resolve conflict i: [{label, settings: {block, values} | insert: k | remove: k}], only those that help. */
export function conflictFixes(blocks, i) {
  const n = blocks.length, j = (i + 1) % n, name = k => `block ${k + 1} (${blockName(blocks[k])})`, out = [];
  const change = (block, values, label) => out.push({label, settings: {block, values}});
  for (const [k, side] of [[j, 'previous'], [i, 'next']]) {
    const b = blocks[k];
    if (!takes(b, side)) continue;
    if (b.type === 'grains') change(k, {way: side === 'previous' ? 'rises' : 'falls'}, `Let block ${k + 1} ${side === 'previous' ? 'rise' : 'collapse'} instead`);
    if (b.type === 'hold') change(k, {show: side === 'previous' ? 'next' : 'previous'}, `Let the pause (block ${k + 1}) show the block ${side === 'previous' ? 'after' : 'before'}`);
    if (b.type === 'life') change(k, {start: 'squadron'}, `Let block ${k + 1} (Game of Life) start with gliders`);
  }
  out.push({label: n === 1 ? 'Add a text' : `Put a text between block ${i + 1} and block ${j + 1}`, insert: i + 1});
  if (n > 1) for (const k of [j, i]) out.push({label: `Delete ${name(k)}`, remove: k});
  const before = conflicts(blocks).length;
  return out.filter(fix => conflicts(fixed(blocks, fix)).length < before);
}
function fixed(blocks, {settings, insert, remove}) {
  if (settings) return blocks.map((b, k) => (k === settings.block ? {...b, ...settings.values} : b));
  return insert !== undefined ? blocks.toSpliced(insert, 0, newBlock('text')) : blocks.toSpliced(remove, 1);
}
/** Apply a fix. Returns the block to select. */
export function applyFix(show, {settings, insert, remove}, spans = null) {
  const blocks = show.timeline.blocks;
  if (settings) Object.assign(blocks[settings.block], settings.values);
  else if (insert !== undefined) blocks.splice(insert, 0, newBlock('text'));
  else removeBlock(show, remove, spans);
  return Math.min(settings?.block ?? insert ?? remove, blocks.length - 1);
}
/** Shorten the blocks so the show has at most `limit` frames, all by the same share as far as possible.
 * `lengths` is how long they are now. Returns [{index, changes}] and the frames that this makes, by estimate. */
export function shortened(blocks, lengths, limit) {
  const total = list => list.reduce((sum, r) => sum + r.frames, 0);
  const attempt = (share, least) => blocks.map((b, i) => {
    const target = Math.max(Math.min(least, lengths[i]), Math.floor(lengths[i] * share));
    const r = target < lengths[i] ? withLength(b, lengths[i], target) : null;
    return r && r.frames < lengths[i] ? r : {changes: null, frames: lengths[i]};
  });
  let best = attempt(1, 1);
  if (total(best) <= limit) return {changes: [], frames: total(best)};
  for (const least of [4, 1]) { // blocks of a frame or two flash by, so only if there is no other way
    let lo = 0, hi = 1;
    best = attempt(0, least);
    if (total(best) > limit) continue;
    for (let step = 0; step < 12; step++) {
      const share = (lo + hi) / 2, now = attempt(share, least);
      if (total(now) <= limit) { lo = share; best = now; } else hi = share;
    }
    break;
  }
  return {changes: best.map((r, index) => ({index, changes: r.changes})).filter(r => r.changes), frames: total(best)};
}

/** Remove block i. Look ends on it move to where it was, so the looks keep their frames as far as possible;
 * a look that covered only this block goes, too. With `spans`, looks with shifted ends count exactly. */
export function removeBlock(show, i, spans = null) {
  const blocks = show.timeline.blocks, gone = blocks[i].id, within = new Set();
  const all = Object.values(show.timeline.looks).flat(), ends = all.map(seg => [seg, segmentBounds(seg, blocks)]);
  for (const [seg, {from, to}] of ends) {
    const at = spans && lookSpan(seg, blocks, spans);
    if (!seg.from && !seg.to) continue; // over the whole show
    if (at?.length ? at.start >= spans[i].start && at.start + at.length <= spans[i].start + spans[i].length : from === i && to === i + 1) within.add(seg);
  }
  blocks.splice(i, 1);
  for (const [seg, before] of ends) {
    for (const side of ['from', 'to']) {
      if (seg[side]?.id !== gone) continue;
      const k = before[side] > i ? before[side] - 1 : before[side]; // where the block was
      seg[side] = blocks.length ? endAt(blocks, k, side, seg[side].offset || 0) : null;
    }
  }
  for (const [lane, segments] of Object.entries(show.timeline.looks)) {
    show.timeline.looks[lane] = segments.filter(seg => blocks.length > 0 && !within.has(seg));
  }
  return gone;
}

/* ================================================================ saving and loading */
/** A block as files have it: without its id, which only names it while the editor runs. */
export function blockToJSON(b) {
  const {id, ...j} = b;
  if (b.type === 'drawing') j.frames = b.frames.map(toRows);
  if (b.type === 'life') j.grid = toRows(b.grid);
  return j;
}
/** A block of a show as the server opens it (all its settings written; see projectFrom). */
export function blockFromJSON(b) {
  if (!b || !INFO.blockInfo[b?.type]) return null;
  const block = {...structuredClone(b), id: uid()}; // it has all its settings, and only those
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
    return i < 0 ? undefined : {block: i, edge: edgeOf(end, side), offset: end.offset || 0, ...(end.keep && {keep: true})};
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
  if (!blocks.length && o.timeline?.blocks?.length !== 0) blocks.push(newBlock('text')); // unless it was saved empty
  s.timeline.blocks = blocks;
  const id = (end, side) => {
    const i = Number(end?.block);
    return Number.isInteger(i) && blocks[i] ? {id: blocks[i].id, edge: edgeOf(end, side), offset: Math.round(Number(end.offset)) || 0, ...(end.keep === true && {keep: true})} : null;
  };
  for (const lane of Object.keys(INFO.lanes)) {
    const saved = o.timeline?.looks?.[lane];
    s.timeline.looks[lane] = (Array.isArray(saved) ? saved : []).filter(seg => seg && typeof seg === 'object' && seg.style !== 'none') // a former style that showed nothing
      .map(seg => withPreset({...structuredClone(INFO.laneDefaults[lane]), ...seg, id: uid(), from: id(seg.from, 'from'), to: id(seg.to, 'to')}));
  }
  return s;
}
/** A show file that an earlier editor saved in the browser, as the editor writes it now: its blocks had ids, and its
 * generator blocks the settings of every effect, which the server refuses as unknown. */
export function asWrittenNow(file) {
  for (const b of file?.show?.timeline?.blocks || []) if (b && typeof b === 'object') delete b.id;
  for (const b of file?.show?.timeline?.blocks || []) {
    const own = INFO.generatorOptions[b?.effect];
    if (b?.type !== 'generator' || !own) continue;
    for (const options of Object.values(INFO.generatorOptions)) for (const k of Object.keys(options)) if (!(k in own)) delete b[k];
  }
  return file;
}
/** The show file of a project (see showfile.py): what the editor saves, exports and the command line plays. */
export function serialize(p) {
  return JSON.stringify({version: INFO.fileVersion, ledColor: p.ledColor, show: showToJSON(p.show)}, null, 1);
}
/** A project from a show file as the server opens it ({version, ledColor, show}, see api.openFile): the server
 * brings older files up to date and writes every setting the show leaves out with the value that a missing
 * setting means, so the editor plays a file exactly as the command line does. */
export function projectFrom(opened) {
  return {ledColor: opened.ledColor || LED_COLOR, show: showFromJSON(opened.show)};
}

/* ================================================================ moving through the frames */
/** The frame `step` frames further; after the last one comes the first. */
export const stepFrame = (frame, step, count) => (count ? (((frame + step) % count) + count) % count : 0);
/** Where the next block begins; backwards the current one, or the one before if its first frame is shown. */
export function stepSpan(spans, frame, dir) {
  const starts = spans.filter(s => s.length).map(s => s.start);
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
  /** Whether there is something to go back to. */
  canBack(unchanged = () => false) { return this.undo.some(snap => !unchanged(snap)); }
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
