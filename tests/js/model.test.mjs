// Tests of the web app's show model (src/badge_magic/web/model.js). Run by tests/test_web_model.py,
// which hands over the server's /api/info in the file named by BADGE_INFO.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import * as M from '../../src/badge_magic/web/model.js';

const INFO = JSON.parse(readFileSync(process.env.BADGE_INFO, 'utf8'));
M.init(INFO);

const showOf = (...types) => M.newShow(types.map(M.newBlock));

test('takes the size of the display from the server', () => {
  assert.equal(M.W, INFO.width);
  assert.equal(M.H, INFO.height);
  assert.deepEqual([M.blank().length, M.blank()[0].length], [INFO.height, INFO.width]);
});

test('new blocks have the defaults of the server', () => {
  for (const type of Object.keys(INFO.blockInfo)) {
    const b = M.newBlock(type);
    assert.equal(b.type, type);
    for (const [k, v] of Object.entries(INFO.blockDefaults[type])) {
      if (k !== 'seed' || type === 'life') assert.deepEqual(b[k], v); // games, effects and transitions get their own seed
    }
  }
  const a = M.newBlock('text'), b = M.newBlock('text');
  assert.notEqual(a.id, b.id);
  a.text = 'changed';
  assert.equal(M.newBlock('text').text, INFO.blockDefaults.text.text); // defaults are copied, not shared
});

test('every new game, effect and transition plays differently', () => {
  for (const type of ['pong', 'snake', 'generator', 'juggle', 'grains']) {
    const a = M.newBlock(type), b = M.newBlock(type);
    assert.notEqual(a.seed, b.seed);
  }
  assert.ok(M.isTransition(M.newBlock('grains')) && !M.isTransition(M.newBlock('hold')));
});

test('names of blocks say what they do', () => {
  assert.equal(M.blockName(M.newBlock('grains', {way: 'rises', material: 'snow'})), 'Rise: Snow');
  assert.equal(M.blockName(M.newBlock('grains')), 'Collapse: Sand (fast)');
  assert.equal(M.blockName(M.newBlock('generator', {effect: 'starfield'})), 'Starfield');
  assert.equal(M.blockName(M.newBlock('wipe')), INFO.blockInfo.wipe.name);
});

test('settings that do nothing are hidden', () => {
  const shown = (key, settings) => M.optionMatters(M.newBlock('grains', settings), key);
  assert.deepEqual([shown('start', {}), shown('start', {material: 'snow'}), shown('stays', {material: 'sand_slow'}), shown('wind', {})], [false, true, false, true]);
});

/** The compiled places of blocks with these lengths. */
const spansOf = (...lengths) => lengths.map((length, i) => ({start: lengths.slice(0, i).reduce((a, b) => a + b, 0), length}));

test('looks can begin and end at any frame', () => {
  const s = showOf('text', 'text', 'text'), blocks = s.timeline.blocks, spans = spansOf(10, 8, 6);
  const seg = M.newSegment('border');
  assert.deepEqual(M.lookSpan(seg, blocks, spans), {start: 0, length: 24});
  assert.deepEqual(M.endAtFrame(blocks, spans, 13, 'from'), {id: blocks[1].id, edge: 'start', offset: 3}); // 3 frames after block 1
  assert.deepEqual(M.endAtFrame(blocks, spans, 16, 'to'), {id: blocks[1].id, edge: 'end', offset: -2});
  assert.deepEqual(M.endAtFrame(blocks, spans, 24, 'from'), {id: blocks[2].id, edge: 'end', offset: 0});
  for (let a = 0; a < 24; a++) for (let b = a + 1; b <= 24; b++) {
    Object.assign(seg, {from: M.endAtFrame(blocks, spans, a, 'from'), to: M.endAtFrame(blocks, spans, b, 'to')});
    assert.deepEqual(M.lookSpan(seg, blocks, spans), {start: a, length: b - a});
  }
  Object.assign(seg, {from: M.endAtFrame(blocks, spans, 13, 'from'), to: M.endAtFrame(blocks, spans, 17, 'to')});
  assert.deepEqual(M.lookSpan(seg, blocks, spansOf(20, 8, 6)), {start: 23, length: 4}); // moves along with its block
  assert.deepEqual(M.lookSpan(seg, blocks, spansOf(10, 2, 1)), {start: 13, length: 0}); // nothing is left of it
  seg.to = {id: 'gone', edge: 'end', offset: 0};
  assert.equal(M.lookSpan(seg, blocks, spans), null);
});

test('finds the free frames of a lane', () => {
  const taken = [{start: 5, length: 5}, {start: 15, length: 2}, {start: 11, length: 0}];
  assert.deepEqual([0, 4, 10, 14, 17, 30].map(f => M.freeFrames(f, taken, 40)), [[0, 5], [0, 5], [10, 15], [10, 15], [17, 40], [17, 40]]);
  assert.deepEqual([5, 9, 16].map(f => M.freeFrames(f, taken, 40)), [null, null, null]);
});

test('a look inside a deleted block goes, too', () => {
  const s = showOf('text', 'text', 'text'), blocks = s.timeline.blocks, spans = spansOf(10, 8, 6), look = (a, b) => {
    const seg = Object.assign(M.newSegment('border'), {from: M.endAtFrame(blocks, spans, a, 'from'), to: M.endAtFrame(blocks, spans, b, 'to')});
    s.timeline.looks.border.push(seg);
    return seg;
  };
  const before = look(2, 4), inside = look(11, 13), over = look(14, 20);
  assert.equal(M.coveredBlocks(inside, blocks), null); // both ends are attached to the same edge
  M.removeBlock(s, 1, spans);
  assert.deepEqual(s.timeline.looks.border, [before, over]);
});

test('dragging the end of a block changes the setting that makes it longer', () => {
  const set = (b, now, target) => { const r = M.withLength(b, now, target); return [r.changes, r.frames]; };
  const text = settings => M.newBlock('text', {hold: 8, move: 24, ...settings});
  assert.deepEqual(set(text(), 8, 12), [{hold: 12}, 12]);
  assert.deepEqual(set(text(), 8, -3), [{hold: 1}, 1]);
  assert.deepEqual(set(text({motion: 'scroll_in'}), 20, 15), [{hold: 3}, 15]);
  assert.deepEqual(set(text({motion: 'scroll_in'}), 20, 5), [{hold: 0}, 12]); // it cannot scroll faster
  assert.deepEqual(set(text({motion: 'jump'}), 32, 40), [{hold: 16, move: 24}, 40]);
  assert.deepEqual(set(text({motion: 'jump'}), 32, 20), [{hold: 0, move: 20}, 20]); // then it moves for a shorter time
  assert.deepEqual(set(text({motion: 'wave', hold: 0}), 24, 30), [{hold: 0, move: 30}, 30]);
  assert.deepEqual(set(text({motion: 'scroll_through', step: 2}), 40, 20), [{step: 4}, 20]);
  const life = settings => M.newBlock('life', {generations: 20, ...settings});
  assert.deepEqual(set(life(), 20, 30), [{generations: 30}, 30]);
  assert.deepEqual(set(life({backwards: true}), 39, 21), [{generations: 11}, 21]);
  assert.deepEqual(set(life(), 7, 9), [{}, 7]); // it repeats
  assert.deepEqual(set(M.newBlock('hold'), 6, 9), [{frames: 9}, 9]);
  assert.deepEqual(set(M.newBlock('pong'), 60, 5), [{length: INFO.ranges.length[0]}, INFO.ranges.length[0]]);
  assert.deepEqual(set(M.newBlock('wipe'), 5, 500), [{frames: INFO.ranges.transition_frames[1]}, INFO.ranges.transition_frames[1]]);
  assert.deepEqual(set(M.newBlock('flash', {flashes: '3'}), 6, 2), [{frames: 5}, 5]);
  assert.deepEqual(set(M.newBlock('grains', {frames: 14}), 9, 12), [{}, 9]); // everything has landed
});

test('dragging the end of a drawing repeats its last picture, and never deletes a drawn one', () => {
  const b = M.newBlock('drawing');
  b.frames = [M.blank(), M.blank()];
  b.frames[1][2][3] = 1;
  const longer = M.withLength(b, 2, 5);
  assert.equal(longer.frames, 5);
  assert.deepEqual(longer.changes.frames[4], b.frames[1]);
  longer.changes.frames[4][0][0] = 1;
  assert.equal(longer.changes.frames[3][0][0], 0); // copies
  assert.equal(M.withLength({...b, frames: M.withLength(b, 2, 5).changes.frames}, 5, 1).frames, 2);
  assert.equal(b.frames.length, 2);
});

test('new look segments have the defaults of their lane, presets as dashes', () => {
  for (const lane of Object.keys(INFO.lanes)) {
    const seg = M.newSegment(lane);
    assert.equal(seg.from, null);
    assert.equal(seg.to, null);
  }
  const border = M.newSegment('border', 'a', 'b'), preset = INFO.borderPresets[INFO.laneDefaults.border.style];
  assert.deepEqual([border.from, border.to], [{id: 'a', edge: 'start', offset: 0}, {id: 'b', edge: 'end', offset: 0}]);
  if (preset) {
    assert.equal(border.style, 'dashes');
    for (const [k, v] of Object.entries(preset.settings)) assert.equal(border[k], v);
  }
});

test('a project survives saving and loading', () => {
  const p = M.newProject(), blocks = p.show.timeline.blocks;
  const life = M.newBlock('life');
  life.grid[3][5] = 1;
  const drawing = M.newBlock('drawing');
  drawing.frames = [M.blank(), M.blank()];
  drawing.frames[1][0][0] = 1;
  blocks.push(M.newBlock('grains'), life, drawing);
  const looks = p.show.timeline.looks;
  looks.border.push(M.newSegment('border', blocks[1].id, blocks[2].id));
  looks.invert.push(Object.assign(M.newSegment('invert'), {style: 'blink'}));
  looks.blink.push(M.newSegment('blink', blocks[3].id));
  looks.border[0].to.offset = -2;
  Object.assign(p.show, {speed: 6, brightness: 50, messages: 'manual'});
  const file = JSON.parse(M.serialize(p)), again = M.projectFrom(file);
  assert.deepEqual(M.showToJSON(again.show), M.showToJSON(p.show));
  assert.ok(file.show.timeline.blocks.every(b => !('id' in b))); // ids only name blocks while the editor runs
  const loaded = again.show.timeline.blocks;
  assert.equal(new Set(loaded.map(b => b.id)).size, loaded.length); // each gets a new one
  assert.equal(again.show.timeline.looks.border[0].from.id, loaded[1].id); // attached to the same blocks
});

test('saved shows number the blocks of a look segment', () => {
  const s = showOf('text', 'wipe', 'text'), [a, , c] = s.timeline.blocks;
  s.timeline.looks.border.push(Object.assign(M.newSegment('border', a.id, c.id), {style: 'solid'}));
  s.timeline.looks.border[0].to.offset = 3;
  const seg = M.showToJSON(s).timeline.looks.border[0];
  assert.deepEqual([seg.from, seg.to, seg.style, 'id' in seg], [{block: 0, edge: 'start', offset: 0}, {block: 2, edge: 'end', offset: 3}, 'solid', false]);
  const whole = M.showToJSON(Object.assign(s, {timeline: {...s.timeline, looks: {...s.timeline.looks, border: [M.newSegment('border')]}}}));
  assert.ok(!('from' in whole.timeline.looks.border[0]) && !('to' in whole.timeline.looks.border[0])); // the whole show
});

test('the ends of a look are at the start or end of a block', () => {
  const s = showOf('text', 'grains', 'juggle', 'text'), blocks = s.timeline.blocks;
  const seg = M.newSegment('border', blocks[1].id, blocks[2].id);
  assert.deepEqual(M.segmentBounds(seg, blocks), {from: 1, to: 3});
  seg.from.edge = 'end';
  seg.to.edge = 'start';
  assert.deepEqual(M.segmentBounds(seg, blocks), {from: 2, to: 2});
  assert.equal(M.coveredBlocks(seg, blocks), null); // the same moment
  assert.deepEqual(M.segmentBounds(M.newSegment('invert'), blocks), {from: 0, to: 4}); // the whole show
  assert.deepEqual(M.endAt(blocks, 2, 'from'), {id: blocks[2].id, edge: 'start', offset: 0}); // the block inside the look
  assert.deepEqual(M.endAt(blocks, 2, 'to', 3), {id: blocks[1].id, edge: 'end', offset: 3});
  assert.deepEqual(M.endAt(blocks, 4, 'from'), {id: blocks[3].id, edge: 'end', offset: 0}); // at the end of the show
  assert.deepEqual(M.endAt(blocks, 0, 'to'), {id: blocks[0].id, edge: 'start', offset: 0});
  const json = M.showToJSON(Object.assign(s, {timeline: {...s.timeline, looks: {...s.timeline.looks, border: [seg]}}}));
  assert.deepEqual([json.timeline.looks.border[0].from, json.timeline.looks.border[0].to], [{block: 1, edge: 'end', offset: 0}, {block: 2, edge: 'start', offset: 0}]);
  const again = M.showFromJSON(json).timeline.looks.border[0];
  assert.deepEqual([again.from.edge, again.to.edge], ['end', 'start']);
});

test('look segments stay on their blocks when blocks are moved or deleted', () => {
  const s = showOf('text', 'grains', 'juggle', 'grains', 'text'), blocks = s.timeline.blocks;
  const seg = M.newSegment('border', blocks[1].id, blocks[3].id);
  s.timeline.looks.border.push(seg);
  blocks.push(...blocks.splice(0, 1)); // the first text goes to the end
  assert.deepEqual(M.segmentBounds(seg, blocks), {from: 0, to: 3});
  M.removeBlock(s, 0); // where it begins: it begins with the next block
  assert.deepEqual([seg.from.id, seg.from.edge], [blocks[0].id, 'start']);
  M.removeBlock(s, 1); // where it ends: it ends with the block before
  assert.deepEqual([seg.to.id, seg.to.edge], [blocks[0].id, 'end']);
  assert.deepEqual(M.segmentBounds(seg, blocks), {from: 0, to: 1});
  M.removeBlock(s, 0); // nothing is left of it
  assert.deepEqual(s.timeline.looks.border, []);
  const whole = M.newSegment('invert');
  s.timeline.looks.invert.push(whole);
  M.removeBlock(s, 0);
  assert.deepEqual(s.timeline.looks.invert, [whole]); // over the whole show, as long as there is one
});

test('a look end at the edge of a deleted block keeps its place', () => {
  const s = showOf('text', 'text', 'text', 'text'), blocks = s.timeline.blocks;
  const seg = M.newSegment('border', blocks[0].id, blocks[3].id);
  seg.from = {id: blocks[1].id, edge: 'end', offset: 2}; // from the end of block 1
  s.timeline.looks.border.push(seg);
  M.removeBlock(s, 1);
  assert.deepEqual(seg.from, {id: blocks[1].id, edge: 'start', offset: 2}); // the start of the block that followed
  assert.deepEqual(M.segmentBounds(seg, blocks), {from: 1, to: 3});
});

test('a new generator block has only the settings of its effect', () => {
  const own = b => Object.keys(b).filter(k => !(k in INFO.blockDefaults.generator) && !['id', 'type'].includes(k)).sort();
  assert.deepEqual(own(M.newBlock('generator', {effect: 'eyes'})), Object.keys(INFO.generatorOptions.eyes).sort());
  const saved = {show: {timeline: {blocks: [{...M.newBlock('generator'), ...Object.assign({}, ...Object.values(INFO.effectDefaults)), effect: 'eyes'}]}}};
  const [written] = M.asWrittenNow(saved).show.timeline.blocks;
  assert.deepEqual(own(written), Object.keys(INFO.generatorOptions.eyes).sort());
  assert.ok(!('id' in written)); // earlier editors saved the ids of blocks
});

test('opens a show as the server hands it over', () => {
  const timeline = {blocks: [{type: 'hold', frames: 3}], looks: {border: [{style: 'solid', from: {block: 0}}]}};
  const loaded = M.projectFrom({ledColor: null, show: {speed: 7, timeline}});
  assert.equal(loaded.show.speed, 7);
  assert.equal(loaded.ledColor, '#ff3b30');
  assert.deepEqual(loaded.show.timeline.looks.border[0].from, {id: loaded.show.timeline.blocks[0].id, edge: 'start', offset: 0});
  assert.equal(JSON.parse(M.serialize(loaded)).version, INFO.fileVersion); // saved with the format version
});

test('repairs what does not fit', () => {
  const [lo, hi] = INFO.ranges.speed;
  const blocks = Array.from({length: INFO.maxBlocks + 5}, () => ({type: 'hold'}));
  const looks = {border: [{style: 'solid', from: {block: 999}}, null], sparkles: [{}]};
  const s = M.showFromJSON({speed: 99, brightness: 33, messages: 'odd', timeline: {blocks: [...blocks, {type: 'nope'}, null], looks}});
  assert.equal(s.speed, hi);
  assert.equal(M.showFromJSON({speed: -5}).speed, lo);
  assert.equal(s.brightness, 100);
  assert.equal(s.messages, 'auto');
  assert.equal(s.timeline.blocks.length, INFO.maxBlocks);
  assert.deepEqual(Object.keys(s.timeline.looks), Object.keys(INFO.lanes));
  assert.equal(s.timeline.looks.border[0].from, null); // an unknown block: from the start
  assert.equal(M.showFromJSON({}).timeline.blocks[0].type, 'text'); // never empty
  assert.deepEqual(M.blockFromJSON({type: 'life', grid: ['01']}).grid, M.blank());
  assert.deepEqual(M.blockFromJSON({type: 'drawing', frames: [['1']]}).frames, [M.blank()]);
  assert.equal(M.blockFromJSON({type: 'ticker'}), null);
});

test('steps through frames and blocks', () => {
  assert.deepEqual([M.stepFrame(4, 1, 5), M.stepFrame(0, -1, 5), M.stepFrame(2, 1, 5), M.stepFrame(0, 1, 0)], [0, 4, 3, 0]);
  const spans = [{start: 0, length: 4}, {start: 4, length: 3}, {start: 7, length: 2}];
  assert.deepEqual([0, 5, 8].map(f => M.stepSpan(spans, f, 1)), [4, 7, 0]);
  assert.deepEqual([8, 7, 5, 0].map(f => M.stepSpan(spans, f, -1)), [7, 4, 4, 7]);
  assert.equal(M.stepSpan([], 3, 1), 0);
});

test('undo and redo', () => {
  const h = new M.History(3);
  for (const s of ['a', 'b', 'b', 'c', 'd']) h.push(s);
  assert.deepEqual(h.undo, ['b', 'c', 'd']); // the same state twice counts once, the oldest goes
  assert.equal(h.back('e'), 'd');
  assert.equal(h.forward('d'), 'e');
  assert.equal(h.back('e', s => s === 'd'), 'c'); // skips states without a change
  h.push('x');
  assert.equal(h.forward('x'), null); // a new change ends redo
  assert.equal(new M.History().back('a'), null);
});

test('frames per second follow the badges that were timed', () => {
  assert.equal(M.fpsAt(3), INFO.animationFps[2]);
  assert.equal(M.fpsAt(3, {3: 2.5}), 2.5);
  const doubled = M.fpsAt(5, {3: INFO.animationFps[2] * 2});
  assert.ok(Math.abs(doubled - INFO.animationFps[4] * 2) < 1e-9);
});

test('grid helpers', () => {
  const g = M.fromRows(['10', '00']);
  assert.deepEqual(M.toRows(M.flipH(g)), ['01', '00']);
  assert.deepEqual(M.toRows(M.flipV(g)), ['00', '10']);
  assert.deepEqual(M.toRows(M.rotateCW(g)), ['01', '00']);
  assert.deepEqual(M.toRows(M.resize(g, 3)), ['100', '000']);
  assert.deepEqual(M.patternFromRows(['#.']), [[1, 0]]);
  const centered = M.centerInto(M.fromRows(Array(INFO.height).fill('11')));
  assert.equal(centered[0].indexOf(1), Math.floor((INFO.width - 2) / 2));
  assert.ok(M.validGrid(M.blank()) && !M.validGrid(M.blank(3)) && M.validGrid(M.blank(3), null));
});

test('knows which blocks are random', () => {
  const random = (type, settings = {}) => M.isRandom({...M.newBlock(type), ...settings});
  assert.deepEqual(['pong', 'generator', 'dissolve', 'glitch', 'grains'].map(t => random(t)), Array(5).fill(true));
  assert.deepEqual(['text', 'drawing', 'hold', 'wipe', 'rain', 'iris'].map(t => random(t)), Array(6).fill(false));
  assert.ok(random('text', {motion: 'glitch'}) && random('wipe', {edge: 'soft'}));
  assert.ok(random('rain', {by: 'grains'}) && random('rain', {start: 'random'}));
});

/* ---------- several blocks at once */
const lengths8 = show => show.timeline.blocks.map((_, i) => ({start: 8 * i, length: 8}));
const texts = (...names) => M.newShow(names.map(text => M.newBlock('text', {text, hold: 8})));
const textsOf = show => show.timeline.blocks.map(b => b.text).join('');

test('several blocks move together, in their order', () => {
  for (const [indices, k, order, places] of [
    [[0, 2], 4, 'BDAC', [2, 3]], [[1, 3], 0, 'BDAC', [0, 1]], [[0, 1], 1, 'ABCD', [0, 1]], [[0, 3], 2, 'BADC', [1, 2]], [[2], 1, 'ACBD', [1]],
  ]) {
    const show = texts('A', 'B', 'C', 'D');
    assert.deepEqual(M.moveBlocks(show.timeline.blocks, indices, k), places);
    assert.equal(textsOf(show), order);
  }
});

test('several blocks are removed with the looks on them', () => {
  const show = texts('A', 'B', 'C', 'D'), [, b, c] = show.timeline.blocks;
  show.timeline.looks.invert.push(M.newSegment('invert', b.id, b.id), M.newSegment('invert', c.id, c.id));
  M.removeBlocks(show, [3, 1], lengths8(show));
  assert.equal(textsOf(show), 'AC');
  assert.deepEqual(show.timeline.looks.invert.map(s => s.from.id), [c.id]);
});

test('copies of blocks bring the looks that lie on them', () => {
  const show = texts('A', 'B', 'C'), [a, b, c] = show.timeline.blocks;
  show.timeline.looks.invert.push({...M.newSegment('invert', b.id, b.id), from: {id: b.id, edge: 'start', offset: 2}});
  show.timeline.looks.blink.push(M.newSegment('blink', a.id, c.id));
  const copied = M.copyBlocks(show, [2, 1]);
  assert.equal(copied.blocks.map(x => x.text).join(''), 'BC');
  assert.deepEqual(copied.looks.map(l => l.lane), ['invert']); // the blinking also lies on A
  assert.deepEqual(M.pasteBlocks(show, copied, 3), [3, 4]);
  assert.equal(textsOf(show), 'ABCBC');
  const [, copy] = show.timeline.looks.invert;
  assert.deepEqual([copy.from, copy.to.id], [{id: show.timeline.blocks[3].id, edge: 'start', offset: 2}, show.timeline.blocks[3].id]);
  assert.equal(new Set(show.timeline.blocks.map(x => x.id)).size, 5);
  M.pasteBlocks(show, {blocks: [M.newBlock('text')], looks: [{lane: 'blink', seg: {...M.newSegment('blink'), from: {id: 0}, to: {id: 0}}}]}, 1);
  assert.equal(show.timeline.looks.blink.length, 1); // the one that runs across covers the copy, too
});

test('looks to the ends of the show cover what is pasted there', () => {
  for (const k of [0, 2]) {
    const show = texts('A', 'B');
    show.timeline.looks.blink.push(M.newSegment('blink'));
    M.pasteBlocks(show, {blocks: [M.newBlock('text')], looks: [{lane: 'blink', seg: {...M.newSegment('blink'), from: {id: 0}, to: {id: 0}}}]}, k);
    assert.equal(show.timeline.looks.blink.length, 1);
  }
});

test('a split block shows the same frames, and looks stay', () => {
  const show = texts('A', 'B'), [a] = show.timeline.blocks;
  show.timeline.looks.invert.push(M.newSegment('invert', a.id, a.id));
  M.splitBlock(show, 0, 3);
  assert.deepEqual(show.timeline.blocks.map(b => b.hold), [3, 5, 8]);
  const [seg] = show.timeline.looks.invert;
  assert.deepEqual([seg.from.id, seg.to.id], show.timeline.blocks.slice(0, 2).map(b => b.id));
  assert.ok(M.canSplit(a) && !M.canSplit(M.newBlock('pong')) && !M.canSplit(M.newBlock('text', {motion: 'jump'})));
  const drawing = {...M.newBlock('drawing'), frames: [1, 2, 3].map(() => M.blank())}, drawn = M.newShow([drawing]);
  M.splitBlock(drawn, 0, 1);
  assert.deepEqual(drawn.timeline.blocks.map(b => b.frames.length), [1, 2]);
});

/* ---------- repairs */
test('offers only repairs that resolve a circle', () => {
  const cases = [
    [M.newBlock('text'), M.newBlock('morph'), M.newBlock('hold', {show: 'previous'})],
    [M.newBlock('text'), M.newBlock('wipe'), M.newBlock('push')],
    [M.newBlock('text'), M.newBlock('grains', {way: 'rises'}), M.newBlock('grains', {way: 'falls'})],
    [M.newBlock('hold', {show: 'next'}), M.newBlock('life', {start: 'previous'})],
    [M.newBlock('hold', {show: 'previous'}), M.newBlock('hold', {show: 'previous'})],
    [M.newBlock('morph')],
  ];
  for (const blocks of cases) {
    const [i] = M.conflicts(blocks);
    assert.ok(i >= 0);
    const fixes = M.conflictFixes(blocks, i);
    assert.ok(fixes.length > 0 && new Set(fixes.map(f => f.label)).size === fixes.length);
    for (const fix of fixes) {
      const show = M.newShow(structuredClone(blocks)), at = M.applyFix(show, fix);
      assert.ok(M.conflicts(show.timeline.blocks).length < M.conflicts(blocks).length, fix.label);
      assert.ok(show.timeline.blocks[at]);
    }
  }
  assert.deepEqual(M.conflicts([M.newBlock('text'), M.newBlock('morph'), M.newBlock('text')]), []);
});

test('shortens all blocks by about the same share', () => {
  const blocks = [100, 60, 40].map(hold => M.newBlock('text', {hold}));
  const {changes, frames} = M.shortened(blocks, [100, 60, 40], 100);
  assert.ok(frames <= 100 && frames >= 97);
  assert.deepEqual(changes.map(c => Math.round(c.changes.hold / 10)), [5, 3, 2]);
  assert.deepEqual(M.shortened(blocks, [100, 60, 40], 200).changes, []);
  const drawing = {...M.newBlock('drawing'), frames: [M.blank(), M.patternFromRows(Array(M.H).fill('#'.repeat(M.W)))]};
  assert.deepEqual(M.shortened([drawing], [2], 1).changes, []); // no picture gets lost
  const [change] = M.shortened([M.newBlock('text', {hold: 900})], [INFO.ranges.hold[1]], 50).changes; // stored beyond the range
  assert.equal(change.changes.hold, 50);
});

test('knows whether there is something to undo', () => {
  const h = new M.History();
  assert.ok(!h.canBack());
  h.push('a');
  assert.ok(h.canBack() && !h.canBack(snap => snap === 'a'));
});

test('a timeline can be empty', () => {
  const show = texts('A', 'B');
  show.timeline.looks.blink.push(M.newSegment('blink'));
  M.removeBlocks(show, [0, 1], lengths8(show));
  assert.deepEqual([show.timeline.blocks, show.timeline.looks.blink], [[], []]);
  assert.deepEqual(M.showFromJSON(M.showToJSON(show)).timeline.blocks, []); // also after it was saved
  assert.equal(M.showFromJSON({timeline: {blocks: [{type: 'unknown'}]}}).timeline.blocks.length, 1);
  assert.deepEqual(M.conflicts([]), []);
  assert.deepEqual(M.pasteBlocks(show, M.copyBlocks(texts('C'), [0]), 0), [0]);
});

test('looks of the former style "none" are left out', () => {
  assert.ok(!('none' in INFO.borders) && !('none' in INFO.inversions));
  const looks = {border: [{style: 'none'}, {style: 'solid'}], invert: [{style: 'none'}]};
  const show = M.showFromJSON({timeline: {blocks: [{type: 'text'}], looks}});
  assert.deepEqual([show.timeline.looks.border.map(s => s.style), show.timeline.looks.invert], [['solid'], []]);
});

test('an end of a look stays on the block edge that the user has chosen', () => {
  const blocks = ['text', 'wipe', 'text'].map(t => M.newBlock(t)), spans = spansOf(10, 5, 10), [a, b] = blocks;
  const chosen = {id: a.id, edge: 'start', offset: 12, keep: true};
  assert.deepEqual(M.endMoved(chosen, 'from', blocks, spans, 16), {...chosen, offset: 16}); // not to the nearest edge
  assert.equal(M.anchorFrame({id: b.id, edge: 'end'}, 'from', blocks, spans), 15);
  const nearest = {id: a.id, edge: 'start', offset: 12};
  assert.deepEqual(M.endMoved(nearest, 'to', blocks, spans, 16), {id: b.id, edge: 'end', offset: 1});
  assert.deepEqual(M.endMoved({...chosen, id: 'gone'}, 'to', blocks, spans, 16), {id: b.id, edge: 'end', offset: 1});
  assert.deepEqual(M.endMoved(null, 'to', blocks, spans, 25), {id: blocks[2].id, edge: 'end', offset: 0});

  const show = M.newShow(blocks);
  show.timeline.looks.border.push({...M.newSegment('border'), from: chosen, to: nearest});
  const saved = M.showToJSON(show).timeline.looks.border[0], loaded = M.showFromJSON(M.showToJSON(show)).timeline.looks.border[0];
  assert.deepEqual([saved.from, saved.to], [{block: 0, edge: 'start', offset: 12, keep: true}, {block: 0, edge: 'start', offset: 12}]);
  assert.deepEqual([loaded.from.keep, 'keep' in loaded.to], [true, false]);
});

test('lines, rectangles and fills of the pixel editor', () => {
  assert.deepEqual(M.linePoints([0, 0], [3, 1]), [[0, 0], [1, 0], [2, 1], [3, 1]]);
  assert.deepEqual(M.linePoints([2, 2], [2, 2]), [[2, 2]]);
  assert.deepEqual(M.linePoints([0, 3], [0, 0]), [[0, 3], [0, 2], [0, 1], [0, 0]]);
  const outline = M.rectPoints([2, 1], [0, 3], false);
  assert.equal(outline.length, 8);
  assert.ok(!outline.some(([x, y]) => x === 1 && y === 2)); // the middle stays out
  assert.equal(M.rectPoints([0, 0], [2, 2], true).length, 9);

  const h = M.blank(5); // pictures of the editor are always as high as the display
  h.forEach(r => { r[2] = 1; }); // a wall from top to bottom
  M.floodFill(h, 0, 0, 1);
  assert.ok(h.every(r => r.join('') === '11100'));
  h[4][4] = 1;
  M.floodFill(h, 4, 0, 1); // flows round the single lit pixel
  assert.ok(h.every(r => r.join('') === '11111'));
  M.floodFill(h, 0, 0, 1); // the same value again: nothing to do
  assert.ok(h.every(r => r.join('') === '11111'));
});
