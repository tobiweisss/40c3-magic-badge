/* The pixel editor: draws the picture of the selected block, a frame of a drawing or the start picture of
 * Game of Life, with pen, eraser, line, rectangle, fill and stamps. It changes the picture in place and
 * tells the page through app.pictureChanged(); undo steps, selection and the rest of the page stay in the other modules. */
import * as api from './api.js';
import {H, W, blank, centerInto, clone, flipH, flipV, floodFill, fromRows, gw, linePoints, patternFromRows, rectPoints} from './model.js';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

// From the page, set by setupEditor.
let state, selBlock, pushUndo, edit, undo, redo, showStatus, drawThumb, STAMPS, onChange;

/** The picture the pixel editor works on, or null. */
export function editorTarget() {
  const c = selBlock();
  if (c?.type === 'drawing') return {get: () => c.frames[state.drawFrame], set: g => { c.frames[state.drawFrame] = g; }};
  if (c?.type === 'life' && c.start === 'own') return {get: () => c.grid, set: g => { c.grid = g; }};
  return null;
}
export const curGrid = () => editorTarget()?.get();
function setCurGrid(g) { editorTarget()?.set(g); }

const ed = {cs: 16, drawing: false, value: 1, start: null, hover: null, lastCell: null, shift: false};

export function renderEditorPanel() {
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

export function renderEditor() {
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
export function selectDrawFrame(i) {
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
function setCells(pts, v) { const g = curGrid(); for (const [x, y] of pts) if (inGrid([x, y])) g[y][x] = v; }
function pictureChanged() {
  renderEditor();
  if (selBlock()?.type === 'drawing') {
    const el = $(`.frame-thumb[data-i="${state.drawFrame}"] canvas`);
    if (el) drawThumb(el, curGrid());
  }
  onChange();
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

export function setTool(t) {
  if (t === 'stamp' && !state.stamp) return;
  state.tool = t;
  if (t !== 'stamp') $('#stampSelect').value = '';
  $$('[data-tool]').forEach(b => b.classList.toggle('active', b.dataset.tool === t));
  renderEditor();
}
function setStamp(grid, label) { state.stamp = grid; state.stampLabel = label; setTool('stamp'); }

export function pictureOp(fn) {
  if (!editorTarget()) return;
  pushUndo(); setCurGrid(fn(curGrid())); pictureChanged();
}
function framesOp(fn) {
  const c = selBlock();
  if (c?.type !== 'drawing') return;
  edit(() => fn(c));
}
export const OPS = {
  shiftLeft: () => pictureOp(g => g.map(r => r.slice(1).concat(r[0]))),
  shiftRight: () => pictureOp(g => g.map(r => [r[r.length - 1]].concat(r.slice(0, -1)))),
  shiftUp: () => pictureOp(g => g.slice(1).concat([g[0]]).map(r => r.slice())),
  shiftDown: () => pictureOp(g => [g[H - 1]].concat(g.slice(0, -1)).map(r => r.slice())),
  flipH: () => pictureOp(flipH),
  flipV: () => pictureOp(flipV),
  invert: () => pictureOp(g => g.map(r => r.map(v => 1 - v))),
  clear: () => pictureOp(g => blank(gw(g), H)),
  undo: () => undo(), redo: () => redo(),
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

/** Start the editor. `app`: the page's state, the selected block, its undo steps and refreshes (see boot() in app.js). */
export function setupEditor(app) {
  ({state, selBlock, pushUndo, edit, undo, redo, showStatus, drawThumb, stamps: STAMPS, pictureChanged: onChange} = app);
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
      api.textImage(t)
        .then(d => setStamp(fromRows(d.rows), `“${t}”`))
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
