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
  for (const type of ['pong', 'snake', 'generator', 'juggle', 'sand']) {
    const a = M.newBlock(type), b = M.newBlock(type);
    assert.notEqual(a.seed, b.seed);
  }
  assert.ok(M.isTransition(M.newBlock('rise_snow')) && !M.isTransition(M.newBlock('hold')));
});

test('names of transitions say what they do', () => {
  assert.equal(M.blockName('rise_snow'), `Rise: ${INFO.blockInfo.rise_snow.name}`);
  assert.equal(M.blockName('snow'), `Collapse: ${INFO.blockInfo.snow.name}`);
  assert.equal(M.blockName('wipe'), INFO.blockInfo.wipe.name);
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
  blocks.push(M.newBlock('sand'), life, drawing);
  const looks = p.show.timeline.looks;
  looks.border.push(M.newSegment('border', blocks[1].id, blocks[2].id));
  looks.invert.push(Object.assign(M.newSegment('invert'), {style: 'blink'}));
  looks.blink.push(M.newSegment('blink', blocks[3].id));
  looks.border[0].to.offset = -2;
  Object.assign(p.show, {speed: 6, brightness: 50, messages: 'manual'});
  const again = M.deserialize(M.serialize(p));
  const withoutIds = s => JSON.parse(JSON.stringify(M.showToJSON(s)));
  assert.deepEqual(withoutIds(again.show), withoutIds(p.show));
  assert.deepEqual(again.show.timeline.blocks.map(b => b.id), blocks.map(b => b.id));
  assert.equal(again.show.timeline.looks.border[0].from.id, blocks[1].id); // attached to the same blocks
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
  const s = showOf('text', 'sand', 'juggle', 'text'), blocks = s.timeline.blocks;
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
  const s = showOf('text', 'sand', 'juggle', 'rise_sand', 'text'), blocks = s.timeline.blocks;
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

test('loads shows exported for the command line, and bare timelines', () => {
  const timeline = {blocks: [{type: 'hold', frames: 3}], looks: {border: [{style: 'solid', from: {block: 0}}]}};
  const loaded = M.deserialize(JSON.stringify({speed: 7, timeline})).show;
  assert.equal(loaded.speed, 7);
  assert.deepEqual(loaded.timeline.looks.border[0].from, {id: loaded.timeline.blocks[0].id, edge: 'start', offset: 0});
  assert.equal(M.deserialize(JSON.stringify(timeline)).show.timeline.blocks[0].frames, 3);
  assert.throws(() => M.deserialize('{"slots": []}'), /not a Badge Studio project/);
  assert.throws(() => M.deserialize('{"show": {"timeline": {"clips": []}}}'), /not a Badge Studio project/); // the former format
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
  const segments = [{start: 0, length: 4}, {start: 4, length: 3}, {start: 7, length: 2}];
  assert.deepEqual([0, 5, 8].map(f => M.stepSegment(segments, f, 1)), [4, 7, 0]);
  assert.deepEqual([8, 7, 5, 0].map(f => M.stepSegment(segments, f, -1)), [7, 4, 4, 7]);
  assert.equal(M.stepSegment([], 3, 1), 0);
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
  assert.deepEqual(['pong', 'generator', 'dissolve', 'glitch', 'sand', 'rise_snow'].map(t => random(t)), Array(6).fill(true));
  assert.deepEqual(['text', 'drawing', 'hold', 'wipe', 'rain', 'iris'].map(t => random(t)), Array(6).fill(false));
  assert.ok(random('text', {motion: 'glitch'}) && random('wipe', {edge: 'soft'}));
  assert.ok(random('rain', {by: 'grains'}) && random('rain', {start: 'random'}));
});
