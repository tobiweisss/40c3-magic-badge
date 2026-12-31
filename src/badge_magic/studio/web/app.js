/* Badge Studio: show editor and uploader for 11x44 Badge Magic LED badges.
 * A show is one timeline of blocks, with look lanes (border, inversion, blink) below it. The server
 * compiles it into frames and splits it into badge messages (/api/render, badge_magic/show/compile.py). The show
 * model lives in model.js; everything about the badge, and all names and options, come from the server.
 * This file reacts to changes of the show and starts the page; the parts of the page are in the modules it imports. */
import * as api from './api.js';
import {INFO, newProject, projectFrom} from './model.js';
import {renderEditor, renderEditorPanel, setTool, setupEditor} from './editor.js';
import {$, $$, RANGES, STAMPS, STORAGE_KEY, UNREADABLE_KEY, applyInfo, edit, esc, pushUndo, redo, scheduleSave, selBlock, show, state, undo, updateHistory} from './state.js';
import {scheduleCompile, updateMemory} from './compile.js';
import {applyAccent, drawThumb, previewTick, pv, rebuildPlaylist, setupColor, togglePlay, toggleRehearse, updatePreviewInfo} from './preview.js';
import {renderTimeline, view} from './timeline.js';
import {setupTimeline} from './timeline-input.js';
import {setupContextMenus} from './context-menus.js';
import {fixSelection} from './edit.js';
import {renderInspector, setupInspector} from './inspector.js';
import {openReadyMade, setupExtras, setupReadyMade} from './files.js';
import {setupKeys} from './keys.js';
import {setupDevice, setupUpload, upload} from './upload.js';

/* ================================================================ device & upload */
export function showStatus(msg, kind = '', autoHideMs = 0) {
  const bar = $('#statusBar');
  bar.hidden = false;
  bar.className = `statusbar ${kind}`;
  $('#statusText').textContent = msg;
  clearTimeout(showStatus.t);
  if (autoHideMs) showStatus.t = setTimeout(() => { bar.hidden = true; }, autoHideMs);
}
/* ================================================================ orchestration */
/** Something in the show changed. */
export function changed({compile = true, inspector = true, timeline = true, delay = undefined} = {}) {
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
/** After the pixel editor changed a picture. Lighter than changed(), so drawing stays smooth; the editor redraws itself. */
export function pictureEdited() {
  scheduleCompile(); scheduleSave(); updateMemory(); updateHistory(); pv.lastKey = '';
}
export function renderAll() {
  fixSelection();
  rebuildPlaylist();
  renderTimeline(); renderEditorPanel(); renderInspector(); updateMemory(); updatePreviewInfo(); updateHistory();
  pv.lastKey = '';
}
export function afterProjectLoad() {
  state.sel = {kind: 'block', index: 0};
  state.drawFrame = 0;
  state.playing = true;
  pv.t0 = performance.now();
  applyAccent();
  scheduleCompile(0);
  renderAll();
  scheduleSave();
}

export async function boot() {
  applyInfo(await api.info());
  $$('[data-info]').forEach(el => { el.textContent = INFO[el.dataset.info]; });
  [$('#showSpeed').min, $('#showSpeed').max] = RANGES.speed;
  let saved = null, unreadable = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
    state.project = saved ? projectFrom(await api.openFile(JSON.parse(saved))) : newProject();
  } catch (err) {
    state.project = newProject();
    if (saved) { // kept, so that it is not overwritten by the new show
      try { localStorage.setItem(UNREADABLE_KEY, saved); } catch { /* quota */ }
      unreadable = err.message;
    }
  }
  if (!saved) $('#explainer').open = true;
  if (unreadable) showStatus(`Your saved show could not be opened (${unreadable}). It is kept in this browser as “${UNREADABLE_KEY}”.`, 'error');
  setupTimeline();
  setupEditor({
    state, selBlock, pushUndo, edit, undo, redo, showStatus, drawThumb, stamps: STAMPS,
    pictureChanged: pictureEdited,
  });
  setupInspector(); setupExtras(); setupReadyMade(); setupContextMenus(); setupColor(); setupDevice(); setupUpload(); setupKeys();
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
