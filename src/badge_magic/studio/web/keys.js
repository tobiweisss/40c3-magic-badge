/* Keyboard shortcuts. */
import {rotateCW, stepFrame, stepSpan} from './model.js';
import {OPS, curGrid, renderEditor, selectDrawFrame, setTool} from './editor.js';
import {$, blocks, redo, selBlock, selectionOf, state, undo} from './state.js';
import {plan} from './compile.js';
import {pv, togglePlay, toggleRehearse} from './preview.js';
import {drag, goToFrame} from './timeline.js';
import {openSelectionMenu} from './context-menus.js';
import {closePicker, openPicker} from './picker.js';
import {copySelection, deleteSelection, duplicateSelection, moveSelection, paste, select} from './edit.js';
import {readyMade} from './files.js';

/* ================================================================ keys */
/** The frame that the preview shows. */
export const hereNow = () => Math.min(state.playing ? pv.idx : state.pausedFrame ?? 0, Math.max(0, (plan?.frames.length || 0) - 1));
/** Whether a key belongs to the control that has the focus instead of being a shortcut. */
export function belongsTo(el, e) {
  const control = el.closest('input, select, textarea');
  if (!control || control.type === 'checkbox') return false;
  if (control.matches('select, [type=radio], [type=range]')) return !(e.key === 'Delete' || e.ctrlKey || e.metaKey);
  return true;
}
export const modalOpen = () => !$('#uploadModal').hidden || $('#readyMade').open;
export function setupKeys() {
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
    else if (ctrl && !e.shiftKey && (k === 'arrowleft' || k === 'arrowright')) goToFrame(stepSpan(plan?.spans || [], hereNow(), k === 'arrowright' ? 1 : -1));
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
