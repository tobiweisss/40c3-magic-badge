/* The settings of the selected look, and where it is shown. */
import {blockName, coveredBlocks, edgeOf, endAtFrame, endMoved, freeFrames} from './model.js';
import {$, BORDERS, BORDER_DIRECTIONS, BORDER_PRESETS, BORDER_SIDES, INVERSIONS, blocks, edit, esc, looks, selSegment, show, state} from './state.js';
import {plan} from './compile.js';
import {attached, blockLabel, blockSpan, drag, invisible, lookFrames, otherLooks, overlaps, sidesOf, spans} from './timeline.js';
import {select} from './edit.js';
import {field, framesField, group, num, numberField, options, renderInspector, secs, selectField} from './inspector.js';
import {up} from './upload.js';
import {changed} from './app.js';

/** Where a block gets its pictures from, in words. */
export function bindingText(b, i) {
  const seg = blockSpan(i), needs = seg?.needs || [], n = blocks().length;
  if (!needs.length) return '';
  const name = k => `block ${k + 1} (${blockName(blocks()[k])})`;
  const parts = needs.map(side => (side === 'previous' ? `the end of ${name((i - 1 + n) % n)}` : `the start of ${name((i + 1) % n)}`));
  return `<p class="hint">Takes ${parts.join(' and ')}.</p>`;
}

export const lookOptions = lane => ({border: BORDERS, invert: INVERSIONS, blink: {blink: 'Dark every few frames'}}[lane]);
/** Something that repeats faster than twice per dash seems to flicker or to move backwards. */
export const dashHint = c => (c.border_speed * 2 >= Number(c.border_dash) + Number(c.border_gap) ? 'At this speed, dashes this short seem to flicker or to move backwards. Make them longer or slower.'
  : 'The dashes are fitted to the display, so their lengths are approximate.');
export function sidesField(seg) {
  const chosen = sidesOf(seg), button = ([side, name]) => `<button class="small ${chosen.includes(side) ? 'active' : ''}" data-border-side="${side}" aria-pressed="${chosen.includes(side)}">${name}</button>`;
  return `<div class="field"><span class="name">Sides</span><span class="control sides" role="group" aria-label="Sides of the border">${Object.entries(BORDER_SIDES).map(button).join('')}</span></div>${
    chosen.length ? '' : `<div class="info-box warn"><p>${invisible('border', seg)}</p><button class="ghost small" data-act="allSides">Show all sides</button></div>`}`;
}
export function lookSettings(lane, seg) {
  if (lane === 'blink') return framesField('Blink every', 'blink_every', seg.blink_every);
  if (lane === 'invert') return seg.style === 'blink' ? framesField('Blink every', 'invert_blink', seg.invert_blink)
    : seg.style === 'wipe' ? framesField('Sweep every', 'invert_sweep', seg.invert_sweep) : '';
  if (seg.style !== 'dashes') return sidesField(seg) + (seg.style === 'blink' ? framesField('Blink every', 'border_blink', seg.border_blink) : '');
  return `<div class="field"><span class="name">Presets</span><span class="control">${Object.entries(BORDER_PRESETS).map(([k, p]) => `<button class="ghost small" data-preset="${k}">${p.name}</button>`).join('')}</span></div>${
    numberField('Dash', 'border_dash', seg.border_dash, 'pixels')}${numberField('Gap', 'border_gap', seg.border_gap, 'pixels')}${
    sidesField(seg)}${selectField('Direction', 'border_direction', BORDER_DIRECTIONS, seg.border_direction)}${
    numberField('Speed', 'border_speed', seg.border_speed, 'pixels per frame', 'step="0.25"')}<p class="hint" id="dashHint">${dashHint(seg)}</p>`;
}
/* ---------- where a look is shown: on the whole show, on whole blocks, or on any frames */
export const frameCount = n => `${n} frame${n === 1 ? '' : 's'}`;
/** The frames that a look may cover: up to the other looks in its lane, as [first, end). */
export function roomFor(lane, seg) {
  const total = plan.frames.length, r = lookFrames(seg);
  return freeFrames(Math.min(r.start, total - 1), otherLooks(lane, seg), total) || [r.start, r.start + r.length];
}
/** The blocks that a look can cover as a whole, as numbers. */
export function blocksFor(lane, seg) {
  const [lo, hi] = roomFor(lane, seg);
  return spans().flatMap((s, i) => (s.length && s.start >= lo && s.start + s.length <= hi ? [i] : []));
}
/** How the panel shows a look: "show", "blocks" or "frames". */
export function lookMode(seg) {
  if (state.lookByFrames === seg.id) return 'frames';
  if (!seg.from && !seg.to) return 'show';
  const whole = (end, side) => !end || (!end.offset && edgeOf(end, side) === (side === 'from' ? 'start' : 'end'));
  return whole(seg.from, 'from') && whole(seg.to, 'to') && coveredBlocks(seg, blocks()) ? 'blocks' : 'frames';
}
/** Which frames a look covers and what it stays attached to, in words. */
export function whereText(seg) {
  const r = lookFrames(seg);
  if (!r) return '';
  if (!r.length) return 'Nothing is left of it, since its blocks have changed. Choose anew where it is shown.';
  const many = `${frameCount(r.length)}, ${secs(r.length)}`, mode = lookMode(seg);
  if (mode === 'show') return `Always there (${many}), also on blocks that you add later.`;
  if (mode === 'blocks') return `That is frame ${r.start + 1} to ${r.start + r.length} (${many}). It stays on these blocks when you move them or change their length.`;
  return `That is ${many}. When blocks move or change their length, each end keeps its distance to the block edge it moves with. A pin in the timeline shows it; drag it to choose another one.`;
}
/** Which block edge an end of a look moves with: the nearest one, or one that the user has chosen. */
export function edgeField(seg, side) {
  const end = seg[side], chosen = end?.keep ? `${end.id} ${edgeOf(end, side)}` : '';
  const nearest = !end ? `${side === 'from' ? 'start' : 'end'} of show` : end.keep ? '' : `${edgeOf(end, side)} of ${blocks().findIndex(b => b.id === end.id) + 1}`;
  const names = {'': nearest ? `Nearest: ${nearest}` : 'Nearest block edge'};
  blocks().forEach((b, i) => { for (const edge of ['start', 'end']) names[`${b.id} ${edge}`] = `${edge === 'start' ? 'Start' : 'End'} of ${i + 1}: ${esc(blockLabel(b))}`; });
  return field('Moves with', `<select data-look-edge="${side}">${options(names, chosen)}</select>`);
}
export function whereFields(lane, seg) {
  if (!lookFrames(seg)) return '';
  const mode = lookMode(seg), r = lookFrames(seg), total = plan.frames.length, [lo, hi] = roomFor(lane, seg), fits = blocksFor(lane, seg);
  const button = (key, name, why) => `<button class="small ${mode === key ? 'active' : ''}" data-look-on="${key}" aria-pressed="${mode === key}" ${why && mode !== key ? `disabled title="${why}"` : ''}>${name}</button>`;
  const others = 'Another look in this lane is in the way';
  const modes = `<div class="modes" role="group" aria-label="Where it is shown">${button('show', 'Whole show', lo > 0 || hi < total ? others : '')}${button('blocks', 'Some blocks', fits.length ? '' : others)}${button('frames', 'Some frames')}</div>`;
  let fields = '';
  if (mode === 'blocks') {
    const {first, last} = coveredBlocks(seg, blocks());
    const pick = (label, side, chosen) => field(label, `<select data-look-block="${side}">${blocks().map((b, i) => `<option value="${i}" ${i === chosen ? 'selected' : ''} ${fits.includes(i) || i === chosen ? '' : 'disabled'}>${i + 1}: ${esc(blockLabel(b))}</option>`).join('')}</select>`);
    fields = pick('First block', 'from', first) + pick('Last block', 'to', last);
  } else if (mode === 'frames') {
    const pick = (label, side, value) => field(label, `<input type="number" data-look-frame="${side}" min="${lo + 1}" max="${hi}" value="${value}">`, side === 'from' ? '' : `of ${total}`);
    fields = pick('First frame', 'from', r.start + 1) + edgeField(seg, 'from') + pick('Last frame', 'to', r.start + r.length) + edgeField(seg, 'to');
  }
  return `${modes}${fields}<p class="hint" id="lookWhere">${esc(whereText(seg))}</p>`;
}
/** After the show was computed: the frames may be other ones. A field in use stays as it is. */
export function refreshWhere() {
  const box = $('#lookOn'), seg = selSegment();
  if (!box || !seg) return;
  if (!box.matches(':focus-within')) box.innerHTML = whereFields(state.sel.lane, seg);
  else if ($('#lookWhere')) $('#lookWhere').textContent = whereText(seg);
}
/** Switch between the whole show, whole blocks and frames. The look stays where it is as far as possible. */
export function setLookMode(lane, seg, mode) {
  const r = lookFrames(seg), fits = blocksFor(lane, seg), where = spans();
  state.lookByFrames = mode === 'frames' ? seg.id : null;
  if (mode === 'frames') return renderInspector();
  if (mode === 'show') return edit(() => Object.assign(seg, {from: null, to: null}));
  let under = fits.filter(i => overlaps(where[i], r));
  if (!under.length) under = fits.slice(0, 1);
  return edit(() => coverBlocks(seg, under[0], under.at(-1)));
}
export const coverBlocks = (seg, first, last) => Object.assign(seg, {from: {id: blocks()[first].id, edge: 'start', offset: 0}, to: {id: blocks()[last].id, edge: 'end', offset: 0}});
/** A field of whereFields() was changed. */
export function setWhere(lane, seg, el) {
  const r = lookFrames(seg);
  if (!r) return;
  if (el.dataset.lookBlock) {
    const {first, last} = coveredBlocks(seg, blocks()), k = Number(el.value);
    return el.dataset.lookBlock === 'from' ? coverBlocks(seg, k, Math.max(k, last)) : coverBlocks(seg, Math.min(first, k), k);
  }
  const [lo, hi] = roomFor(lane, seg), end = r.start + r.length;
  state.lookByFrames = seg.id;
  if (el.dataset.lookEdge) {
    const side = el.dataset.lookEdge, frame = side === 'from' ? r.start : end, [id, edge] = el.value.split(' ');
    seg[side] = el.value ? attached({id, edge}, side, frame) : endAtFrame(blocks(), spans(), frame, side);
    return;
  }
  if (el.dataset.lookFrame === 'from') seg.from = endMoved(seg.from, 'from', blocks(), spans(), num(el.value, lo + 1, Math.max(lo + 1, end), r.start + 1) - 1);
  else seg.to = endMoved(seg.to, 'to', blocks(), spans(), num(el.value, Math.min(hi, r.start + 1), hi, end));
}
export function lookFields(lane, seg) {
  const style = lane === 'blink' ? '' : selectField('Style', 'style', lookOptions(lane), seg.style);
  return group('Appearance', style, lookSettings(lane, seg)) + group('Shown on', `<div id="lookOn">${whereFields(lane, seg)}</div>`);
}
