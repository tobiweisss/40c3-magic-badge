/* Asking the server for the frames of the show, and showing how much of the badge's memory it uses. */
import * as api from './api.js';
import {INFO, H, fromRows, conflicts, conflictFixes, applyFix, shortened} from './model.js';
import {$, blocks, edit, emptyPlan, pending, pushUndo, show, showToJSON, state} from './state.js';
import {pv, rebuildPlaylist, updatePreviewInfo} from './preview.js';
import {blockSpan, renderTimeline, spans} from './timeline.js';
import {renderInspector, updateLength} from './inspector.js';
import {CONNECTION_NAMES, connection} from './upload.js';
import {changed, showStatus} from './app.js';

/* ================================================================ compile (server) */
export let plan = null; // last /api/render result
export function scheduleCompile(delay = 120) {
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
        const data = await api.render(showToJSON());
        if (seq !== pending.seq) return;
        plan = {...data, frames: data.frames.map(fromRows), lengths: null, error: null};
      } catch (err) {
        if (seq !== pending.seq) return;
        plan = !(err instanceof api.ServerError) ? {...emptyPlan(), error: `Server not reachable: ${err.message}`}
          : {...(plan || emptyPlan()), lengths: err.data.lengths, error: typeof err.data.detail === 'string' ? err.data.detail : 'The show could not be computed.'};
      }
      finish();
    }, delay);
    const finish = () => {
      rebuildPlaylist();
      renderTimeline(); updateLength(); updateMemory(); updatePreviewInfo();
      const issue = blockSpan(state.sel.index)?.issue;
      if (state.sel.kind === 'block' && (issue || $('#selBody [data-issue]'))) renderInspector(); // show the problem, or that it is gone
      pv.lastKey = '';
      pending.waiting.splice(0).forEach(done => done());
    };
  });
  return pending.promise;
}

/* ================================================================ memory & budget */
export function problems() {
  if (!plan) return ['The show is still being computed.'];
  return plan.error ? [plan.error] : plan.problems;
}
/** Frames of each block, even if the show is too long to be computed; null if unknown. */
export const blockLengths = () => (plan?.lengths?.length === blocks().length ? plan.lengths : spans()?.map(s => s.length) || null);
const sum = list => list.reduce((a, b) => a + b, 0);
/** By how many frames the show is too long for the badge. */
function excess() {
  const lengths = blockLengths();
  if (!lengths) return 0;
  const bytes = plan.lengths ? 0 : plan.bytes - INFO.maxBytes;
  return Math.max(0, sum(lengths) - INFO.maxShowFrames, Math.ceil(bytes / (H * INFO.frameWidth / 8)));
}
/** Ways to repair the first problem of the show: [{label, hint, run}]. */
export function fixes() {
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
export const circleFixes = i => conflictFixes(blocks(), i).map(fix => ({label: fix.label, short: 'Fix it', hint: fix.label, run: () => {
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
export function renderFixes() {
  const list = fixes();
  $('#fixBtn').hidden = !list.length;
  $('#moreFixesBtn').hidden = list.length < 2;
  if (!list.length) return;
  $('#fixBtn').textContent = list[0].short || list[0].label;
  $('#fixBtn').title = list[0].hint || 'Repairs this problem (Ctrl+Z brings it back)';
}
export function updateMemory() {
  const used = plan?.bytes || 64, probs = problems();
  $('#memFill').style.width = `${Math.min(100, (used / INFO.maxBytes) * 100)}%`;
  $('#memText').textContent = `${used} / ${INFO.maxBytes} B`;
  $('.memory').classList.toggle('over', used > INFO.maxBytes);
  $('#uploadBtn').disabled = state.uploading || probs.length > 0;
  $('#uploadBtn').title = probs.length ? probs.join('\n') : `Upload the show to the badge (${CONNECTION_NAMES[connection()]})`;
}
