/* Selecting, moving, copying, pasting, adding and deleting blocks and looks. */
import * as api from './api.js';
import {INFO, fromRows, blockName, newBlock, segmentBounds, removeBlock, removeBlocks, moveBlocks, copyBlocks, pasteBlocks} from './model.js';
import {OPS, renderEditorPanel} from './editor.js';
import {place} from './track.js';
import {$, LANES, blocks, edit, findSegment, looks, pending, selBlock, selIndices, selSegment, selectionOf, show, state} from './state.js';
import {seekSelection, updatePreviewInfo} from './preview.js';
import {blockSpan, renderTimeline, spans, view} from './timeline.js';
import {renderInspector} from './inspector.js';
import {up} from './upload.js';
import {showStatus} from './app.js';

/** After the selected block, or after the last block of the selected look. */
export function insertionIndex() {
  if (state.sel.kind === 'look') { const seg = selSegment(); return seg ? Math.max(0, segmentBounds(seg, blocks()).to) : blocks().length; }
  return (selIndices().at(-1) ?? blocks().length - 1) + 1;
}
/** Move blocks to boundary k, and select them. */
export function moveTo(indices, k) {
  const at = selIndices().indexOf(state.sel.index), now = moveBlocks(blocks(), indices, k);
  state.sel = selectionOf(now, now[Math.max(0, at)] ?? now[0]);
}
/** Whether the selected blocks can go one place further; dir is -1 or 1. Blocks with others between them move together first. */
export function canMove(dir) {
  const all = selIndices();
  return all.length > 0 && (dir < 0 ? all.at(-1) >= all.length : all[0] < blocks().length - all.length);
}
/** Move the selected blocks one place earlier or later. */
export function moveSelection(dir) {
  const all = selIndices();
  if (!canMove(dir)) return;
  edit(() => moveTo(all, dir < 0 ? Math.max(0, all[0] - 1) : Math.min(blocks().length, all.at(-1) + 2)));
  view.holdUntil = performance.now() + 3000; // rather show the block than follow the playhead
  pending.promise.then(() => $('#track .block.selected')?.scrollIntoView({block: 'nearest', inline: 'nearest'}));
}
/** A click on a block selects it; with Ctrl it is added or removed, with Shift all up to it are selected. */
export function clickBlock(i, e = {}) {
  const now = selIndices();
  if (e.shiftKey && now.length) {
    const from = state.sel.index, all = Array.from({length: Math.abs(i - from) + 1}, (_, k) => Math.min(i, from) + k);
    return select(selectionOf(all, from), true);
  }
  if (!(e.ctrlKey || e.metaKey) || !now.length) return select({kind: 'block', index: i});
  const rest = now.includes(i) ? now.filter(k => k !== i) : [...now, i].sort((a, b) => a - b);
  if (rest.length) select(selectionOf(rest, now.includes(i) ? rest[0] : i), true);
}
export function duplicateSelection() {
  const indices = selIndices();
  if (indices.length) insertCopies(copyBlocks(show(), indices), indices.at(-1) + 1);
}
export function copySelection() {
  const indices = selIndices();
  if (!blocks().length) return;
  if (!indices.length) return showStatus('Looks are copied together with the blocks they lie on. Select the blocks.', '', 4000);
  state.clipboard = copyBlocks(show(), indices);
  showStatus(`${indices.length === 1 ? 'Block' : `${indices.length} blocks`} copied. Ctrl+V inserts ${indices.length === 1 ? 'it' : 'them'} after the selection.`, 'ok', 2500);
}
/** Paste what was copied last: a picture into the pixel editor, or blocks after the selection (or at boundary k). */
export function paste(k = null) {
  if (state.clipboard?.picture) return OPS.paste();
  if (state.clipboard) insertCopies(state.clipboard, k ?? insertionIndex());
}
export function insertCopies(copies, k) {
  if (blocks().length + copies.blocks.length > INFO.maxBlocks) return showStatus(`A show can have at most ${INFO.maxBlocks} blocks.`, 'error', 4000);
  edit(() => { const now = pasteBlocks(show(), copies, k); state.sel = selectionOf(now); state.picker = null; state.drawFrame = 0; });
  return true;
}

/** Add an entry of the picker. */
export function addBlock({type, settings}, at = null) {
  if (blocks().length >= INFO.maxBlocks) return showStatus(`A show can have at most ${INFO.maxBlocks} blocks.`, 'error', 4000);
  const where = at ?? insertionIndex(), b = newBlock(type, settings);
  if (type === 'grains' && blocks().length) { // after a pile, or a block that waits for the next picture, the next one rises
    const k = (where - 1 + blocks().length) % blocks().length, before = blocks()[k];
    if (blockSpan(k)?.needs.includes('next') || (before.type === 'grains' && before.way === 'falls')) b.way = 'rises';
  }
  edit(() => {
    if (type === 'drawing') {
      const seg = blockSpan(where - 1);
      if (seg?.last) b.frames = [fromRows(seg.last)]; // continue from the previous picture
    }
    blocks().splice(where, 0, b);
    state.sel = {kind: 'block', index: where};
    state.picker = null;
    state.drawFrame = 0;
  });
}
/** A random start picture from the server: always the same for a seed, or without one a lively one with a new seed. */
export async function randomizeLife(b, seed = '') {
  try {
    const data = await api.randomPicture(b.density, seed);
    const block = blocks().find(x => x.id === b.id); // the block object may have been replaced meanwhile
    if (block) edit(() => { block.grid = fromRows(data.rows); block.seed = data.seed; });
  } catch (err) { showStatus(`Could not make a random picture: ${err.message}`, 'error', 4000); }
}
/** Delete what is selected: blocks or a look. */
export function deleteSelection() {
  const indices = selIndices();
  if (state.sel.kind === 'look') deleteSegment(state.sel.id);
  else if (indices.length === 1) deleteBlock(indices[0]);
  else if (indices.length) {
    edit(() => { removeBlocks(show(), indices, spans()); state.sel = {kind: 'block', index: Math.max(0, Math.min(indices[0], blocks().length - 1))}; state.picker = null; });
    deletedNote(`${indices.length} blocks`, 'them');
  }
}
export const deletedNote = (what, them = 'it') => showStatus(`${what} deleted. Ctrl+Z brings ${them} back.`, '', 3000);
export function deleteBlock(i) {
  const kept = blocks()[state.sel.index]?.id, name = `Block ${i + 1} (${blockName(blocks()[i])})`;
  edit(() => {
    removeBlock(show(), i, spans());
    const still = blocks().findIndex(b => b.id === kept);
    if (state.sel.kind === 'block') state.sel.index = still >= 0 ? still : Math.max(0, Math.min(i, blocks().length - 1));
    state.picker = null;
  });
  deletedNote(name);
}
export function deleteSegment(id) {
  const [lane] = Object.entries(looks()).find(([, segments]) => segments.some(seg => seg.id === id)), under = segmentBounds(findSegment(id), blocks()).from;
  edit(() => {
    looks()[lane] = looks()[lane].filter(seg => seg.id !== id);
    if (state.sel.id === id) state.sel = {kind: 'block', index: Math.max(0, under)}; // the block where it began
  });
  deletedNote(`${LANES[lane]} look`);
}
export function fixSelection() {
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
export function select(sel, keepPreview = false) {
  state.sel = sel;
  state.picker = null;
  if (!keepPreview) state.drawFrame = 0;
  fixSelection();
  if (!keepPreview) seekSelection();
  renderTimeline(); renderEditorPanel(); renderInspector(); updatePreviewInfo();
}
