// Tests of the web app's show model (src/badge_magic/web/model.js). Run by tests/test_web_model.py,
// which hands over the server's /api/info in the file named by BADGE_INFO.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import * as M from '../../src/badge_magic/web/model.js';

const INFO = JSON.parse(readFileSync(process.env.BADGE_INFO, 'utf8'));
M.init(INFO);

test('takes the size of the display from the server', () => {
  assert.equal(M.W, INFO.width);
  assert.equal(M.H, INFO.height);
  assert.deepEqual([M.blank().length, M.blank()[0].length], [INFO.height, INFO.width]);
});

test('new clips have the defaults of the server', () => {
  for (const type of Object.keys(INFO.clipInfo)) {
    const c = M.newClip(type);
    assert.equal(c.type, type);
    assert.equal(c.transition.type, 'cut');
    for (const [k, v] of Object.entries(INFO.clipDefaults[type])) {
      if (k !== 'seed' || type === 'life') assert.deepEqual(c[k], v); // a new game gets its own seed
    }
  }
  const a = M.newClip('text'), b = M.newClip('text');
  assert.notEqual(a.id, b.id);
  a.text = 'changed';
  assert.equal(M.newClip('text').text, INFO.clipDefaults.text.text); // defaults are copied, not shared
});

test('every new game plays differently', () => {
  for (const type of ['pong', 'snake', 'generator']) {
    const a = M.newClip(type), b = M.newClip(type);
    assert.match(a.seed, /^\d+$/);
    assert.notEqual(a.seed, b.seed);
  }
});

test('new transitions take their length from the server', () => {
  assert.equal(M.newTransition('juggle').frames, INFO.transitionFrames.juggle);
  assert.equal(M.newTransition('cut').frames, 4);
});

test('a project survives saving and loading', () => {
  const p = M.newProject();
  const life = M.newClip('life');
  life.grid[3][5] = 1;
  const drawing = M.newClip('drawing');
  drawing.frames = [M.blank(), M.blank()];
  drawing.frames[1][0][0] = 1;
  const ticker = Object.assign(M.newClip('ticker'), {custom: true, image: [[1, 0, 1], ...Array(INFO.height - 1).fill([0, 0, 0])]});
  p.show.timeline.clips.push(life, drawing, ticker);
  p.show.timeline.loop = M.newTransition('morph');
  Object.assign(p.show, {speed: 6, brightness: 50, blink: true, messages: 'manual'});
  const again = M.deserialize(M.serialize(p));
  assert.deepEqual(again, p);
});

test('the former borders become dashes with their settings', () => {
  const {settings} = INFO.borderPresets.chase, c = M.clipFromJSON({type: 'text', border: 'chase', invert: 'blink'});
  assert.equal(c.border, 'dashes');
  for (const [k, v] of Object.entries(settings)) assert.equal(c[k], v);
  assert.deepEqual(Object.keys(M.lookOf(c)), Object.keys(INFO.lookDefaults));
  assert.equal(M.clipFromJSON({type: 'text', border: 'ants', border_dash: 7}).border_dash, 7);
  assert.equal(M.clipFromJSON({type: 'text', border: 'solid'}).border, 'solid');
});

test('pauses of older projects keep their look', () => {
  const follows = o => { const c = M.clipFromJSON({type: 'hold', ...o}); return [c.follow_border, c.follow_invert]; };
  assert.deepEqual(follows({border: 'solid'}), [false, false]);
  assert.deepEqual(follows({show: 'next'}), [true, true]);
  const c = M.clipFromJSON({type: 'hold', show: 'next', invert: 'solid', inverted: false});
  assert.deepEqual([c.follow_border, c.follow_invert, c.invert, 'inverted' in c], [true, false, 'none', false]);
  assert.deepEqual(follows({follow_border: true}), [true, false]);
  assert.equal(M.newClip('hold').follow_border, true); // new ones have the look of the clip that they show
});

test('steps through frames and clips', () => {
  assert.deepEqual([M.stepFrame(4, 1, 5), M.stepFrame(0, -1, 5), M.stepFrame(2, 1, 5), M.stepFrame(0, 1, 0)], [0, 4, 3, 0]);
  const segments = [{start: 0, length: 4}, {start: 4, length: 0}, {start: 4, length: 3}, {start: 7, length: 2}];
  assert.deepEqual([0, 5, 8].map(f => M.stepSegment(segments, f, 1)), [4, 7, 0]);
  assert.deepEqual([8, 7, 5, 0].map(f => M.stepSegment(segments, f, -1)), [7, 4, 4, 7]);
  assert.equal(M.stepSegment([], 3, 1), 0);
});

test('scrolling texts that follow their text are saved without picture', () => {
  const c = M.newClip('ticker');
  assert.equal('image' in M.clipToJSON(c), false);
  assert.deepEqual(M.clipFromJSON(M.clipToJSON(c)).image, M.blank(1, INFO.height));
});

test('loads shows exported for the command line, and bare timelines', () => {
  const timeline = {clips: [{type: 'hold', frames: 3}], loop: null};
  assert.equal(M.deserialize(JSON.stringify({speed: 7, timeline})).show.speed, 7);
  assert.equal(M.deserialize(JSON.stringify(timeline)).show.timeline.clips[0].frames, 3);
  assert.throws(() => M.deserialize('{"slots": []}'), /not a Badge Studio project/);
});

test('repairs what does not fit', () => {
  const [lo, hi] = INFO.ranges.speed;
  const clips = Array.from({length: INFO.maxClips + 5}, () => ({type: 'hold'}));
  const s = M.showFromJSON({speed: 99, brightness: 33, messages: 'odd', timeline: {clips: [...clips, {type: 'nope'}, null]}});
  assert.equal(s.speed, hi);
  assert.equal(M.showFromJSON({speed: -5}).speed, lo);
  assert.equal(s.brightness, 100);
  assert.equal(s.messages, 'auto');
  assert.equal(s.timeline.clips.length, INFO.maxClips);
  assert.equal(M.showFromJSON({}).timeline.clips[0].type, 'text'); // never empty
  const broken = M.clipFromJSON({type: 'life', grid: ['01']});
  assert.deepEqual(broken.grid, M.blank());
  assert.deepEqual(M.clipFromJSON({type: 'drawing', frames: [['1']]}).frames, [M.blank()]);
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

test('scrolling texts take as long as the badge needs', () => {
  const c = Object.assign(M.newClip('ticker'), {image: M.blank(56, INFO.height), speed: 4});
  assert.ok(Math.abs(M.tickerSeconds(c) - (56 + INFO.width) / INFO.scrollPps[3]) < 1e-9);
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

test('names of rising transitions', () => {
  assert.equal(M.transName('rise_snow'), `Rise: ${INFO.transitionInfo.rise_snow[1]}`);
  assert.equal(M.transName('wipe'), INFO.transitionInfo.wipe[1]);
});
