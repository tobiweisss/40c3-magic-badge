/* Badge Studio: show editor and uploader for 11x44 Badge Magic LED badges.
 * A show is one timeline of clips and transitions. The server compiles it into frames and
 * splits it into badge messages (/api/render, badge_magic/show.py). The show model lives in
 * model.js; everything about the badge, and all names and options, come from the server. */
import {
  INFO, W, H, init, blank, clone, gw, toRows, fromRows, gridKey, uid, randSeed, patternFromRows, flipH, flipV,
  resize, centerInto, viewport, rotateCW, lookOf, showsNext, isTicker, transName, newTransition, newClip,
  newShow, newProject, clipFromJSON, clipToJSON, showToJSON as showJSON, showFromJSON, serialize as serializeProject,
  deserialize, History, fpsAt, tickerSeconds, stepFrame, stepSegment,
} from './model.js';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const STORAGE_KEY = 'badge-studio-project-v1';
const ADDRESS_KEY = 'badge-studio-address'; // the Bluetooth badge that was used last
const CONNECTION_KEY = 'badge-studio-connection'; // auto | usb | ble
const FPS_KEY = 'badge-studio-fps'; // frames per second that the user timed on the badge, by speed
const ZOOM_KEY = 'badge-studio-zoom'; // of the timeline: width of a frame, or "fit"
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

// Names and options of the editor, from the server (catalogue.py).
let CLIP_INFO, TRANS_INFO, TRANS_GROUPS, TRANS_OPTIONS, RISE_OPTIONS, MOTIONS, MOVES, FONTS, OUTLINES;
let TEXT_OPTIONS, BORDERS, BORDER_PRESETS, BORDER_DIRECTIONS, INVERSIONS, SECOND_TEXTS, LIFE_STARTS, PAUSE_SHOWS, SCENE_FRAMES, STAMPS, RANGES;
function applyInfo(info) {
  init(info);
  ({clipInfo: CLIP_INFO, transitionInfo: TRANS_INFO, transitionGroups: TRANS_GROUPS, transitionOptionLabels: TRANS_OPTIONS,
    riseOptionLabels: RISE_OPTIONS, motions: MOTIONS, textOptionLabels: TEXT_OPTIONS, moves: MOVES, fonts: FONTS, outlines: OUTLINES, borders: BORDERS,
    borderPresets: BORDER_PRESETS, borderDirections: BORDER_DIRECTIONS, secondTexts: SECOND_TEXTS,
    inversions: INVERSIONS, lifeStarts: LIFE_STARTS, pauseShows: PAUSE_SHOWS, sceneFrames: SCENE_FRAMES, stamps: STAMPS,
    ranges: RANGES} = info);
}

/* ================================================================ model */
const state = {
  project: null,               // {version: 4, ledColor, show}
  sel: {kind: 'clip', index: 0}, // clip | transition | loop
  drawFrame: 0,
  tool: 'pen', stamp: null, stampLabel: '',
  onion: true, playing: true, pausedFrame: null, rehearse: false, // rehearse: play only the selected part
  clipboard: null, history: new History(), uploading: false,
};
const emptyPlan = () => ({frames: [], segments: [], parts: [], bytes: 64, maxFrames: INFO.maxShowFrames, problems: [], error: null});
let plan = null; // last /api/render result
const pending = {timer: null, seq: 0, promise: Promise.resolve(), waiting: []};

const show = () => state.project.show;
const clips = () => show().timeline.clips;
const selClip = () => (state.sel.kind === 'clip' ? clips()[state.sel.index] : null);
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

/* ---------- undo / redo */
function snapshot() { return JSON.stringify({show: showToJSON(), sel: state.sel, drawFrame: state.drawFrame}); }
function restore(snap) {
  const d = JSON.parse(snap);
  state.project.show = showFromJSON(d.show);
  state.sel = d.sel;
  state.drawFrame = d.drawFrame;
  refreshTickers();
  fixSelection();
}
function pushUndo() { state.history.push(snapshot()); }
function undo() {
  const now = JSON.stringify(showToJSON());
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
      pv.lastKey = '';
      pending.waiting.splice(0).forEach(done => done());
    }, delay);
  });
  return pending.promise;
}

const textTimers = new WeakMap();
/** Render a ticker clip's text into its picture (unless it was edited by hand). */
function scheduleTextImage(c) {
  if (!isTicker(c) || c.custom) return;
  clearTimeout(textTimers.get(c));
  textTimers.set(c, setTimeout(async () => {
    const res = await fetch('/api/text-image', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: c.text || ' ', font: c.font, gap: c.gap, raise: c.raise})});
    if (c.custom) return;
    c.image = fromRows((await res.json()).rows);
    if (c === selClip()) renderEditor();
    rebuildPlaylist(); renderTimeline(); updatePreviewInfo();
    pv.lastKey = '';
  }, 100));
}
function refreshTickers() { clips().forEach(scheduleTextImage); }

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
  const items = [];
  let t = 0;
  for (const p of plan?.parts || []) {
    if (p.kind === 'animation') {
      const dur = p.length / fps();
      items.push({...p, dur, t0: t});
      t += dur;
    } else {
      const c = clips()[p.index];
      if (!isTicker(c)) continue;
      const dur = tickerSeconds(c);
      items.push({kind: 'ticker', index: p.index, clip: c, dur, t0: t});
      t += dur;
    }
  }
  playlist = {items, total: t};
}
/** The selected clip or transition as an item of a playlist, or null if it has no frames. */
function selectedItem() {
  const {kind, index} = state.sel;
  if (kind === 'clip' && isTicker(clips()[index])) {
    const it = playlist.items.find(x => x.kind === 'ticker' && x.index === index);
    return it ? {...it, t0: 0} : null;
  }
  const seg = segmentFor(kind, index)[0];
  return seg?.length ? {kind: 'animation', start: seg.start, length: seg.length, dur: seg.length / fps(), t0: 0} : null;
}
/** What the preview plays: the show, or only the selected part. */
function nowPlaying() {
  const it = state.rehearse && selectedItem();
  return it ? {items: [it], total: it.dur} : playlist;
}
/** Continue the preview at a frame (or at a scrolling text). */
function seek(frame, ticker = -1) {
  const it = nowPlaying().items.find(x => (x.kind === 'ticker' ? x.index === ticker : frame >= x.start && frame < x.start + x.length));
  const at = !it ? 0 : it.t0 + (it.kind === 'ticker' ? 0 : (frame - it.start) / fps() + 0.001);
  pv.t0 = performance.now() - at * 1000;
  if (!state.playing && frame >= 0) state.pausedFrame = frame;
  view.jumped = true;
  pv.lastKey = '';
}
function seekSelection() {
  const it = selectedItem();
  if (it) seek(it.kind === 'ticker' ? -1 : it.start, it.kind === 'ticker' ? it.index : -1);
}
function toggleRehearse() {
  state.rehearse = !state.rehearse;
  if (state.rehearse && !state.playing) state.playing = true;
  seekSelection();
  updatePreviewInfo();
}
/** The badge's own scroll effect, approximated. */
function tickerFrame(c, t) {
  const img = c.image, iw = gw(img), step = Math.floor(t * INFO.scrollPps[c.speed - 1]);
  return viewport(img, c.direction === 'right' ? iw - step : step - W);
}
function applyMarquee(g, t) {
  const out = clone(g), per = [];
  for (let x = 0; x < W; x++) per.push([x, 0]);
  for (let y = 1; y < H; y++) per.push([W - 1, y]);
  for (let x = W - 2; x >= 0; x--) per.push([x, H - 1]);
  for (let y = H - 2; y > 0; y--) per.push([0, y]);
  const step = Math.floor(t * 10); // also timed by ledbadge
  per.forEach(([x, y], i) => { if ((i + step) % 4 < 2) out[y][x] = 1; });
  return out;
}
function previewTick(now) {
  const s = show(), t = Math.max(0, now - pv.t0) / 1000, frames = plan?.frames || [], list = nowPlaying();
  let g = blank(), idx = -1, tickerIdx = -1, share = 0.5; // share of the frame or scrolling text that is over
  if (!state.playing) {
    idx = Math.min(state.pausedFrame ?? 0, frames.length - 1);
    if (idx >= 0) g = frames[idx];
  } else if (list.total > 0) {
    const tt = t % list.total;
    const it = list.items.find(x => tt < x.t0 + x.dur) || list.items[list.items.length - 1];
    if (it.kind === 'ticker') { g = tickerFrame(it.clip, tt - it.t0); tickerIdx = it.index; share = (tt - it.t0) / it.dur; }
    else {
      const over = (tt - it.t0) * fps();
      idx = it.start + Math.min(it.length - 1, Math.floor(over));
      share = Math.min(1, over - (idx - it.start));
      g = frames[idx] || blank();
    }
  }
  if (idx >= 0) pv.idx = idx;
  if (state.playing && s.blink && Math.floor(t * 2) % 2) g = blank();
  if (tickerIdx >= 0 && lookOf(clips()[tickerIdx]).border !== 'none') g = applyMarquee(g, t); // other frames already contain the border
  const key = `${state.project.ledColor}|${$('#previewCanvas').clientWidth}|${gridKey(g)}|${idx}|${tickerIdx}`;
  if (key !== pv.lastKey) {
    drawLeds($('#previewCanvas'), g);
    pv.lastKey = key;
    $$('#track .playing').forEach(e => e.classList.remove('playing'));
    (idx >= 0 ? $(`.film[data-i="${idx}"]`) : tickerIdx >= 0 ? $(`.film[data-ticker="${tickerIdx}"]`) : null)?.classList.add('playing');
    const seg = tickerIdx >= 0 ? {kind: 'clip', index: tickerIdx} : (plan?.segments || []).find(x => idx >= x.start && idx < x.start + x.length);
    if (seg) $({clip: `#track [data-clip="${seg.index}"]`, transition: `#track [data-trans="${seg.index}"]`, loop: '#track [data-loop]'}[seg.kind])?.classList.add('playing');
  }
  movePlayhead(idx >= 0 || tickerIdx >= 0 ? {frame: idx, ticker: tickerIdx, share} : null);
  requestAnimationFrame(previewTick);
}
function updatePreviewInfo() {
  renderTiming(); // depends on the number of frames, too
  const scrolls = playlist.items.some(x => x.kind === 'ticker'); // their speed is approximated
  let txt = `${fpsText()} frames/s · loop ${scrolls ? '≈ ' : ''}${playlist.total.toFixed(1)} s`;
  const part = state.rehearse && selectedItem();
  if (!state.playing) txt = `Paused at frame ${Math.max(1, Math.min((state.pausedFrame ?? 0) + 1, plan?.frames.length || 1))} · ${txt}`;
  else if (part) txt = `Looping ${part.kind === 'ticker' ? 'the scrolling text' : `frames ${part.start + 1}–${part.start + part.length}`} (${part.dur.toFixed(1)} s) · ${txt}`;
  $('#previewInfo').textContent = txt;
  $('#playBtn').textContent = state.playing ? '❚❚ Pause' : '▶ Play';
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
function segmentFor(kind, index) {
  return (plan?.segments || []).filter(s => s.kind === kind && s.index === index);
}
const segFrames = (kind, i) => segmentFor(kind, i).reduce((a, s) => a + s.length, 0);
/** Transitions next to a scrolling text are always cuts (it is its own badge message). */
function fixedCut(i) { return isTicker(clips()[i]) || isTicker(clips()[i - 1]); }
function loopFixed() { return isTicker(clips()[0]) || isTicker(clips()[clips().length - 1]); }

function clipLabel(c) {
  if (c.type === 'text' && c.second !== 'none') return `${CLIP_INFO.text.icon} “${c.text || ' '}” ${c.second === 'line' ? '/' : '⇄'} “${c.text2 || ' '}”`;
  if (c.type === 'text' || c.type === 'ticker') return `${CLIP_INFO[c.type].icon} “${c.text || (c.custom ? 'picture' : ' ')}”`;
  if (showsNext(c)) return '⏸ Pause (shows next)';
  if (c.type === 'life') return SCENE_FRAMES[c.start] ? `✦ ${LIFE_STARTS[c.start]}` : `✦ Life${c.start === 'previous' ? ' (from previous)' : ''}`;
  if (c.type === 'generator') return `${INFO.generators[c.effect][0]} ${INFO.generators[c.effect][1]}`;
  return `${CLIP_INFO[c.type].icon} ${CLIP_INFO[c.type].name}`;
}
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

/* One track holds the badge messages, the clips and transitions, and the frames. All of them get their
 * places from the same layout, so every clip encloses its own frames, and everything scrolls together. */
const ZOOMS = [14, 26, 48, 70, 92], NORMAL_ZOOM = 48; // width of a frame; its picture is 4 pixels narrower
const TICKER_W = 130, WAITING_W = 110, MESSAGE_GAP = 10; // WAITING_W: a clip whose frames are not computed yet
const view = {zoom: NORMAL_ZOOM, layout: null, playhead: 0, holdUntil: 0, offset: 0, scrolled: 0, jumped: false, reveal: false};

function layoutTimeline(fw) {
  const starts = new Set((plan?.parts || []).filter(p => p.kind === 'animation').map(p => p.start));
  const at = {fw, frames: [], clips: [], transitions: [], loop: null, end: 0};
  const place = seg => {
    if (!seg?.length) return null;
    for (let i = seg.start; i < seg.start + seg.length; i++) {
      if (at.end && starts.has(i)) at.end += MESSAGE_GAP;
      at.frames[i] = at.end;
      at.end += fw;
    }
    return {left: at.frames[seg.start], right: at.end};
  };
  const block = width => { const left = at.end; at.end += width; return {left, right: at.end}; };
  clips().forEach((c, i) => {
    at.transitions[i] = i ? place(segmentFor('transition', i)[0]) : null;
    if (isTicker(c)) {
      if (at.end) at.end += MESSAGE_GAP;
      at.clips[i] = block(TICKER_W);
    } else at.clips[i] = place(segmentFor('clip', i)[0]) || block(WAITING_W);
  });
  at.loop = place(segmentFor('loop', -1)[0]);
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

const place = ({left, right}) => `style="left:${left + 1}px;width:${right - left - 2}px"`;
const sizeClass = ({left, right}) => (right - left < 34 ? 'tiny' : right - left < 84 ? 'narrow' : '');

function transitionBlock(t, i, box, at, loop = false) {
  const attrs = loop ? 'data-loop="1"' : `data-trans="${i}"`;
  const selected = state.sel.kind === (loop ? 'loop' : 'transition') && (loop || state.sel.index === i) ? 'selected' : '';
  const type = t?.type || 'cut', where = loop ? 'from the last clip back to the first' : 'between these clips';
  if (box) {
    const n = segFrames(loop ? 'loop' : 'transition', loop ? -1 : i);
    return `<button class="trans block ${selected} ${sizeClass(box)}" ${attrs} ${place(box)} title="${transName(type)}, ${n} frames: transition ${where}. Click to change.">
      <span class="block-label"><b>${loop ? '↺ ' : ''}${TRANS_INFO[type][0]}</b> <span class="block-name">${transName(type)}</span><span class="block-meta">${n} frames</span></span></button>`;
  }
  // No frames: a cut, or not computed yet. A button sits on the joint.
  const left = loop ? at.end + 26 : (at.clips[i].left + at.clips[i - 1].right) / 2;
  if (loop ? loopFixed() : fixedCut(i)) {
    return loop ? '' : `<span class="trans joint fixed" style="left:${left}px" title="Scrolling texts are their own badge message, so they always join with a cut.">✂</span>`;
  }
  return `<button class="trans joint ${selected} ${loop ? 'loop' : ''}" ${attrs} style="left:${left}px" title="Cut ${where}. Click to add a transition." aria-label="Add a transition">${loop ? '↺ ' : ''}+</button>`;
}

function renderTimeline() {
  if (postponed(renderTimeline)) return;
  const s = show(), list = clips(), frames = plan?.frames || [], parts = plan?.parts || [], segs = plan?.segments || [];
  const at = view.layout = layoutTimeline(frameWidth()), track = $('#track');
  track.style.width = `${at.end + (loopFixed() ? 8 : 60)}px`;
  track.style.setProperty('--fw', `${at.fw}px`);
  track.style.setProperty('--fh', `${Math.max(9, Math.round((at.fw - 4) / 4))}px`);

  $('#clipStrip').innerHTML = list.map((clip, i) => {
    const box = at.clips[i], selected = state.sel.kind === 'clip' && state.sel.index === i, n = segFrames('clip', i);
    const meta = isTicker(clip) ? `scrolls ≈ ${tickerSeconds(clip).toFixed(0)} s` : n ? `${n} frame${n === 1 ? '' : 's'} · ${(n / fps()).toFixed(1)} s` : '…';
    const del = list.length > 1 ? `<button class="clip-del" data-del-clip="${i}" title="Delete this clip (Ctrl+Z undoes)" aria-label="Delete this clip">✕</button>` : '';
    return `${i ? transitionBlock(clip.transition, i, at.transitions[i], at) : ''}
      <div class="clip block ${selected ? 'selected' : ''} ${sizeClass(box)} ${i && !at.transitions[i] && !fixedCut(i) ? 'after-joint' : ''}" data-clip="${i}" data-type="${clip.type}" draggable="true" ${place(box)} title="${esc(clipLabel(clip))}, ${meta}. Drag to rearrange.">
        <span class="block-label"><span class="block-name">${esc(clipLabel(clip))}</span><span class="block-meta">${meta}</span></span>${del}</div>`;
  }).join('') + transitionBlock(s.timeline.loop, -1, at.loop, at, true);

  // budget: frames of the whole show and badge messages
  const n = frames.length, max = plan?.maxFrames || INFO.maxAnimationFrames, probs = problems();
  $('#budgetFill').style.width = `${Math.min(100, (n / max) * 100)}%`;
  $('#budgetText').textContent = !plan ? 'Computing frames…' : plan.error ? `⚠ ${plan.error}`
    : `${n} / ${max} frames · ${parts.length} / ${INFO.maxMessages} messages`;
  $('#budget').classList.toggle('over', probs.length > 0);
  $('#budget').title = probs.length ? probs.join('\n') : `Frames of the whole show. The badge memory holds about ${INFO.maxShowFrames} frames in up to ${INFO.maxMessages} messages.`;

  // badge messages, each exactly above its frames
  $('#messageBar').innerHTML = parts.map((p, k) => {
    const ticker = p.kind === 'ticker', box = ticker ? at.clips[p.index] : {left: at.frames[p.start], right: at.frames[p.start + p.length - 1] + at.fw};
    if (!box || !Number.isFinite(box.left + box.right)) return ''; // the clips have changed meanwhile
    const over = !ticker && p.length > INFO.maxAnimationFrames;
    const title = ticker ? `scrolling text, ${p.width} px` : `frames ${p.start + 1}–${p.start + p.length}${over ? ` (too many, at most ${INFO.maxAnimationFrames})` : ''}`;
    return `<span class="msg ${ticker ? 'ticker' : ''} ${over ? 'over' : ''}" ${place(box)} title="Badge message ${k + 1}: ${title}"><span>M${k + 1}${ticker ? '' : ` · ${p.length}`}</span></span>`;
  }).join('');

  // every frame as the badge plays it, and one picture per scrolling text
  const film = $('#filmstrip'), tiles = [], every = at.fw >= 26 ? 1 : 5;
  const tile = (left, picture, label, seg) => {
    const el = document.createElement('div'), canvas = document.createElement('canvas'), chosen = seg && seg.kind === state.sel.kind && seg.index === state.sel.index;
    el.className = `film${chosen ? ' selected' : ''}`;
    el.style.left = `${left}px`;
    drawThumb(canvas, picture, at.fw > 60 ? 2 : 1);
    el.append(canvas, label);
    tiles.push(el);
    return el;
  };
  for (const p of parts) {
    if (p.kind === 'ticker') {
      const c = list[p.index];
      if (!isTicker(c)) continue;
      const el = tile(at.clips[p.index].left, gw(c.image) > W ? viewport(c.image, 0) : centerInto(c.image), '⇠ scrolls', {kind: 'clip', index: p.index});
      el.classList.add('ticker-film');
      el.dataset.ticker = p.index;
      continue;
    }
    for (let i = p.start; i < p.start + p.length; i++) {
      if (at.frames[i] === undefined || !frames[i]) continue;
      const el = tile(at.frames[i], frames[i], every === 1 || (i + 1) % every === 0 ? String(i + 1) : '', segs.find(x => i >= x.start && i < x.start + x.length));
      el.dataset.i = i;
      el.classList.toggle('over', i - p.start >= INFO.maxAnimationFrames);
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
  const start = !now || !at ? undefined : now.ticker >= 0 ? at.clips[now.ticker]?.left : at.frames[now.frame];
  head.hidden = start === undefined;
  if (head.hidden) return;
  const x = view.playhead = start + now.share * (now.ticker >= 0 ? TICKER_W : at.fw), width = scroller.clientWidth;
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
  if (seg.kind === 'clip' && clips()[seg.index]?.type === 'drawing') state.drawFrame = Math.min(i - seg.start, clips()[seg.index].frames.length - 1);
  select(seg.kind === 'loop' ? {kind: 'loop', index: -1} : {kind: seg.kind, index: seg.index}, true);
}

/** Stop at a frame, select what it belongs to, and bring it into view (for the arrow keys). */
function goToFrame(i) {
  const seg = (plan?.segments || []).find(x => i >= x.start && i < x.start + x.length);
  if (!seg) return;
  togglePlay(i);
  view.jumped = true;
  view.holdUntil = 0; // even if the mouse rests on the timeline
  if (seg.kind !== state.sel.kind || (seg.kind !== 'loop' && seg.index !== state.sel.index)) selectFrame(i);
  else if (selClip()?.type === 'drawing') selectDrawFrame(i - seg.start);
}

function setupTimeline() {
  const track = $('#track'), scroller = $('#trackScroll'), film = $('#filmstrip');
  let dragFrom = null, edge = 0; // edge: -1 or 1 while a clip is held at the left or right end of the track
  const scrollAtEdge = () => {
    if (dragFrom === null) return;
    scroller.scrollLeft += edge * 12;
    requestAnimationFrame(scrollAtEdge);
  };
  document.addEventListener('pointerdown', e => { redraw.pressed = !!e.target.closest('button, select, .clip, .film'); }, true);
  window.addEventListener('pointerup', () => setTimeout(releaseRedraw)); // after the click
  window.addEventListener('pointercancel', () => { if (dragFrom === null) releaseRedraw(); }); // also comes when a drag starts
  document.addEventListener('change', e => { // the list of a select may swallow the pointerup
    if (e.target.matches('select')) { redraw.pressed = false; setTimeout(releaseRedraw); }
  }, true);
  track.addEventListener('click', e => {
    const d = e.target.closest('[data-del-clip]');
    if (d) { e.stopPropagation(); return deleteClip(Number(d.dataset.delClip)); }
    const c = e.target.closest('[data-clip]'), t = e.target.closest('[data-trans]'), l = e.target.closest('[data-loop]');
    if (c) select({kind: 'clip', index: Number(c.dataset.clip)});
    else if (t) select({kind: 'transition', index: Number(t.dataset.trans)});
    else if (l) select({kind: 'loop', index: -1});
  });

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

  /** New position of the dragged clip: that of the clip under the mouse, or the gap between two clips. */
  const landing = e => {
    const el = e.target.closest ? e.target : e.target.parentElement; // Firefox may report a text node
    const over = el.closest('[data-clip]');
    if (over) return Number(over.dataset.clip);
    const middle = c => { const r = c.getBoundingClientRect(); return r.left + r.width / 2; };
    const before = $$('.clip', track).filter(c => middle(c) < e.clientX).length;
    return before > dragFrom ? before - 1 : before;
  };
  const mark = to => $$('.clip', track).forEach((c, i) => {
    c.classList.toggle('drop-before', i === to && to < dragFrom);
    c.classList.toggle('drop-after', i === to && to > dragFrom);
  });
  track.addEventListener('dragstart', e => {
    const c = e.target.closest('[data-clip]');
    if (!c) return;
    dragFrom = Number(c.dataset.clip);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', clipLabel(clips()[dragFrom])); // some browsers do not drag without data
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
    if (to !== from) edit(() => moveClip(from, to));
  });
  track.addEventListener('dragend', () => { mark(-1); dragFrom = null; releaseRedraw(); });

  $('#addClipMenu [data-clip="cancel"]').insertAdjacentHTML('beforebegin', INFO.clipGroups.map(([heading, types]) =>
    `<div class="clip-group" role="group" aria-label="${heading || 'Clips'}">${heading ? `<span class="muted">${heading}:</span>` : ''}${types.map(t =>
      `<button data-clip="${t}">${CLIP_INFO[t].icon} ${CLIP_INFO[t].name}</button>`).join('')}</div>`).join(''));
  const toggle = (menu, other) => { $(other).hidden = true; $(menu).hidden = !$(menu).hidden; };
  $('#addClipBtn').addEventListener('click', () => toggle('#addClipMenu', '#templateMenu'));
  $('#templateBtn').addEventListener('click', () => toggle('#templateMenu', '#addClipMenu'));
  $('#addClipMenu').addEventListener('click', e => {
    const b = e.target.closest('[data-clip]');
    if (!b) return;
    $('#addClipMenu').hidden = true;
    if (b.dataset.clip !== 'cancel') addClip(b.dataset.clip);
  });
  $('#templateMenu').addEventListener('click', e => {
    const b = e.target.closest('[data-template]');
    if (!b) return;
    $('#templateMenu').hidden = true;
    if (b.dataset.template !== 'cancel') addTemplate(b.dataset.template);
  });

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
    if (f.dataset.ticker !== undefined) return select({kind: 'clip', index: Number(f.dataset.ticker)});
    togglePlay(Number(f.dataset.i));
    selectFrame(Number(f.dataset.i));
  });
}

function moveClip(from, to) {
  const list = clips(), [c] = list.splice(from, 1);
  list.splice(to, 0, c);
  state.sel = {kind: 'clip', index: to};
}
function addClip(type) {
  if (clips().length >= INFO.maxClips) return showStatus(`A show can have at most ${INFO.maxClips} clips.`, 'error', 4000);
  const at = state.sel.kind === 'loop' ? clips().length : state.sel.index + 1;
  const c = newClip(type);
  edit(() => {
    if (type === 'drawing') {
      const seg = segmentFor('clip', at - 1).at(-1);
      if (seg?.last) c.frames = [fromRows(seg.last)]; // continue from the previous picture
    }
    let before = at - 1;
    while (clips()[before]?.follow_border && !showsNext(clips()[before]) && before > 0) before--; // to the clip with this look
    while (clips()[before]?.follow_border && before + 1 < clips().length) before++;
    Object.assign(c, lookOf(clips()[before]));
    clips().splice(at, 0, c);
    state.sel = {kind: 'clip', index: at};
    state.drawFrame = 0;
  });
  scheduleTextImage(c);
}
function isUntouched() {
  const s = show(), c = s.timeline.clips;
  return c.length === 1 && c[0].type === 'text' && c[0].text === 'Hello' && c[0].motion === 'still' && c[0].second === 'none' && !s.timeline.loop;
}
/** Ready-made sequences from the server (catalogue.py); added at the end of the show. */
async function addTemplate(type) {
  let t;
  try {
    const res = await fetch(`/api/template/${encodeURIComponent(type)}`);
    if (!res.ok) throw new Error((await res.json()).detail);
    t = await res.json();
  } catch (err) { return showStatus(`Could not load the template: ${err.message}`, 'error', 4000); }
  t.clips = t.clips.map(clipFromJSON);
  if (clips().length + t.clips.length > INFO.maxClips) return showStatus(`A show can have at most ${INFO.maxClips} clips.`, 'error', 4000);
  edit(() => {
    const s = show();
    if (isUntouched()) {
      Object.assign(s, {speed: t.speed});
      s.timeline = {clips: t.clips, loop: t.loop};
      state.sel = {kind: 'clip', index: 0};
    } else {
      s.timeline.clips.push(...t.clips);
      state.sel = {kind: 'clip', index: s.timeline.clips.length - t.clips.length};
    }
  });
}
/** A random start picture from the server: always the same for a typed seed, else a lively one. */
async function randomizeLife(c) {
  try {
    const res = await fetch('/api/random-picture', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({density: c.density, seed: String(c.seed)})});
    if (!res.ok) throw new Error((await res.json()).detail);
    const {rows} = await res.json();
    const clip = clips().find(x => x.id === c.id); // the clip object may have been replaced meanwhile
    if (clip) edit(() => { clip.grid = fromRows(rows); });
  } catch (err) { showStatus(`Could not make a random picture: ${err.message}`, 'error', 4000); }
}
function deleteClip(i) {
  if (clips().length === 1) return;
  edit(() => { clips().splice(i, 1); state.sel = {kind: 'clip', index: Math.min(i, clips().length - 1)}; });
}
function fixSelection() {
  const n = clips().length;
  if (state.sel.kind === 'transition' && (state.sel.index < 1 || state.sel.index >= n || fixedCut(state.sel.index))) state.sel = {kind: 'clip', index: Math.max(0, Math.min(state.sel.index, n - 1))};
  if (state.sel.kind === 'loop' && loopFixed()) state.sel = {kind: 'clip', index: n - 1};
  if (state.sel.kind === 'clip' && state.sel.index >= n) state.sel = {kind: 'clip', index: n - 1};
  const c = selClip();
  if (c?.type === 'drawing') state.drawFrame = Math.max(0, Math.min(state.drawFrame, c.frames.length - 1));
}
function select(sel, keepPreview = false) {
  state.sel = sel;
  if (!keepPreview) state.drawFrame = 0;
  fixSelection();
  if (!keepPreview) seekSelection();
  renderTimeline(); renderEditorPanel(); renderInspector(); updatePreviewInfo();
}

/* ================================================================ editor */
/** The picture the pixel editor works on, or null. */
function editorTarget() {
  const c = selClip();
  if (isTicker(c)) return {get: () => c.image, set: g => { c.image = g; c.custom = true; }, wide: true};
  if (c?.type === 'drawing') return {get: () => c.frames[state.drawFrame], set: g => { c.frames[state.drawFrame] = g; }};
  if (c?.type === 'life' && c.start === 'own') return {get: () => c.grid, set: g => { c.grid = g; }};
  return null;
}
const curGrid = () => editorTarget()?.get();
function setCurGrid(g) { editorTarget()?.set(g); }

const ed = {cs: 16, drawing: false, value: 1, start: null, hover: null, lastCell: null, shift: false};

function renderEditorPanel() {
  const target = editorTarget(), c = selClip();
  $('#editorPanel').hidden = !target;
  if (!target) return;
  const drawing = c?.type === 'drawing';
  $('#drawingFrames').hidden = !drawing;
  $('#onionWrap').hidden = !drawing;
  if (isTicker(c)) {
    $('#editorTitle').textContent = 'Scrolling text picture';
    $('#editorHint').textContent = c.custom ? 'Edited by hand. "Reset to text" in the clip settings undoes that.' : 'Generated from the text. Drawing here turns it into a custom picture.';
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
  if (isTicker(selClip())) selClip().custom = true;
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
  STAMPS.forEach((p, i) => sel.add(new Option(p.name, String(i))));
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
const NUMERIC_KEYS = ['every', 'raise', 'step', 'hold', 'move', 'generations', 'skip', 'frames', 'speed', 'swap', 'outline_blink',
  'border_dash', 'border_gap', 'border_speed', 'border_blink', 'invert_blink', 'invert_sweep',
  'length', 'paddle', 'start_length', 'wave_length', 'wave_every', 'glitch_every'];
const AUTO_KEYS = ['gap', 'wave_height']; // numbers that are chosen automatically if the field is empty

const options = (names, value) => Object.entries(names).map(([k, v]) => `<option value="${k}" ${String(value) === k ? 'selected' : ''}>${v}</option>`).join('');
/** One line of the inspector: name, control, and what follows it (a unit, a duration or a button). */
const field = (label, control, after = '') => `<label class="field"><span class="name">${label}</span><span class="control">${control}${after && `<span class="after">${after}</span>`}</span></label>`;
const selectField = (label, k, names, value, after) => field(label, `<select data-k="${k}">${options(names, value)}</select>`, after);
/** A number setting, with the range that the server allows for it. */
const numberField = (label, k, value, unit = '', extra = '', lo = RANGES[k][0]) => {
  const hi = RANGES[k][1];
  return field(label, `<input type="number" data-k="${k}" min="${lo}" max="${hi}" value="${value}" ${extra}>`, unit);
};
const framesField = (label, k, value, lo) => numberField(label, k, value, `frames ${duration(value)}`, '', lo);
const textField = (c, max, label = 'Text', k = 'text') => field(label, `<input type="text" data-k="${k}" value="${esc(c[k])}" maxlength="${max}">`);
const checkField = (k, on, label) => `<label class="check"><input type="checkbox" data-k="${k}" ${on ? 'checked' : ''}> ${label}</label>`;
const group = (title, ...fields) => `<div class="group"><h3>${title}</h3>${fields.join('')}</div>`;

function fontFields(c) {
  const onGround = c.motion === 'jump' || c.motion === 'pixels';
  if (c.second === 'line') return numberField('Letter gap', 'gap', c.gap, 'pixels', 'placeholder="auto"');
  return [selectField('Font', 'font', FONTS, c.font), numberField('Letter gap', 'gap', c.gap, 'pixels', 'placeholder="auto"'),
    onGround ? '' : numberField('Raise by', 'raise', c.raise, 'pixels')].join('');
}
/** Settings that only some motions of a text have. */
function motionFields(c) {
  const pick = k => selectField(TEXT_OPTIONS[k][0], k, TEXT_OPTIONS[k][1], c[k]);
  const shuffle = '<button class="ghost" data-act="shuffle">🎲 Shuffle randomness</button>';
  if (c.motion === 'wave') return selectField('Runs to the', 'from', {right: 'Left', left: 'Right'}, c.from) + numberField('Wave height', 'wave_height', c.wave_height, 'pixels', 'placeholder="auto"')
    + numberField('Wave length', 'wave_length', c.wave_length, 'pixels') + framesField('A wave every', 'wave_every', c.wave_every);
  if (c.motion === 'glitch') return framesField('Glitch every', 'glitch_every', c.glitch_every) + pick('glitch_strength') + shuffle;
  return c.motion === 'pixels' ? shuffle : '';
}
const TURNS_HINT = 'The texts take turns while they stand still, so let them stand for longer than one swap.';
function secondTextFields(c) {
  if (c.second === 'none') return selectField('Second text', 'second', SECOND_TEXTS, c.second);
  const pick = selectField('Second text', 'second', SECOND_TEXTS, c.second) + textField(c, INFO.maxText, c.second === 'line' ? 'Line 2' : 'Text 2', 'text2');
  if (c.second === 'line') return `${pick}<p class="hint">Two lines fill the display from top to bottom, so there is no outline, and a border covers their edges.</p>`;
  return pick + framesField('Swap every', 'swap', c.swap) + (['scroll_in', 'typewriter', 'run'].includes(c.motion) ? `<p class="hint">${TURNS_HINT}</p>` : '');
}
/** Something that repeats faster than twice per dash seems to flicker or to move backwards. */
const dashHint = c => (c.border_speed * 2 >= Number(c.border_dash) + Number(c.border_gap) ? 'At this speed, dashes this short seem to flicker or to move backwards. Make them longer or slower.'
  : 'The dashes are fitted to the display, so their lengths are approximate.');
function borderFields(c) {
  if (c.border === 'blink') return framesField('Blink every', 'border_blink', c.border_blink);
  if (c.border !== 'dashes') return '';
  return `<div class="field"><span class="name">Presets</span><span class="control">${Object.entries(BORDER_PRESETS).map(([k, p]) => `<button class="ghost small" data-preset="${k}">${p.name}</button>`).join('')}</span></div>${
    numberField('Dash', 'border_dash', c.border_dash, 'pixels')}${numberField('Gap', 'border_gap', c.border_gap, 'pixels')}${
    selectField('Direction', 'border_direction', BORDER_DIRECTIONS, c.border_direction)}${
    numberField('Speed', 'border_speed', c.border_speed, 'pixels per frame', 'step="0.25"')}<p class="hint" id="dashHint">${dashHint(c)}</p>`;
}
const invertFields = c => (c.invert === 'blink' ? framesField('Blink every', 'invert_blink', c.invert_blink)
  : c.invert === 'wipe' ? framesField('Sweep every', 'invert_sweep', c.invert_sweep) : '');
function lookFields(c) {
  const n = clips().length;
  const forAll = (act, what) => (n > 1 ? `<button class="ghost small" data-act="${act}" title="Use this ${what} for all clips">For all</button>` : '');
  if (c.type === 'hold') {
    const like = `Like the ${showsNext(c) ? 'next' : 'previous'} clip`;
    const pick = (label, k, names, what, settings) => (c[`follow_${k}`] ? selectField(label, k, {like, ...names}, 'like')
      : selectField(label, k, {like, ...names}, c[k], forAll(`${k}ForAll`, what)) + settings(c));
    return group('Look', pick('Border', 'border', BORDERS, 'border', borderFields), pick('Invert', 'invert', INVERSIONS, 'inversion', invertFields));
  }
  return group('Look', isTicker(c)
    ? selectField('Border', 'border', {none: 'None', dashes: 'Marching ants'}, lookOf(c).border === 'none' ? 'none' : 'dashes', forAll('borderForAll', 'border'))
    : selectField('Border', 'border', BORDERS, c.border, forAll('borderForAll', 'border')) + borderFields(c) + selectField('Invert', 'invert', INVERSIONS, c.invert, forAll('invertForAll', 'inversion')) + invertFields(c));
}

function inspectorForClip(c, i) {
  const n = clips().length;
  let body = '';
  if (c.type === 'text') {
    const scrolls = c.motion.startsWith('scroll');
    body = group('Text', textField(c, INFO.maxText, c.second === 'line' ? 'Line 1' : 'Text'), secondTextFields(c), fontFields(c),
      c.second === 'line' ? '' : selectField('Outline', 'outline', OUTLINES, c.outline) + (c.outline === 'blink' ? framesField('Blink every', 'outline_blink', c.outline_blink) : ''))
      + group('Motion', selectField('Motion', 'motion', MOTIONS, c.motion),
        scrolls || c.motion === 'run' ? selectField('Enter from', 'from', {right: 'Right', left: 'Left'}, c.from) : '',
        scrolls ? numberField('Scroll by', 'step', c.step, 'pixels per frame') : '',
        MOVES.includes(c.motion) ? framesField('Move for', 'move', c.move) : '',
        c.motion !== 'scroll_through' ? framesField({still: 'Show for', glitch: 'Show for', run: 'Stay for', jump: 'First stand for', pixels: 'First stand for', wave: 'First stand for'}[c.motion] || 'Then hold for', 'hold', c.hold, ['still', 'glitch'].includes(c.motion) ? 1 : undefined) : '',
        motionFields(c),
        scrolls ? '<p class="hint">Long texts need many frames here. A <em>Scrolling text</em> clip has no frame limit.</p>' : '');
  } else if (c.type === 'ticker') {
    body = group('Text', textField(c, INFO.maxTickerText), fontFields(c), c.custom ? '<button class="ghost" data-act="resetTicker">Reset picture to text</button>' : '')
      + group('Motion', selectField('Direction', 'direction', {left: '← to the left', right: '→ to the right'}, c.direction),
        numberField('Speed', 'speed', c.speed, `${RANGES.speed[0]} (slow) to ${RANGES.speed[1]} (fast)`),
        '<p class="hint">The badge scrolls this by itself, so it needs no frames. It is always its own badge message and joins its neighbors with a cut.</p>');
  } else if (c.type === 'drawing') {
    body = `<p class="hint">Draw the ${c.frames.length === 1 ? 'frame' : `${c.frames.length} frames`} of this clip in the editor below the timeline.</p>`;
  } else if (c.type === 'life') {
    const scene = SCENE_FRAMES[c.start];
    body = group('Start', selectField('Start from', 'start', LIFE_STARTS, c.start),
      c.start === 'own' ? numberField('Density', 'density', c.density, 'share of lit pixels', 'step="0.05"')
        + field('Seed', `<input type="text" data-k="seed" value="${esc(c.seed)}" placeholder="random">`) + '<button data-act="randomize">Fill start picture randomly</button>' : '',
      scene ? `<p class="hint">Gliders that never collide. It repeats seamlessly after ${scene} generations.</p>` : '',
      numberField('Skip the first', 'skip', c.skip, 'generations'))
      + group('Course', framesField('Show for', 'generations', c.generations), numberField('Pace', 'every', c.every, 'generations per frame'),
        scene ? '' : selectField('Edges', 'wrap', {1: 'Wrap around (torus)', 0: 'Open (patterns fly away)'}, c.wrap ? '1' : '0'),
        checkField('stop_on_repeat', c.stop_on_repeat, 'Stop when it repeats'), checkField('backwards', c.backwards, 'Then play it backwards'));
  } else if (c.type === 'pong' || c.type === 'snake') {
    const pong = c.type === 'pong';
    body = group('Game', framesField('Play for', 'length', c.length),
      numberField('Pace', 'every', c.every, pong ? 'steps of the ball per frame' : 'steps of the snake per frame'),
      pong ? numberField('Paddles', 'paddle', c.paddle, 'pixels high') + checkField('net', c.net, 'Net in the middle')
        : numberField('Snake starts with', 'start_length', c.start_length, 'pixels'),
      field('Seed', `<input type="text" data-k="seed" value="${esc(c.seed)}">`, '<button class="ghost small" data-act="newGame" title="Play another game">🎲 New game</button>'))
      + group('Ending', selectField('At the end', 'ending', INFO.gameEndings[c.type], c.ending),
        pong && c.ending === 'fails' ? selectField('Who misses', 'loser', INFO.losers, c.loser) : '',
        `<p class="hint">${c.ending === 'fails'
          ? `${pong ? 'A paddle misses the ball' : 'The snake runs into a wall or itself'} shortly before the end, then ${pong ? 'it' : 'the snake'} blinks until the clip is over. A clip that is too short for this gets longer.`
          : pong ? 'The rally goes on forever and the clip loops without a jump. Its length is rounded to whole rounds of the ball (there and back).'
          : 'The game simply stops when the clip is over. A snake that gets stuck starts again.'}</p>`);
  } else if (c.type === 'generator') {
    const kinds = Object.fromEntries(Object.entries(INFO.generators).map(([k, [icon, name]]) => [k, `${icon} ${name}`]));
    const settings = Object.entries(INFO.generatorOptions[c.effect]).map(([k, [standard]]) => {
      const [label, names] = INFO.generatorOptionLabels[k];
      return selectField(label, k, names, c[k] ?? standard);
    });
    body = group('Effect', selectField('Effect', 'effect', kinds, c.effect), `<p class="hint">${INFO.generators[c.effect][2]}</p>`,
      framesField('Play for', 'length', c.length), ...settings,
      field('Seed', `<input type="text" data-k="seed" value="${esc(c.seed)}">`, '<button class="ghost small" data-act="newGame" title="Make it differently">🎲 Shuffle</button>'),
      '<p class="hint">It loops without a jump: the last frame leads smoothly into the first.</p>');
  } else {
    body = group('Pause', framesField('Pause for', 'frames', c.frames), selectField('Show', 'show', PAUSE_SHOWS, c.show),
      `<p class="hint">${c.show === 'next' ? 'The first picture of what follows: the pile, if the next clip rises from one (<em>Resurrection</em>). After the last clip, the show starts again.'
        : 'Freezes the last picture. After a <em>Collapse</em> into this pause, that is the pile.'}</p>`);
  }
  if (show().messages === 'manual' && i > 0 && !isTicker(c) && !isTicker(clips()[i - 1])) {
    body += `<label class="check new-msg"><input type="checkbox" data-k="new_message" ${c.new_message ? 'checked' : ''}> Start a new badge message here</label>`;
  }
  return `<div class="clip-actions">
      <button class="ghost small" data-act="left" title="Move earlier" aria-label="Move earlier" ${i === 0 ? 'disabled' : ''}>◀</button>
      <button class="ghost small" data-act="right" title="Move later" aria-label="Move later" ${i === n - 1 ? 'disabled' : ''}>▶</button>
      <button class="ghost small" data-act="duplicate" title="Duplicate this clip" aria-label="Duplicate">⧉</button>
      <button class="ghost small danger" data-act="delete" title="Delete this clip (Ctrl+Z undoes)" aria-label="Delete" ${n === 1 ? 'disabled' : ''}>✕</button>
    </div>${body}${lookFields(c)}`;
}

function transitionFields(t) {
  const unused = t.by === 'grains' ? ['bounces'] : []; // only letters bounce
  return Object.entries(INFO.transitionOptions[t.type] || {}).filter(([key]) => !unused.includes(key)).map(([key, [standard, choices]]) => {
    const [label, names] = (t.type.startsWith('rise_') && RISE_OPTIONS[key]) || TRANS_OPTIONS[key], chosen = String(t[key] ?? standard);
    return field(label, `<select data-tk="${key}">${choices.map(v => `<option value="${v}" ${v === chosen ? 'selected' : ''}>${names[v]}</option>`).join('')}</select>`);
  }).join('');
}
/** Change the type, and keep only the settings that the new type has, too. */
function setTransitionType(t, type) {
  const known = INFO.transitionOptions[type] || {};
  for (const key of Object.keys(TRANS_OPTIONS)) if (!known[key]?.[1].includes(t[key])) delete t[key];
  Object.assign(t, {type, frames: INFO.transitionFrames[type] || t.frames});
}
const flashFrames = t => (t.type === 'flash' && Number(t.flashes) ? 2 * t.flashes - 1 : 1); // needed at least

function inspectorForTransition(t, isLoop) {
  t ||= {type: 'cut'};
  const before = clips()[isLoop ? clips().length - 1 : state.sel.index - 1];
  const pileAppears = t.type.startsWith('rise_') && !showsNext(before);
  const seeded = /dissolve|juggle|glitch|sand|snow/.test(t.type) || t.type === 'wipe' && t.edge === 'soft'
    || t.type === 'rain' && (t.by === 'grains' || t.start === 'random');
  const types = TRANS_GROUPS.map(([title, kinds]) => `${title && `<h4>${title}</h4>`}<div class="type-grid">${kinds.map(k =>
    `<button class="${t.type === k ? 'active' : 'ghost'}" data-trans-type="${k}" title="${TRANS_INFO[k][2]}"><span>${TRANS_INFO[k][0]}</span>${TRANS_INFO[k][1]}</button>`).join('')}</div>`).join('');
  const settings = t.type === 'cut' ? '' : group(transName(t.type),
    `<p class="hint">${TRANS_INFO[t.type][2]}</p>`,
    pileAppears ? '<p class="info-box">The pile appears at once. To get there smoothly, put a <em>Pause</em> before this that shows how the next clip begins, with <em>Juggle</em> as its transition.</p>' : '',
    field('Length', `<input type="number" data-tk="frames" min="${flashFrames(t)}" max="${RANGES.transition_frames[1]}" value="${t.frames}">`, `frames ${duration(t.frames)}${t.type.endsWith('sand') ? ' at most' : ''}`),
    ['wipe', 'push'].includes(t.type) ? field('Direction', `<select data-tk="direction">${options({left: '← Left', right: '→ Right', up: '↑ Up', down: '↓ Down'}, t.direction)}</select>`) : '',
    transitionFields(t),
    seeded ? '<button class="ghost" data-act="reseed">🎲 Shuffle randomness</button>' : '');
  return `${isLoop ? '<p class="hint">From the last clip back to the first, so the show repeats smoothly.</p>' : ''}${types}${settings}`;
}

/** What the inspector shows. A field that disappears while it has the focus still reports its value afterwards;
 * that must not end up in the clip that is selected by then. */
let inspected = '';
const inspectedNow = () => `${state.sel.kind} ${clips()[state.sel.index]?.id}`;

function renderInspector() {
  if (postponed(renderInspector)) return;
  inspected = ''; // until the new fields are there
  const s = show();
  $('#showSpeed').value = s.speed;
  $('#speedLabel').textContent = `${s.speed} · ${fpsText()} frames/s${timing.fps[s.speed] ? ' (timed)' : ''}`;
  renderTiming();
  $('#showBrightness').value = s.brightness;
  $('#showBlink').checked = s.blink;
  $('#showMessages').value = s.messages;
  $('#messagesHint').textContent = s.messages === 'manual'
    ? `Tick “Start a new badge message here” on a clip. Each message holds at most ${INFO.maxAnimationFrames} frames. Without M1-8, the badge button switches between messages.`
    : 'Long shows are split into badge messages automatically. After the upload, press the badge button until it shows M1-8.';

  const body = $('#selBody');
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
  inspected = inspectedNow();
}

function currentTransition(create) {
  const s = show();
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
    const el = e.target;
    if (inspected !== inspectedNow()) return;
    if (el.dataset.k) {
      const c = selClip(), k = el.dataset.k;
      const look = c.type === 'hold' && (k === 'border' || k === 'invert'), like = look && el.value === 'like';
      if (look) c[`follow_${k}`] = like; // the look of the clip that the pause shows
      if (!like) c[k] = el.type === 'checkbox' ? el.checked
        : k === 'wrap' ? el.value === '1'
        : NUMERIC_KEYS.includes(k) ? num(el.value, Number(el.min), Number(el.max), c[k])
        : AUTO_KEYS.includes(k) ? (el.value === '' ? '' : num(el.value, ...RANGES[k], ''))
        : k === 'density' ? num(el.value, 0.05, 0.8, 0.25)
        : el.value;
      if (k === 'second' && c.second === 'alternate') c.hold = Math.max(c.hold, 2 * c.swap); // long enough to see both
      if (k.startsWith('border_') && $('#dashHint')) $('#dashHint').textContent = dashHint(c);
      if (k === 'start' && SCENE_FRAMES[c.start]) Object.assign(c, {generations: SCENE_FRAMES[c.start], every: 1}); // one loop
      if (isTicker(c) && ['text', 'font', 'gap', 'raise'].includes(k)) { c.custom = false; scheduleTextImage(c); }
      changed({inspector: !live});
    } else if (el.dataset.tk) {
      const t = currentTransition(true), k = el.dataset.tk;
      t[k] = k === 'frames' ? num(el.value, flashFrames(t), 60, t.frames) : el.value;
      if (k === 'flashes') t.frames = Math.max(t.frames, flashFrames(t));
      changed({inspector: !live});
    }
  };
  body.addEventListener('input', e => {
    if (!e.target.matches('input[type=text], input[type=number]')) return;
    apply(e, true);
    const time = $('.time', e.target.closest('.field') || body);
    if (time) time.textContent = secs(Number(e.target.value)); // the fields are only redrawn after typing
  });
  body.addEventListener('change', e => {
    const el = e.target, {k, tk} = el.dataset;
    if (!el.matches('input[type=text], input[type=number]')) return apply(e, false);
    if (inspected !== inspectedNow()) return;
    const custom = selClip()?.custom;
    apply(e, true);
    if (custom) return renderInspector(); // the text replaces the picture that was drawn by hand
    el.value = tk ? currentTransition()[tk] : selClip()[k];
    const time = $('.time', el.closest('.field'));
    if (time) time.textContent = secs(Number(el.value));
  });
  body.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.transType) {
      return edit(() => setTransitionType(currentTransition(true), b.dataset.transType));
    }
    if (b.dataset.preset) return edit(() => Object.assign(selClip(), BORDER_PRESETS[b.dataset.preset].settings));
    const i = state.sel.index, act = b.dataset.act;
    if (act === 'left') edit(() => moveClip(i, i - 1));
    else if (act === 'right') edit(() => moveClip(i, i + 1));
    else if (act === 'duplicate') {
      const src = clips()[i], copy = clipFromJSON(JSON.parse(JSON.stringify({...clipToJSON(src), id: uid()})));
      if (isTicker(src)) copy.image = clone(src.image);
      edit(() => { clips().splice(i + 1, 0, copy); state.sel.index = i + 1; });
    } else if (act === 'delete') deleteClip(i);
    else if (act === 'borderForAll' || act === 'invertForAll') edit(() => {
      const what = act === 'borderForAll' ? 'border' : 'invert'; // with its settings
      const look = Object.fromEntries(Object.entries(lookOf(selClip())).filter(([k]) => k.startsWith(what)));
      clips().forEach(c => Object.assign(c, look));
    });
    else if (act === 'reseed') edit(() => { currentTransition(true).seed = randSeed(); });
    else if (act === 'randomize') randomizeLife(selClip());
    else if (act === 'shuffle') edit(() => { selClip().seed = randSeed(); });
    else if (act === 'newGame') edit(() => { selClip().seed = String(randSeed()); });
    else if (act === 'resetTicker') { const c = selClip(); edit(() => { c.custom = false; }); scheduleTextImage(c); }
  });

  $('#showSpeed').addEventListener('pointerdown', () => pushUndo());
  $('#showSpeed').addEventListener('input', e => { show().speed = Number(e.target.value); pv.t0 = performance.now(); changed({compile: false}); });
  setupTiming();
  INFO.brightness.forEach(b => $('#showBrightness').add(new Option(`${b} %`, b)));
  $('#showBrightness').addEventListener('change', e => { pushUndo(); show().brightness = Number(e.target.value); changed({compile: false}); });
  $('#showBlink').addEventListener('change', e => edit(() => { show().blink = e.target.checked; }));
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
  const problem = clips().some(isTicker) ? 'This does not work with a scrolling text in the show.' : n < 2 ? 'The show needs at least two frames.' : '';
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
/** The frame that the preview shows, or showed last before a scrolling text. */
const hereNow = () => Math.min(state.playing ? pv.idx : state.pausedFrame ?? 0, Math.max(0, (plan?.frames.length || 0) - 1));
function setupKeys() {
  document.addEventListener('keydown', e => {
    if (e.target.closest('input, select, textarea') || !$('#uploadModal').hidden) return;
    if (e.key === ' ' && e.target.closest('summary')) return; // opens it
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey, drawing = selClip()?.type === 'drawing';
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
    else if (k === 'escape') setTool('pen');
    else if (k === 'i') OPS.invert();
    else if (e.key === 'Delete' && e.shiftKey && drawing) OPS.delFrame();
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
  if (n === 1) return showStatus('✓ Uploaded. The badge now plays your show.', 'ok', 6000);
  showStatus(`✓ Uploaded as ${n} badge messages. ` + (show().messages === 'manual' // stays, because there is something to do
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
  state.sel = {kind: 'clip', index: 0};
  state.drawFrame = 0;
  state.playing = true;
  pv.t0 = performance.now();
  applyAccent();
  refreshTickers();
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
