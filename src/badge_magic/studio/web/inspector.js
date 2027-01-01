/* The inspector: the settings of the selected block, and the panel on the right. */
import {INFO, randSeed, isRandom, isTransition, blockName, optionMatters, flashFrames, withLength, conflicts} from './model.js';
import {$, BLOCK_INFO, BORDER_PRESETS, BORDER_SIDES, FONTS, LANES, LIFE_STARTS, MOTIONS, MOVES, OUTLINES, PAUSE_SHOWS, PICKS, RANGES, RISE_OPTIONS, SCENE_FRAMES, SECOND_TEXTS, TEXT_OPTIONS, TRANS_OPTIONS, blocks, edit, esc, fps, fpsText, pending, pushUndo, selBlock, selIndices, selSegment, show, state} from './state.js';
import {blockLengths, circleFixes} from './compile.js';
import {pv} from './preview.js';
import {blockSpan, issueText, lookFrames, postponed, sidesOf} from './timeline.js';
import {closePicker, loadPreviews, openPicker} from './picker.js';
import {addBlock, randomizeLife} from './edit.js';
import {bindingText, dashHint, lookFields, setLookMode, setWhere} from './look-panel.js';
import {renderTiming, setupTiming, timing} from './timing.js';
import {openReadyMade} from './files.js';
import {changed} from './app.js';

/* ================================================================ inspector */
export const num = (v, lo, hi, d) => Math.max(lo, Math.min(hi, Number.isFinite(Number(v)) && v !== '' ? Number(v) : d));
export const secs = n => `≈ ${(n / fps()).toFixed(1)} s`;
const duration = n => `<span class="time">${secs(n)}</span>`;

export const options = (names, value) => Object.entries(names).map(([k, v]) => `<option value="${k}" ${String(value) === k ? 'selected' : ''}>${v}</option>`).join('');
/** One line of the inspector: name, control, and what follows it (a unit, a duration or a button). */
export const field = (label, control, after = '') => `<label class="field"><span class="name">${label}</span><span class="control">${control}${after && `<span class="after">${after}</span>`}</span></label>`;
export const selectField = (label, k, names, value, after) => field(label, `<select data-k="${k}">${options(names, value)}</select>`, after);
/** A number setting, with the range that the server allows for it. */
export const numberField = (label, k, value, unit = '', extra = '', lo = RANGES[k][0], hi = RANGES[k][1]) =>
  field(label, `<input type="number" data-k="${k}" min="${lo}" max="${hi}" value="${value}" ${extra}>`, unit);
export const framesField = (label, k, value, lo, hi) => numberField(label, k, value, `frames ${duration(value)}`, '', lo, hi);
const textField = (c, max, label = 'Text', k = 'text') => field(label, `<input type="text" data-k="${k}" value="${esc(c[k])}" maxlength="${max}">`);
const checkField = (k, on, label) => `<label class="check"><input type="checkbox" data-k="${k}" ${on ? 'checked' : ''}> ${label}</label>`;
export const group = (title, ...fields) => `<div class="group"><h3>${title}</h3>${fields.join('')}</div>`;
const marginField = b => numberField('Playing field', 'margin', b.margin ?? 0, 'pixels in from the edge');

const SEED_HINT = 'The seed decides everything random: the same seed always gives the same animation. It can be a number or any text.';
const seedInput = (b, button) => field('Seed', `<input type="text" data-k="seed" value="${esc(b.seed)}" maxlength="40" placeholder="none" title="${SEED_HINT}">`, button);
/** The seed of a block, if anything about it is random. */
const seedField = b => (isRandom(b) ? seedInput(b, `<button class="ghost small" data-act="reseed" title="Take a new random seed. ${SEED_HINT}">Shuffle</button>`) : '');
/** Settings that only some motions of a text have. */
function motionFields(b) {
  if (b.motion === 'wave') return selectField('Runs to the', 'from', {right: 'Left', left: 'Right'}, b.from) + numberField('Wave height', 'wave_height', b.wave_height, 'pixels', 'placeholder="auto"')
    + numberField('Wave length', 'wave_length', b.wave_length, 'pixels') + framesField('A wave every', 'wave_every', b.wave_every);
  if (b.motion === 'glitch') return framesField('Glitch every', 'glitch_every', b.glitch_every)
    + selectField(TEXT_OPTIONS.glitch_strength[0], 'glitch_strength', TEXT_OPTIONS.glitch_strength[1], b.glitch_strength);
  return '';
}
function fontFields(c) {
  const onGround = c.motion === 'jump' || c.motion === 'pixels';
  if (c.second === 'line') return numberField('Letter gap', 'gap', c.gap, 'pixels', 'placeholder="auto"');
  return [selectField('Font', 'font', FONTS, c.font), numberField('Letter gap', 'gap', c.gap, 'pixels', 'placeholder="auto"'),
    onGround ? '' : numberField('Raise by', 'raise', c.raise, 'pixels')].join('');
}
const TURNS_HINT = 'The texts take turns while they stand still, so let them stand for longer than one swap.';
function secondTextFields(c) {
  if (c.second === 'none') return selectField('Second text', 'second', SECOND_TEXTS, c.second);
  const pick = selectField('Second text', 'second', SECOND_TEXTS, c.second) + textField(c, INFO.maxText, c.second === 'line' ? 'Line 2' : 'Text 2', 'text2');
  if (c.second === 'line') return `${pick}<p class="hint">Two lines fill the display from top to bottom, so there is no outline, and a border covers their edges.</p>`;
  return pick + framesField('Swap every', 'swap', c.swap) + (['scroll_in', 'typewriter', 'run'].includes(c.motion) ? `<p class="hint">${TURNS_HINT}</p>` : '');
}

/** The form of a simulation that declares its settings: built from them, those that do something now. A number has its
    unit where a choice has the names of the choices, and a switch is a check box. */
function simulationFields(b) {
  const labels = INFO.simulationOptionLabels[b.type], hints = INFO.simulationHints[b.type];
  const control = (key, [label, names]) => (typeof b[key] === 'boolean' ? checkField(key, b[key], label)
    : typeof names === 'string' ? numberField(label, key, b[key], names) : selectField(label, key, names, b[key]));
  const pick = key => (optionMatters(b, key) ? control(key, labels[key])
    + (key === 'bricks' && optionMatters(b, 'text') ? textField(b, INFO.maxText) : '') : '');
  const keys = Object.keys(INFO.simulationOptions[b.type]), hint = `<p class="hint">${hints[b.ending] ?? hints}</p>`;
  const settings = [...keys.filter(key => key !== 'ending').map(pick), seedField(b)], name = BLOCK_INFO[b.type].name;
  return 'ending' in b ? group(name, ...settings) + group('Course', pick('ending'), hint) : group(name, ...settings, hint);
}

function blockFields(b) {
  if (b.type === 'text') {
    const scrolls = b.motion.startsWith('scroll');
    return group('Text', textField(b, INFO.maxText, b.second === 'line' ? 'Line 1' : 'Text'), secondTextFields(b), fontFields(b),
      b.second === 'line' ? '' : selectField('Outline', 'outline', OUTLINES, b.outline) + (b.outline === 'blink' ? framesField('Blink every', 'outline_blink', b.outline_blink) : ''))
      + group('Motion', selectField('Motion', 'motion', MOTIONS, b.motion),
        scrolls || b.motion === 'run' ? selectField('Enter from', 'from', {right: 'Right', left: 'Left'}, b.from) : '',
        scrolls ? numberField('Scroll by', 'step', b.step, 'pixels per frame') : '',
        MOVES.includes(b.motion) ? framesField('Move for', 'move', b.move) : '',
        !['scroll_through', 'still', 'glitch'].includes(b.motion) ? framesField({run: 'Stay for', jump: 'First stand for', pixels: 'First stand for', wave: 'First stand for'}[b.motion] || 'Then hold for', 'hold', b.hold) : '',
        motionFields(b), seedField(b),
        scrolls ? '<p class="hint">Long texts need many frames: a show holds about ' + INFO.maxShowFrames + ' frames in all.</p>' : '');
  }
  if (b.type === 'drawing') return `<p class="hint">Draw the ${b.frames.length === 1 ? 'frame' : `${b.frames.length} frames`} of this block in the editor below the timeline.</p>`;
  if (b.type === 'life') {
    const scene = SCENE_FRAMES[b.start];
    return group('Start', selectField('Start from', 'start', LIFE_STARTS, b.start),
      b.start === 'own' ? numberField('Density', 'density', b.density, 'share of lit pixels', 'step="0.05"')
        + seedInput(b, '<button class="ghost small" data-act="newStart" title="Fill the start picture with a new, lively random one">Shuffle</button>')
        + '<button data-act="randomize" title="The same seed and density always give the same picture">Fill start picture from the seed</button>' : '',
      scene ? `<p class="hint">Gliders that never collide. It repeats seamlessly after ${scene} generations.</p>` : '',
      numberField('Skip the first', 'skip', b.skip, 'generations'))
      + group('Course', numberField('Pace', 'every', b.every, 'generations per frame'),
        scene ? '' : selectField('Edges', 'wrap', {1: 'Wrap around (torus)', 0: 'Open (patterns fly away)'}, b.wrap ? '1' : '0'),
        checkField('stop_on_repeat', b.stop_on_repeat, 'Stop when it repeats'), checkField('backwards', b.backwards, 'Then play it backwards'));
  }
  if (b.type === 'pong' || b.type === 'snake') {
    const pong = b.type === 'pong';
    return group('Game',
      numberField('Pace', 'every', b.every, pong ? 'steps of the ball per frame' : 'steps of the snake per frame'),
      pong ? numberField('Paddles', 'paddle', b.paddle, 'pixels high') + checkField('net', b.net, 'Net in the middle')
        : numberField('Snake starts with', 'start_length', b.start_length, 'pixels'),
      seedField(b))
      + group('Ending', selectField('At the end', 'ending', INFO.gameEndings[b.type], b.ending),
        pong && b.ending === 'fails' ? selectField('Who misses', 'loser', INFO.losers, b.loser) : '',
        `<p class="hint">${b.ending === 'fails'
          ? `${pong ? 'A paddle misses the ball' : 'The snake runs into a wall or itself'} shortly before the end, then ${pong ? 'it' : 'the snake'} blinks until the block is over. A block that is too short for this gets longer.`
          : pong ? 'The rally goes on forever and the block loops without a jump. Its length is rounded to whole rounds of the ball (there and back).'
          : 'The game simply stops when the block is over. A snake that gets stuck starts again.'}</p>`);
  }
  if (INFO.simulationOptions[b.type]) return simulationFields(b);
  if (b.type === 'generator') {
    const settings = Object.entries(INFO.generatorOptions[b.effect]).map(([k, [standard]]) => {
      const [label, names] = INFO.generatorOptionLabels[k];
      return selectField(label, k, names, b[k] ?? standard);
    });
    const [name, description] = INFO.generators[b.effect];
    return group(name, `<p class="hint">${description}</p>`,
      ...settings, seedField(b), `<p class="hint">${b.begin === 'dark' && b.effect === 'fireworks'
        ? 'The first frame is dark, then the first rocket goes up. All sparks are gone in the end; if the block is too short for that, the last ones are cut off.'
        : 'It loops without a jump: the last frame leads smoothly into the first.'}</p>`);
  }
  if (b.type === 'hold') {
    return group('Pause', selectField('Show', 'show', PAUSE_SHOWS, b.show),
      `<p class="hint">${b.show === 'next' ? 'Shows the first picture of the next block, for example the pile that it rises from. After the last block comes the first one.'
        : 'Freezes the last picture of the block before, for example the pile after a collapse.'}</p>`);
  }
  return ''; // a kind of block without settings of its own
}

function transitionOptionFields(t) {
  return Object.entries(INFO.transitionOptions[t.type] || {}).filter(([key]) => optionMatters(t, key)).map(([key, [standard, choices]]) => {
    const [label, names] = (t.way === 'rises' && RISE_OPTIONS[key]) || TRANS_OPTIONS[key], chosen = String(t[key] ?? standard);
    return field(label, `<select data-k="${key}">${choices.map(v => `<option value="${v}" ${v === chosen ? 'selected' : ''}>${names[v]}</option>`).join('')}</select>`);
  }).join('');
}
/** Change the type of a transition, and keep only the settings that the new type has, too. */
function setTransitionType(t, type) {
  const fresh = INFO.blockDefaults[type], known = INFO.transitionOptions[type] || {};
  for (const key of Object.keys(TRANS_OPTIONS)) if (!known[key]?.[1].includes(t[key])) delete t[key];
  for (const [key, [standard]] of Object.entries(known)) if (!(key in t)) t[key] = standard;
  Object.assign(t, {type, frames: fresh.frames});
}

function transitionFields(t) {
  const info = BLOCK_INFO[t.type], kinds = INFO.changes.includes(t.type) ? INFO.changes : [];
  const types = kinds.length ? `<div class="type-grid">${kinds.map(k =>
    `<button class="${t.type === k ? 'active' : 'ghost'}" data-trans-type="${k}" title="${esc(BLOCK_INFO[k].description)}">${BLOCK_INFO[k].name}</button>`).join('')}</div>` : '';
  return group(kinds.length ? 'Transition' : info.name, types, `<p class="hint">${info.description}</p>`,
    ['wipe', 'push'].includes(t.type) ? selectField('Direction', 'direction', {left: 'Left', right: 'Right', up: 'Up', down: 'Down'}, t.direction) : '',
    transitionOptionFields(t),
    seedField(t));
}

/* ---------- what every block has, below its own settings */
const hasPlayingField = b => 'margin' in INFO.blockDefaults[b.type] && !(b.type === 'text' && b.second === 'line');
/** How long the selected blocks last: one number, or '' if they differ or are still being computed. */
function chosenLength() {
  const all = blockLengths(), [n, ...rest] = all ? selIndices().map(i => all[i]) : [];
  return rest.every(x => x === n) ? n ?? '' : '';
}
/** Why the selected block does not get longer or shorter, if so. */
function lengthHint() {
  const b = selBlock(), n = chosenLength();
  if (!b || state.sel.also || !n) return '';
  const longer = withLength(b, n, n + 1), shorter = withLength(b, n, n - 1);
  if (longer.frames <= n && !longer.about) return `${longer.note || 'It cannot last longer'}.`;
  return n > 1 && shorter.frames >= n && !shorter.about ? `${shorter.note || 'It cannot be shorter'}.` : '';
}
/** Settings that all blocks have in common, or all of the selected ones. */
function commonFields(many) {
  const list = many.map(i => blocks()[i]), b = selBlock(), several = many.length > 1, n = chosenLength();
  return group(several ? 'All of them' : 'General',
    field('Length', `<input type="number" data-each min="1" max="${INFO.maxShowFrames}" value="${n}" placeholder="${blockLengths() ? 'mixed' : '…'}">`, `frames${several ? ' each' : ''} <span class="time">${n ? secs(n) : ''}</span>`),
    `<p class="hint" id="lengthHint">${lengthHint()}</p>`,
    list.every(hasPlayingField) ? marginField(b) : '',
    list.every(isTransition) ? checkField('take_looks', b.take_looks, 'Take the looks along (a border falls with the sand)') : '',
    !several && show().messages === 'manual' && many[0] > 0 ? `<label class="check new-msg"><input type="checkbox" data-k="new_message" ${b.new_message ? 'checked' : ''}> Start a new badge message here</label>` : '');
}
/** Show the computed length, unless the user is typing one. */
export function updateLength() {
  const el = $('#selBody [data-each]');
  if (!el || el.dataset.typing) return;
  const n = chosenLength();
  el.value = n;
  el.placeholder = blockLengths() ? 'mixed' : '…';
  $('.time', el.closest('.field')).textContent = n ? secs(n) : '';
  $('#lengthHint').textContent = lengthHint();
}
/** Let these blocks last for so many frames, as far as they can. */
function setLengths(ids, target) {
  const lengths = blockLengths();
  if (!lengths) return;
  blocks().forEach((b, i) => { if (ids.includes(b.id)) Object.assign(b, withLength(b, lengths[i], target).changes); });
  changed();
}

/** What the inspector shows. A field that disappears while it has the focus still reports its value afterwards;
 * that must not end up in the block that is selected by then. */
let inspected = '';
const inspectedNow = () => (state.picker ? 'picker' : state.sel.kind === 'look' ? `look ${state.sel.id}` : `block ${blocks()[state.sel.index]?.id} ${state.sel.also || ''}`);

/** The block picker: every kind of block, by group, to insert at state.picker.at. */
function pickerHtml() {
  const n = blocks().length, at = state.picker.at;
  const where = at >= n ? 'at the end of the show' : at === 0 ? 'at the start of the show' : `between block ${at} and block ${at + 1}`;
  const card = pick => `<button class="pick" data-thumb data-add="${PICKS.indexOf(pick)}" style="--block-color:${pick.color}" title="${esc(pick.description)}" aria-label="${esc(`${pick.name}. ${pick.description}`)}"><canvas width="132" height="33"></canvas><b>${pick.name}</b></button>`;
  return `<p class="hint">The new block goes ${where} (see the dashed one in the timeline). Transitions take their pictures from the blocks next to them.</p>
    ${INFO.picker.map(([title, entries]) => `<div class="group"><h3>${title}</h3><div class="pick-grid">${entries.map(card).join('')}</div></div>`).join('')}
    <button class="ghost cancel-pick" data-act="closePicker">Cancel</button>`;
}

/** The problem of a block, with buttons that repair it. */
let offered = [];
function issueBox(seg, i) {
  const all = conflicts(blocks()), k = seg.issue === 'next' ? i : (i - 1 + blocks().length) % blocks().length;
  offered = all.length ? circleFixes(all.includes(k) ? k : all[0]) : [];
  return `<div class="info-box warn" data-issue><p>${issueText(seg)}</p>${offered.map((fix, f) => `<button class="ghost small" data-fix="${f}">${esc(fix.label)}</button>`).join('')}</div>`;
}
export function renderInspector() {
  if (postponed(renderInspector)) return;
  inspected = ''; // until the new fields are there
  const s = show();
  $('#showSpeed').value = s.speed;
  $('#speedLabel').textContent = `${s.speed} · ${fpsText()} frames/s${timing.fps[s.speed] ? ' (timed)' : ''}`;
  renderTiming();
  $('#showBrightness').value = s.brightness;
  $('#showMessages').value = s.messages;
  $('#messagesHint').textContent = s.messages === 'manual'
    ? `Tick “Start a new badge message here” on a block. Each message holds at most ${INFO.maxAnimationFrames} frames. Without M1-8, the badge button switches between messages.`
    : 'Long shows are split into badge messages automatically. After the upload, press the badge button until it shows M1-8.';

  const body = $('#selBody');
  if (state.picker) {
    $('#selTitle').textContent = 'Add a block';
    body.innerHTML = pickerHtml();
    loadPreviews();
  } else if (state.sel.kind === 'look') {
    const seg = selSegment();
    $('#selTitle').textContent = LANES[state.sel.lane];
    body.innerHTML = lookFields(state.sel.lane, seg);
  } else if (!blocks().length) {
    $('#selTitle').textContent = 'No blocks';
    body.innerHTML = `<p class="hint">The timeline is empty, so there is nothing to upload. Add a block, or start from a ready-made show.</p>
      <div class="row"><button class="primary" data-act="addBlock">Add a block</button><button class="ghost" data-act="readyMade">Ready-made shows…</button></div>`;
  } else {
    const i = state.sel.index, b = blocks()[i], seg = blockSpan(i);
    $('#selTitle').textContent = `Block ${i + 1}: ${blockName(b)}`;
    const many = selIndices(), same = many.every(k => blocks()[k].type === b.type && blocks()[k].effect === b.effect);
    const issue = seg?.issue ? issueBox(seg, i) : '';
    const hint = many.length < 2 ? '' : `<p class="hint">${same ? `These are the settings of block ${i + 1}. What you change here changes in all of them.` : 'These are different kinds of blocks, so they have few settings in common.'}</p>`;
    if (many.length > 1) $('#selTitle').textContent = `${many.length} blocks${same ? `: ${b.type === 'generator' ? blockName(b) : BLOCK_INFO[b.type].name}` : ''}`;
    body.innerHTML = `${hint || issue + bindingText(b, i)}${!same ? '' : isTransition(b) ? transitionFields(b) : blockFields(b)}${commonFields(many)}`;
  }
  inspected = inspectedNow();
}

export function setupInspector() {
  const body = $('#selBody');
  // What is typed into one field is one step to undo; so is every other change.
  let typing = null;
  const beforeTyping = el => { if (typing !== el) pushUndo(); typing = el; };
  body.addEventListener('focusout', () => { typing = null; });
  /** The block or look segment that the fields belong to. */
  const target = () => (state.sel.kind === 'look' ? selSegment() : selBlock());
  const apply = (e, live) => {
    const el = e.target;
    if (inspected !== inspectedNow()) return;
    const c = target();
    if (!c) return;
    if (el.dataset.lookBlock || el.dataset.lookFrame || el.dataset.lookEdge) {
      setWhere(state.sel.lane, c, el);
      return changed({inspector: !live});
    }
    const k = el.dataset.k;
    if (!k) return;
    if (state.sel.also) blocks().forEach((b, i) => { if (selIndices().includes(i) && b !== c) setValue(b, k, el); });
    setValue(c, k, el);
    changed({inspector: !live});
  };
  const setValue = (c, k, el) => {
    const lo = el.min === '' ? -Infinity : Number(el.min), hi = el.max === '' ? Infinity : Number(el.max);
    c[k] = el.type === 'checkbox' ? el.checked
      : k === 'wrap' ? el.value === '1'
      : INFO.autoNumbers.includes(k) ? (el.value === '' ? '' : num(el.value, ...RANGES[k], '')) // empty: automatic
      : k in RANGES ? num(el.value, lo, hi, c[k]) // every number setting has a range
      : el.value;
    if (k === 'second' && c.second === 'alternate') c.hold = Math.max(c.hold, 2 * c.swap); // long enough to see both
    if (k.startsWith('border_') && $('#dashHint')) $('#dashHint').textContent = dashHint(c);
    if (k === 'start' && SCENE_FRAMES[c.start]) Object.assign(c, {generations: SCENE_FRAMES[c.start], every: 1}); // one loop
    if (k === 'flashes') c.frames = Math.max(c.frames, flashFrames(c));
    if (k === 'edge' && el.value === 'pacman') c.frames = Math.max(c.frames, 16); // time to eat
    if (k === 'edge' && ['arrow', 'chevron'].includes(el.value)) Object.assign(c, {front: c.front === 'hidden' ? 'solid' : c.front, frames: Math.max(c.frames, 10)}); // so that one sees it
    if (k === 'material') c.frames = INFO.blockDefaults.grains.frames;
  };
  body.addEventListener('input', e => {
    if (!e.target.matches('input[type=text], input[type=number]') || inspected !== inspectedNow()) return;
    beforeTyping(e.target);
    if (e.target.hasAttribute('data-each')) e.target.dataset.typing = 'yes';
    apply(e, true);
    const time = $('.time', e.target.closest('.field') || body);
    if (time) time.textContent = secs(Number(e.target.value)); // the fields are only redrawn after typing
  });
  body.addEventListener('change', e => {
    const el = e.target;
    if (inspected !== inspectedNow()) return;
    if (!el.matches('input[type=text], input[type=number]')) { pushUndo(); return apply(e, false); }
    beforeTyping(el);
    if (el.hasAttribute('data-each')) {
      const ids = selIndices().map(k => blocks()[k].id), length = Number(el.value);
      delete el.dataset.typing;
      if (length >= 1) pending.promise.then(() => setLengths(ids, length)); // it depends on how long they are now
      else updateLength();
      return;
    }
    apply(e, true);
    const c = target();
    if (!c) return;
    if (el.dataset.lookFrame) { const r = lookFrames(c); if (r) el.value = el.dataset.lookFrame === 'from' ? r.start + 1 : r.start + r.length; }
    else el.value = c[el.dataset.k]; // as it was clamped
    const time = $('.time', el.closest('.field'));
    if (time) time.textContent = secs(Number(el.value));
  });
  body.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.add) return addBlock(PICKS[b.dataset.add], state.picker?.at ?? null);
    if (b.dataset.transType) return edit(() => selIndices().forEach(k => setTransitionType(blocks()[k], b.dataset.transType)));
    if (b.dataset.fix) return offered[b.dataset.fix].run();
    if (b.dataset.lookOn) return setLookMode(state.sel.lane, selSegment(), b.dataset.lookOn);
    if (b.dataset.borderSide) {
      const side = b.dataset.borderSide, seg = selSegment(), sides = sidesOf(seg);
      return edit(() => { seg.border_sides = sides.includes(side) ? sides.filter(s => s !== side) : [...sides, side]; });
    }
    if (b.dataset.preset) return edit(() => Object.assign(selSegment(), BORDER_PRESETS[b.dataset.preset].settings, {style: 'dashes'}));
    const all = selIndices(), act = b.dataset.act;
    if (act === 'closePicker') closePicker();
    else if (act === 'addBlock') openPicker(0);
    else if (act === 'readyMade') openReadyMade();
    else if (act === 'allSides') edit(() => { selSegment().border_sides = Object.keys(BORDER_SIDES); });
    else if (act === 'reseed') edit(() => all.forEach(k => { blocks()[k].seed = String(randSeed()); }));
    else if (act === 'newStart') randomizeLife(selBlock());
    else if (act === 'randomize') randomizeLife(selBlock(), String(selBlock().seed));
  });

  // The ghost in the timeline shows the entry of the picker that the user points at.
  const point = e => {
    const pick = PICKS[e.target.closest('[data-add]')?.dataset.add], ghost = $('#ghostBlock');
    if (!pick || !ghost || !state.picker || state.picker.pick === pick) return;
    state.picker.pick = pick;
    ghost.style.setProperty('--block-color', pick.color);
    $('.block-name', ghost).textContent = pick.name;
  };
  body.addEventListener('pointerover', point);
  body.addEventListener('focusin', point);

  $('#showSpeed').addEventListener('pointerdown', () => pushUndo());
  $('#showSpeed').addEventListener('input', e => { show().speed = Number(e.target.value); pv.t0 = performance.now(); changed({compile: false}); });
  setupTiming();
  INFO.brightness.forEach(b => $('#showBrightness').add(new Option(`${b} %`, b)));
  $('#showBrightness').addEventListener('change', e => { pushUndo(); show().brightness = Number(e.target.value); changed({compile: false}); });
  $('#showMessages').addEventListener('change', e => edit(() => { show().messages = e.target.value; }));
}
