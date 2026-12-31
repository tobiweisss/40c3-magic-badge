/* Drawing the timeline: blocks, their frames, the look lanes, the playhead and zoom. */
import {INFO, blockName, newSegment, segmentBounds, edgeOf, lookSpan, endAtFrame, endMoved, freeFrames} from './model.js';
import {selectDrawFrame} from './editor.js';
import {ZOOMS, NORMAL_ZOOM, GUTTER, layout, boundaryX, spanBox, placeCss, place, sizeClass} from './track.js';
import {$, $$, BLOCK_INFO, BORDERS, BORDER_SIDES, INVERSIONS, LANES, LIFE_STARTS, SCENE_FRAMES, ZOOM_KEY, blocks, edit, esc, fps, looks, selBlock, selIndices, selSegment, show, state} from './state.js';
import {plan, problems, renderFixes} from './compile.js';
import {drawThumb, pv, seekSelection, selectedRanges, togglePlay} from './preview.js';
import {setupTimeline} from './timeline-input.js';
import {select} from './edit.js';
import {field} from './inspector.js';
import {refreshWhere} from './look-panel.js';
import {up} from './upload.js';

/* ================================================================ timeline UI */
/** The compiled frames of block i; null while the last result does not match the blocks. */
export function blockSpan(i) {
  const segs = plan?.spans;
  return segs && segs.length === blocks().length && segs[i]?.type === blocks()[i]?.type ? segs[i] : null;
}
/** Where the blocks are in the compiled show (see model.js); null while the last result does not match them. */
export const spans = () => (blocks().length && blocks().every((_, i) => blockSpan(i)) ? plan.spans : null);
/** The frames of a look segment; null while unknown. */
export const lookFrames = seg => (seg && spans() ? lookSpan(seg, blocks(), spans()) : null);
/** An end of a look at a frame, attached to the block edge that the user has chosen. */
export const attached = ({id, edge}, side, frame) => endMoved({id, edge, keep: true}, side, blocks(), spans(), frame);
/** In words: the block edge that an end of a look moves with. */
export function edgeText(end, side) {
  const i = blocks().findIndex(b => b.id === end.id);
  return `the ${edgeOf(end, side)} of block ${i + 1} (${blockName(blocks()[i])})`;
}
/** In words: where an end of a look is attached. */
export function endText(end, side) {
  if (!end) return side === 'from' ? 'the start of the show' : 'the end of the show';
  const by = Math.abs(end.offset || 0);
  const shift = by ? `${by} frame${by === 1 ? '' : 's'} ${end.offset > 0 ? 'after' : 'before'} ` : '';
  return shift + edgeText(end, side);
}

export function blockLabel(b) {
  if (b.type === 'text' && b.second !== 'none') return `“${b.text || ' '}” ${b.second === 'line' ? '/' : 'and'} “${b.text2 || ' '}”`;
  if (b.type === 'text') return `“${b.text || ' '}”`;
  if (b.type === 'hold') return `Pause (${b.show === 'next' ? 'next start' : 'previous end'})`;
  if (b.type === 'life') return SCENE_FRAMES[b.start] ? LIFE_STARTS[b.start] : `Life${b.start === 'previous' ? ' (goes on)' : ''}`;
  if (b.effect === 'eyes' && b.type === 'generator') return `Eyes: ${INFO.generatorOptionLabels.eyes[1][b.eyes]}`;
  if (b.effect === 'animals' && b.type === 'generator') return INFO.generatorOptionLabels.animal[1][b.animal];
  return blockName(b);
}
/** Blocks that lead from one block to another: transitions and pauses. */
export const isBetween = b => INFO.changes.includes(b.type) || b.type === 'hold';
/** The sides of the display that a border has, in the usual order. */
export const sidesOf = seg => Object.keys(BORDER_SIDES).filter(side => seg.border_sides.includes(side));
export function lookLabel(lane, seg) {
  if (lane === 'border') {
    const sides = sidesOf(seg), all = Object.keys(BORDER_SIDES).length;
    const which = sides.length === all ? '' : `: ${sides.map(s => BORDER_SIDES[s].toLowerCase()).join(', ') || 'no side chosen'}`;
    return `${BORDERS[seg.style] || seg.style} border${which}`;
  }
  if (lane === 'invert') return `Inverted: ${INVERSIONS[seg.style] || seg.style}`;
  return `Blinks every ${seg.blink_every} frames`;
}
/** Why nothing is to be seen of a look, if so. */
export const invisible = (lane, seg) => (lane === 'border' && !sidesOf(seg).length ? 'No side is chosen for this border, so there is nothing to see.' : '');
export const NEEDS_TEXT = {previous: 'the end of the block before', next: 'the start of the block after'};
export const issueText = seg => `It cannot get ${NEEDS_TEXT[seg.issue]}: the blocks wait for each other in a circle. Put a block with a picture of its own between them, or change what one of them shows.`;

/** Redraws wait while the mouse button is down: replacing the element under it would end the click or drag.
 * That happens when a text field loses the focus, and when the server answers during a drag. */
export const redraw = {pressed: false, waiting: new Set()};
export function postponed(render) {
  if (redraw.pressed) redraw.waiting.add(render);
  return redraw.pressed;
}
export function releaseRedraw() {
  const waiting = [...redraw.waiting];
  redraw.pressed = false;
  redraw.waiting.clear();
  waiting.forEach(render => render());
}

/* The track: its geometry comes from track.js. */
export const view = {zoom: NORMAL_ZOOM, layout: null, playhead: 0, holdUntil: 0, offset: 0, scrolled: 0, jumped: false, reveal: false};

export function layoutTimeline(fw) {
  return layout(fw, blocks().map((_, i) => blockSpan(i)), (plan?.parts || []).map(p => p.start), state.picker?.at);
}
/** Width of a frame at the chosen zoom; "fit" shows the whole show at once if possible. */
export function frameWidth() {
  if (view.zoom !== 'fit') return view.zoom;
  const fixed = layoutTimeline(0), n = Object.keys(fixed.frames).length;
  return Math.max(6, Math.min(ZOOMS.at(-1), Math.floor(($('#trackScroll').clientWidth - fixed.end - 60) / Math.max(1, n))));
}
export function setZoom(zoom) {
  view.zoom = zoom;
  localStorage.setItem(ZOOM_KEY, String(zoom));
  renderTimeline();
  const scroller = $('#trackScroll');
  movePlayhead(); // to its place at the new zoom
  scroller.scrollLeft = view.playhead - scroller.clientWidth / 2;
  view.scrolled = scroller.scrollLeft;
}
export function zoomBy(step) {
  const fw = view.layout?.fw || NORMAL_ZOOM;
  const next = step > 0 ? ZOOMS.find(z => z > fw) : ZOOMS.findLast(z => z < fw);
  if (next) setZoom(next);
}

/** Where a look segment lies on the track: on its frames, or at its block edges while they are computed. */
export function lookBox(seg, at) {
  const r = lookFrames(seg);
  if (r?.length && at.frames[r.start] !== undefined) return spanBox(at, r.start, r.start + r.length);
  const {from, to} = segmentBounds(seg, blocks());
  if (from < 0 || to < 0) return null;
  const left = boundaryX(at, from);
  return {left, right: Math.max(left + 10, boundaryX(at, to))};
}

export const overlaps = (a, b) => a.start < b.start + b.length && b.start < a.start + a.length;

export function blockElement(b, i, box) {
  const seg = blockSpan(i), n = seg?.length || 0, selected = selIndices().includes(i);
  const meta = n ? `${n} frame${n === 1 ? '' : 's'} · ${(n / fps()).toFixed(1)} s` : '…';
  const needs = seg?.needs || [];
  const pins = (needs.includes('previous') ? '<span class="pin prev" aria-hidden="true">&lt;</span>' : '')
    + (needs.includes('next') ? '<span class="pin next" aria-hidden="true">&gt;</span>' : '');
  const takes = needs.length ? ` It takes ${needs.map(x => NEEDS_TEXT[x]).join(' and ')}.` : '';
  const issue = seg?.issue ? ` Problem: ${issueText(seg)}` : '';
  const del = `<button class="block-del" data-del="${i}" title="Delete this block (Del)" aria-label="Delete block ${i + 1}">×</button>`;
  const look = state.sel.kind === 'look' && lookFrames(selSegment()), covered = look && seg && overlaps(look, seg);
  const classes = ['block', isBetween(b) && 'trans', selected && 'selected', covered && 'covered', seg?.issue && 'issue', sizeClass(box)].filter(Boolean).join(' ');
  return `<div class="${classes}" data-block="${i}" data-type="${b.type}" draggable="true" style="${placeCss(box)};--block-color:${BLOCK_INFO[b.type].color}"
      title="${esc(blockLabel(b))}, ${meta}.${takes}${issue} Drag it to move it, or its right end to change its length.">${pins}
    <span class="block-label"><span class="block-name">${seg?.issue ? '! ' : ''}${esc(blockLabel(b))}</span><span class="block-meta">${meta}</span></span>${del}</div>`;
}
/** The end of a block, to change its length by dragging. */
export function grip(b, i, {left, right}) {
  const width = Math.min(10, (right - left) / 3);
  return blockSpan(i) ? `<span class="grip" data-grip="${i}" style="left:${right - width}px;width:${width}px" title="Drag to change how long block ${i + 1} lasts"></span>` : '';
}
/** A button before a block, or after the last one, that inserts a block there. */
export function joint(i, at) {
  const n = blocks().length;
  if (!n) return state.picker ? '' : `<button class="empty-track" data-insert="0" style="left:${GUTTER + 1}px">The timeline is empty. Add a block</button>`;
  const left = i < n ? at.blocks[i].left : at.blocks[n - 1].right + 16;
  if (state.picker?.at === i) return ''; // the ghost is there
  const tight = i > 0 && i < n && Math.min(at.blocks[i].right - left, left - at.blocks[i - 1].left) < 40;
  const where = i === n ? 'at the end' : i ? `between block ${i} and block ${i + 1}` : 'at the start';
  return `<button class="joint ${tight ? 'tight' : ''}" data-insert="${i}" style="left:${left}px" title="Add a block ${where}" aria-label="Add a block ${where}">+</button>`;
}
/** Where the new block will go, while the picker is open. */
export function ghostElement(at) {
  const pick = state.picker?.pick;
  return at.ghost ? `<div class="block ghost-block" id="ghostBlock" style="${placeCss(at.ghost)};--block-color:${pick?.color || '#8b90a0'}" title="The new block goes here">
    <span class="block-label"><span class="block-name">${esc(pick?.name || 'New block')}</span><span class="block-meta">goes here</span></span>
    <button class="block-del" data-cancel-pick title="Do not add a block (Esc)" aria-label="Do not add a block">×</button></div>` : '';
}
export const LANE_HINTS = {border: 'Drag here to add a border', invert: 'Drag here to invert the display', blink: 'Drag here to let the display blink'};
export function lookElement(lane, seg, at) {
  const box = lookBox(seg, at);
  if (!box || !Number.isFinite(box.left + box.right)) return '';
  const selected = state.sel.kind === 'look' && state.sel.id === seg.id, label = lookLabel(lane, seg);
  const problem = invisible(lane, seg), shift = (end, cls) => (end?.offset && !problem ? `<span class="shift ${cls}">${end.offset > 0 ? '+' : '−'}${Math.abs(end.offset)}</span>` : '');
  const del = box.right - box.left > 44 ? `<button class="look-del" data-look-del="${seg.id}" title="Delete this look (Del)" aria-label="Delete this look">×</button>` : '';
  return `<div class="look ${selected ? 'selected' : ''} ${problem ? 'issue' : ''}" data-lane="${lane}" data-style="${esc(seg.style || '')}" data-seg="${seg.id}" ${place(box)}
      title="${problem ? `${problem} ` : ''}${esc(label)}: from ${esc(endText(seg.from, 'from'))} to ${esc(endText(seg.to, 'to'))}. Drag it to move it, or its ends to make it longer or shorter.">
    <span class="handle start" data-side="from"></span>${shift(seg.from, 'start')}<span class="look-name">${problem ? '! No side chosen' : esc(label)}</span><span class="fill"></span>${shift(seg.to, 'end')}${del}<span class="handle end" data-side="to"></span></div>`;
}

/** Pins at the block edges that the ends of a look move with, each with a line to its end. `box`: where the look is. */
export const PIN_INSET = 8;
export function pinX(at, end, side) {
  const i = blocks().findIndex(b => b.id === end.id), {left, right} = at.blocks[i], inset = Math.min(PIN_INSET, (right - left) / 3);
  return edgeOf(end, side) === 'start' ? left + inset : right - inset;
}
export function pins(lane, ends, box, at) {
  const both = ends.from && ends.to && ends.from.id === ends.to.id && edgeOf(ends.from, 'from') === edgeOf(ends.to, 'to');
  const down = Object.keys(LANES).indexOf(lane) * ($('.lane[data-lane=invert]').offsetTop - $('.lane[data-lane=border]').offsetTop) + 14; // to the upper side of the look
  return ['from', 'to'].filter(side => ends[side] && at.blocks[blocks().findIndex(b => b.id === ends[side].id)]).map(side => {
    const end = ends[side], x = pinX(at, end, side) + (both && side === 'to' ? (edgeOf(end, side) === 'start' ? 13 : -13) : 0), tip = side === 'from' ? box.left + 2 : box.right - 2;
    const what = `The ${side === 'from' ? 'beginning' : 'end'} of this look moves with the ${edgeOf(end, side)} of block ${blocks().findIndex(b => b.id === end.id) + 1}`;
    return `<span class="pin-line ${x <= tip ? 'right' : 'left'}" style="left:${Math.min(x, tip)}px;width:${Math.abs(tip - x)}px;height:${down}px"></span>
      <span class="look-pin" data-pin="${side}" style="left:${x}px" title="${what}. Drag the pin to another block edge to change that."></span>`;
  }).join('');
}
/** Draw the pins of the selected look, or of one that is being dragged. */
export function drawPins(lane = null, ends = null, box = null) {
  const seg = selSegment();
  $('#pins')?.remove();
  if (!lane && (!seg || !spans())) return;
  box = box || lookBox(seg, view.layout);
  if (!box) return;
  const el = document.createElement('div');
  el.id = 'pins';
  el.innerHTML = pins(lane || state.sel.lane, ends || seg, box, view.layout);
  $('#laneStrip').append(el);
}

export function renderTimeline() {
  if (postponed(renderTimeline)) return;
  const list = blocks(), frames = plan?.frames || [], parts = plan?.parts || [];
  const at = view.layout = layoutTimeline(frameWidth()), track = $('#track');
  track.style.width = `${at.end + 60}px`;
  track.style.setProperty('--fw', `${at.fw}px`);
  track.style.setProperty('--fh', `${Math.max(9, Math.round((at.fw - 4) / 4))}px`);

  $('#blockStrip').innerHTML = list.map((b, i) => blockElement(b, i, at.blocks[i])).join('') + ghostElement(at)
    + list.map((b, i) => grip(b, i, at.blocks[i])).join('') + list.map((_, i) => joint(i, at)).join('') + joint(list.length, at);

  $('#laneStrip').innerHTML = Object.entries(LANES).map(([lane, name]) => {
    const segments = looks()[lane];
    return `<div class="lane" data-lane="${lane}"><div class="lane-head"><span>${name}</span>
        <button class="lane-add ghost small" data-lane-add="${lane}" title="${list.length ? `Add a ${name.toLowerCase()} look over the selected block` : 'Add a block first: looks lie on blocks'}" ${list.length ? '' : 'disabled'} aria-label="Add a ${name.toLowerCase()} look">+</button></div>
      ${segments.length || !list.length ? '' : `<span class="lane-hint" style="left:${GUTTER + 8}px">${LANE_HINTS[lane]}</span>`}${segments.map(seg => lookElement(lane, seg, at)).join('')}</div>`;
  }).join('');

  drawPins();

  // budget: frames of the whole show and badge messages
  const n = frames.length, max = INFO.maxShowFrames, probs = problems();
  $('#budgetText').textContent = !plan ? 'Computing frames…' : plan.error ? `Problem: ${plan.error}`
    : probs.length ? `Problem: ${probs[0]}` : `${n} / ${max} frames · ${parts.length} / ${INFO.maxMessages} messages`;
  $('#budget').classList.toggle('over', probs.length > 0);
  renderFixes();
  $('#budget').title = probs.length ? probs.join('\n') : `Frames of the whole show. The badge memory holds about ${INFO.maxShowFrames} frames in up to ${INFO.maxMessages} messages.`;

  // badge messages, each exactly above its frames
  $('#messageBar').innerHTML = parts.map((p, k) => {
    const box = {left: at.frames[p.start], right: at.frames[p.start + p.length - 1] + at.fw};
    if (!Number.isFinite(box.left + box.right)) return ''; // the blocks have changed meanwhile
    const over = p.length > INFO.maxAnimationFrames;
    const title = `frames ${p.start + 1}–${p.start + p.length}${over ? ` (too many, at most ${INFO.maxAnimationFrames})` : ''}`;
    return `<span class="msg ${over ? 'over' : ''}" ${place(box)} title="Badge message ${k + 1}: ${title}"><span>M${k + 1} · ${p.length}</span></span>`;
  }).join('');

  // every frame as the badge plays it
  const film = $('#filmstrip'), tiles = [], every = at.fw >= 26 ? 1 : 5, chosen = selectedRanges();
  for (const p of parts) {
    for (let i = p.start; i < p.start + p.length; i++) {
      if (at.frames[i] === undefined || !frames[i]) continue;
      const el = document.createElement('div'), canvas = document.createElement('canvas');
      el.className = `film${chosen.some(r => i >= r.start && i < r.start + r.length) ? ' selected' : ''}`;
      el.style.left = `${at.frames[i]}px`;
      drawThumb(canvas, frames[i], at.fw > 60 ? 2 : 1);
      el.append(canvas, every === 1 || (i + 1) % every === 0 ? String(i + 1) : '');
      el.dataset.i = i;
      el.classList.toggle('over', i - p.start >= INFO.maxAnimationFrames);
      tiles.push(el);
    }
  }
  film.replaceChildren(...tiles);
  refreshWhere();
  if (view.showGhost && at.ghost) { // it may be out of sight
    const scroller = $('#trackScroll');
    view.showGhost = false;
    if (at.ghost.right > scroller.scrollLeft + scroller.clientWidth) scroller.scrollLeft = at.ghost.right - scroller.clientWidth + 20;
    if (at.ghost.left < scroller.scrollLeft) scroller.scrollLeft = at.ghost.left - 20;
    view.holdUntil = performance.now() + 3000;
  }
  $('#zoomFit').classList.toggle('active', view.zoom === 'fit');
  $('#zoomOut').disabled = at.fw <= ZOOMS[0];
  $('#zoomIn').disabled = at.fw >= ZOOMS.at(-1);
  pv.lastKey = '';
}

/** Put the playhead where the preview is, and let the track fly along below it. */
export function movePlayhead(now = pv.at) {
  const at = view.layout, head = $('#playhead'), scroller = $('#trackScroll');
  pv.at = now;
  const start = !now || !at ? undefined : at.frames[now.frame];
  head.hidden = start === undefined;
  if (head.hidden) return;
  const x = view.playhead = start + now.share * at.fw, width = scroller.clientWidth;
  head.style.transform = `translateX(${x}px)`;

  const left = scroller.scrollLeft, target = Math.max(0, Math.min(scroller.scrollWidth - width, x - width / 2));
  if (redraw.pressed || performance.now() < view.holdUntil) { view.offset = left - target; return; } // the user is busy here
  if (view.jumped) { // to another place: glide there, unless it is in view while the preview is paused
    view.jumped = false;
    view.offset = left - target;
    view.reveal = x < left + 20 || x > left + width - 20;
  }
  if (!state.playing && !view.reveal) { view.offset = left - target; return; }
  if (Math.abs(view.offset) < 1) view.reveal = false;
  view.offset = Math.abs(view.offset) < 1 ? 0 : view.offset * 0.85; // glide back after the user has scrolled
  scroller.scrollLeft = target + view.offset;
  view.scrolled = scroller.scrollLeft;
}

export function selectFrame(i) {
  const seg = (plan?.spans || []).find(x => i >= x.start && i < x.start + x.length);
  if (!seg) return;
  if (blocks()[seg.index]?.type === 'drawing') state.drawFrame = Math.min(i - seg.start, blocks()[seg.index].frames.length - 1);
  select({kind: 'block', index: seg.index}, true);
}

/** Stop at a frame, select the block it belongs to, and bring it into view (for the arrow keys). */
export function goToFrame(i) {
  const seg = (plan?.spans || []).find(x => i >= x.start && i < x.start + x.length);
  if (!seg) return;
  togglePlay(i);
  view.jumped = true;
  view.holdUntil = 0; // even if the mouse rests on the timeline
  if (state.sel.kind !== 'block' || seg.index !== state.sel.index) selectFrame(i);
  else if (selBlock()?.type === 'drawing') selectDrawFrame(i - seg.start);
}

/** The frames of the other looks in a lane. */
export const otherLooks = (lane, seg = null) => looks()[lane].filter(other => other !== seg).map(lookFrames).filter(Boolean);
/** A new look over frames a to b (exclusive), or over the whole show, whatever is added to it. */
export function addLook(lane, a = null, b = null) {
  const seg = newSegment(lane), list = blocks(), at = spans();
  if (a !== null) Object.assign(seg, {from: endAtFrame(list, at, a, 'from'), to: endAtFrame(list, at, b, 'to')});
  edit(() => { looks()[lane].push(seg); state.sel = {kind: 'look', lane, id: seg.id}; state.picker = null; });
  seekSelection();
}
/** A new look over these blocks, as far as the lane is free there, or the look that is there already. */
export function addLookOver(lane, indices, frame = null) {
  const at = spans();
  if (!at) return;
  const start = at[indices[0] ?? 0].start, last = at[indices.at(-1) ?? 0], block = {start, length: last.start + last.length - start};
  const first = frame ?? block.start, free = freeFrames(first, otherLooks(lane), plan.frames.length);
  if (free) return addLook(lane, Math.max(free[0], block.start), Math.min(free[1], block.start + block.length));
  const covering = looks()[lane].find(seg => { const r = lookFrames(seg); return r && r.start <= first && first < r.start + r.length; });
  select({kind: 'look', lane, id: covering.id});
}
/** Light up the blocks that a look over frames a to b touches, while it is dragged. */
export function markCovered(a = 0, b = 0) {
  $$('#blockStrip [data-block]').forEach((el, i) => el.classList.toggle('covered', b > a && !!blockSpan(i) && overlaps({start: a, length: b - a}, blockSpan(i))));
}
/** A line at a boundary and a note on what happens there, while something is dragged. */
export function showTip(x, text) {
  const tip = $('#laneTip');
  tip.hidden = x === null;
  if (x === null) return;
  tip.style.left = `${x}px`;
  const note = $('span', tip), scroller = $('#trackScroll');
  note.textContent = text;
  note.classList.toggle('left', x - scroller.scrollLeft > scroller.clientWidth - note.offsetWidth - 20);
}

/** Something that is dragged on the track: {now, done, end(cancelled)}, see setupTimeline(). */
export const drag = {now: null, done: false, end: () => {}};
/** Shows block i longer or shorter while its end is dragged, and moves what follows it along. */
export function stretcher(i, at) {
  const edge = at.blocks[i].right, track = $('#track'), width = track.offsetWidth;
  const items = $$('#messageBar > *, #blockStrip > *, #filmstrip > *, #laneStrip .look').map(el => ({el, left: el.offsetLeft, right: el.offsetLeft + el.offsetWidth}));
  $('#pins')?.remove();
  return dx => {
    track.style.width = `${width + dx}px`;
    for (const {el, left, right} of items) {
      if (left >= edge - 2 || el.dataset.grip === String(i)) el.style.translate = `${dx}px 0`;
      else if (el.matches('.film')) el.style.visibility = left >= edge + dx - 2 ? 'hidden' : '';
      else if (!el.matches('.joint, .grip') && right >= edge - 4) el.style.width = `${Math.max(6, right - left + dx)}px`;
    }
  };
}
