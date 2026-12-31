/* The page's state: the show, the selection and the clipboard, the names and options from the server,
 * and saving and undo. */
import {init, showToJSON as showJSON, serialize as serializeProject, History, fpsAt} from './model.js';
import {problems} from './compile.js';
import {attached, spans} from './timeline.js';
import {fixSelection} from './edit.js';
import {field} from './inspector.js';
import {timing} from './timing.js';
import {connection} from './upload.js';
import {changed} from './app.js';

export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];

export const STORAGE_KEY = 'badge-studio-show';
export const UNREADABLE_KEY = 'badge-studio-show-unreadable'; // a saved show that could not be opened
export const ADDRESS_KEY = 'badge-studio-address'; // the Bluetooth badge that was used last
export const CONNECTION_KEY = 'badge-studio-connection'; // auto | usb | ble
export const FPS_KEY = 'badge-studio-fps'; // frames per second that the user timed on the badge, by speed
export const ZOOM_KEY = 'badge-studio-zoom'; // of the timeline: width of a frame, or "fit"
export const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

// Names and options of the editor, from the server (catalogue.py).
export let BLOCK_INFO, PICKS, TRANS_OPTIONS, RISE_OPTIONS, MOTIONS, MOVES, FONTS, OUTLINES, LANES;
export let TEXT_OPTIONS, BORDERS, BORDER_PRESETS, BORDER_DIRECTIONS, BORDER_SIDES, INVERSIONS, SECOND_TEXTS, LIFE_STARTS, PAUSE_SHOWS, SCENE_FRAMES, STAMPS, RANGES;
export function applyInfo(info) {
  init(info);
  ({blockInfo: BLOCK_INFO, transitionOptionLabels: TRANS_OPTIONS,
    riseOptionLabels: RISE_OPTIONS, motions: MOTIONS, textOptionLabels: TEXT_OPTIONS, moves: MOVES, fonts: FONTS, outlines: OUTLINES, borders: BORDERS,
    borderPresets: BORDER_PRESETS, borderDirections: BORDER_DIRECTIONS, borderSides: BORDER_SIDES, secondTexts: SECOND_TEXTS, lanes: LANES,
    inversions: INVERSIONS, lifeStarts: LIFE_STARTS, pauseShows: PAUSE_SHOWS, sceneFrames: SCENE_FRAMES, stamps: STAMPS,
    ranges: RANGES} = info);
  PICKS = info.picker.flatMap(([, entries]) => entries);
}

/* ================================================================ model */
export const state = {
  project: null,                // {ledColor, show}, see model.js
  sel: {kind: 'block', index: 0}, // or {kind: 'look', lane, id}; also: the ids of all selected blocks, if there are several
  picker: null,                 // {at, pick}: the block picker inserts a block at that place; pick: the entry pointed at
  drawFrame: 0,
  tool: 'pen', stamp: null, stampLabel: '',
  lookByFrames: null,           // the id of a look for which the user chose to set single frames
  onion: true, playing: true, pausedFrame: null, rehearse: false, // rehearse: play only the selected part
  clipboard: null,              // {picture} or {blocks, looks}
  inEditor: false,              // whether the user was last busy in the pixel editor
  history: new History(), uploading: false,
};
export const emptyPlan = () => ({frames: [], spans: [], parts: [], bytes: 64, problems: [], error: null});
export const pending = {timer: null, seq: 0, promise: Promise.resolve(), waiting: []};

export const show = () => state.project.show;
export const blocks = () => show().timeline.blocks;
export const looks = () => show().timeline.looks;
export const selBlock = () => (state.sel.kind === 'block' ? blocks()[state.sel.index] : null);
/** The selected blocks, in order. */
export function selIndices() {
  if (state.sel.kind !== 'block') return [];
  const ids = state.sel.also;
  return ids ? blocks().flatMap((b, i) => (ids.includes(b.id) ? [i] : [])) : selBlock() ? [state.sel.index] : [];
}
/** The selection of these blocks; `index` is the one whose settings are shown. */
export const selectionOf = (indices, index = indices[0]) => ({kind: 'block', index, ...(indices.length > 1 && {also: indices.map(i => blocks()[i].id)})});
export const findSegment = id => Object.values(looks()).flat().find(seg => seg.id === id) || null;
export const selSegment = () => (state.sel.kind === 'look' ? findSegment(state.sel.id) : null);
/** Frames per second at the show's speed: timed on the user's badge, or else the published (rough) value. */
export const fps = (speed = show().speed) => fpsAt(speed, timing.fps);
export const fpsText = (value = fps()) => String(Math.round(value * 10) / 10);

/* ---------- saving (model.js) */
export const showToJSON = (s = show()) => showJSON(s);
export const serialize = (p = state.project) => serializeProject(p);
export let saveTimer = null;
export function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try { localStorage.setItem(STORAGE_KEY, serialize()); } catch { /* quota */ }
  }, 300);
}

/* ---------- undo / redo. Snapshots keep the ids, so look segments stay attached to their blocks. */
export function snapshot() { return JSON.stringify({show: show(), sel: state.sel, drawFrame: state.drawFrame}); }
export function restore(snap) {
  const d = JSON.parse(snap);
  state.project.show = d.show;
  state.sel = d.sel;
  state.drawFrame = d.drawFrame;
  fixSelection();
}
export function pushUndo() { state.history.push(snapshot()); }
/** Whether a snapshot has the show as it is now: then only a field or another block was selected. */
export function sameShow() {
  const now = `{"show":${JSON.stringify(show())},"sel":`;
  return snap => snap.startsWith(now);
}
export function undo() {
  const snap = state.history.back(snapshot(), sameShow());
  if (snap === null) return;
  restore(snap);
  changed();
}
export function redo() { const snap = state.history.forward(snapshot()); if (snap === null) return; restore(snap); changed(); }
export function updateHistory() {
  $('#undoBtn').disabled = !state.history.canBack(sameShow());
  $('#redoBtn').disabled = !state.history.redo.length;
}
export function edit(fn) { pushUndo(); fn(); changed(); }
