/* The block picker and the live previews of its blocks. */
import * as api from './api.js';
import {toRows, fromRows} from './model.js';
import {play as playThumb} from './thumbs.js';
import {$, $$, blocks, state} from './state.js';
import {plan} from './compile.js';
import {drawThumb} from './preview.js';
import {renderTimeline, spans, view} from './timeline.js';
import {insertionIndex} from './edit.js';
import {renderInspector} from './inspector.js';

/* ---------- live previews in the block picker */
export const previews = {key: '', frames: null};
/** Show every entry between the pictures that the new block would lie between. */
export async function loadPreviews() {
  const n = blocks().length, where = spans(), {at} = state.picker;
  const before = where?.[(at - 1 + n) % n], after = where?.[at % n];
  const between = where ? {before: toRows(plan.frames[before.start + before.length - 1]), after: toRows(plan.frames[after.start])} : {};
  const key = JSON.stringify(between);
  if (key !== previews.key) {
    try {
      Object.assign(previews, {key, frames: (await api.previews(between)).map(frames => frames.map(fromRows))});
    } catch { return; } // the names are enough
  }
  $$('#selBody [data-add]').forEach(card => playThumb($('canvas', card), previews.frames[card.dataset.add], (canvas, g) => drawThumb(canvas, g, 3)));
}

/** Open the block picker in the right panel, to insert a block at index `at` (null: after the selected block). */
export function openPicker(at) {
  state.picker = {at: at ?? insertionIndex(), pick: null};
  view.showGhost = true;
  renderTimeline(); renderInspector();
}
export function closePicker() {
  state.picker = null;
  renderTimeline(); renderInspector();
}
