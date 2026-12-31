/* The right-click menus of blocks, looks and lanes. */
import {uid, endAtFrame, freeFrames, canSplit, splitBlock} from './model.js';
import {openMenu} from './menu.js';
import {frameUnder} from './track.js';
import {$, blocks, edit, looks, selIndices, selSegment, show, state} from './state.js';
import {plan} from './compile.js';
import {toggleRehearse} from './preview.js';
import {addLook, addLookOver, blockSpan, drag, lookFrames, otherLooks, overlaps, spans, view} from './timeline.js';
import {openPicker} from './picker.js';
import {canMove, copySelection, deleteSelection, duplicateSelection, moveSelection, paste, select} from './edit.js';
import {hereNow} from './keys.js';

/* ---------- right-click menus */
/** What one can do with the selected blocks. `frame` is the one under the pointer. */
export function blockMenu(frame) {
  const indices = selIndices(), i = state.sel.index, seg = blockSpan(i), many = indices.length > 1, n = frame - seg?.start;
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
export function lookMenu(frame) {
  const seg = selSegment(), {lane} = state.sel, r = lookFrames(seg), where = spans();
  const put = (a, b) => edit(() => Object.assign(seg, {from: endAtFrame(blocks(), where, a, 'from'), to: endAtFrame(blocks(), where, b, 'to')}));
  const total = plan.frames.length, [lo, hi] = freeFrames(r.start, otherLooks(lane, seg), total) || [0, total], end = r.start + r.length;
  const under = where.filter(s => overlaps(s, r)), first = Math.max(lo, under[0]?.start ?? 0), last = Math.min(hi, under.length ? under.at(-1).start + under.at(-1).length : total);
  return [
    {label: 'Cover whole blocks', disabled: first === r.start && last === end, run: () => put(first, last)},
    {label: 'Cover the whole show', disabled: lo > 0 || hi < total || r.length === total, hint: lo > 0 || hi < total ? 'There are other looks in this lane' : '', run: () => edit(() => Object.assign(seg, {from: null, to: null}))},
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
export function laneMenu(lane, frame) {
  const what = {border: 'a border', invert: 'an inversion', blink: 'blinking'}[lane], i = spans().findIndex(s => frame >= s.start && frame < s.start + s.length);
  return [
    {label: `Add ${what} over this block`, run: () => addLookOver(lane, [i], frame)},
    {label: `Add ${what} over the whole show`, disabled: looks()[lane].length > 0, hint: looks()[lane].length ? 'There are other looks in this lane' : '', run: () => addLook(lane)},
  ];
}
export function setupContextMenus() {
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
export function openSelectionMenu() {
  const el = $('#track .look.selected, #track .block.selected');
  if (!el || !spans()) return;
  el.scrollIntoView({block: 'nearest', inline: 'nearest'});
  const box = el.getBoundingClientRect();
  openMenu(Math.max(box.left, $('#trackScroll').getBoundingClientRect().left) + 20, box.top + 24, state.sel.kind === 'look' ? lookMenu(hereNow()) : blockMenu(hereNow()));
}
