/* Badge Studio: show editor and uploader for 11x44 Badge Magic LED badges.
 * A show is one timeline of blocks, with look lanes (border, inversion, blink) below it. The server
 * compiles it into frames and splits it into badge messages (/api/render, badge_magic/show.py). The show
 * model lives in model.js; everything about the badge, and all names and options, come from the server. */
import {
  INFO, W, H, init, blank, clone, gw, toRows, fromRows, gridKey, uid, randSeed, isRandom, patternFromRows, flipH, flipV,
  resize, centerInto, rotateCW, isTransition, blockName, newBlock, newSegment, newProject, blockFromJSON, blockToJSON,
  showToJSON as showJSON, showFromJSON, serialize as serializeProject, deserialize, History, fpsAt, stepFrame, stepSegment,
  segmentBounds, endAt, edgeOf, coveredBlocks, removeBlock,
} from './model.js';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const STORAGE_KEY = 'badge-studio-project-v5'; // projects of the former format (clips and transitions) are not loaded
const ADDRESS_KEY = 'badge-studio-address'; // the Bluetooth badge that was used last
const CONNECTION_KEY = 'badge-studio-connection'; // auto | usb | ble
const FPS_KEY = 'badge-studio-fps'; // frames per second that the user timed on the badge, by speed
const ZOOM_KEY = 'badge-studio-zoom'; // of the timeline: width of a frame, or "fit"
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

// Names and options of the editor, from the server (catalogue.py).
let BLOCK_INFO, TRANS_GROUPS, TRANS_OPTIONS, RISE_OPTIONS, MOTIONS, MOVES, FONTS, OUTLINES, LANES;
let TEXT_OPTIONS, BORDERS, BORDER_PRESETS, BORDER_DIRECTIONS, INVERSIONS, SECOND_TEXTS, LIFE_STARTS, PAUSE_SHOWS, SCENE_FRAMES, STAMPS, RANGES;
function applyInfo(info) {
  init(info);
  ({blockInfo: BLOCK_INFO, transitionGroups: TRANS_GROUPS, transitionOptionLabels: TRANS_OPTIONS,
    riseOptionLabels: RISE_OPTIONS, motions: MOTIONS, textOptionLabels: TEXT_OPTIONS, moves: MOVES, fonts: FONTS, outlines: OUTLINES, borders: BORDERS,
    borderPresets: BORDER_PRESETS, borderDirections: BORDER_DIRECTIONS, secondTexts: SECOND_TEXTS, lanes: LANES,
    inversions: INVERSIONS, lifeStarts: LIFE_STARTS, pauseShows: PAUSE_SHOWS, sceneFrames: SCENE_FRAMES, stamps: STAMPS,
    ranges: RANGES} = info);
}

/* ================================================================ model */
const state = {
  project: null,                // {version: 5, ledColor, show}
  sel: {kind: 'block', index: 0}, // or {kind: 'look', lane, id}
  picker: null,                 // {at}: the block picker in the right panel inserts a block at that place
  drawFrame: 0,
  tool: 'pen', stamp: null, stampLabel: '',
  onion: true, playing: true, pausedFrame: null, rehearse: false, // rehearse: play only the selected part
  clipboard: null, history: new History(), uploading: false,
};
const emptyPlan = () => ({frames: [], segments: [], parts: [], bytes: 64, maxFrames: INFO.maxShowFrames, problems: [], error: null});
let plan = null; // last /api/render result
const pending = {timer: null, seq: 0, promise: Promise.resolve(), waiting: []};

const show = () => state.project.show;
const blocks = () => show().timeline.blocks;
const looks = () => show().timeline.looks;
const selBlock = () => (state.sel.kind === 'block' ? blocks()[state.sel.index] : null);
const findSegment = id => Object.values(looks()).flat().find(seg => seg.id === id) || null;
const selSegment = () => (state.sel.kind === 'look' ? findSegment(state.sel.id) : null);
/** Frames per second at the show's speed: timed on the user's badge, or else the published (rough) value. */
const fps = (speed = show().speed) => fpsAt(speed, timing.fps);
const fpsText = (value = fps()) => String(Math.round(value * 10) / 10);

/* ---------- saving (model.js) */
const showToJSON = (s = show()) => showJSON(s);
const serialize = (p = state.project) => serializeProject(p);
let saveTimer = null;
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try { localStorage.setItem(STORAGE_KEY, serialize()); } catch { /* quota */ }
  }, 300);
}

/* ---------- undo / redo. Snapshots keep the ids, so look segments stay attached to their blocks. */
function snapshot() { return JSON.stringify({show: show(), sel: state.sel, drawFrame: state.drawFrame}); }
function restore(snap) {
  const d = JSON.parse(snap);
  state.project.show = d.show;
  state.sel = d.sel;
  state.drawFrame = d.drawFrame;
  fixSelection();
}
function pushUndo() { state.history.push(snapshot()); }
function undo() {
  const now = JSON.stringify(show());
  const snap = state.history.back(snapshot(), s => JSON.stringify(JSON.parse(s).show) === now); // a field was only selected
  if (snap === null) return;
  restore(snap);
  changed();
}
function redo() { const snap = state.history.forward(snapshot()); if (snap === null) return; restore(snap); changed(); }
function edit(fn) { pushUndo(); fn(); changed(); }

/* ================================================================ compile (server) */
function scheduleCompile(delay = 120) {
  clearTimeout(pending.timer);
  const seq = ++pending.seq; // older answers are ignored
  pending.promise = new Promise(resolve => {
    pending.waiting.push(resolve); // whoever waits for an older compile gets the newest one
    pending.timer = setTimeout(async () => {
      $('#budgetText').textContent = 'Computing frames…';
      try {
        const res = await fetch('/api/render', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show: showToJSON()})});
        const data = await res.json();
        if (seq !== pending.seq) return;
        plan = res.ok ? {...data, frames: data.frames.map(fromRows), error: null}
          : {...(plan || emptyPlan()), error: typeof data.detail === 'string' ? data.detail : 'The show could not be computed.'};
      } catch (err) {
        if (seq !== pending.seq) return;
        plan = {...emptyPlan(), error: `Server not reachable: ${err.message}`};
      }
      rebuildPlaylist();
      renderTimeline(); updateMemory(); updatePreviewInfo();
      if (state.sel.kind === 'block' && blockSeg(state.sel.index)?.issue !== undefined) renderInspector(); // show the problem
      pv.lastKey = '';
      pending.waiting.splice(0).forEach(done => done());
    }, delay);
  });
  return pending.promise;
}

/* ================================================================ memory & budget */
function problems() {
  if (!plan) return ['The show is still being computed.'];
  return plan.error ? [plan.error] : plan.problems;
}
function updateMemory() {
  const used = plan?.bytes || 64, probs = problems();
  $('#memFill').style.width = `${Math.min(100, (used / INFO.maxBytes) * 100)}%`;
  $('#memText').textContent = `${used} / ${INFO.maxBytes} B`;
  $('.memory').classList.toggle('over', used > INFO.maxBytes);
  $('#uploadBtn').disabled = state.uploading || probs.length > 0;
  $('#uploadBtn').title = probs.length ? probs.join('\n') : 'Upload the show to the badge';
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
  ctx.globalAlpha = 0.4 + 0.6 * show().brightness / 100;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (g[y][x]) ctx.drawImage(spr, x * pitch - pitch / 2, y * pitch - pitch / 2, pitch * 2, pitch * 2);
  }
  ctx.globalCompositeOperation = 'source-over';
  ctx.globalAlpha = 1;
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
const pv = {t0: performance.now(), lastKey: '', idx: 0, at: null}; // at: the place of the playhead
let playlist = {items: [], total: 0}; // badge messages in playback order, with durations

function rebuildPlaylist() {
  let t = 0;
  const items = (plan?.parts || []).map(p => {
    const it = {...p, dur: p.length / fps(), t0: t};
    t += it.dur;
    return it;
  });
  playlist = {items, total: t};
}
/** The frames of the selection: a block, or where a look segment lies; null if there are none. */
function selectedRange() {
  if (state.sel.kind === 'look') return lookFrames(selSegment());
  const seg = blockSeg(state.sel.index);
  return seg ? {start: seg.start, length: seg.length} : null;
}
function selectedItem() {
  const r = selectedRange();
  return r?.length ? {...r, dur: r.length / fps(), t0: 0} : null;
}
/** What the preview plays: the show, or only the selected part. */
function nowPlaying() {
  const it = state.rehearse && selectedItem();
  return it ? {items: [it], total: it.dur} : playlist;
}
/** Continue the preview at a frame. */
function seek(frame) {
  const it = nowPlaying().items.find(x => frame >= x.start && frame < x.start + x.length);
  const at = !it ? 0 : it.t0 + (frame - it.start) / fps() + 0.001;
  pv.t0 = performance.now() - at * 1000;
  if (!state.playing && frame >= 0) state.pausedFrame = frame;
  view.jumped = true;
  pv.lastKey = '';
}
function seekSelection() {
  const r = selectedRange();
  if (r?.length) seek(r.start);
}
function toggleRehearse() {
  state.rehearse = !state.rehearse;
  if (state.rehearse && !state.playing) state.playing = true;
  seekSelection();
  updatePreviewInfo();
}
function previewTick(now) {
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
    $$('#track .playing').forEach(e => e.classList.remove('playing'));
    if (idx >= 0) {
      $(`.film[data-i="${idx}"]`)?.classList.add('playing');
      const seg = (plan?.segments || []).find(x => idx >= x.start && idx < x.start + x.length);
      if (seg) $(`#track [data-block="${seg.index}"]`)?.classList.add('playing');
    }
  }
  movePlayhead(idx >= 0 ? {frame: idx, share} : null);
  requestAnimationFrame(previewTick);
}
function updatePreviewInfo() {
  renderTiming(); // depends on the number of frames, too
  let txt = `${fpsText()} frames/s · loop ${playlist.total.toFixed(1)} s`;
  const part = state.rehearse && selectedItem();
  if (!state.playing) txt = `Paused at frame ${Math.max(1, Math.min((state.pausedFrame ?? 0) + 1, plan?.frames.length || 1))} · ${txt}`;
  else if (part) txt = `Looping frames ${part.start + 1}–${part.start + part.length} (${part.dur.toFixed(1)} s) · ${txt}`;
  $('#previewInfo').textContent = txt;
  $('#playBtn').textContent = state.playing ? 'Pause' : 'Play';
  $('#rehearseBtn').classList.toggle('active', state.rehearse);
  $('#rehearseBtn').setAttribute('aria-pressed', state.rehearse);
}
function togglePlay(forceFrame) {
  if (forceFrame !== undefined) { state.playing = false; state.pausedFrame = forceFrame; }
  else {
    state.playing = !state.playing;
    if (state.playing) seek(state.pausedFrame ?? 0); // go on from there
    else state.pausedFrame = pv.idx;
  }
  pv.lastKey = '';
  updatePreviewInfo();
}

/* ================================================================ timeline UI */
/** The compiled frames of block i; null while the last result does not match the blocks. */
function blockSeg(i) {
  const segs = plan?.segments;
  return segs && segs.length === blocks().length && segs[i]?.type === blocks()[i]?.type ? segs[i] : null;
}
/** The frames of a look segment, as the server places it (see _anchor in timeline.py); null while unknown. */
function lookFrames(seg) {
  const segs = plan?.segments, n = plan?.frames.length || 0, list = blocks();
  if (!seg || !segs || segs.length !== list.length) return null;
  const at = (end, side) => {
    if (!end) return side === 'from' ? 0 : n;
    const i = list.findIndex(b => b.id === end.id);
    if (i < 0) return NaN;
    return (edgeOf(end, side) === 'start' ? segs[i].start : segs[i].start + segs[i].length) + (end.offset || 0);
  };
  const a = at(seg.from, 'from'), b = at(seg.to, 'to');
  if (!Number.isFinite(a + b)) return null;
  const start = Math.max(0, Math.min(n, a)), end = Math.max(0, Math.min(n, b));
  return {start, length: Math.max(0, end - start)};
}
/** In words: where an end of a look is attached. */
function endText(end, side) {
  if (!end) return side === 'from' ? 'start of the show' : 'end of the show';
  const i = blocks().findIndex(b => b.id === end.id), shift = end.offset ? ` ${end.offset > 0 ? '+' : '−'}${Math.abs(end.offset)} frames` : '';
  return `${edgeOf(end, side)} of block ${i + 1} (${blockName(blocks()[i].type)})${shift}`;
}

function blockLabel(b) {
  if (b.type === 'text' && b.second !== 'none') return `“${b.text || ' '}” ${b.second === 'line' ? '/' : 'and'} “${b.text2 || ' '}”`;
  if (b.type === 'text') return `“${b.text || ' '}”`;
  if (b.type === 'hold') return `Pause (${b.show === 'next' ? 'next start' : 'previous end'})`;
  if (b.type === 'life') return SCENE_FRAMES[b.start] ? LIFE_STARTS[b.start] : `Life${b.start === 'previous' ? ' (goes on)' : ''}`;
  if (b.type === 'generator') return INFO.generators[b.effect][0];
  return blockName(b.type);
}
function lookLabel(lane, seg) {
  if (lane === 'border') return `${BORDERS[seg.style] || seg.style} border`;
  if (lane === 'invert') return `Inverted: ${INVERSIONS[seg.style] || seg.style}`;
  return `Blinks every ${seg.blink_every} frames`;
}
const NEEDS_TEXT = {previous: 'the end of the block before', next: 'the start of the block after'};
const issueText = seg => `It cannot get ${NEEDS_TEXT[seg.issue]}: the blocks wait for each other in a circle. Put a block with a picture of its own between them, or change what one of them shows.`;

/** Redraws wait while the mouse button is down: replacing the element under it would end the click or drag.
 * That happens when a text field loses the focus, and when the server answers during a drag. */
const redraw = {pressed: false, waiting: new Set()};
function postponed(render) {
  if (redraw.pressed) redraw.waiting.add(render);
  return redraw.pressed;
}
function releaseRedraw() {
  const waiting = [...redraw.waiting];
  redraw.pressed = false;
  redraw.waiting.clear();
  waiting.forEach(render => render());
}

/* One track holds the badge messages, the blocks, the frames and the look lanes. All of them get their
 * places from the same layout, so every block encloses its own frames, and everything scrolls together. */
const ZOOMS = [14, 26, 48, 70, 92], NORMAL_ZOOM = 48; // width of a frame; its picture is 4 pixels narrower
const WAITING_W = 110, MESSAGE_GAP = 10; // WAITING_W: a block whose frames are not computed yet
const GUTTER = 96; // room on the left for the names of the look lanes
const view = {zoom: NORMAL_ZOOM, layout: null, playhead: 0, holdUntil: 0, offset: 0, scrolled: 0, jumped: false, reveal: false};

function layoutTimeline(fw) {
  const starts = new Set((plan?.parts || []).map(p => p.start));
  const at = {fw, frames: [], blocks: [], end: GUTTER};
  blocks().forEach((b, i) => {
    const seg = blockSeg(i), left = at.end;
    if (!seg?.length) { at.end += WAITING_W; at.blocks[i] = {left, right: at.end}; return; }
    for (let f = seg.start; f < seg.start + seg.length; f++) {
      if (at.end > GUTTER && starts.has(f)) at.end += MESSAGE_GAP;
      at.frames[f] = at.end;
      at.end += fw;
    }
    at.blocks[i] = {left: at.frames[seg.start], right: at.end};
  });
  return at;
}
/** Width of a frame at the chosen zoom; "fit" shows the whole show at once if possible. */
function frameWidth() {
  if (view.zoom !== 'fit') return view.zoom;
  const fixed = layoutTimeline(0), n = Object.keys(fixed.frames).length;
  return Math.max(6, Math.min(ZOOMS.at(-1), Math.floor(($('#trackScroll').clientWidth - fixed.end - 60) / Math.max(1, n))));
}
function setZoom(zoom) {
  view.zoom = zoom;
  localStorage.setItem(ZOOM_KEY, String(zoom));
  renderTimeline();
  const scroller = $('#trackScroll');
  movePlayhead(); // to its place at the new zoom
  scroller.scrollLeft = view.playhead - scroller.clientWidth / 2;
  view.scrolled = scroller.scrollLeft;
}
function zoomBy(step) {
  const fw = view.layout?.fw || NORMAL_ZOOM;
  const next = step > 0 ? ZOOMS.find(z => z > fw) : ZOOMS.findLast(z => z < fw);
  if (next) setZoom(next);
}

const placeCss = ({left, right}) => `left:${left + 1}px;width:${Math.max(2, right - left - 2)}px`;
const place = box => `style="${placeCss(box)}"`;
const sizeClass = ({left, right}) => (right - left < 34 ? 'tiny' : right - left < 84 ? 'narrow' : '');

/** The place of boundary k on the track: the start of block k, or the end of the last block. */
function boundaryX(at, k) {
  const n = at.blocks.length;
  return k < n ? at.blocks[k].left : at.blocks[n - 1].right;
}
/** Where a look segment lies on the track: on its frames, or at its block edges while they are computed. */
function lookBox(seg, at) {
  const r = lookFrames(seg);
  if (r?.length && at.frames[r.start] !== undefined) return {left: at.frames[r.start], right: at.frames[r.start + r.length - 1] + at.fw};
  const {from, to} = segmentBounds(seg, blocks());
  if (from < 0 || to < 0) return null;
  const left = boundaryX(at, from);
  return {left, right: Math.max(left + 10, boundaryX(at, to))};
}

function blockElement(b, i, box) {
  const list = blocks(), seg = blockSeg(i), n = seg?.length || 0, selected = state.sel.kind === 'block' && state.sel.index === i;
  const meta = n ? `${n} frame${n === 1 ? '' : 's'} · ${(n / fps()).toFixed(1)} s` : '…';
  const needs = seg?.needs || [];
  const pins = (needs.includes('previous') ? '<span class="pin prev" aria-hidden="true">&lt;</span>' : '')
    + (needs.includes('next') ? '<span class="pin next" aria-hidden="true">&gt;</span>' : '');
  const takes = needs.length ? ` It takes ${needs.map(x => NEEDS_TEXT[x]).join(' and ')}.` : '';
  const issue = seg?.issue ? ` Problem: ${issueText(seg)}` : '';
  const del = list.length > 1 ? `<button class="block-del" data-del="${i}" title="Delete this block (Ctrl+Z undoes)" aria-label="Delete this block">×</button>` : '';
  const look = state.sel.kind === 'look' && selSegment() && coveredBlocks(selSegment(), list), covered = look && i >= look.first && i <= look.last;
  const classes = ['block', isTransition(b) && 'trans', selected && 'selected', covered && 'covered', seg?.issue && 'issue', sizeClass(box)].filter(Boolean).join(' ');
  return `<div class="${classes}" data-block="${i}" data-type="${b.type}" draggable="true" style="${placeCss(box)};--block-color:${BLOCK_INFO[b.type].color}"
      title="${esc(blockLabel(b))}, ${meta}.${takes}${issue} Drag to rearrange.">${pins}
    <span class="block-label"><span class="block-name">${seg?.issue ? '! ' : ''}${esc(blockLabel(b))}</span><span class="block-meta">${meta}</span></span>${del}</div>`;
}
/** A button between two blocks, or after the last one, that inserts a block there. */
function joint(i, at) {
  const n = blocks().length, left = i < n ? at.blocks[i].left : at.blocks[n - 1].right + 16;
  const active = state.picker?.at === i ? 'active' : '';
  return `<button class="joint ${i === n ? 'end' : ''} ${active}" data-insert="${i}" style="left:${left}px" title="Insert a block here" aria-label="Insert a block here">+</button>`;
}
const LANE_HINTS = {border: 'Drag across blocks to add a border', invert: 'Drag across blocks to invert the display', blink: 'Drag across blocks to let the display blink'};
function lookElement(lane, seg, at) {
  const box = lookBox(seg, at);
  if (!box || !Number.isFinite(box.left + box.right)) return '';
  const selected = state.sel.kind === 'look' && state.sel.id === seg.id, label = lookLabel(lane, seg);
  const shift = (end, cls) => (end?.offset ? `<span class="shift ${cls}">${end.offset > 0 ? '+' : '−'}${Math.abs(end.offset)}</span>` : '');
  const del = selected && box.right - box.left > 60 ? '<button class="look-del" data-look-del title="Delete this look (Delete)" aria-label="Delete this look">×</button>' : '';
  return `<div class="look ${selected ? 'selected' : ''}" data-lane="${lane}" data-style="${esc(seg.style || '')}" data-seg="${seg.id}" ${place(box)}
      title="${esc(label)}: from the ${esc(endText(seg.from, 'from'))} to the ${esc(endText(seg.to, 'to'))}. Drag it to move it, or its ends to other blocks.">
    <span class="handle start" data-side="from"></span>${shift(seg.from, 'start')}<span class="look-name">${esc(label)}</span>${shift(seg.to, 'end')}${del}<span class="handle end" data-side="to"></span></div>`;
}

function renderTimeline() {
  if (postponed(renderTimeline)) return;
  const list = blocks(), frames = plan?.frames || [], parts = plan?.parts || [], segs = plan?.segments || [];
  const at = view.layout = layoutTimeline(frameWidth()), track = $('#track');
  track.style.width = `${at.end + 60}px`;
  track.style.setProperty('--fw', `${at.fw}px`);
  track.style.setProperty('--fh', `${Math.max(9, Math.round((at.fw - 4) / 4))}px`);

  $('#blockStrip').innerHTML = list.map((b, i) => blockElement(b, i, at.blocks[i])).join('')
    + list.map((_, i) => (i ? joint(i, at) : '')).join('') + joint(list.length, at);

  $('#laneStrip').innerHTML = Object.entries(LANES).map(([lane, name]) => {
    const segments = looks()[lane];
    return `<div class="lane" data-lane="${lane}"><div class="lane-head"><span>${name}</span>
        <button class="lane-add ghost small" data-lane-add="${lane}" title="Add a ${name.toLowerCase()} look over the selected block" aria-label="Add a ${name.toLowerCase()} look">+</button></div>
      ${segments.length ? '' : `<span class="lane-hint" style="left:${GUTTER + 8}px">${LANE_HINTS[lane]}</span>`}${segments.map(seg => lookElement(lane, seg, at)).join('')}</div>`;
  }).join('');
  const gap = state.picker ? boundaryX(at, state.picker.at) : null;
  $('#gapMark').hidden = gap === null;
  if (gap !== null) $('#gapMark').style.left = `${gap - 2}px`;

  // budget: frames of the whole show and badge messages
  const n = frames.length, max = plan?.maxFrames || INFO.maxAnimationFrames, probs = problems();
  $('#budgetFill').style.width = `${Math.min(100, (n / max) * 100)}%`;
  $('#budgetText').textContent = !plan ? 'Computing frames…' : plan.error ? `Problem: ${plan.error}`
    : probs.length ? `Problem: ${probs[0]}` : `${n} / ${max} frames · ${parts.length} / ${INFO.maxMessages} messages`;
  $('#budget').classList.toggle('over', probs.length > 0);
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
  const film = $('#filmstrip'), tiles = [], every = at.fw >= 26 ? 1 : 5, chosen = selectedRange();
  for (const p of parts) {
    for (let i = p.start; i < p.start + p.length; i++) {
      if (at.frames[i] === undefined || !frames[i]) continue;
      const el = document.createElement('div'), canvas = document.createElement('canvas');
      el.className = `film${chosen && i >= chosen.start && i < chosen.start + chosen.length ? ' selected' : ''}`;
      el.style.left = `${at.frames[i]}px`;
      drawThumb(canvas, frames[i], at.fw > 60 ? 2 : 1);
      el.append(canvas, every === 1 || (i + 1) % every === 0 ? String(i + 1) : '');
      el.dataset.i = i;
      el.classList.toggle('over', i - p.start >= INFO.maxAnimationFrames);
      tiles.push(el);
    }
  }
  film.replaceChildren(...tiles);
  $('#zoomFit').classList.toggle('active', view.zoom === 'fit');
  $('#zoomOut').disabled = at.fw <= ZOOMS[0];
  $('#zoomIn').disabled = at.fw >= ZOOMS.at(-1);
  pv.lastKey = '';
}

/** Put the playhead where the preview is, and let the track fly along below it. */
function movePlayhead(now = pv.at) {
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

function selectFrame(i) {
  const seg = (plan?.segments || []).find(x => i >= x.start && i < x.start + x.length);
  if (!seg) return;
  if (blocks()[seg.index]?.type === 'drawing') state.drawFrame = Math.min(i - seg.start, blocks()[seg.index].frames.length - 1);
  select({kind: 'block', index: seg.index}, true);
}

/** Stop at a frame, select the block it belongs to, and bring it into view (for the arrow keys). */
function goToFrame(i) {
  const seg = (plan?.segments || []).find(x => i >= x.start && i < x.start + x.length);
  if (!seg) return;
  togglePlay(i);
  view.jumped = true;
  view.holdUntil = 0; // even if the mouse rests on the timeline
  if (state.sel.kind !== 'block' || seg.index !== state.sel.index) selectFrame(i);
  else if (selBlock()?.type === 'drawing') selectDrawFrame(i - seg.start);
}

/** The boundaries that a look may reach without running into another look of its lane. */
function laneRoom(lane, seg) {
  const list = blocks(), self = seg ? segmentBounds(seg, list) : null;
  let lo = 0, hi = list.length;
  for (const other of looks()[lane]) {
    if (other === seg) continue;
    const o = segmentBounds(other, list);
    if (self ? o.to <= self.from : false) lo = Math.max(lo, o.to);
    if (self ? o.from >= self.to : false) hi = Math.min(hi, o.from);
  }
  return [lo, hi];
}
/** Around block k: the blocks that no look of the lane covers. Null if one covers k. */
function freeAround(lane, k) {
  const list = blocks();
  let lo = 0, hi = list.length;
  for (const other of looks()[lane]) {
    const o = segmentBounds(other, list);
    if (o.from <= k && k < o.to) return null;
    if (o.to <= k) lo = Math.max(lo, o.to);
    if (o.from > k) hi = Math.min(hi, o.from);
  }
  return [lo, hi - 1];
}
/** The block above a place on the track, and the boundary nearest to it. */
function blockAt(x) {
  const at = view.layout;
  return at ? at.blocks.findIndex(box => x >= box.left && x < box.right) : -1;
}
function boundaryAt(x, lo = 0, hi = blocks().length) {
  let best = lo;
  for (let k = lo; k <= hi; k++) if (Math.abs(boundaryX(view.layout, k) - x) < Math.abs(boundaryX(view.layout, best) - x)) best = k;
  return best;
}
/** A new look over blocks first to last, or the one that covers the first already. */
function addSegment(lane, first, last = first) {
  const list = blocks(), covering = looks()[lane].find(seg => { const {from, to} = segmentBounds(seg, list); return from <= first && first < to; });
  if (covering) return select({kind: 'look', lane, id: covering.id});
  const seg = newSegment(lane, list[first].id, list[last].id);
  edit(() => { looks()[lane].push(seg); state.sel = {kind: 'look', lane, id: seg.id}; state.picker = null; });
  seekSelection();
}
/** Light up blocks first to last while a look is dragged over them. */
function markCovered(first = -1, last = -2) {
  $$('#blockStrip .block').forEach((el, i) => el.classList.toggle('covered', i >= first && i <= last));
}
/** A line at a boundary and a note on what happens there, while something is dragged. */
function showTip(x, text) {
  const tip = $('#laneTip');
  tip.hidden = x === null;
  if (x === null) return;
  tip.style.left = `${x}px`;
  $('span', tip).textContent = text;
}

function setupTimeline() {
  const track = $('#track'), scroller = $('#trackScroll'), film = $('#filmstrip');
  let dragFrom = null, edge = 0; // edge: -1 or 1 while a block is held at the left or right end of the track
  const scrollAtEdge = () => {
    if (dragFrom === null) return;
    scroller.scrollLeft += edge * 12;
    requestAnimationFrame(scrollAtEdge);
  };
  document.addEventListener('pointerdown', e => { redraw.pressed = !!e.target.closest('button, select, .block, .film, .lane'); }, true);
  window.addEventListener('pointerup', () => setTimeout(releaseRedraw)); // after the click
  window.addEventListener('pointercancel', () => { if (dragFrom === null) releaseRedraw(); }); // also comes when a drag starts
  document.addEventListener('change', e => { // the list of a select may swallow the pointerup
    if (e.target.matches('select')) { redraw.pressed = false; setTimeout(releaseRedraw); }
  }, true);
  track.addEventListener('click', e => {
    if (lookDrag.done) { lookDrag.done = false; return; } // the end of dragging a look
    const d = e.target.closest('[data-del]');
    if (d) { e.stopPropagation(); return deleteBlock(Number(d.dataset.del)); }
    const ins = e.target.closest('[data-insert]');
    if (ins) return openPicker(Number(ins.dataset.insert));
    const add = e.target.closest('[data-lane-add]');
    if (add) {
      return addSegment(add.dataset.laneAdd, state.sel.kind === 'block' ? state.sel.index : 0);
    }
    if (e.target.closest('[data-look-del]')) return deleteSegment(state.sel.id);
    const b = e.target.closest('[data-block]');
    if (b) select({kind: 'block', index: Number(b.dataset.block)});
  });

  /* Looks are made and changed by dragging in their lanes:
   * - on an empty spot: paint a new look over the blocks the pointer passes (a click covers one block);
   * - at an end of a look: move that end to another block boundary;
   * - on a look: move it by whole blocks (a click selects it).
   * While dragging, the blocks under it light up and a note says where it would be attached. */
  const lookDrag = {kind: '', done: false};
  const trackX = e => e.clientX - track.getBoundingClientRect().left;
  track.addEventListener('pointerdown', e => {
    const lane = e.target.closest('.lane');
    if (!lane || e.button !== 0 || e.target.closest('.lane-head, button')) return;
    const at = view.layout, list = blocks(), x = trackX(e), name = lane.dataset.lane;
    const el = e.target.closest('.look'), seg = el && findSegment(el.dataset.seg), handle = e.target.closest('.handle');
    if (seg) {
      const bounds = segmentBounds(seg, list);
      if (bounds.from < 0 || bounds.to < 0) return;
      Object.assign(lookDrag, {kind: handle ? 'end' : 'move', side: handle?.dataset.side, lane: name, seg, el, bounds, room: laneRoom(name, seg),
        start: boundaryAt(x), x0: x, moved: false, now: {...bounds}});
    } else {
      const k = blockAt(x), free = k >= 0 && freeAround(name, k);
      if (!free) return;
      const ghost = document.createElement('div');
      ghost.className = 'look ghost';
      lane.append(ghost);
      Object.assign(lookDrag, {kind: 'paint', lane: name, first: k, last: k, k0: k, free, el: ghost, moved: false});
      ghost.setAttribute('style', placeCss({left: at.blocks[k].left, right: at.blocks[k].right}));
      markCovered(k, k);
    }
    e.preventDefault();
    track.setPointerCapture(e.pointerId);
  });
  track.addEventListener('pointermove', e => {
    const g = lookDrag;
    if (!g.kind) return;
    const at = view.layout, list = blocks(), x = trackX(e);
    if (g.kind === 'paint') {
      const k = Math.max(g.free[0], Math.min(g.free[1], blockAt(x) < 0 ? (x < at.blocks[0].left ? 0 : list.length - 1) : blockAt(x)));
      [g.first, g.last] = [Math.min(g.k0, k), Math.max(g.k0, k)];
      g.moved ||= k !== g.k0;
      g.el.setAttribute('style', placeCss({left: at.blocks[g.first].left, right: at.blocks[g.last].right}));
      markCovered(g.first, g.last);
      return showTip(at.blocks[g.first].left, g.first === g.last ? `Block ${g.first + 1}` : `Blocks ${g.first + 1} to ${g.last + 1}`);
    }
    if (!g.moved && Math.abs(x - g.x0) < 4) return; // still a click
    g.moved = true;
    const [lo, hi] = g.room, now = {...g.bounds};
    if (g.kind === 'end' && g.side === 'from') now.from = boundaryAt(x, lo, g.bounds.to - 1);
    else if (g.kind === 'end') now.to = boundaryAt(x, g.bounds.from + 1, hi);
    else {
      const d = Math.max(lo - g.bounds.from, Math.min(hi - g.bounds.to, boundaryAt(x) - g.start));
      Object.assign(now, {from: g.bounds.from + d, to: g.bounds.to + d});
    }
    g.now = now;
    g.el.setAttribute('style', placeCss({left: boundaryX(at, now.from), right: boundaryX(at, now.to)}));
    markCovered(now.from, now.to - 1);
    const end = side => endText(endAt(list, now[side], side, g.seg[side]?.offset || 0), side);
    if (g.kind === 'end') showTip(boundaryX(at, now[g.side]), `${g.side === 'from' ? 'From' : 'To'}: ${end(g.side)}`);
    else showTip(boundaryX(at, now.from), `From the ${end('from')} to the ${end('to')}`);
  });
  const endLookDrag = cancelled => {
    const g = lookDrag;
    if (!g.kind) return;
    const kind = g.kind;
    g.kind = '';
    showTip(null);
    markCovered();
    if (kind === 'paint') {
      g.el.remove();
      lookDrag.done = true;
      if (!cancelled) addSegment(g.lane, g.first, g.last);
    } else if (!g.moved) {
      lookDrag.done = true;
      select({kind: 'look', lane: g.lane, id: g.seg.id});
    } else {
      lookDrag.done = true;
      const list = blocks(), {seg, now} = g;
      if (cancelled || now.from === g.bounds.from && now.to === g.bounds.to) return renderTimeline();
      edit(() => {
        for (const side of ['from', 'to']) {
          if (now[side] === g.bounds[side]) continue;
          seg[side] = (side === 'from' ? now.from === 0 && !seg.from : now.to === list.length && !seg.to) ? null
            : endAt(list, now[side], side, seg[side]?.offset || 0);
        }
        state.sel = {kind: 'look', lane: g.lane, id: seg.id};
      });
    }
    setTimeout(() => { lookDrag.done = false; }); // only the click right after the drag is swallowed
  };
  track.addEventListener('pointerup', () => endLookDrag(false));
  track.addEventListener('pointercancel', () => endLookDrag(true));

  // The track stops flying while the user points at it or scrolls it.
  const hold = ms => { view.holdUntil = Math.max(view.holdUntil, performance.now() + ms); };
  scroller.addEventListener('pointermove', () => hold(1200));
  scroller.addEventListener('scroll', () => { if (Math.abs(scroller.scrollLeft - view.scrolled) > 2) { view.scrolled = scroller.scrollLeft; hold(3000); } });
  scroller.addEventListener('wheel', e => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    if (e.timeStamp - (view.wheeled || 0) > 150) { view.wheeled = e.timeStamp; zoomBy(-e.deltaY); }
  }, {passive: false});
  $('#zoomIn').addEventListener('click', () => zoomBy(1));
  $('#zoomOut').addEventListener('click', () => zoomBy(-1));
  $('#zoomFit').addEventListener('click', () => setZoom(view.zoom === 'fit' ? NORMAL_ZOOM : 'fit'));
  const saved = localStorage.getItem(ZOOM_KEY);
  view.zoom = saved === 'fit' ? saved : ZOOMS.includes(Number(saved)) ? Number(saved) : NORMAL_ZOOM;

  /** New position of the dragged block: that of the block under the mouse, or the gap between two blocks. */
  const landing = e => {
    const el = e.target.closest ? e.target : e.target.parentElement; // Firefox may report a text node
    const over = el.closest('[data-block]');
    if (over) return Number(over.dataset.block);
    const middle = c => { const r = c.getBoundingClientRect(); return r.left + r.width / 2; };
    const before = $$('.block', track).filter(c => middle(c) < e.clientX).length;
    return before > dragFrom ? before - 1 : before;
  };
  const mark = to => $$('.block', track).forEach((c, i) => {
    c.classList.toggle('drop-before', i === to && to < dragFrom);
    c.classList.toggle('drop-after', i === to && to > dragFrom);
  });
  track.addEventListener('dragstart', e => {
    const c = e.target.closest('[data-block]');
    if (!c) return;
    dragFrom = Number(c.dataset.block);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', blockLabel(blocks()[dragFrom])); // some browsers do not drag without data
    edge = 0;
    requestAnimationFrame(scrollAtEdge);
  });
  track.addEventListener('dragover', e => {
    if (dragFrom === null) return;
    e.preventDefault();
    mark(landing(e));
    const box = scroller.getBoundingClientRect();
    edge = e.clientX < box.left + 50 ? -1 : e.clientX > box.right - 50 ? 1 : 0;
  });
  track.addEventListener('dragleave', e => { if (!track.contains(e.relatedTarget)) { mark(-1); edge = 0; } });
  track.addEventListener('drop', e => {
    if (dragFrom === null) return;
    e.preventDefault();
    const from = dragFrom, to = landing(e);
    mark(-1);
    dragFrom = null;
    releaseRedraw();
    if (to !== from) edit(() => moveBlock(from, to));
  });
  track.addEventListener('dragend', () => { mark(-1); dragFrom = null; releaseRedraw(); });

  $('#addBlockBtn').addEventListener('click', () => (state.picker ? closePicker() : openPicker(null)));

  // Click a frame to stop there, or drag along the frames to scrub.
  let scrubbed = -1;
  film.addEventListener('pointerdown', () => { scrubbed = -1; });
  film.addEventListener('pointermove', e => {
    const f = e.buttons === 1 && e.target.closest('.film[data-i]');
    if (!f || !redraw.pressed || Number(f.dataset.i) === (state.playing ? -1 : state.pausedFrame)) return;
    scrubbed = Number(f.dataset.i);
    togglePlay(scrubbed);
  });
  window.addEventListener('pointerup', () => { if (scrubbed >= 0) { selectFrame(scrubbed); scrubbed = -1; } });
  film.addEventListener('click', e => {
    const f = e.target.closest('.film');
    if (!f) return;
    togglePlay(Number(f.dataset.i));
    selectFrame(Number(f.dataset.i));
  });
}

/** Open the block picker in the right panel, to insert a block at index `at` (null: after the selected block). */
function openPicker(at) {
  state.picker = {at: at ?? insertionIndex()};
  renderTimeline(); renderInspector();
}
function closePicker() {
  state.picker = null;
  renderTimeline(); renderInspector();
}
/** After the selected block, or after the last block of the selected look. */
function insertionIndex() {
  if (state.sel.kind === 'look') { const seg = selSegment(); return seg ? Math.max(0, segmentBounds(seg, blocks()).to) : blocks().length; }
  return state.sel.index + 1;
}
function moveBlock(from, to) {
  const list = blocks(), [b] = list.splice(from, 1);
  list.splice(to, 0, b);
  state.sel = {kind: 'block', index: to};
}
function addBlock(type, at = null) {
  if (blocks().length >= INFO.maxBlocks) return showStatus(`A show can have at most ${INFO.maxBlocks} blocks.`, 'error', 4000);
  const where = at ?? insertionIndex(), b = newBlock(type);
  edit(() => {
    if (type === 'drawing') {
      const seg = blockSeg(where - 1);
      if (seg?.last) b.frames = [fromRows(seg.last)]; // continue from the previous picture
    }
    blocks().splice(where, 0, b);
    state.sel = {kind: 'block', index: where};
    state.picker = null;
    state.drawFrame = 0;
  });
}
/** A random start picture from the server: always the same for a seed, or without one a lively one with a new seed. */
async function randomizeLife(b, seed = '') {
  try {
    const res = await fetch('/api/random-picture', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({density: b.density, seed})});
    if (!res.ok) throw new Error((await res.json()).detail);
    const data = await res.json();
    const block = blocks().find(x => x.id === b.id); // the block object may have been replaced meanwhile
    if (block) edit(() => { block.grid = fromRows(data.rows); block.seed = data.seed; });
  } catch (err) { showStatus(`Could not make a random picture: ${err.message}`, 'error', 4000); }
}
function deleteBlock(i) {
  if (blocks().length === 1) return;
  edit(() => { removeBlock(show(), i); state.sel = {kind: 'block', index: Math.min(i, blocks().length - 1)}; });
}
function deleteSegment(id) {
  edit(() => {
    for (const lane of Object.keys(looks())) looks()[lane] = looks()[lane].filter(seg => seg.id !== id);
    state.sel = {kind: 'block', index: 0};
  });
}
function fixSelection() {
  const n = blocks().length;
  if (state.sel.kind === 'look' && !selSegment()) state.sel = {kind: 'block', index: 0};
  if (state.sel.kind === 'block') state.sel.index = Math.max(0, Math.min(state.sel.index, n - 1));
  const b = selBlock();
  if (b?.type === 'drawing') state.drawFrame = Math.max(0, Math.min(state.drawFrame, b.frames.length - 1));
}
function select(sel, keepPreview = false) {
  state.sel = sel;
  state.picker = null;
  if (!keepPreview) state.drawFrame = 0;
  fixSelection();
  if (!keepPreview) seekSelection();
  renderTimeline(); renderEditorPanel(); renderInspector(); updatePreviewInfo();
}

/* ================================================================ editor */
/** The picture the pixel editor works on, or null. */
function editorTarget() {
  const c = selBlock();
  if (c?.type === 'drawing') return {get: () => c.frames[state.drawFrame], set: g => { c.frames[state.drawFrame] = g; }};
  if (c?.type === 'life' && c.start === 'own') return {get: () => c.grid, set: g => { c.grid = g; }};
  return null;
}
const curGrid = () => editorTarget()?.get();
function setCurGrid(g) { editorTarget()?.set(g); }

const ed = {cs: 16, drawing: false, value: 1, start: null, hover: null, lastCell: null, shift: false};

function renderEditorPanel() {
  const target = editorTarget(), c = selBlock();
  $('#editorPanel').hidden = !target;
  if (!target) return;
  const drawing = c?.type === 'drawing';
  $('#drawingFrames').hidden = !drawing;
  $('#onionWrap').hidden = !drawing;
  if (drawing) {
    $('#editorTitle').textContent = 'Draw this block';
    $('#editorHint').textContent = 'Each frame is one picture of the drawing.';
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
  const color = state.project.ledColor, c = selBlock();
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
  const c = selBlock(), box = $('#frames');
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
  const c = selBlock();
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
  renderEditor();
  if (selBlock()?.type === 'drawing') {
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
  const c = selBlock();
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
    pictureOp(() => (gw(state.clipboard) === W ? clone(state.clipboard) : centerInto(state.clipboard)));
  },
  addFrame: () => framesOp(c => { c.frames.splice(state.drawFrame + 1, 0, blank()); state.drawFrame++; }),
  dupFrame: () => framesOp(c => { c.frames.splice(state.drawFrame + 1, 0, clone(c.frames[state.drawFrame])); state.drawFrame++; }),
  delFrame: () => framesOp(c => {
    if (c.frames.length === 1) c.frames[0] = blank();
    else { c.frames.splice(state.drawFrame, 1); state.drawFrame = Math.min(state.drawFrame, c.frames.length - 1); }
  }),
  delAllFrames: () => {
    const c = selBlock();
    if (c?.type !== 'drawing') return;
    const n = c.frames.length;
    framesOp(cl => { cl.frames = [blank()]; state.drawFrame = 0; });
    showStatus(`Deleted ${n} frame${n > 1 ? 's' : ''}. Press Ctrl+Z to undo.`, 'ok', 5000);
  },
  moveFrameLeft: () => { if (state.drawFrame > 0) framesOp(c => { const f = c.frames, i = state.drawFrame; [f[i - 1], f[i]] = [f[i], f[i - 1]]; state.drawFrame--; }); },
  moveFrameRight: () => {
    const c = selBlock();
    if (c?.type === 'drawing' && state.drawFrame < c.frames.length - 1) framesOp(cl => { const f = cl.frames, i = state.drawFrame; [f[i + 1], f[i]] = [f[i], f[i + 1]]; state.drawFrame++; });
  },
};

function setupEditor() {
  $$('[data-tool]').forEach(b => b.addEventListener('click', () => setTool(b.dataset.tool)));
  $$('[data-op]').forEach(b => b.addEventListener('click', () => OPS[b.dataset.op]()));
  $('#onionToggle').addEventListener('change', e => { state.onion = e.target.checked; renderEditor(); });
  const sel = $('#stampSelect');
  STAMPS.forEach((p, i) => sel.add(new Option(p.name, String(i))));
  sel.add(new Option('Text…', 'text'));
  sel.addEventListener('change', () => {
    const v = sel.value;
    if (v === '') return setTool('pen');
    if (v === 'text') {
      const t = prompt('Text to place:', 'Hi');
      if (!t) { sel.value = ''; return; }
      fetch('/api/text-image', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: t})})
        .then(r => r.json()).then(d => setStamp(fromRows(d.rows), `“${t}”`))
        .catch(err => showStatus(`Could not make the text: ${err.message}`, 'error', 4000));
      return;
    }
    const p = STAMPS[Number(v)];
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
const secs = n => `≈ ${(n / fps()).toFixed(1)} s`;
const duration = n => `<span class="time">${secs(n)}</span>`;
const NUMERIC_KEYS = ['every', 'raise', 'step', 'hold', 'move', 'generations', 'skip', 'frames', 'swap', 'outline_blink',
  'border_dash', 'border_gap', 'border_speed', 'border_blink', 'invert_blink', 'invert_sweep', 'blink_every',
  'length', 'paddle', 'start_length', 'margin', 'wave_length', 'wave_every', 'glitch_every'];
const AUTO_KEYS = ['gap', 'wave_height']; // numbers that are chosen automatically if the field is empty

const options = (names, value) => Object.entries(names).map(([k, v]) => `<option value="${k}" ${String(value) === k ? 'selected' : ''}>${v}</option>`).join('');
/** One line of the inspector: name, control, and what follows it (a unit, a duration or a button). */
const field = (label, control, after = '') => `<label class="field"><span class="name">${label}</span><span class="control">${control}${after && `<span class="after">${after}</span>`}</span></label>`;
const selectField = (label, k, names, value, after) => field(label, `<select data-k="${k}">${options(names, value)}</select>`, after);
/** A number setting, with the range that the server allows for it. */
const numberField = (label, k, value, unit = '', extra = '', lo = RANGES[k][0], hi = RANGES[k][1]) =>
  field(label, `<input type="number" data-k="${k}" min="${lo}" max="${hi}" value="${value}" ${extra}>`, unit);
const framesField = (label, k, value, lo, hi) => numberField(label, k, value, `frames ${duration(value)}`, '', lo, hi);
const textField = (c, max, label = 'Text', k = 'text') => field(label, `<input type="text" data-k="${k}" value="${esc(c[k])}" maxlength="${max}">`);
const checkField = (k, on, label) => `<label class="check"><input type="checkbox" data-k="${k}" ${on ? 'checked' : ''}> ${label}</label>`;
const group = (title, ...fields) => `<div class="group"><h3>${title}</h3>${fields.join('')}</div>`;
const marginField = b => numberField('Playing field', 'margin', b.margin ?? 0, 'pixels in from the edge');

const SEED_HINT = 'The seed decides everything random: the same seed always gives the same animation. It can be a number or any text.';
const seedInput = (b, button) => field('Seed', `<input type="text" data-k="seed" value="${esc(b.seed)}" maxlength="40" placeholder="none" title="${SEED_HINT}">`, button);
/** The seed of a block, if anything about it is random. */
const seedField = b => (isRandom(b) ? seedInput(b, `<button class="ghost small" data-act="reseed" title="Take a new random seed. ${SEED_HINT}">Shuffle</button>`) : '');
/** Settings that only some motions of a text have. */
function motionFields(b) {
  if (b.motion === 'wave') return selectField('Runs to the', 'from', {right: 'Left', left: 'Right'}, b.from) + numberField('Wave height', 'wave_height', b.wave_height, 'pixels', 'placeholder="auto"')
    + numberField('Wave length', 'wave_length', b.wave_length, 'pixels') + framesField('A wave every', 'wave_every', b.wave_every);
  if (b.motion === 'glitch') return framesField('Glitch every', 'glitch_every', b.glitch_every)
    + selectField(TEXT_OPTIONS.glitch_strength[0], 'glitch_strength', TEXT_OPTIONS.glitch_strength[1], b.glitch_strength);
  return '';
}
function fontFields(c) {
  const onGround = c.motion === 'jump' || c.motion === 'pixels';
  if (c.second === 'line') return numberField('Letter gap', 'gap', c.gap, 'pixels', 'placeholder="auto"');
  return [selectField('Font', 'font', FONTS, c.font), numberField('Letter gap', 'gap', c.gap, 'pixels', 'placeholder="auto"'),
    onGround ? '' : numberField('Raise by', 'raise', c.raise, 'pixels')].join('');
}
const TURNS_HINT = 'The texts take turns while they stand still, so let them stand for longer than one swap.';
function secondTextFields(c) {
  if (c.second === 'none') return selectField('Second text', 'second', SECOND_TEXTS, c.second);
  const pick = selectField('Second text', 'second', SECOND_TEXTS, c.second) + textField(c, INFO.maxText, c.second === 'line' ? 'Line 2' : 'Text 2', 'text2');
  if (c.second === 'line') return `${pick}<p class="hint">Two lines fill the display from top to bottom, so there is no outline, and a border covers their edges.</p>`;
  return pick + framesField('Swap every', 'swap', c.swap) + (['scroll_in', 'typewriter', 'run'].includes(c.motion) ? `<p class="hint">${TURNS_HINT}</p>` : '');
}

function blockFields(b) {
  if (b.type === 'text') {
    const scrolls = b.motion.startsWith('scroll');
    return group('Text', textField(b, INFO.maxText, b.second === 'line' ? 'Line 1' : 'Text'), secondTextFields(b), fontFields(b),
      b.second === 'line' ? '' : selectField('Outline', 'outline', OUTLINES, b.outline) + (b.outline === 'blink' ? framesField('Blink every', 'outline_blink', b.outline_blink) : ''))
      + group('Motion', selectField('Motion', 'motion', MOTIONS, b.motion),
        scrolls || b.motion === 'run' ? selectField('Enter from', 'from', {right: 'Right', left: 'Left'}, b.from) : '',
        scrolls ? numberField('Scroll by', 'step', b.step, 'pixels per frame') : '',
        MOVES.includes(b.motion) ? framesField('Move for', 'move', b.move) : '',
        b.motion !== 'scroll_through' ? framesField({still: 'Show for', glitch: 'Show for', run: 'Stay for', jump: 'First stand for', pixels: 'First stand for', wave: 'First stand for'}[b.motion] || 'Then hold for', 'hold', b.hold, ['still', 'glitch'].includes(b.motion) ? 1 : undefined) : '',
        motionFields(b), seedField(b),
        scrolls ? '<p class="hint">Long texts need many frames: a show holds about ' + INFO.maxShowFrames + ' frames in all.</p>' : '',
        marginField(b));
  }
  if (b.type === 'drawing') return `<p class="hint">Draw the ${b.frames.length === 1 ? 'frame' : `${b.frames.length} frames`} of this block in the editor below the timeline.</p>`;
  if (b.type === 'life') {
    const scene = SCENE_FRAMES[b.start];
    return group('Start', selectField('Start from', 'start', LIFE_STARTS, b.start),
      b.start === 'own' ? numberField('Density', 'density', b.density, 'share of lit pixels', 'step="0.05"')
        + seedInput(b, '<button class="ghost small" data-act="newStart" title="Fill the start picture with a new, lively random one">Shuffle</button>')
        + '<button data-act="randomize" title="The same seed and density always give the same picture">Fill start picture from the seed</button>' : '',
      scene ? `<p class="hint">Gliders that never collide. It repeats seamlessly after ${scene} generations.</p>` : '',
      numberField('Skip the first', 'skip', b.skip, 'generations'))
      + group('Course', framesField('Show for', 'generations', b.generations), numberField('Pace', 'every', b.every, 'generations per frame'),
        scene ? '' : selectField('Edges', 'wrap', {1: 'Wrap around (torus)', 0: 'Open (patterns fly away)'}, b.wrap ? '1' : '0'),
        checkField('stop_on_repeat', b.stop_on_repeat, 'Stop when it repeats'), checkField('backwards', b.backwards, 'Then play it backwards'));
  }
  if (b.type === 'pong' || b.type === 'snake') {
    const pong = b.type === 'pong';
    return group('Game', framesField('Play for', 'length', b.length),
      numberField('Pace', 'every', b.every, pong ? 'steps of the ball per frame' : 'steps of the snake per frame'),
      pong ? numberField('Paddles', 'paddle', b.paddle, 'pixels high') + checkField('net', b.net, 'Net in the middle')
        : numberField('Snake starts with', 'start_length', b.start_length, 'pixels'),
      seedField(b),
      marginField(b))
      + group('Ending', selectField('At the end', 'ending', INFO.gameEndings[b.type], b.ending),
        pong && b.ending === 'fails' ? selectField('Who misses', 'loser', INFO.losers, b.loser) : '',
        `<p class="hint">${b.ending === 'fails'
          ? `${pong ? 'A paddle misses the ball' : 'The snake runs into a wall or itself'} shortly before the end, then ${pong ? 'it' : 'the snake'} blinks until the block is over. A block that is too short for this gets longer.`
          : pong ? 'The rally goes on forever and the block loops without a jump. Its length is rounded to whole rounds of the ball (there and back).'
          : 'The game simply stops when the block is over. A snake that gets stuck starts again.'}</p>`);
  }
  if (b.type === 'generator') {
    const kinds = Object.fromEntries(Object.entries(INFO.generators).map(([k, [name]]) => [k, name]));
    const settings = Object.entries(INFO.generatorOptions[b.effect]).map(([k, [standard]]) => {
      const [label, names] = INFO.generatorOptionLabels[k];
      return selectField(label, k, names, b[k] ?? standard);
    });
    return group('Effect', selectField('Effect', 'effect', kinds, b.effect), `<p class="hint">${INFO.generators[b.effect][1]}</p>`,
      framesField('Play for', 'length', b.length), ...settings,
      seedField(b),
      marginField(b), '<p class="hint">It loops without a jump: the last frame leads smoothly into the first.</p>');
  }
  return group('Pause', framesField('Pause for', 'frames', b.frames), selectField('Show', 'show', PAUSE_SHOWS, b.show),
    `<p class="hint">${b.show === 'next' ? 'Shows the first picture of the next block, for example the pile that it rises from. After the last block comes the first one.'
      : 'Freezes the last picture of the block before, for example the pile after a collapse.'}</p>`);
}

function transitionOptionFields(t) {
  const unused = t.by === 'grains' ? ['bounces'] : []; // only letters bounce
  return Object.entries(INFO.transitionOptions[t.type] || {}).filter(([key]) => !unused.includes(key)).map(([key, [standard, choices]]) => {
    const [label, names] = (t.type.startsWith('rise_') && RISE_OPTIONS[key]) || TRANS_OPTIONS[key], chosen = String(t[key] ?? standard);
    return field(label, `<select data-k="${key}">${choices.map(v => `<option value="${v}" ${v === chosen ? 'selected' : ''}>${names[v]}</option>`).join('')}</select>`);
  }).join('');
}
/** Change the type of a transition, and keep only the settings that the new type has, too. */
function setTransitionType(t, type) {
  const fresh = INFO.blockDefaults[type], known = INFO.transitionOptions[type] || {};
  for (const key of Object.keys(TRANS_OPTIONS)) if (!known[key]?.[1].includes(t[key])) delete t[key];
  for (const [key, [standard]] of Object.entries(known)) if (!(key in t)) t[key] = standard;
  Object.assign(t, {type, frames: fresh.frames});
}
const flashFrames = t => (t.type === 'flash' && Number(t.flashes) ? 2 * t.flashes - 1 : 1); // needed at least

function transitionFields(t) {
  const info = BLOCK_INFO[t.type], kinds = TRANS_GROUPS.find(([title]) => title === info.group)[1];
  const types = `<div class="type-grid">${kinds.map(k =>
    `<button class="${t.type === k ? 'active' : 'ghost'}" data-trans-type="${k}" title="${esc(BLOCK_INFO[k].description)}">${BLOCK_INFO[k].name}</button>`).join('')}</div>`;
  return group(info.group, types, `<p class="hint">${info.description}</p>`,
    framesField('Length', 'frames', t.frames, flashFrames(t), RANGES.transition_frames[1]) + (t.type.endsWith('sand') ? '<p class="hint">At most: it ends when every grain has landed.</p>' : ''),
    ['wipe', 'push'].includes(t.type) ? selectField('Direction', 'direction', {left: 'Left', right: 'Right', up: 'Up', down: 'Down'}, t.direction) : '',
    transitionOptionFields(t),
    seedField(t),
    marginField(t),
    checkField('take_looks', t.take_looks, 'Take the looks along (a border falls with the sand)'));
}

/** Where a block gets its pictures from, in words. */
function bindingText(b, i) {
  const seg = blockSeg(i), needs = seg?.needs || [], n = blocks().length;
  if (!needs.length) return '';
  const name = k => `block ${k + 1} (${blockName(blocks()[k].type)})`;
  const parts = needs.map(side => (side === 'previous' ? `the end of ${name((i - 1 + n) % n)}` : `the start of ${name((i + 1) % n)}`));
  return `<p class="hint">Takes ${parts.join(' and ')}.</p>`;
}

const lookOptions = lane => ({border: BORDERS, invert: INVERSIONS, blink: {blink: 'Dark every few frames'}}[lane]);
/** Something that repeats faster than twice per dash seems to flicker or to move backwards. */
const dashHint = c => (c.border_speed * 2 >= Number(c.border_dash) + Number(c.border_gap) ? 'At this speed, dashes this short seem to flicker or to move backwards. Make them longer or slower.'
  : 'The dashes are fitted to the display, so their lengths are approximate.');
function lookSettings(lane, seg) {
  if (lane === 'blink') return framesField('Blink every', 'blink_every', seg.blink_every);
  if (lane === 'invert') return seg.style === 'blink' ? framesField('Blink every', 'invert_blink', seg.invert_blink)
    : seg.style === 'wipe' ? framesField('Sweep every', 'invert_sweep', seg.invert_sweep) : '';
  if (seg.style === 'blink') return framesField('Blink every', 'border_blink', seg.border_blink);
  if (seg.style !== 'dashes') return '';
  return `<div class="field"><span class="name">Presets</span><span class="control">${Object.entries(BORDER_PRESETS).map(([k, p]) => `<button class="ghost small" data-preset="${k}">${p.name}</button>`).join('')}</span></div>${
    numberField('Dash', 'border_dash', seg.border_dash, 'pixels')}${numberField('Gap', 'border_gap', seg.border_gap, 'pixels')}${
    selectField('Direction', 'border_direction', BORDER_DIRECTIONS, seg.border_direction)}${
    numberField('Speed', 'border_speed', seg.border_speed, 'pixels per frame', 'step="0.25"')}<p class="hint" id="dashHint">${dashHint(seg)}</p>`;
}
/** Where a look begins or ends: the start or end of a block, and frames before or after it. */
function endFields(seg, side) {
  const list = blocks(), names = {'': side === 'from' ? 'Start of the show' : 'End of the show'};
  list.forEach((b, k) => { names[b.id] = `Block ${k + 1}: ${blockName(b.type)}`; });
  const at = seg[side];
  return field(side === 'from' ? 'From' : 'To', `<select data-end="${side}">${options(names, at?.id ?? '')}</select>`)
    + (at ? field('Edge', `<select data-edge="${side}">${options({start: 'Start of the block', end: 'End of the block'}, edgeOf(at, side))}</select>`)
      + numberField('Shift by', 'offset', at.offset || 0, 'frames (negative: earlier)', `data-offset="${side}"`) : '');
}
function lookFields(lane, seg) {
  const style = lane === 'blink' ? '' : selectField('Style', 'style', lookOptions(lane), seg.style);
  return group(LANES[lane], style, lookSettings(lane, seg))
    + group('Where', endFields(seg, 'from'), endFields(seg, 'to'),
      '<p class="hint">Each end is attached to the start or end of a block, so the look stays with it when blocks are moved or get longer. In the lane, drag the look to move it, or its ends to other blocks.</p>')
    + '<button class="ghost danger" data-act="deleteLook">Delete this look</button>';
}

/** What the inspector shows. A field that disappears while it has the focus still reports its value afterwards;
 * that must not end up in the block that is selected by then. */
let inspected = '';
const inspectedNow = () => (state.picker ? 'picker' : state.sel.kind === 'look' ? `look ${state.sel.id}` : `block ${blocks()[state.sel.index]?.id}`);

/** The block picker: every kind of block, by group, to insert at state.picker.at. */
function pickerHtml() {
  const n = blocks().length, at = state.picker.at;
  const where = at >= n ? 'at the end of the show' : at === 0 ? 'at the start of the show' : `between block ${at} and block ${at + 1}`;
  const card = type => `<button class="pick" data-add="${type}" style="--block-color:${BLOCK_INFO[type].color}"><b>${BLOCK_INFO[type].name}</b><span>${esc(BLOCK_INFO[type].description || '')}</span></button>`;
  const groups = [...INFO.contentGroups, ...TRANS_GROUPS];
  return `<p class="hint">The new block goes ${where} (marked in the timeline). Transitions take their pictures from the blocks next to them.</p>
    ${groups.map(([title, kinds]) => `<div class="group"><h3>${title}</h3><div class="pick-grid">${kinds.map(card).join('')}</div></div>`).join('')}
    <button class="ghost" data-act="closePicker">Cancel</button>`;
}

function renderInspector() {
  if (postponed(renderInspector)) return;
  inspected = ''; // until the new fields are there
  const s = show();
  $('#showSpeed').value = s.speed;
  $('#speedLabel').textContent = `${s.speed} · ${fpsText()} frames/s${timing.fps[s.speed] ? ' (timed)' : ''}`;
  renderTiming();
  $('#showBrightness').value = s.brightness;
  $('#showMessages').value = s.messages;
  $('#messagesHint').textContent = s.messages === 'manual'
    ? `Tick “Start a new badge message here” on a block. Each message holds at most ${INFO.maxAnimationFrames} frames. Without M1-8, the badge button switches between messages.`
    : 'Long shows are split into badge messages automatically. After the upload, press the badge button until it shows M1-8.';

  const body = $('#selBody');
  if (state.picker) {
    $('#selTitle').textContent = 'Add a block';
    body.innerHTML = pickerHtml();
  } else if (state.sel.kind === 'look') {
    const seg = selSegment();
    $('#selTitle').textContent = `Look: ${LANES[state.sel.lane]}`;
    body.innerHTML = lookFields(state.sel.lane, seg);
  } else {
    const i = state.sel.index, b = blocks()[i], n = blocks().length, seg = blockSeg(i);
    $('#selTitle').textContent = `Block ${i + 1}: ${blockName(b.type)}`;
    const issue = seg?.issue ? `<p class="info-box warn">${issueText(seg)}</p>` : '';
    const message = show().messages === 'manual' && i > 0
      ? `<label class="check new-msg"><input type="checkbox" data-k="new_message" ${b.new_message ? 'checked' : ''}> Start a new badge message here</label>` : '';
    body.innerHTML = `<div class="block-actions">
        <button class="ghost small" data-act="left" title="Move earlier" aria-label="Move earlier" ${i === 0 ? 'disabled' : ''}>Earlier</button>
        <button class="ghost small" data-act="right" title="Move later" aria-label="Move later" ${i === n - 1 ? 'disabled' : ''}>Later</button>
        <button class="ghost small" data-act="duplicate" title="Duplicate this block">Duplicate</button>
        <button class="ghost small danger" data-act="delete" title="Delete this block (Ctrl+Z undoes)" ${n === 1 ? 'disabled' : ''}>Delete</button>
      </div>${issue}${bindingText(b, i)}${isTransition(b) ? transitionFields(b) : blockFields(b)}${message}`;
  }
  inspected = inspectedNow();
}

function setupInspector() {
  const body = $('#selBody');
  body.addEventListener('focusin', () => pushUndo());
  /** The block or look segment that the fields belong to. */
  const target = () => (state.sel.kind === 'look' ? selSegment() : selBlock());
  const apply = (e, live) => {
    const el = e.target;
    if (inspected !== inspectedNow()) return;
    const c = target();
    if (!c) return;
    if (el.dataset.end || el.dataset.edge) { // where a look begins or ends
      const side = el.dataset.end || el.dataset.edge, seg = c;
      if (el.dataset.end) seg[side] = el.value ? {id: el.value, edge: edgeOf(seg[side], side), offset: 0} : null;
      else seg[side] = {...seg[side], edge: el.value};
      const {from, to} = segmentBounds(seg, blocks()); // keep it the right way round
      if (from > to) [seg.from, seg.to] = [seg.to, seg.from];
      return changed({inspector: !live});
    }
    if (el.dataset.offset) {
      const end = c[el.dataset.offset];
      if (end) end.offset = Math.round(num(el.value, RANGES.offset[0], RANGES.offset[1], 0));
      return changed({inspector: !live});
    }
    const k = el.dataset.k;
    if (!k) return;
    const lo = el.min === '' ? -Infinity : Number(el.min), hi = el.max === '' ? Infinity : Number(el.max);
    c[k] = el.type === 'checkbox' ? el.checked
      : k === 'wrap' ? el.value === '1'
      : NUMERIC_KEYS.includes(k) ? num(el.value, lo, hi, c[k])
      : AUTO_KEYS.includes(k) ? (el.value === '' ? '' : num(el.value, ...RANGES[k], ''))
      : k === 'density' ? num(el.value, 0.05, 0.8, 0.25)
      : el.value;
    if (k === 'second' && c.second === 'alternate') c.hold = Math.max(c.hold, 2 * c.swap); // long enough to see both
    if (k.startsWith('border_') && $('#dashHint')) $('#dashHint').textContent = dashHint(c);
    if (k === 'start' && SCENE_FRAMES[c.start]) Object.assign(c, {generations: SCENE_FRAMES[c.start], every: 1}); // one loop
    if (k === 'flashes') c.frames = Math.max(c.frames, flashFrames(c));
    changed({inspector: !live});
  };
  body.addEventListener('input', e => {
    if (!e.target.matches('input[type=text], input[type=number]')) return;
    apply(e, true);
    const time = $('.time', e.target.closest('.field') || body);
    if (time) time.textContent = secs(Number(e.target.value)); // the fields are only redrawn after typing
  });
  body.addEventListener('change', e => {
    const el = e.target;
    if (!el.matches('input[type=text], input[type=number]')) return apply(e, false);
    if (inspected !== inspectedNow()) return;
    apply(e, true);
    const c = target();
    if (!c) return;
    el.value = el.dataset.offset ? c[el.dataset.offset]?.offset ?? 0 : c[el.dataset.k]; // as it was clamped
    const time = $('.time', el.closest('.field'));
    if (time) time.textContent = secs(Number(el.value));
  });
  body.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.add) return addBlock(b.dataset.add, state.picker?.at ?? null);
    if (b.dataset.transType) return edit(() => setTransitionType(selBlock(), b.dataset.transType));
    if (b.dataset.preset) return edit(() => Object.assign(selSegment(), BORDER_PRESETS[b.dataset.preset].settings, {style: 'dashes'}));
    const i = state.sel.index, act = b.dataset.act;
    if (act === 'left') edit(() => moveBlock(i, i - 1));
    else if (act === 'right') edit(() => moveBlock(i, i + 1));
    else if (act === 'duplicate') {
      if (blocks().length >= INFO.maxBlocks) return showStatus(`A show can have at most ${INFO.maxBlocks} blocks.`, 'error', 4000);
      const copy = blockFromJSON({...JSON.parse(JSON.stringify(blockToJSON(blocks()[i]))), id: uid()});
      edit(() => { blocks().splice(i + 1, 0, copy); state.sel = {kind: 'block', index: i + 1}; });
    } else if (act === 'delete') deleteBlock(i);
    else if (act === 'deleteLook') deleteSegment(state.sel.id);
    else if (act === 'closePicker') closePicker();
    else if (act === 'reseed') edit(() => { selBlock().seed = String(randSeed()); });
    else if (act === 'newStart') randomizeLife(selBlock());
    else if (act === 'randomize') randomizeLife(selBlock(), String(selBlock().seed));
  });

  $('#showSpeed').addEventListener('pointerdown', () => pushUndo());
  $('#showSpeed').addEventListener('input', e => { show().speed = Number(e.target.value); pv.t0 = performance.now(); changed({compile: false}); });
  setupTiming();
  INFO.brightness.forEach(b => $('#showBrightness').add(new Option(`${b} %`, b)));
  $('#showBrightness').addEventListener('change', e => { pushUndo(); show().brightness = Number(e.target.value); changed({compile: false}); });
  $('#showMessages').addEventListener('change', e => edit(() => { show().messages = e.target.value; }));
}

/* ================================================================ timing the badge */
// The badge cannot tell how fast it plays, so the user taps along. Kept in the browser, not in the project.
const timing = {fps: {}, taps: [], speed: 0};
/** Frames per second according to the taps, or null. */
function tappedFps() {
  const {taps} = timing, n = plan?.frames.length || 0;
  return taps.length > 1 && n ? n * (taps.length - 1) * 1000 / (taps[taps.length - 1] - taps[0]) : null;
}
function renderTiming() {
  const speed = show().speed, n = plan?.frames.length || 0;
  if (timing.speed !== speed) Object.assign(timing, {speed, taps: []});
  const problem = n < 2 ? 'The show needs at least two frames.' : '';
  const loops = timing.taps.length - 1, value = tappedFps();
  $('#timingTap').disabled = !!problem;
  $('#timingSave').disabled = !!problem || loops < 3;
  $('#timingRestart').disabled = loops < 0;
  $('#timingReset').hidden = !Object.keys(timing.fps).length;
  $('#timingResult').textContent = problem || (loops < 0 ? '' : loops === 0 ? 'Started. Tap at every restart.'
    : `${loops} loop${loops === 1 ? '' : 's'}: ${fpsText(value)} frames/s at speed ${speed} (preview: ${fpsText()})${loops < 3 ? `, ${3 - loops} more to go` : ''}`);
}
function setupTiming() {
  try {
    for (const [speed, value] of Object.entries(JSON.parse(localStorage.getItem(FPS_KEY)) || {}))
      if (INFO.animationFps[speed - 1] && value > 0.1 && value < 200) timing.fps[speed] = value;
  } catch { /* not timed yet */ }
  const use = measured => {
    timing.fps = measured;
    timing.taps = [];
    localStorage.setItem(FPS_KEY, JSON.stringify(measured));
    rebuildPlaylist();
    pv.t0 = performance.now();
    renderAll();
    updatePreviewInfo();
  };
  const tap = () => { timing.taps.push(performance.now()); renderTiming(); };
  $('#timingTap').addEventListener('pointerdown', e => { if (e.button === 0) tap(); });
  $('#timingTap').addEventListener('keydown', e => {
    if (e.key !== ' ' && e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation(); // the space bar would pause the preview
    if (!e.repeat) tap();
  });
  $('#timingSave').addEventListener('click', () => use({...timing.fps, [show().speed]: tappedFps()}));
  $('#timingRestart').addEventListener('click', () => { timing.taps = []; renderTiming(); });
  $('#timingReset').addEventListener('click', () => use({}));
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
    if (!target) return showStatus('Select a drawing or a Game of Life start picture first.', 'error', 5000);
    const img = importedImage;
    const k = Math.min(W / img.width, H / img.height), w = Math.max(1, Math.round(img.width * k)), h = Math.max(1, Math.round(img.height * k));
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
    pictureOp(() => centerInto(full));
  });
  const download = (data, name) => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([data], {type: 'application/json'}));
    a.download = name; a.click(); URL.revokeObjectURL(a.href);
  };
  $('#exportBtn').addEventListener('click', () => download(serialize(), 'badge-project.json'));
  $('#exportTimelineBtn').addEventListener('click', () => {
    download(JSON.stringify(showToJSON(), null, 1), 'badge-show.json');
    showStatus('Saved. Upload it with: uv run badge show badge-show.json', 'ok', 8000);
  });
  $('#importFile').addEventListener('change', async e => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const p = deserialize(await file.text());
      pushUndo();
      state.project = p;
      afterProjectLoad();
      showStatus('Project imported. Ctrl+Z goes back.', 'ok', 3000);
    } catch (err) { showStatus(`Import failed: ${err.message}`, 'error'); }
    e.target.value = '';
  });
  $('#resetBtn').addEventListener('click', () => {
    if (!confirm('Start over with an empty show? Export first if you want to keep it.')) return;
    pushUndo();
    state.project = newProject();
    afterProjectLoad();
  });
}
/** The interface has the color of the LEDs. */
function applyAccent() {
  const color = state.project.ledColor, style = document.documentElement.style;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16));
  style.setProperty('--accent', color);
  style.setProperty('--on-accent', 0.299 * r + 0.587 * g + 0.114 * b > 140 ? '#000' : '#fff'); // readable on bright colors
  $$('#colorMenu button').forEach(el => el.classList.toggle('active', el.dataset.color === color));
}
function setupColor() {
  const btn = $('#colorBtn'), menu = $('#colorMenu');
  const open = on => { menu.hidden = !on; btn.setAttribute('aria-expanded', on); };
  $$('button', menu).forEach(el => $('.brand-dot', el).style.setProperty('--accent', el.dataset.color));
  btn.addEventListener('click', () => open(menu.hidden));
  menu.addEventListener('click', e => {
    const el = e.target.closest('button');
    if (!el) return;
    state.project.ledColor = el.dataset.color;
    open(false);
    applyAccent(); renderAll(); scheduleSave();
  });
  document.addEventListener('pointerdown', e => { if (!e.target.closest('.brand')) open(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') open(false); });
}

/* ================================================================ keys */
/** The frame that the preview shows. */
const hereNow = () => Math.min(state.playing ? pv.idx : state.pausedFrame ?? 0, Math.max(0, (plan?.frames.length || 0) - 1));
function setupKeys() {
  document.addEventListener('keydown', e => {
    if (e.target.closest('input, select, textarea') || !$('#uploadModal').hidden) return;
    if (e.key === ' ' && e.target.closest('summary')) return; // opens it
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey, drawing = selBlock()?.type === 'drawing';
    let handled = true;
    if (ctrl && k === 'z') (e.shiftKey ? redo : undo)();
    else if (ctrl && k === 'y') redo();
    else if (ctrl && k === 'c') OPS.copy();
    else if (ctrl && k === 'v') OPS.paste();
    else if (ctrl && !e.shiftKey && (k === 'arrowleft' || k === 'arrowright')) goToFrame(stepSegment(plan?.segments || [], hereNow(), k === 'arrowright' ? 1 : -1));
    else if (ctrl || e.altKey) handled = false;
    else if (e.shiftKey && e.key.startsWith('Arrow')) OPS[{ArrowLeft: 'shiftLeft', ArrowRight: 'shiftRight', ArrowUp: 'shiftUp', ArrowDown: 'shiftDown'}[e.key]]();
    else if (k === 'b') setTool('pen');
    else if (k === 'e') setTool('eraser');
    else if (k === 'l') setTool('line');
    else if (k === 'r') setTool('rect');
    else if (k === 'f') setTool('fill');
    else if (k === 'q' && state.stamp) { state.stamp = rotateCW(state.stamp); renderEditor(); }
    else if (k === 'escape') { if (state.picker) closePicker(); setTool('pen'); }
    else if (k === 'i') OPS.invert();
    else if (e.key === 'Delete' && e.shiftKey && drawing) OPS.delFrame();
    else if (e.key === 'Delete' && state.sel.kind === 'look') deleteSegment(state.sel.id);
    else if (e.key === 'Delete') OPS.clear();
    else if (k === ' ') togglePlay();
    else if (k === 'o') toggleRehearse();
    else if (k === 'arrowleft' || k === 'arrowright') goToFrame(stepFrame(hereNow(), k === 'arrowright' ? 1 : -1, plan?.frames.length || 0));
    else if (k === 'home') goToFrame(0);
    else if (k === 'end') goToFrame((plan?.frames.length || 1) - 1);
    else if (drawing && k === ',') selectDrawFrame(state.drawFrame - 1);
    else if (drawing && k === '.') selectDrawFrame(state.drawFrame + 1);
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
const savedAddress = () => localStorage.getItem(ADDRESS_KEY) || '';
const connection = () => localStorage.getItem(CONNECTION_KEY) || 'auto';
function setConnection(kind, address) {
  localStorage.setItem(CONNECTION_KEY, kind);
  if (address) localStorage.setItem(ADDRESS_KEY, address);
  else if (address === '') localStorage.removeItem(ADDRESS_KEY);
}
function renderDevices(devices = []) {
  const sel = $('#deviceSelect'), saved = savedAddress(), known = new Set();
  sel.textContent = '';
  const opts = [['auto', 'Auto: USB if plugged in, else Bluetooth'], ['usb', 'USB']];
  devices.forEach(d => { known.add(d.address); opts.push([`ble ${d.address}`, `Bluetooth: ${d.name || 'Badge'} · ${d.address} · ${d.rssi} dBm`]); });
  if (saved && !known.has(saved)) opts.push([`ble ${saved}`, `Bluetooth: saved badge · ${saved}`]);
  opts.push(['ble', 'Bluetooth: first badge found'], ['manual', 'Bluetooth: enter address…']);
  for (const [v, t] of opts) sel.add(new Option(t, v));
  sel.value = connection() === 'ble' && saved ? `ble ${saved}` : connection();
}
function setupDevice() {
  renderDevices();
  $('#deviceSelect').addEventListener('change', e => {
    const [kind, address = ''] = e.target.value.split(' ');
    if (kind === 'manual') {
      const v = (prompt('Badge Bluetooth address (e.g. AA:BB:CC:DD:EE:FF):', savedAddress()) || '').trim().toUpperCase();
      if (/^([0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(v)) setConnection('ble', v);
      else if (v) alert('That does not look like a Bluetooth address.');
    } else if (kind === 'ble') setConnection('ble', address); // "first badge found" forgets the saved one
    else setConnection(kind);
    renderDevices();
  });
  $('#scanBtn').addEventListener('click', async () => {
    const btn = $('#scanBtn');
    btn.disabled = true;
    showStatus('Searching for 6 s… For Bluetooth, press the button on the badge so it becomes visible.');
    try {
      const res = await fetch('/api/scan');
      if (!res.ok) throw new Error(res.statusText);
      const found = await res.json(), n = found.bluetooth.length;
      if (n && !savedAddress()) localStorage.setItem(ADDRESS_KEY, found.bluetooth[0].address);
      renderDevices(found.bluetooth);
      const parts = [];
      if (found.usb) parts.push('a badge on USB');
      if (n) parts.push(`${n} badge${n > 1 ? 's' : ''} over Bluetooth`);
      if (parts.length) showStatus(`Found ${parts.join(' and ')}.`, 'ok', 4000);
      else showStatus(found.bluetoothError || 'No badge found. Plug it in via USB, or press its button and search again.', 'error');
    } catch (err) { showStatus(`Search failed: ${err.message}`, 'error'); } finally { btn.disabled = false; }
  });
}


const up = {ws: null, timer: null, usb: false};
function uploadStep(step, failed = false) {
  const order = ['wait', 'send'], idx = order.indexOf(step);
  $$('.steps li').forEach(li => {
    const i = order.indexOf(li.dataset.step);
    li.className = i < idx ? 'done' : i === idx ? (failed ? 'failed' : 'active') : '';
  });
}
function uploadFinished(kind, message = '') {
  clearInterval(up.timer);
  state.uploading = false;
  updateMemory();
  if (up.ws) { up.ws.onclose = null; up.ws.close(); up.ws = null; }
  $('#uploadModal').hidden = kind !== 'error'; // only a failure needs attention
  if (kind !== 'error') return;
  uploadStep($('.steps li.active')?.dataset.step || 'wait', true);
  $('#uploadCancel').hidden = true;
  $('#uploadClose').hidden = $('#uploadRetry').hidden = $('#uploadError').hidden = false;
  $('#uploadError').textContent = message || 'The upload failed for an unknown reason.';
}
function uploadNote() {
  const n = plan.parts.length;
  if (n === 1) return showStatus('Uploaded. The badge now plays your show.', 'ok', 6000);
  showStatus(`Uploaded as ${n} badge messages. ` + (show().messages === 'manual' // stays, because there is something to do
    ? 'Press the badge button to switch between them, or until it briefly shows "M1-8" to play them all in a row.'
    : 'Press the badge button until it briefly shows "M1-8": then it plays the whole show in a row.'), 'ok');
}
async function upload() {
  if (state.uploading) return;
  state.uploading = true;
  updateMemory();
  await pending.promise; // make sure the plan matches the show
  const probs = problems();
  if (probs.length) { state.uploading = false; updateMemory(); return showStatus(probs.join(' '), 'error'); }
  $('#uploadModal').hidden = false;
  $('#uploadError').hidden = true;
  $('#uploadCancel').hidden = false; $('#uploadRetry').hidden = true; $('#uploadClose').hidden = true;
  $('#uploadFill').style.width = '0';
  $('#sendText').textContent = 'Keep the badge close to the computer.';
  $('#statusBar').hidden = true;
  $('#waitText').textContent = 'Looking for the badge…';
  uploadStep('wait');

  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = (up.ws = new WebSocket(`${proto}://${location.host}/api/ws`));
  ws.onopen = () => ws.send(JSON.stringify({type: 'upload', connection: connection(), address: savedAddress() || null, show: showToJSON()}));
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.type === 'waiting') {
      let left = m.seconds;
      const intro = m.reason ? `${m.reason} Wait until the badge shows its normal display, then press the button. (Attempt ${m.round} of ${m.rounds})` : 'Press the button on your badge until the Bluetooth symbol appears.';
      uploadStep('wait');
      $('#uploadFill').style.width = '0';
      const tick = () => { $('#waitText').textContent = `${intro} Waiting for the badge… ${left--} s`; };
      tick();
      clearInterval(up.timer);
      up.timer = setInterval(() => { if (left >= 0) tick(); }, 1000);
    } else if (m.type === 'connecting') {
      clearInterval(up.timer);
      up.usb = m.via === 'usb';
      $('#waitText').textContent = up.usb ? 'Badge found on USB.' : `Badge found (${m.address}).`;
      if (!up.usb && !savedAddress()) { localStorage.setItem(ADDRESS_KEY, m.address); renderDevices(); }
      uploadStep('send');
      $('#sendText').textContent = up.usb ? 'Connecting…' : 'Connecting… keep the badge close to the computer.';
    } else if (m.type === 'progress') {
      uploadStep('send');
      $('#uploadFill').style.width = `${(m.sent / m.total) * 100}%`;
      $('#sendText').textContent = `${Math.round((m.sent / m.total) * 100)} % · about ${m.secondsLeft} s left`;
    } else if (m.type === 'done') {
      uploadFinished('done'); uploadNote();
    } else if (m.type === 'cancelled') {
      uploadFinished('cancelled');
    } else if (m.type === 'error') {
      uploadFinished('error', m.message);
    }
  };
  ws.onclose = () => { if (state.uploading) uploadFinished('error', 'Lost the connection to the Badge Studio server. Is it still running?'); };
}
function setupUpload() {
  $('#uploadBtn').addEventListener('click', upload);
  $('#uploadCancel').addEventListener('click', () => {
    if (up.ws?.readyState === WebSocket.OPEN) up.ws.send(JSON.stringify({type: 'cancel'}));
    uploadFinished('cancelled');
  });
  $('#uploadClose').addEventListener('click', () => { $('#uploadModal').hidden = true; });
  $('#uploadRetry').addEventListener('click', upload);
}

/* ================================================================ orchestration */
/** Something in the show changed. */
function changed({compile = true, inspector = true} = {}) {
  fixSelection();
  if (compile) scheduleCompile();
  rebuildPlaylist();
  renderTimeline();
  renderEditorPanel();
  if (inspector) renderInspector();
  updateMemory();
  updatePreviewInfo();
  pv.lastKey = '';
  scheduleSave();
}
function renderAll() {
  fixSelection();
  rebuildPlaylist();
  renderTimeline(); renderEditorPanel(); renderInspector(); updateMemory(); updatePreviewInfo();
  pv.lastKey = '';
}
function afterProjectLoad() {
  state.sel = {kind: 'block', index: 0};
  state.drawFrame = 0;
  state.playing = true;
  pv.t0 = performance.now();
  applyAccent();
  scheduleCompile(0);
  renderAll();
  scheduleSave();
}

async function boot() {
  applyInfo(await (await fetch('/api/info')).json());
  $$('[data-info]').forEach(el => { el.textContent = INFO[el.dataset.info]; });
  [$('#showSpeed').min, $('#showSpeed').max] = RANGES.speed;
  let saved = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
    state.project = saved ? deserialize(saved) : newProject();
  } catch { state.project = newProject(); }
  if (!saved) $('#explainer').open = true;
  plan = null;
  setupTimeline(); setupEditor(); setupInspector(); setupExtras(); setupColor(); setupDevice(); setupUpload(); setupKeys();
  $('#playBtn').addEventListener('click', () => togglePlay());
  $('#rehearseBtn').addEventListener('click', toggleRehearse);
  $('#statusClose').addEventListener('click', () => { $('#statusBar').hidden = true; });
  window.addEventListener('resize', () => { renderEditor(); if (view.zoom === 'fit') renderTimeline(); pv.lastKey = ''; });
  setTool('pen');
  afterProjectLoad();
  requestAnimationFrame(previewTick);
}
boot().catch(err => {
  document.body.innerHTML = `<p style="padding:24px">Could not start Badge Studio: ${esc(err.message)}. Is the server running (<code>uv run badge-web</code>)?</p>`;
});
