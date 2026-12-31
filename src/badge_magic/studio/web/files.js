/* The File menu: importing and exporting shows and pictures, and the ready-made shows. */
import * as api from './api.js';
import {W, H, blank, fromRows, centerInto, newProject, projectFrom, copyBlocks, showFromJSON} from './model.js';
import {editorTarget, pictureOp} from './editor.js';
import {closeMenu, openMenu} from './menu.js';
import {play as playThumb} from './thumbs.js';
import {$, $$, blocks, esc, pushUndo, redo, serialize, show, state, undo} from './state.js';
import {fixes} from './compile.js';
import {drawThumb} from './preview.js';
import {insertCopies} from './edit.js';
import {upload} from './upload.js';
import {afterProjectLoad, showStatus} from './app.js';

/* ================================================================ extras */
export let importedImage = null;
export function setupExtras() {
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
      const p = projectFrom(await api.openFile(JSON.parse(await file.text())));
      pushUndo();
      state.project = p;
      afterProjectLoad();
      showStatus('Show imported. Ctrl+Z goes back.', 'ok', 3000);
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
      {label: 'Import a show…', run: () => $('#importFile').click()},
      {label: 'Export the show', hint: 'Shows are also saved automatically in this browser', run: () => {
        download(serialize(), 'badge-show.json');
        showStatus('Saved. Import it here, or upload it with: uv run badge show badge-show.json', 'ok', 8000);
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
export let readyMade = [];
export async function openReadyMade() {
  const dialog = $('#readyMade'), list = $('#readyMadeList');
  list.textContent = 'Loading…';
  dialog.showModal();
  try { readyMade = await api.readyMade(); } catch (err) { list.textContent = `They could not be loaded: ${err.message}`; return; }
  list.innerHTML = readyMade.map((r, i) => `<article class="ready" data-thumb><canvas width="132" height="33"></canvas><h3>${esc(r.name)}</h3><p>${esc(r.description)}</p>
    <div class="row"><button class="primary small" data-open="${i}">Open</button><button class="ghost small" data-append="${i}" title="Add its blocks at the end of your show">Add to my show</button></div></article>`).join('');
  $$('canvas', list).forEach((canvas, i) => playThumb(canvas, readyMade[i].frames.map(fromRows), (c, g) => drawThumb(c, g, 4)));
}
export function setupReadyMade() {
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
