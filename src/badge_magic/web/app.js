/* Badge Studio: show editor and uploader for 11x44 Badge Magic LED badges.
 * A show is one timeline of blocks, with look lanes (border, inversion, blink) below it. The server
 * compiles it into frames and splits it into badge messages (/api/render, badge_magic/show.py). The show
 * model lives in model.js; everything about the badge, and all names and options, come from the server. */
import {
  INFO, W, H, init, blank, clone, gw, toRows, fromRows, gridKey, uid, randSeed, isRandom, patternFromRows, flipH, flipV,
  centerInto, rotateCW, isTransition, blockName, newBlock, newSegment, newProject,
  showToJSON as showJSON, serialize as serializeProject, deserialize, History, fpsAt, stepFrame, stepSegment,
  segmentBounds, edgeOf, removeBlock, optionMatters, flashFrames, lookSpan, endAtFrame, freeFrames, withLength,
  removeBlocks, moveBlocks, copyBlocks, pasteBlocks, canSplit, splitBlock, conflicts, conflictFixes, applyFix, shortened, showFromJSON,
} from './model.js';
import {closeMenu, openMenu} from './menu.js';
import {play as playThumb} from './thumbs.js';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const STORAGE_KEY = 'badge-studio-project-v5'; // projects of the former format (clips and transitions) are not loaded
const ADDRESS_KEY = 'badge-studio-address'; // the Bluetooth badge that was used last
const CONNECTION_KEY = 'badge-studio-connection'; // auto | usb | ble
const FPS_KEY = 'badge-studio-fps'; // frames per second that the user timed on the badge, by speed
const ZOOM_KEY = 'badge-studio-zoom'; // of the timeline: width of a frame, or "fit"
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

// Names and options of the editor, from the server (catalogue.py).
let BLOCK_INFO, PICKS, TRANS_OPTIONS, RISE_OPTIONS, MOTIONS, MOVES, FONTS, OUTLINES, LANES;
let TEXT_OPTIONS, BORDERS, BORDER_PRESETS, BORDER_DIRECTIONS, BORDER_SIDES, INVERSIONS, SECOND_TEXTS, LIFE_STARTS, PAUSE_SHOWS, SCENE_FRAMES, STAMPS, RANGES;
function applyInfo(info) {
  init(info);
  ({blockInfo: BLOCK_INFO, transitionOptionLabels: TRANS_OPTIONS,
    riseOptionLabels: RISE_OPTIONS, motions: MOTIONS, textOptionLabels: TEXT_OPTIONS, moves: MOVES, fonts: FONTS, outlines: OUTLINES, borders: BORDERS,
    borderPresets: BORDER_PRESETS, borderDirections: BORDER_DIRECTIONS, borderSides: BORDER_SIDES, secondTexts: SECOND_TEXTS, lanes: LANES,
    inversions: INVERSIONS, lifeStarts: LIFE_STARTS, pauseShows: PAUSE_SHOWS, sceneFrames: SCENE_FRAMES, stamps: STAMPS,
    ranges: RANGES} = info);
  PICKS = info.picker.flatMap(([, entries]) => entries);
}

/* ================================================================ model */
const state = {
  project: null,                // {version: 5, ledColor, show}
  sel: {kind: 'block', index: 0}, // or {kind: 'look', lane, id}; also: the ids of all selected blocks, if there are several
  picker: null,                 // {at, pick}: the block picker inserts a block at that place; pick: the entry pointed at
  drawFrame: 0,
  tool: 'pen', stamp: null, stampLabel: '',
  onion: true, playing: true, pausedFrame: null, rehearse: false, // rehearse: play only the selected part
  clipboard: null,              // {picture} or {blocks, looks}
  inEditor: false,              // whether the user was last busy in the pixel editor
  history: new History(), uploading: false,
};
const emptyPlan = () => ({frames: [], segments: [], parts: [], bytes: 64, maxFrames: INFO.maxShowFrames, problems: [], error: null});
let plan = null; // last /api/render result
const pending = {timer: null, seq: 0, promise: Promise.resolve(), waiting: []};

const show = () => state.project.show;
const blocks = () => show().timeline.blocks;
const looks = () => show().timeline.looks;
const selBlock = () => (state.sel.kind === 'block' ? blocks()[state.sel.index] : null);
/** The selected blocks, in order. */
function selIndices() {
  if (state.sel.kind !== 'block') return [];
  const ids = state.sel.also;
  return ids ? blocks().flatMap((b, i) => (ids.includes(b.id) ? [i] : [])) : selBlock() ? [state.sel.index] : [];
}
/** The selection of these blocks; `index` is the one whose settings are shown. */
const selectionOf = (indices, index = indices[0]) => ({kind: 'block', index, ...(indices.length > 1 && {also: indices.map(i => blocks()[i].id)})});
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
/** Whether a snapshot has the show as it is now: then only a field or another block was selected. */
function sameShow() {
  const now = `{"show":${JSON.stringify(show())},"sel":`;
  return snap => snap.startsWith(now);
}
function undo() {
  const snap = state.history.back(snapshot(), sameShow());
  if (snap === null) return;
  restore(snap);
  changed();
}
function redo() { const snap = state.history.forward(snapshot()); if (snap === null) return; restore(snap); changed(); }
function updateHistory() {
  $('#undoBtn').disabled = !state.history.canBack(sameShow());
  $('#redoBtn').disabled = !state.history.redo.length;
}
function edit(fn) { pushUndo(); fn(); changed(); }

/* ================================================================ compile (server) */
function scheduleCompile(delay = 120) {
  clearTimeout(pending.timer);
  const seq = ++pending.seq; // older answers are ignored
  pending.promise = new Promise(resolve => {
    pending.waiting.push(resolve); // whoever waits for an older compile gets the newest one
    pending.timer = setTimeout(async () => {
      if (!blocks().length) {
        plan = {...emptyPlan(), problems: ['The timeline is empty.']};
        return finish();
      }
      $('#budgetText').textContent = 'Computing frames…';
      try {
        const res = await fetch('/api/render', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({show: showToJSON()})});
        const data = await res.json();
        if (seq !== pending.seq) return;
        plan = res.ok ? {...data, frames: data.frames.map(fromRows), lengths: null, error: null}
          : {...(plan || emptyPlan()), lengths: data.lengths, error: typeof data.detail === 'string' ? data.detail : 'The show could not be computed.'};
      } catch (err) {
        if (seq !== pending.seq) return;
        plan = {...emptyPlan(), error: `Server not reachable: ${err.message}`};
      }
      finish();
    }, delay);
    const finish = () => {
      rebuildPlaylist();
      renderTimeline(); updateMemory(); updatePreviewInfo();
      if (state.sel.kind === 'block' && blockSeg(state.sel.index)?.issue !== undefined) renderInspector(); // show the problem
      pv.lastKey = '';
      pending.waiting.splice(0).forEach(done => done());
    };
  });
  return pending.promise;
}

/* ================================================================ memory & budget */
function problems() {
  if (!plan) return ['The show is still being computed.'];
  return plan.error ? [plan.error] : plan.problems;
}
/** Frames of each block, even if the show is too long to be computed; null if unknown. */
const blockLengths = () => (plan?.lengths?.length === blocks().length ? plan.lengths : spans()?.map(s => s.length) || null);
const sum = list => list.reduce((a, b) => a + b, 0);
/** By how many frames the show is too long for the badge. */
function excess() {
  const lengths = blockLengths();
  if (!lengths) return 0;
  const bytes = plan.lengths ? 0 : plan.bytes - INFO.maxBytes;
  return Math.max(0, sum(lengths) - INFO.maxShowFrames, Math.ceil(bytes / (H * INFO.frameWidth / 8)));
}
/** Ways to repair the first problem of the show: [{label, hint, run}]. */
function fixes() {
  if (!plan || !problems().length) return [];
  if (!blocks().length) return []; // the timeline and the panel on the right offer to add some
  const [circle] = plan.lengths ? [] : conflicts(blocks());
  if (circle !== undefined) return circleFixes(circle);
  if (show().messages === 'manual' && !plan.error && (plan.parts.length > INFO.maxMessages || plan.parts.some(p => p.length > INFO.maxAnimationFrames))) {
    return [{label: 'Automatic breaks', hint: 'Let the app split the show into badge messages', run: () => edit(() => { show().messages = 'auto'; })}];
  }
  const over = excess();
  return over ? [{label: 'Fit to badge', hint: `Shorten the blocks by ${over} frame${over === 1 ? '' : 's'}, all by the same share`, run: fitToBadge}] : [];
}
/** Ways out if block i and the one after it wait for each other. */
const circleFixes = i => conflictFixes(blocks(), i).map(fix => ({label: fix.label, short: 'Fix it', hint: fix.label, run: () => {
  edit(() => { state.sel = {kind: 'block', index: applyFix(show(), fix, spans())}; state.picker = null; });
  showStatus(`Done: ${fix.label[0].toLowerCase()}${fix.label.slice(1)}. Ctrl+Z brings it back.`, 'ok', 5000);
}}));
async function fitToBadge() {
  const before = sum(blockLengths()), show0 = JSON.stringify(show());
  pushUndo();
  for (let round = 0; round < 5 && excess(); round++) { // some lengths are only estimated
    const {changes} = shortened(blocks(), blockLengths(), sum(blockLengths()) - excess() - round);
    if (!changes.length) break;
    changes.forEach(c => Object.assign(blocks()[c.index], c.changes));
    changed({delay: 0});
    await pending.promise;
  }
  if (!excess()) showStatus(`Shortened from ${before} to ${sum(blockLengths())} frames. Ctrl+Z brings it back.`, 'ok', 6000);
  else showStatus(`${JSON.stringify(show()) === show0 ? 'These blocks cannot be shorter' : 'That is as short as these blocks get'}. Delete one, or pictures of a drawing.`, 'error', 7000);
}
/** The first fix as a button next to the problem, the other ones in a menu. */
function renderFixes() {
  const list = fixes();
  $('#fixBtn').hidden = !list.length;
  $('#moreFixesBtn').hidden = list.length < 2;
  if (!list.length) return;
  $('#fixBtn').textContent = list[0].short || list[0].label;
  $('#fixBtn').title = list[0].hint || 'Repairs this problem (Ctrl+Z brings it back)';
}
function updateMemory() {
  const used = plan?.bytes || 64, probs = problems();
  $('#memFill').style.width = `${Math.min(100, (used / INFO.maxBytes) * 100)}%`;
  $('#memText').textContent = `${used} / ${INFO.maxBytes} B`;
  $('.memory').classList.toggle('over', used > INFO.maxBytes);
  $('#uploadBtn').disabled = state.uploading || probs.length > 0;
  $('#uploadBtn').title = probs.length ? probs.join('\n') : `Upload the show to the badge (${CONNECTION_NAMES[connection()]})`;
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
/** The frames of the selection, as ranges {start, length}: blocks, or where a look segment lies. */
function selectedRanges() {
  const list = state.sel.kind === 'look' ? [lookFrames(selSegment())] : selIndices().map(blockSeg), out = [];
  for (const r of list) {
    if (!r?.length) continue;
    if (out.at(-1)?.start + out.at(-1)?.length === r.start) out.at(-1).length += r.length;
    else out.push({start: r.start, length: r.length});
  }
  return out;
}
/** What the preview plays: the show, or only the selected part. */
function nowPlaying() {
  const ranges = state.rehearse ? selectedRanges() : [];
  if (!ranges.length) return playlist;
  let total = 0;
  const items = ranges.map(r => { const it = {...r, dur: r.length / fps(), t0: total}; total += it.dur; return it; });
  return {items, total};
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
  const [r] = selectedRanges();
  if (r) seek(r.start);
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
    updateNow();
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
/** What plays now, in the corner of the timeline. */
function updateNow() {
  const parts = state.rehearse ? selectedRanges() : [], n = plan?.frames.length || 0;
  $('#nowText').textContent = !n ? '' : !state.playing ? `Paused at ${Math.min((state.pausedFrame ?? 0) + 1, n)}`
    : parts.length ? `Looping ${parts.map(r => `${r.start + 1}–${r.start + r.length}`).slice(0, 3).join(', ')}${parts.length > 3 ? ', …' : ''}` : `Frame ${pv.idx + 1}`;
}
function updatePreviewInfo() {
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
/** Where the blocks are in the compiled show (see model.js); null while the last result does not match them. */
const spans = () => (blocks().length && blocks().every((_, i) => blockSeg(i)) ? plan.segments : null);
/** The frames of a look segment; null while unknown. */
const lookFrames = seg => (seg && spans() ? lookSpan(seg, blocks(), spans()) : null);
/** In words: where an end of a look is attached. */
function endText(end, side) {
  if (!end) return side === 'from' ? 'the start of the show' : 'the end of the show';
  const i = blocks().findIndex(b => b.id === end.id), by = Math.abs(end.offset || 0);
  const shift = by ? `${by} frame${by === 1 ? '' : 's'} ${end.offset > 0 ? 'after' : 'before'} ` : '';
  return `${shift}the ${edgeOf(end, side)} of block ${i + 1} (${blockName(blocks()[i])})`;
}

function blockLabel(b) {
  if (b.type === 'text' && b.second !== 'none') return `“${b.text || ' '}” ${b.second === 'line' ? '/' : 'and'} “${b.text2 || ' '}”`;
  if (b.type === 'text') return `“${b.text || ' '}”`;
  if (b.type === 'hold') return `Pause (${b.show === 'next' ? 'next start' : 'previous end'})`;
  if (b.type === 'life') return SCENE_FRAMES[b.start] ? LIFE_STARTS[b.start] : `Life${b.start === 'previous' ? ' (goes on)' : ''}`;
  return blockName(b);
}
/** The sides of the display that a solid or blinking border has, in the usual order. */
const sidesOf = seg => Object.keys(BORDER_SIDES).filter(side => seg.border_sides.includes(side));
function lookLabel(lane, seg) {
  if (lane === 'border') {
    const sides = seg.style === 'dashes' ? [] : sidesOf(seg), all = Object.keys(BORDER_SIDES).length;
    const which = seg.style === 'dashes' || sides.length === all ? '' : `: ${sides.map(s => BORDER_SIDES[s].toLowerCase()).join(', ') || 'no side'}`;
    return `${BORDERS[seg.style] || seg.style} border${which}`;
  }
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
const GHOST_W = 120; // where a new block will go while the picker is open
const GUTTER = 96; // room on the left for the names of the look lanes
const view = {zoom: NORMAL_ZOOM, layout: null, playhead: 0, holdUntil: 0, offset: 0, scrolled: 0, jumped: false, reveal: false};

function layoutTimeline(fw) {
  const starts = new Set((plan?.parts || []).map(p => p.start));
  const at = {fw, frames: [], blocks: [], ghost: null, end: GUTTER};
  const leaveRoom = i => { if (state.picker?.at === i) { at.ghost = {left: at.end, right: at.end + GHOST_W}; at.end += GHOST_W; } };
  blocks().forEach((b, i) => {
    leaveRoom(i);
    const seg = blockSeg(i), left = at.end;
    if (!seg?.length) { at.end += WAITING_W; at.blocks[i] = {left, right: at.end}; return; }
    for (let f = seg.start; f < seg.start + seg.length; f++) {
      if (at.end > GUTTER && starts.has(f)) at.end += MESSAGE_GAP;
      at.frames[f] = at.end;
      at.end += fw;
    }
    at.blocks[i] = {left: at.frames[seg.start], right: at.end};
  });
  leaveRoom(blocks().length);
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
/** Where frame boundary f is on the track: the left side of frame f, or with `right` the right side of the one before. */
const frameX = (at, f, right = false) => ((right && f > 0) || at.frames[f] === undefined ? at.frames[f - 1] + at.fw : at.frames[f]);
const spanBox = (at, a, b) => ({left: frameX(at, a), right: frameX(at, b, true)});
/** The frame boundary nearest to a place on the track. */
function boundaryNear(at, x) {
  let best = 0;
  for (let f = 1; f <= at.frames.length; f++) if (Math.abs(frameX(at, f) - x) < Math.abs(frameX(at, best) - x)) best = f;
  return best;
}
/** The frame at a place on the track, or the nearest one. */
function frameUnder(at, x) {
  const next = at.frames.findIndex(left => left > x);
  return Math.max(0, (next < 0 ? at.frames.length : next) - 1);
}
/** Where a look segment lies on the track: on its frames, or at its block edges while they are computed. */
function lookBox(seg, at) {
  const r = lookFrames(seg);
  if (r?.length && at.frames[r.start] !== undefined) return spanBox(at, r.start, r.start + r.length);
  const {from, to} = segmentBounds(seg, blocks());
  if (from < 0 || to < 0) return null;
  const left = boundaryX(at, from);
  return {left, right: Math.max(left + 10, boundaryX(at, to))};
}

const overlaps = (a, b) => a.start < b.start + b.length && b.start < a.start + a.length;

function blockElement(b, i, box) {
  const seg = blockSeg(i), n = seg?.length || 0, selected = selIndices().includes(i);
  const meta = n ? `${n} frame${n === 1 ? '' : 's'} · ${(n / fps()).toFixed(1)} s` : '…';
  const needs = seg?.needs || [];
  const pins = (needs.includes('previous') ? '<span class="pin prev" aria-hidden="true">&lt;</span>' : '')
    + (needs.includes('next') ? '<span class="pin next" aria-hidden="true">&gt;</span>' : '');
  const takes = needs.length ? ` It takes ${needs.map(x => NEEDS_TEXT[x]).join(' and ')}.` : '';
  const issue = seg?.issue ? ` Problem: ${issueText(seg)}` : '';
  const del = `<button class="block-del" data-del="${i}" title="Delete this block (Del)" aria-label="Delete block ${i + 1}">×</button>`;
  const look = state.sel.kind === 'look' && lookFrames(selSegment()), covered = look && seg && overlaps(look, seg);
  const classes = ['block', isTransition(b) && 'trans', selected && 'selected', covered && 'covered', seg?.issue && 'issue', sizeClass(box)].filter(Boolean).join(' ');
  return `<div class="${classes}" data-block="${i}" data-type="${b.type}" draggable="true" style="${placeCss(box)};--block-color:${BLOCK_INFO[b.type].color}"
      title="${esc(blockLabel(b))}, ${meta}.${takes}${issue} Drag it to move it, or its right end to change its length.">${pins}
    <span class="block-label"><span class="block-name">${seg?.issue ? '! ' : ''}${esc(blockLabel(b))}</span><span class="block-meta">${meta}</span></span>${del}</div>`;
}
/** The end of a block, to change its length by dragging. */
function grip(b, i, {left, right}) {
  const width = Math.min(10, (right - left) / 3);
  return blockSeg(i) ? `<span class="grip" data-grip="${i}" style="left:${right - width}px;width:${width}px" title="Drag to change how long block ${i + 1} lasts"></span>` : '';
}
/** A button before a block, or after the last one, that inserts a block there. */
function joint(i, at) {
  const n = blocks().length;
  if (!n) return state.picker ? '' : `<button class="empty-track" data-insert="0" style="left:${GUTTER + 1}px">The timeline is empty. Add a block</button>`;
  const left = i < n ? at.blocks[i].left : at.blocks[n - 1].right + 16;
  if (state.picker?.at === i) return ''; // the ghost is there
  const tight = i > 0 && i < n && Math.min(at.blocks[i].right - left, left - at.blocks[i - 1].left) < 40;
  const where = i === n ? 'at the end' : i ? `between block ${i} and block ${i + 1}` : 'at the start';
  return `<button class="joint ${tight ? 'tight' : ''}" data-insert="${i}" style="left:${left}px" title="Add a block ${where}" aria-label="Add a block ${where}">+</button>`;
}
/** Where the new block will go, while the picker is open. */
function ghostElement(at) {
  const pick = state.picker?.pick;
  return at.ghost ? `<div class="block ghost-block" id="ghostBlock" style="${placeCss(at.ghost)};--block-color:${pick?.color || '#8b90a0'}" title="The new block goes here">
    <span class="block-label"><span class="block-name">${esc(pick?.name || 'New block')}</span><span class="block-meta">goes here</span></span>
    <button class="block-del" data-cancel-pick title="Do not add a block (Esc)" aria-label="Do not add a block">×</button></div>` : '';
}
const LANE_HINTS = {border: 'Drag here to add a border', invert: 'Drag here to invert the display', blink: 'Drag here to let the display blink'};
function lookElement(lane, seg, at) {
  const box = lookBox(seg, at);
  if (!box || !Number.isFinite(box.left + box.right)) return '';
  const selected = state.sel.kind === 'look' && state.sel.id === seg.id, label = lookLabel(lane, seg);
  const shift = (end, cls) => (end?.offset ? `<span class="shift ${cls}">${end.offset > 0 ? '+' : '−'}${Math.abs(end.offset)}</span>` : '');
  const del = box.right - box.left > 44 ? `<button class="look-del" data-look-del="${seg.id}" title="Delete this look (Del)" aria-label="Delete this look">×</button>` : '';
  return `<div class="look ${selected ? 'selected' : ''}" data-lane="${lane}" data-style="${esc(seg.style || '')}" data-seg="${seg.id}" ${place(box)}
      title="${esc(label)}: from ${esc(endText(seg.from, 'from'))} to ${esc(endText(seg.to, 'to'))}. Drag it to move it, or its ends to make it longer or shorter.">
    <span class="handle start" data-side="from"></span>${shift(seg.from, 'start')}<span class="look-name">${esc(label)}</span><span class="fill"></span>${shift(seg.to, 'end')}${del}<span class="handle end" data-side="to"></span></div>`;
}

function renderTimeline() {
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

  // budget: frames of the whole show and badge messages
  const n = frames.length, max = plan?.maxFrames || INFO.maxAnimationFrames, probs = problems();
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
  const where = $('#lookWhere');
  if (where) where.textContent = whereText(selSegment());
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

/** The frames of the other looks in a lane. */
const otherLooks = (lane, seg = null) => looks()[lane].filter(other => other !== seg).map(lookFrames).filter(Boolean);
/** A new look over frames a to b (exclusive). */
function addLook(lane, a, b) {
  const seg = newSegment(lane), list = blocks(), at = spans();
  Object.assign(seg, {from: endAtFrame(list, at, a, 'from'), to: endAtFrame(list, at, b, 'to')});
  edit(() => { looks()[lane].push(seg); state.sel = {kind: 'look', lane, id: seg.id}; state.picker = null; });
  seekSelection();
}
/** A new look over these blocks, as far as the lane is free there, or the look that is there already. */
function addLookOver(lane, indices, frame = null) {
  const at = spans();
  if (!at) return;
  const start = at[indices[0] ?? 0].start, last = at[indices.at(-1) ?? 0], block = {start, length: last.start + last.length - start};
  const first = frame ?? block.start, free = freeFrames(first, otherLooks(lane), plan.frames.length);
  if (free) return addLook(lane, Math.max(free[0], block.start), Math.min(free[1], block.start + block.length));
  const covering = looks()[lane].find(seg => { const r = lookFrames(seg); return r && r.start <= first && first < r.start + r.length; });
  select({kind: 'look', lane, id: covering.id});
}
/** Light up the blocks that a look over frames a to b touches, while it is dragged. */
function markCovered(a = 0, b = 0) {
  $$('#blockStrip [data-block]').forEach((el, i) => el.classList.toggle('covered', b > a && !!blockSeg(i) && overlaps({start: a, length: b - a}, blockSeg(i))));
}
/** A line at a boundary and a note on what happens there, while something is dragged. */
function showTip(x, text) {
  const tip = $('#laneTip');
  tip.hidden = x === null;
  if (x === null) return;
  tip.style.left = `${x}px`;
  const note = $('span', tip), scroller = $('#trackScroll');
  note.textContent = text;
  note.classList.toggle('left', x - scroller.scrollLeft > scroller.clientWidth - note.offsetWidth - 20);
}

/** Something that is dragged on the track: {now, done, end(cancelled)}, see setupTimeline(). */
const drag = {now: null, done: false, end: () => {}};
/** Shows block i longer or shorter while its end is dragged, and moves what follows it along. */
function stretcher(i, at) {
  const edge = at.blocks[i].right, track = $('#track'), width = track.offsetWidth;
  const items = $$('#messageBar > *, #blockStrip > *, #filmstrip > *, #laneStrip .look').map(el => ({el, left: el.offsetLeft, right: el.offsetLeft + el.offsetWidth}));
  return dx => {
    track.style.width = `${width + dx}px`;
    for (const {el, left, right} of items) {
      if (left >= edge - 2 || el.dataset.grip === String(i)) el.style.translate = `${dx}px 0`;
      else if (el.matches('.film')) el.style.visibility = left >= edge + dx - 2 ? 'hidden' : '';
      else if (!el.matches('.joint, .grip') && right >= edge - 4) el.style.width = `${Math.max(6, right - left + dx)}px`;
    }
  };
}

function setupTimeline() {
  const track = $('#track'), scroller = $('#trackScroll'), film = $('#filmstrip');
  let dragFrom = null, edge = 0; // edge: -1 or 1 while a block is held at the left or right end of the track
  const scrollAtEdge = () => {
    if (dragFrom === null) return;
    scroller.scrollLeft += edge * 12;
    requestAnimationFrame(scrollAtEdge);
  };
  document.addEventListener('pointerdown', e => { redraw.pressed = !!e.target.closest('button, select, .block, .film, .lane, .grip, .msg, #playhead') && e.button === 0; }, true);
  window.addEventListener('pointerup', () => setTimeout(releaseRedraw)); // after the click
  window.addEventListener('pointercancel', () => { if (dragFrom === null) releaseRedraw(); }); // also comes when a drag starts
  document.addEventListener('change', e => { // the list of a select may swallow the pointerup
    if (e.target.matches('select')) { redraw.pressed = false; setTimeout(releaseRedraw); }
  }, true);
  track.addEventListener('click', e => {
    if (drag.done) { drag.done = false; return; } // the end of dragging something
    const d = e.target.closest('[data-del]');
    if (d) { e.stopPropagation(); return deleteBlock(Number(d.dataset.del)); }
    const ins = e.target.closest('[data-insert]');
    if (ins) return openPicker(Number(ins.dataset.insert));
    if (e.target.closest('[data-cancel-pick]')) return closePicker();
    const add = e.target.closest('[data-lane-add]');
    if (add) return addLookOver(add.dataset.laneAdd, selIndices());
    const gone = e.target.closest('[data-look-del]');
    if (gone) return deleteSegment(gone.dataset.lookDel);
    const b = e.target.closest('[data-block]');
    if (b) clickBlock(Number(b.dataset.block), e);
  });

  /* Everything but the order of the blocks is dragged with pointer events. `drags` below turns a pointerdown into
   * {move(x, e), drop(), click(), cancel()}, all optional. A drag begins after a few pixels; before, it is a click. */
  const trackX = clientX => clientX - track.getBoundingClientRect().left;
  track.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest('button') || drag.now) return;
    const x = trackX(e.clientX), g = drags.map(begin => begin(e, x)).find(Boolean);
    if (!g) return;
    e.preventDefault();
    track.setPointerCapture(e.pointerId);
    drag.now = Object.assign(g, {x0: x, clientX: e.clientX, whole: e.shiftKey, moved: false});
    if (g.atOnce) { g.moved = true; g.move(x, g); }
    requestAnimationFrame(scrollWhileDragging);
  });
  const dragTo = () => {
    const g = drag.now, x = trackX(g.clientX);
    if (!g.moved && Math.abs(x - g.x0) < 5) return;
    g.moved = true;
    g.move?.(x, g);
  };
  /** Scroll on while the pointer is held at the left or right end of the visible track. */
  const scrollWhileDragging = () => {
    const g = drag.now;
    if (!g) return;
    const box = scroller.getBoundingClientRect(), before = scroller.scrollLeft;
    if (g.moved) scroller.scrollLeft += g.clientX < box.left + 30 ? -10 : g.clientX > box.right - 30 ? 10 : 0;
    if (scroller.scrollLeft !== before) dragTo();
    requestAnimationFrame(scrollWhileDragging);
  };
  track.addEventListener('pointermove', e => {
    if (!drag.now) return;
    Object.assign(drag.now, {clientX: e.clientX, whole: e.shiftKey});
    dragTo();
  });
  drag.end = cancelled => {
    const g = drag.now;
    if (!g) return;
    drag.now = null;
    showTip(null);
    markCovered();
    drag.done = true;
    if (cancelled) { g.cancel?.(); releaseRedraw(); renderTimeline(); } else if (g.moved) g.drop?.(); else g.click?.();
    setTimeout(() => { drag.done = false; }); // only the click right after the drag is swallowed
  };
  for (const type of ['keydown', 'keyup']) { // Shift counts at once, not only when the pointer moves
    document.addEventListener(type, e => { if (e.key === 'Shift' && drag.now?.moved) { drag.now.whole = type === 'keydown'; dragTo(); } });
  }
  track.addEventListener('pointerup', () => drag.end(false));
  track.addEventListener('pointercancel', () => drag.end(true));

  /** The frame boundary for a dragged look end: the nearest one, or with Shift the nearest edge of a block. */
  const landingFrame = (at, where, x, whole) => {
    if (!whole) return boundaryNear(at, x);
    const away = f => Math.abs(frameX(at, f) - x);
    return [...where.map(s => s.start), at.frames.length].reduce((best, f) => (away(f) < away(best) ? f : best));
  };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const boxCss = (at, a, b) => placeCss(spanBox(at, a, b));
  const lengthText = n => `${n} frame${n === 1 ? '' : 's'}, ${(n / fps()).toFixed(1)} s`;

  const drags = [
    /** The playhead, or the badge messages above the blocks: move through the show, then go on if it was playing. */
    (e, x) => {
      const head = e.target.closest('#playhead');
      if (!head && !e.target.closest('.msg')) return null;
      const at = view.layout, wasPlaying = state.playing, grabbed = head ? x - view.playhead : 0;
      const go = () => { if (wasPlaying) togglePlay(); };
      return {atOnce: true, move: to => { const f = frameUnder(at, to - grabbed); if (state.playing || f !== state.pausedFrame) togglePlay(f); }, drop: go, cancel: go};
    },
    /** The right end of a block: change how long it lasts. */
    e => {
      const el = e.target.closest('.grip'), i = Number(el?.dataset.grip), seg = el && blockSeg(i);
      if (!seg) return null;
      const at = view.layout, b = blocks()[i], stretch = stretcher(i, at);
      let result = null;
      return {
        move: (x, g) => {
          const target = Math.max(1, seg.length + Math.round((x - g.x0) / at.fw));
          result = withLength(b, seg.length, target);
          const note = result.note || (result.frames > target ? 'not shorter' : result.frames < target ? 'not longer' : '');
          stretch((result.frames - seg.length) * at.fw);
          showTip(at.blocks[i].right + (result.frames - seg.length) * at.fw, (result.about ? 'About ' : '') + lengthText(result.frames) + (note && ` (${note})`));
        },
        click: () => select({kind: 'block', index: i}),
        drop: () => {
          if (result.frames === seg.length) return renderTimeline();
          pushUndo();
          Object.assign(b, result.changes);
          Object.assign(state, {sel: {kind: 'block', index: i}, picker: null});
          changed({timeline: false, delay: 0}); // the timeline keeps the stretched block until its frames are here
        },
      };
    },
    /** A look or one of its ends. */
    e => {
      const el = e.target.closest('.look'), seg = el && findSegment(el.dataset.seg);
      if (!seg) return null;
      const at = view.layout, list = blocks(), where = spans(), lane = el.dataset.lane, side = e.target.closest('.handle')?.dataset.side;
      const span = lookFrames(seg), click = () => select({kind: 'look', lane, id: seg.id});
      if (!span) return {click, drop: click};
      const old = [span.start, span.start + span.length], [lo, hi] = freeFrames(old[0], otherLooks(lane, seg), at.frames.length) || [0, at.frames.length];
      let now = old;
      return {
        click,
        move: (x, g) => {
          if (side) {
            const f = landingFrame(at, where, x, g.whole);
            now = side === 'from' ? [clamp(f, lo, Math.max(lo, old[1] - 1)), old[1]] : [old[0], clamp(f, Math.min(hi, old[0] + 1), hi)];
          } else {
            const by = landingFrame(at, where, frameX(at, old[0]) + x - g.x0, g.whole) - old[0];
            now = old.map(f => f + clamp(by, lo - old[0], Math.max(lo - old[0], hi - old[1])));
          }
          el.setAttribute('style', boxCss(at, ...now));
          markCovered(...now);
          const text = k => endText(endAtFrame(list, where, now[k], k ? 'to' : 'from'), k ? 'to' : 'from');
          const ends = side ? `${side === 'from' ? 'From' : 'To'} ${text(side === 'from' ? 0 : 1)}` : `From ${text(0)} to ${text(1)}`;
          showTip(side === 'to' ? frameX(at, now[1], true) : frameX(at, now[0]), `${ends} · ${lengthText(now[1] - now[0])}`);
        },
        drop: () => {
          if (now[0] === old[0] && now[1] === old[1]) return renderTimeline();
          edit(() => {
            if (now[0] !== old[0]) seg.from = endAtFrame(list, where, now[0], 'from');
            if (now[1] !== old[1]) seg.to = endAtFrame(list, where, now[1], 'to');
            state.sel = {kind: 'look', lane, id: seg.id};
          });
        },
      };
    },
    /** An empty spot in a lane: draw a new look. A click covers the block above. */
    (e, x) => {
      const lane = e.target.closest('.lane');
      if (!lane || e.target.closest('.lane-head') || !spans()) return null;
      const at = view.layout, where = spans(), name = lane.dataset.lane, under = frameUnder(at, x);
      const free = freeFrames(under, otherLooks(name), at.frames.length);
      if (!free) return null;
      const ghost = document.createElement('div'), i = where.findIndex(s => under >= s.start && under < s.start + s.length);
      const put = (a, b) => { ghost.setAttribute('style', boxCss(at, a, b)); markCovered(a, b); };
      ghost.className = 'look ghost';
      lane.append(ghost);
      put(Math.max(free[0], where[i].start), Math.min(free[1], where[i].start + where[i].length));
      const first = boundaryNear(at, x), blockOf = f => where.find(s => f >= s.start && f < s.start + s.length);
      let now = null;
      return {
        move: (to, g) => {
          const f = boundaryNear(at, to), here = frameUnder(at, to);
          let [a, b] = [Math.min(first, f), Math.max(first, f)].map(v => clamp(v, ...free));
          if (g.whole) { // the blocks that the pointer passed
            const [one, other] = [blockOf(Math.min(under, here)), blockOf(Math.max(under, here))];
            [a, b] = [one.start, other.start + other.length].map(v => clamp(v, ...free));
          }
          if (a === b) [a, b] = [Math.min(under, a), Math.max(under + 1, b)]; // at least the frame where it began
          put(...(now = [a, b]));
          showTip(to < x ? frameX(at, a) : frameX(at, b, true), `Frames ${a + 1} to ${b} · ${lengthText(b - a)}`);
        },
        click: () => { ghost.remove(); addLookOver(name, [i], under); },
        drop: () => { ghost.remove(); addLook(name, ...now); },
        cancel: () => ghost.remove(),
      };
    },
  ];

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
    if (to === from) return;
    const group = selIndices().includes(from) ? selIndices() : [from];
    if (!group.includes(to)) edit(() => moveTo(group, to < from ? to : to + 1));
  });
  track.addEventListener('dragend', () => { mark(-1); dragFrom = null; releaseRedraw(); });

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
    if (e.ctrlKey || e.metaKey || e.shiftKey) {
      const i = (spans() || []).findIndex(s => f.dataset.i >= s.start && f.dataset.i < s.start + s.length);
      return i < 0 ? undefined : clickBlock(i, e);
    }
    togglePlay(Number(f.dataset.i));
    selectFrame(Number(f.dataset.i));
  });
}

/* ---------- right-click menus */
/** What one can do with the selected blocks. `frame` is the one under the pointer. */
function blockMenu(frame) {
  const indices = selIndices(), i = state.sel.index, seg = blockSeg(i), many = indices.length > 1, n = frame - seg?.start;
  const cut = !many && seg && canSplit(blocks()[i]), inside = n > 0 && n < seg?.length;
  return [
    {label: many ? `Duplicate ${indices.length} blocks` : 'Duplicate', key: 'Ctrl+D', run: duplicateSelection},
    {label: 'Copy', key: 'Ctrl+C', run: copySelection},
    {label: 'Paste after', key: 'Ctrl+V', disabled: !state.clipboard?.blocks, hint: state.clipboard?.blocks ? '' : 'Copy blocks first', run: () => paste()},
    {label: cut && inside ? `Split before frame ${frame + 1}` : 'Split here', disabled: !cut || !inside,
      hint: many ? 'Select a single block to split it' : !cut ? 'Only still texts, drawings and pauses can be split: the other ones would start again' : inside ? '' : 'Right-click further inside the block',
      run: () => edit(() => { splitBlock(show(), i, n); state.sel = {kind: 'block', index: i + 1}; state.drawFrame = 0; })},
    null,
    {label: 'Move earlier', key: 'Ctrl+Shift+Left', disabled: !canMove(-1), run: () => moveSelection(-1)},
    {label: 'Move later', key: 'Ctrl+Shift+Right', disabled: !canMove(1), run: () => moveSelection(1)},
    null,
    {label: 'Add a block before', run: () => openPicker(indices[0])},
    {label: 'Add a block after', key: 'A', run: () => openPicker(indices.at(-1) + 1)},
    {label: state.rehearse ? 'Stop looping' : 'Loop', key: 'O', run: toggleRehearse},
    null,
    {label: many ? `Delete ${indices.length} blocks` : 'Delete', key: 'Del', danger: true, run: deleteSelection},
  ];
}
function lookMenu(frame) {
  const seg = selSegment(), {lane} = state.sel, r = lookFrames(seg), where = spans();
  const put = (a, b) => edit(() => Object.assign(seg, {from: endAtFrame(blocks(), where, a, 'from'), to: endAtFrame(blocks(), where, b, 'to')}));
  const total = plan.frames.length, [lo, hi] = freeFrames(r.start, otherLooks(lane, seg), total) || [0, total], end = r.start + r.length;
  const under = where.filter(s => overlaps(s, r)), first = Math.max(lo, under[0]?.start ?? 0), last = Math.min(hi, under.length ? under.at(-1).start + under.at(-1).length : total);
  return [
    {label: 'Cover whole blocks', disabled: first === r.start && last === end, run: () => put(first, last)},
    {label: 'Cover the whole show', disabled: lo > 0 || hi < total || r.length === total, hint: lo > 0 || hi < total ? 'There are other looks in this lane' : '', run: () => put(0, total)},
    {label: `Split before frame ${frame + 1}`, disabled: frame <= r.start || frame >= end, run: () => edit(() => {
      const copy = {...structuredClone(seg), id: uid(), from: endAtFrame(blocks(), where, frame, 'from')};
      seg.to = endAtFrame(blocks(), where, frame, 'to');
      looks()[lane].push(copy);
      state.sel = {kind: 'look', lane, id: copy.id};
    })},
    {label: state.rehearse ? 'Stop looping' : 'Loop', key: 'O', run: toggleRehearse},
    null,
    {label: 'Delete', key: 'Del', danger: true, run: deleteSelection},
  ];
}
function laneMenu(lane, frame) {
  const what = {border: 'a border', invert: 'an inversion', blink: 'blinking'}[lane], i = spans().findIndex(s => frame >= s.start && frame < s.start + s.length);
  return [
    {label: `Add ${what} over this block`, run: () => addLookOver(lane, [i], frame)},
    {label: `Add ${what} over the whole show`, disabled: looks()[lane].length > 0, hint: looks()[lane].length ? 'There are other looks in this lane' : '', run: () => addLook(lane, 0, plan.frames.length)},
  ];
}
function setupContextMenus() {
  const track = $('#track');
  track.addEventListener('contextmenu', e => {
    const look = e.target.closest('.look'), lane = e.target.closest('.lane'), at = view.layout;
    if (e.target.closest('.lane-head, #ghostBlock') || !spans() || drag.now) return;
    const frame = frameUnder(at, e.clientX - track.getBoundingClientRect().left);
    const over = e.target.closest('[data-block]'), i = over ? Number(over.dataset.block) : spans().findIndex(s => frame >= s.start && frame < s.start + s.length);
    e.preventDefault();
    let items;
    if (look) {
      select({kind: 'look', lane: look.dataset.lane, id: look.dataset.seg}, true);
      items = lookFrames(selSegment()) && lookMenu(frame);
    } else if (lane) items = freeFrames(frame, otherLooks(lane.dataset.lane), plan.frames.length) && laneMenu(lane.dataset.lane, frame);
    else {
      if (!selIndices().includes(i)) select({kind: 'block', index: i}, true);
      items = blockMenu(frame);
    }
    if (items) openMenu(e.clientX, e.clientY, items);
  });
}
/** The menu of the selection, for the keyboard. */
function openSelectionMenu() {
  const el = $('#track .look.selected, #track .block.selected');
  if (!el || !spans()) return;
  el.scrollIntoView({block: 'nearest', inline: 'nearest'});
  const box = el.getBoundingClientRect();
  openMenu(Math.max(box.left, $('#trackScroll').getBoundingClientRect().left) + 20, box.top + 24, state.sel.kind === 'look' ? lookMenu(hereNow()) : blockMenu(hereNow()));
}

/* ---------- live previews in the block picker */
const previews = {key: '', frames: null};
/** Show every entry between the pictures that the new block would lie between. */
async function loadPreviews() {
  const n = blocks().length, where = spans(), {at} = state.picker;
  const before = where?.[(at - 1 + n) % n], after = where?.[at % n];
  const body = JSON.stringify(where ? {before: toRows(plan.frames[before.start + before.length - 1]), after: toRows(plan.frames[after.start])} : {});
  if (body !== previews.key) {
    try {
      const res = await fetch('/api/previews', {method: 'POST', headers: {'Content-Type': 'application/json'}, body});
      if (!res.ok) return;
      Object.assign(previews, {key: body, frames: (await res.json()).map(frames => frames.map(fromRows))});
    } catch { return; } // the names are enough
  }
  $$('#selBody [data-add]').forEach(card => playThumb($('canvas', card), previews.frames[card.dataset.add], (canvas, g) => drawThumb(canvas, g, 3)));
}

/** Open the block picker in the right panel, to insert a block at index `at` (null: after the selected block). */
function openPicker(at) {
  state.picker = {at: at ?? insertionIndex(), pick: null};
  view.showGhost = true;
  renderTimeline(); renderInspector();
}
function closePicker() {
  state.picker = null;
  renderTimeline(); renderInspector();
}
/** After the selected block, or after the last block of the selected look. */
function insertionIndex() {
  if (state.sel.kind === 'look') { const seg = selSegment(); return seg ? Math.max(0, segmentBounds(seg, blocks()).to) : blocks().length; }
  return (selIndices().at(-1) ?? blocks().length - 1) + 1;
}
/** Move blocks to boundary k, and select them. */
function moveTo(indices, k) {
  const at = selIndices().indexOf(state.sel.index), now = moveBlocks(blocks(), indices, k);
  state.sel = selectionOf(now, now[Math.max(0, at)] ?? now[0]);
}
/** Whether the selected blocks can go one place further; dir is -1 or 1. Blocks with others between them move together first. */
function canMove(dir) {
  const all = selIndices();
  return all.length > 0 && (dir < 0 ? all.at(-1) >= all.length : all[0] < blocks().length - all.length);
}
/** Move the selected blocks one place earlier or later. */
function moveSelection(dir) {
  const all = selIndices();
  if (!canMove(dir)) return;
  edit(() => moveTo(all, dir < 0 ? Math.max(0, all[0] - 1) : Math.min(blocks().length, all.at(-1) + 2)));
  view.holdUntil = performance.now() + 3000; // rather show the block than follow the playhead
  pending.promise.then(() => $('#track .block.selected')?.scrollIntoView({block: 'nearest', inline: 'nearest'}));
}
/** A click on a block selects it; with Ctrl it is added or removed, with Shift all up to it are selected. */
function clickBlock(i, e = {}) {
  const now = selIndices();
  if (e.shiftKey && now.length) {
    const from = state.sel.index, all = Array.from({length: Math.abs(i - from) + 1}, (_, k) => Math.min(i, from) + k);
    return select(selectionOf(all, from), true);
  }
  if (!(e.ctrlKey || e.metaKey) || !now.length) return select({kind: 'block', index: i});
  const rest = now.includes(i) ? now.filter(k => k !== i) : [...now, i].sort((a, b) => a - b);
  if (rest.length) select(selectionOf(rest, now.includes(i) ? rest[0] : i), true);
}
function duplicateSelection() {
  const indices = selIndices();
  if (indices.length) insertCopies(copyBlocks(show(), indices), indices.at(-1) + 1);
}
function copySelection() {
  const indices = selIndices();
  if (!blocks().length) return;
  if (!indices.length) return showStatus('Looks are copied together with the blocks they lie on. Select the blocks.', '', 4000);
  state.clipboard = copyBlocks(show(), indices);
  showStatus(`${indices.length === 1 ? 'Block' : `${indices.length} blocks`} copied. Ctrl+V inserts ${indices.length === 1 ? 'it' : 'them'} after the selection.`, 'ok', 2500);
}
/** Paste what was copied last: a picture into the pixel editor, or blocks after the selection (or at boundary k). */
function paste(k = null) {
  if (state.clipboard?.picture) return OPS.paste();
  if (state.clipboard) insertCopies(state.clipboard, k ?? insertionIndex());
}
function insertCopies(copies, k) {
  if (blocks().length + copies.blocks.length > INFO.maxBlocks) return showStatus(`A show can have at most ${INFO.maxBlocks} blocks.`, 'error', 4000);
  edit(() => { const now = pasteBlocks(show(), copies, k); state.sel = selectionOf(now); state.picker = null; state.drawFrame = 0; });
  return true;
}

/** Add an entry of the picker. */
function addBlock({type, settings}, at = null) {
  if (blocks().length >= INFO.maxBlocks) return showStatus(`A show can have at most ${INFO.maxBlocks} blocks.`, 'error', 4000);
  const where = at ?? insertionIndex(), b = newBlock(type, settings);
  if (type === 'grains' && blocks().length) { // after a pile, or a block that waits for the next picture, the next one rises
    const k = (where - 1 + blocks().length) % blocks().length, before = blocks()[k];
    if (blockSeg(k)?.needs.includes('next') || (before.type === 'grains' && before.way === 'falls')) b.way = 'rises';
  }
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
/** Delete what is selected: blocks or a look. */
function deleteSelection() {
  const indices = selIndices();
  if (state.sel.kind === 'look') deleteSegment(state.sel.id);
  else if (indices.length === 1) deleteBlock(indices[0]);
  else if (indices.length) {
    edit(() => { removeBlocks(show(), indices, spans()); state.sel = {kind: 'block', index: Math.max(0, Math.min(indices[0], blocks().length - 1))}; state.picker = null; });
    deletedNote(`${indices.length} blocks`, 'them');
  }
}
const deletedNote = (what, them = 'it') => showStatus(`${what} deleted. Ctrl+Z brings ${them} back.`, '', 3000);
function deleteBlock(i) {
  const kept = blocks()[state.sel.index]?.id, name = `Block ${i + 1} (${blockName(blocks()[i])})`;
  edit(() => {
    removeBlock(show(), i, spans());
    const still = blocks().findIndex(b => b.id === kept);
    if (state.sel.kind === 'block') state.sel.index = still >= 0 ? still : Math.max(0, Math.min(i, blocks().length - 1));
    state.picker = null;
  });
  deletedNote(name);
}
function deleteSegment(id) {
  const [lane] = Object.entries(looks()).find(([, segments]) => segments.some(seg => seg.id === id)), under = segmentBounds(findSegment(id), blocks()).from;
  edit(() => {
    looks()[lane] = looks()[lane].filter(seg => seg.id !== id);
    if (state.sel.id === id) state.sel = {kind: 'block', index: Math.max(0, under)}; // the block where it began
  });
  deletedNote(`${LANES[lane]} look`);
}
function fixSelection() {
  const n = blocks().length;
  if (state.sel.kind === 'look' && !selSegment()) state.sel = {kind: 'block', index: 0};
  if (state.sel.kind === 'block') {
    state.sel.index = Math.max(0, Math.min(state.sel.index, n - 1));
    const all = selIndices();
    if (state.sel.also) state.sel = all.length ? selectionOf(all, all.includes(state.sel.index) ? state.sel.index : all[0]) : {kind: 'block', index: state.sel.index};
  }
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
  scheduleCompile(); scheduleSave(); updateMemory(); updateHistory(); pv.lastKey = '';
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
  copy: () => { if (curGrid()) { state.clipboard = {picture: clone(curGrid())}; showStatus('Picture copied.', 'ok', 1200); } },
  paste: () => {
    const picture = state.clipboard?.picture;
    if (picture && curGrid()) pictureOp(() => (gw(picture) === W ? clone(picture) : centerInto(picture)));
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
  return Object.entries(INFO.transitionOptions[t.type] || {}).filter(([key]) => optionMatters(t, key)).map(([key, [standard, choices]]) => {
    const [label, names] = (t.way === 'rises' && RISE_OPTIONS[key]) || TRANS_OPTIONS[key], chosen = String(t[key] ?? standard);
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

function transitionFields(t) {
  const info = BLOCK_INFO[t.type], kinds = INFO.changes.includes(t.type) ? INFO.changes : [];
  const types = kinds.length ? `<div class="type-grid">${kinds.map(k =>
    `<button class="${t.type === k ? 'active' : 'ghost'}" data-trans-type="${k}" title="${esc(BLOCK_INFO[k].description)}">${BLOCK_INFO[k].name}</button>`).join('')}</div>` : '';
  return group(kinds.length ? 'Transition' : info.name, types, `<p class="hint">${info.description}</p>`,
    framesField('Length', 'frames', t.frames, flashFrames(t), RANGES.transition_frames[1]) + (t.material === 'sand' ? '<p class="hint">At most: it ends when every grain has landed.</p>' : ''),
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
  const name = k => `block ${k + 1} (${blockName(blocks()[k])})`;
  const parts = needs.map(side => (side === 'previous' ? `the end of ${name((i - 1 + n) % n)}` : `the start of ${name((i + 1) % n)}`));
  return `<p class="hint">Takes ${parts.join(' and ')}.</p>`;
}

const lookOptions = lane => ({border: BORDERS, invert: INVERSIONS, blink: {blink: 'Dark every few frames'}}[lane]);
/** Something that repeats faster than twice per dash seems to flicker or to move backwards. */
const dashHint = c => (c.border_speed * 2 >= Number(c.border_dash) + Number(c.border_gap) ? 'At this speed, dashes this short seem to flicker or to move backwards. Make them longer or slower.'
  : 'The dashes are fitted to the display, so their lengths are approximate.');
function sidesField(seg) {
  const chosen = sidesOf(seg), button = ([side, name]) => `<button class="small ${chosen.includes(side) ? 'active' : ''}" data-border-side="${side}" aria-pressed="${chosen.includes(side)}">${name}</button>`;
  return `<div class="field"><span class="name">Sides</span><span class="control sides" role="group" aria-label="Sides of the border">${Object.entries(BORDER_SIDES).map(button).join('')}</span></div>${
    chosen.length ? '' : '<p class="hint">No side is chosen, so there is no border to see.</p>'}`;
}
function lookSettings(lane, seg) {
  if (lane === 'blink') return framesField('Blink every', 'blink_every', seg.blink_every);
  if (lane === 'invert') return seg.style === 'blink' ? framesField('Blink every', 'invert_blink', seg.invert_blink)
    : seg.style === 'wipe' ? framesField('Sweep every', 'invert_sweep', seg.invert_sweep) : '';
  if (seg.style !== 'dashes') return sidesField(seg) + (seg.style === 'blink' ? framesField('Blink every', 'border_blink', seg.border_blink) : '');
  return `<div class="field"><span class="name">Presets</span><span class="control">${Object.entries(BORDER_PRESETS).map(([k, p]) => `<button class="ghost small" data-preset="${k}">${p.name}</button>`).join('')}</span></div>${
    numberField('Dash', 'border_dash', seg.border_dash, 'pixels')}${numberField('Gap', 'border_gap', seg.border_gap, 'pixels')}${
    selectField('Direction', 'border_direction', BORDER_DIRECTIONS, seg.border_direction)}${
    numberField('Speed', 'border_speed', seg.border_speed, 'pixels per frame', 'step="0.25"')}<p class="hint" id="dashHint">${dashHint(seg)}</p>`;
}
/** Where a look begins or ends: the start or end of a block, and frames before or after it. */
function endFields(seg, side) {
  const list = blocks(), names = {'': side === 'from' ? 'Start of the show' : 'End of the show'};
  list.forEach((b, k) => { names[b.id] = `Block ${k + 1}: ${blockName(b)}`; });
  const at = seg[side];
  return field(side === 'from' ? 'From' : 'To', `<select data-end="${side}">${options(names, at?.id ?? '')}</select>`)
    + (at ? field('Edge', `<select data-edge="${side}">${options({start: 'Start of the block', end: 'End of the block'}, edgeOf(at, side))}</select>`)
      + numberField('Shift by', 'offset', at.offset || 0, 'frames (negative: earlier)', `data-offset="${side}"`) : '');
}
/** Which frames a look covers, in words. */
function whereText(seg) {
  const r = lookFrames(seg);
  if (!r) return '';
  return r.length ? `Now on frames ${r.start + 1} to ${r.start + r.length}: ${r.length} frame${r.length === 1 ? '' : 's'}, ${secs(r.length)}.`
    : 'Nothing is left of it: its end is not after its start. Move one of them.';
}
function lookFields(lane, seg) {
  const style = lane === 'blink' ? '' : selectField('Style', 'style', lookOptions(lane), seg.style);
  return group(LANES[lane], style, lookSettings(lane, seg))
    + group('Where', endFields(seg, 'from'), endFields(seg, 'to'),
      `<p class="hint" id="lookWhere">${whereText(seg)}</p>`,
      '<p class="hint">In the lane, drag the look or its ends to any frame. Each end stays with the block edge that it is attached to when blocks are moved or change their length.</p>');
}

/** What the inspector shows. A field that disappears while it has the focus still reports its value afterwards;
 * that must not end up in the block that is selected by then. */
let inspected = '';
const inspectedNow = () => (state.picker ? 'picker' : state.sel.kind === 'look' ? `look ${state.sel.id}` : `block ${blocks()[state.sel.index]?.id} ${state.sel.also || ''}`);

/** The block picker: every kind of block, by group, to insert at state.picker.at. */
function pickerHtml() {
  const n = blocks().length, at = state.picker.at;
  const where = at >= n ? 'at the end of the show' : at === 0 ? 'at the start of the show' : `between block ${at} and block ${at + 1}`;
  const card = pick => `<button class="pick" data-thumb data-add="${PICKS.indexOf(pick)}" style="--block-color:${pick.color}" title="${esc(pick.description)}" aria-label="${esc(`${pick.name}. ${pick.description}`)}"><canvas width="132" height="33"></canvas><b>${pick.name}</b></button>`;
  return `<p class="hint">The new block goes ${where} (see the dashed one in the timeline). Transitions take their pictures from the blocks next to them.</p>
    ${INFO.picker.map(([title, entries]) => `<div class="group"><h3>${title}</h3><div class="pick-grid">${entries.map(card).join('')}</div></div>`).join('')}
    <button class="ghost" data-act="closePicker">Cancel</button>`;
}

/** The problem of a block, with buttons that repair it. */
let offered = [];
function issueBox(seg, i) {
  const all = conflicts(blocks()), k = seg.issue === 'next' ? i : (i - 1 + blocks().length) % blocks().length;
  offered = all.length ? circleFixes(all.includes(k) ? k : all[0]) : [];
  return `<div class="info-box warn"><p>${issueText(seg)}</p>${offered.map((fix, f) => `<button class="ghost small" data-fix="${f}">${esc(fix.label)}</button>`).join('')}</div>`;
}
/** What several blocks have in common. */
function severalFields(indices, same) {
  const lengths = indices.map(i => blockSeg(i)?.length);
  const all = lengths.every(n => n === lengths[0]) ? lengths[0] : '';
  return `${group('All of them', field('Last for', `<input type="number" data-each min="1" max="${INFO.maxShowFrames}" value="${all ?? ''}" placeholder="mixed">`, 'frames each'))}
    <p class="hint">${same ? `The settings below are those of block ${state.sel.index + 1}. What you change there changes in all of them.` : 'These are different kinds of blocks, so they have no other settings in common.'}</p>`;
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
    loadPreviews();
  } else if (state.sel.kind === 'look') {
    const seg = selSegment();
    $('#selTitle').textContent = `Look: ${LANES[state.sel.lane]}`;
    body.innerHTML = lookFields(state.sel.lane, seg);
  } else if (!blocks().length) {
    $('#selTitle').textContent = 'No blocks';
    body.innerHTML = `<p class="hint">The timeline is empty, so there is nothing to upload. Add a block, or start from a ready-made show.</p>
      <div class="row"><button class="primary" data-act="addBlock">Add a block</button><button class="ghost" data-act="readyMade">Ready-made shows…</button></div>`;
  } else {
    const i = state.sel.index, b = blocks()[i], seg = blockSeg(i);
    $('#selTitle').textContent = `Block ${i + 1}: ${blockName(b)}`;
    const many = selIndices(), same = many.every(k => blocks()[k].type === b.type);
    const issue = seg?.issue ? issueBox(seg, i) : '';
    const message = show().messages === 'manual' && i > 0
      ? `<label class="check new-msg"><input type="checkbox" data-k="new_message" ${b.new_message ? 'checked' : ''}> Start a new badge message here</label>` : '';
    if (many.length > 1) $('#selTitle').textContent = `${many.length} blocks${same ? `: ${BLOCK_INFO[b.type].name}` : ''}`;
    body.innerHTML = `${many.length > 1 ? severalFields(many, same) : issue + bindingText(b, i)}${many.length > 1 && !same ? '' : isTransition(b) ? transitionFields(b) : blockFields(b)}${many.length > 1 ? '' : message}`;
  }
  inspected = inspectedNow();
}

function setupInspector() {
  const body = $('#selBody');
  // What is typed into one field is one step to undo; so is every other change.
  let typing = null;
  const beforeTyping = el => { if (typing !== el) pushUndo(); typing = el; };
  body.addEventListener('focusout', () => { typing = null; });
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
    if (state.sel.also) blocks().forEach((b, i) => { if (selIndices().includes(i) && b !== c) setValue(b, k, el); });
    setValue(c, k, el);
    changed({inspector: !live});
  };
  const setValue = (c, k, el) => {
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
    if (k === 'material') c.frames = INFO.blockDefaults.grains.frames;
  };
  body.addEventListener('input', e => {
    if (!e.target.matches('input[type=text], input[type=number]') || inspected !== inspectedNow()) return;
    beforeTyping(e.target);
    apply(e, true);
    const time = $('.time', e.target.closest('.field') || body);
    if (time) time.textContent = secs(Number(e.target.value)); // the fields are only redrawn after typing
  });
  body.addEventListener('change', e => {
    const el = e.target;
    if (inspected !== inspectedNow()) return;
    if (!el.matches('input[type=text], input[type=number]')) { pushUndo(); return apply(e, false); }
    beforeTyping(el);
    if (el.hasAttribute('data-each')) {
      if (!spans() || !(Number(el.value) >= 1)) return;
      const where = spans();
      selIndices().forEach(i => Object.assign(blocks()[i], withLength(blocks()[i], where[i].length, Number(el.value)).changes));
      return changed();
    }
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
    if (b.dataset.add) return addBlock(PICKS[b.dataset.add], state.picker?.at ?? null);
    if (b.dataset.transType) return edit(() => selIndices().forEach(k => setTransitionType(blocks()[k], b.dataset.transType)));
    if (b.dataset.fix) return offered[b.dataset.fix].run();
    if (b.dataset.borderSide) {
      const side = b.dataset.borderSide, seg = selSegment(), sides = sidesOf(seg);
      return edit(() => { seg.border_sides = sides.includes(side) ? sides.filter(s => s !== side) : [...sides, side]; });
    }
    if (b.dataset.preset) return edit(() => Object.assign(selSegment(), BORDER_PRESETS[b.dataset.preset].settings, {style: 'dashes'}));
    const all = selIndices(), act = b.dataset.act;
    if (act === 'closePicker') closePicker();
    else if (act === 'addBlock') openPicker(0);
    else if (act === 'readyMade') openReadyMade();
    else if (act === 'reseed') edit(() => all.forEach(k => { blocks()[k].seed = String(randSeed()); }));
    else if (act === 'newStart') randomizeLife(selBlock());
    else if (act === 'randomize') randomizeLife(selBlock(), String(selBlock().seed));
  });

  // The ghost in the timeline shows the entry of the picker that the user points at.
  const point = e => {
    const pick = PICKS[e.target.closest('[data-add]')?.dataset.add], ghost = $('#ghostBlock');
    if (!pick || !ghost || !state.picker || state.picker.pick === pick) return;
    state.picker.pick = pick;
    ghost.style.setProperty('--block-color', pick.color);
    $('.block-name', ghost).textContent = pick.name;
  };
  body.addEventListener('pointerover', point);
  body.addEventListener('focusin', point);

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
  const startOver = () => {
    if (!confirm('Start over with an empty show? Ctrl+Z brings yours back.')) return;
    pushUndo();
    state.project = newProject();
    afterProjectLoad();
  };
  const file = $('#fileBtn');
  file.addEventListener('click', () => {
    const box = file.getBoundingClientRect();
    if (file.getAttribute('aria-expanded') === 'true') return closeMenu();
    openMenu(box.left, box.bottom + 6, [
      {label: 'Ready-made shows…', run: openReadyMade},
      {label: 'Start over…', run: startOver},
      null,
      {label: 'Import a project…', run: () => $('#importFile').click()},
      {label: 'Export the project', hint: 'Projects are also saved automatically in this browser', run: () => download(serialize(), 'badge-project.json')},
      {label: 'Export for the command line', run: () => {
        download(JSON.stringify(showToJSON(), null, 1), 'badge-show.json');
        showStatus('Saved. Upload it with: uv run badge show badge-show.json', 'ok', 8000);
      }},
    ], file);
  });
  const more = $('#moreFixesBtn');
  $('#fixBtn').addEventListener('click', () => fixes()[0]?.run());
  more.addEventListener('click', () => { const box = more.getBoundingClientRect(); openMenu(box.right - 260, box.bottom + 6, fixes(), more); });
  $('#undoBtn').addEventListener('click', undo);
  $('#redoBtn').addEventListener('click', redo);
}

/* ---------- ready-made shows */
let readyMade = [];
async function openReadyMade() {
  const dialog = $('#readyMade'), list = $('#readyMadeList');
  list.textContent = 'Loading…';
  dialog.showModal();
  try { readyMade = await (await fetch('/api/ready-made')).json(); } catch (err) { list.textContent = `They could not be loaded: ${err.message}`; return; }
  list.innerHTML = readyMade.map((r, i) => `<article class="ready" data-thumb><canvas width="132" height="33"></canvas><h3>${esc(r.name)}</h3><p>${esc(r.description)}</p>
    <div class="row"><button class="primary small" data-open="${i}">Open</button><button class="ghost small" data-append="${i}" title="Add its blocks at the end of your show">Add to my show</button></div></article>`).join('');
  $$('canvas', list).forEach((canvas, i) => playThumb(canvas, readyMade[i].frames.map(fromRows), (c, g) => drawThumb(c, g, 4)));
}
function setupReadyMade() {
  const dialog = $('#readyMade');
  dialog.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (e.target === dialog || b?.id === 'readyMadeClose') return dialog.close();
    if (!b) return;
    const {name, show: made} = readyMade[b.dataset.open ?? b.dataset.append], fresh = showFromJSON(structuredClone(made));
    dialog.close();
    if (b.dataset.append) {
      if (insertCopies(copyBlocks(fresh, fresh.timeline.blocks.map((_, i) => i)), blocks().length)) showStatus(`“${name}” was added at the end of your show. Ctrl+Z removes it.`, 'ok', 5000);
      return;
    }
    fresh.brightness = show().brightness;
    pushUndo();
    state.project.show = fresh;
    afterProjectLoad();
    showStatus(`“${name}” is open. Ctrl+Z brings your show back.`, 'ok', 6000);
  });
  dialog.addEventListener('close', () => { $('#readyMadeList').textContent = ''; }); // ends the animations
}
/** The interface has the color of the LEDs. */
function applyAccent() {
  const color = state.project.ledColor, style = document.documentElement.style;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16));
  style.setProperty('--accent', color);
  style.setProperty('--on-accent', 0.299 * r + 0.587 * g + 0.114 * b > 140 ? '#000' : '#fff'); // readable on bright colors
  $$('#colorMenu button').forEach(el => el.classList.toggle('active', el.dataset.color === color));
}
/** A menu that a button opens; it closes with Escape or a click elsewhere. Returns a function to open or close it. */
function setupPopup(btn, menu) {
  const open = on => { menu.hidden = !on; btn.setAttribute('aria-expanded', on); };
  btn.addEventListener('click', () => open(menu.hidden));
  document.addEventListener('pointerdown', e => { if (!menu.contains(e.target) && !btn.contains(e.target)) open(false); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !menu.hidden) { open(false); btn.focus(); } });
  return open;
}
function setupColor() {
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

/* ================================================================ keys */
/** The frame that the preview shows. */
const hereNow = () => Math.min(state.playing ? pv.idx : state.pausedFrame ?? 0, Math.max(0, (plan?.frames.length || 0) - 1));
/** Whether a key belongs to the control that has the focus instead of being a shortcut. */
function belongsTo(el, e) {
  const control = el.closest('input, select, textarea');
  if (!control || control.type === 'checkbox') return false;
  if (control.matches('select, [type=radio], [type=range]')) return !(e.key === 'Delete' || e.ctrlKey || e.metaKey);
  return true;
}
const modalOpen = () => !$('#uploadModal').hidden || $('#readyMade').open;
function setupKeys() {
  document.addEventListener('pointerdown', e => { state.inEditor = !!e.target.closest('#editorPanel'); }, true);
  // The space bar plays and pauses wherever the focus is, except where one types a text. Buttons, check boxes and
  // folds that have the focus react to Enter instead.
  const isPlayKey = e => e.key === ' ' && !e.ctrlKey && !e.metaKey && !e.altKey && !modalOpen()
    && !e.target.closest('input[type=text], textarea, #timingTap, [role=menu]');
  document.addEventListener('keydown', e => {
    if (isPlayKey(e)) { e.preventDefault(); e.stopPropagation(); if (!e.repeat) togglePlay(); }
    else if (e.key === 'Enter' && e.target.matches('input[type=checkbox]')) { e.preventDefault(); e.target.click(); }
  }, true);
  document.addEventListener('keyup', e => { if (isPlayKey(e)) e.preventDefault(); }, true); // Firefox clicks buttons here
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && drag.now) return drag.end(true);
    if (belongsTo(e.target, e) || modalOpen()) return;
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey, drawing = selBlock()?.type === 'drawing';
    let handled = true;
    if (ctrl && k === 'z') (e.shiftKey ? redo : undo)();
    else if (ctrl && k === 'y') redo();
    else if (ctrl && k === 'c' && String(getSelection())) handled = false; // text of the page
    else if (ctrl && k === 'c') (state.inEditor && curGrid() ? OPS.copy() : copySelection());
    else if (ctrl && k === 'v') paste();
    else if (ctrl && k === 'd') duplicateSelection();
    else if (ctrl && k === 'a') select(selectionOf(blocks().map((_, i) => i), Math.max(0, state.sel.index ?? 0)), true);
    else if (k === 'contextmenu' || (e.shiftKey && k === 'f10')) openSelectionMenu();
    else if (ctrl && !e.shiftKey && (k === 'arrowleft' || k === 'arrowright')) goToFrame(stepSegment(plan?.segments || [], hereNow(), k === 'arrowright' ? 1 : -1));
    else if (ctrl && e.shiftKey && (k === 'arrowleft' || k === 'arrowright')) moveSelection(k === 'arrowright' ? 1 : -1);
    else if (ctrl || e.altKey) handled = false;
    else if (e.shiftKey && e.key.startsWith('Arrow')) OPS[{ArrowLeft: 'shiftLeft', ArrowRight: 'shiftRight', ArrowUp: 'shiftUp', ArrowDown: 'shiftDown'}[e.key]]();
    else if (k === 'b') setTool('pen');
    else if (k === 'e') setTool('eraser');
    else if (k === 'l') setTool('line');
    else if (k === 'r') setTool('rect');
    else if (k === 'f') setTool('fill');
    else if (k === 'q' && state.stamp) { state.stamp = rotateCW(state.stamp); renderEditor(); }
    else if (k === 'escape') { if (state.picker) closePicker(); else if (state.sel.also) select({kind: 'block', index: state.sel.index}, true); setTool('pen'); }
    else if (k === 'i') OPS.invert();
    else if (e.key === 'Delete' && e.shiftKey && drawing) OPS.delFrame();
    else if ((e.key === 'Delete' && !e.shiftKey) || k === 'backspace') deleteSelection();
    else if (k === 'c') OPS.clear();
    else if (k === 'a') (state.picker ? closePicker() : openPicker(null));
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
const CONNECTION_NAMES = {auto: 'USB if plugged in, else Bluetooth', usb: 'USB', ble: 'Bluetooth'};
let nearby = []; // Bluetooth badges that the last search found
function renderDevices(devices = nearby) {
  nearby = devices;
  const saved = savedAddress(), known = new Set(devices.map(d => d.address));
  const opts = [['auto', 'Automatic', CONNECTION_NAMES.auto], ['usb', 'USB', ''], ['ble', 'Bluetooth', 'The first badge found']];
  devices.forEach(d => opts.push([`ble ${d.address}`, `Bluetooth: ${d.name || 'Badge'}`, `${d.address} · ${d.rssi} dBm`]));
  if (saved && !known.has(saved)) opts.push([`ble ${saved}`, 'Bluetooth: saved badge', saved]);
  const now = connection() === 'ble' && saved ? `ble ${saved}` : connection();
  $('#deviceList').innerHTML = opts.map(([v, name, note]) => `<label class="device"><input type="radio" name="device" value="${esc(v)}" ${v === now ? 'checked' : ''}>
    <span>${esc(name)}${note && `<small>${esc(note)}</small>`}</span></label>`).join('') + '<button class="ghost small" id="addressBtn">Enter a Bluetooth address…</button>';
  updateMemory(); // the upload button names the connection
}
function setupDevice() {
  setupPopup($('#connectionBtn'), $('#connectionMenu'));
  renderDevices();
  $('#deviceList').addEventListener('change', e => {
    const [kind, address = ''] = e.target.value.split(' ');
    if (kind === 'ble') setConnection('ble', address); // "the first badge found" forgets the saved one
    else setConnection(kind);
    renderDevices();
    $('#deviceList input:checked')?.focus();
  });
  $('#deviceList').addEventListener('click', e => {
    if (!e.target.closest('#addressBtn')) return;
    const v = (prompt('Badge Bluetooth address (e.g. AA:BB:CC:DD:EE:FF):', savedAddress()) || '').trim().toUpperCase();
    if (/^([0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(v)) setConnection('ble', v);
    else if (v) alert('That does not look like a Bluetooth address.');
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
function changed({compile = true, inspector = true, timeline = true, delay = undefined} = {}) {
  fixSelection();
  if (compile) scheduleCompile(delay);
  rebuildPlaylist();
  if (timeline) renderTimeline();
  renderEditorPanel();
  if (inspector) renderInspector();
  updateMemory();
  updatePreviewInfo();
  updateHistory();
  pv.lastKey = '';
  scheduleSave();
}
function renderAll() {
  fixSelection();
  rebuildPlaylist();
  renderTimeline(); renderEditorPanel(); renderInspector(); updateMemory(); updatePreviewInfo(); updateHistory();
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
  setupTimeline(); setupEditor(); setupInspector(); setupExtras(); setupReadyMade(); setupContextMenus(); setupColor(); setupDevice(); setupUpload(); setupKeys();
  $('#explainerReady').addEventListener('click', openReadyMade);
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
