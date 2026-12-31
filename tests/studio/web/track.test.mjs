// Tests of the timeline track's geometry (src/badge_magic/studio/web/track.js).
import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as T from '../../../src/badge_magic/studio/web/track.js';

const seg = (start, length) => ({start, length});

test('frames follow each other after the lane names, and every block encloses its frames', () => {
  const at = T.layout(10, [seg(0, 2), seg(2, 3)], [0], undefined);
  assert.deepEqual(at.frames, [96, 106, 116, 126, 136]);
  assert.deepEqual(at.blocks, [{left: 96, right: 116}, {left: 116, right: 146}]);
  assert.equal(at.end, 146);
  assert.equal(at.ghost, null);
});

test('a badge message after the first starts after a gap', () => {
  const at = T.layout(10, [seg(0, 2), seg(2, 2)], [0, 2], undefined);
  assert.deepEqual(at.frames, [96, 106, 126, 136]);
  assert.deepEqual(at.blocks[1], {left: 126, right: 146});
});

test('a block whose frames are not computed yet gets a fixed width', () => {
  const at = T.layout(10, [seg(0, 2), null], [0], undefined);
  assert.deepEqual(at.blocks[1], {left: 116, right: 116 + T.WAITING_W});
});

test('the block picker leaves room where the new block will go', () => {
  const middle = T.layout(10, [seg(0, 1), seg(1, 1)], [0], 1);
  assert.deepEqual(middle.ghost, {left: 106, right: 106 + T.GHOST_W});
  assert.equal(middle.blocks[1].left, 106 + T.GHOST_W);
  const end = T.layout(10, [seg(0, 1)], [0], 1);
  assert.deepEqual(end.ghost, {left: 106, right: 106 + T.GHOST_W});
});

test('places on the track lead to frames and boundaries', () => {
  const at = T.layout(10, [seg(0, 2), seg(2, 2)], [0, 2], undefined); // frames at 96 106 | gap | 126 136
  assert.equal(T.frameX(at, 2), 126);
  assert.equal(T.frameX(at, 2, true), 116); // the right side of frame 1, before the gap
  assert.equal(T.frameX(at, 4), 146); // the end of the last frame
  assert.deepEqual(T.spanBox(at, 1, 3), {left: 106, right: 136});
  assert.equal(T.boundaryX(at, 1), 126);
  assert.equal(T.boundaryX(at, 2), 146);
  assert.equal(T.frameUnder(at, 50), 0);
  assert.equal(T.frameUnder(at, 110), 1);
  assert.equal(T.frameUnder(at, 500), 3);
  assert.equal(T.boundaryNear(at, 104), 1);
  assert.equal(T.boundaryNear(at, 125), 2);
});

test('boxes become styles, and narrow boxes say so', () => {
  assert.equal(T.place({left: 10, right: 50}), 'style="left:11px;width:38px"');
  assert.equal(T.sizeClass({left: 0, right: 20}), 'tiny');
  assert.equal(T.sizeClass({left: 0, right: 60}), 'narrow');
  assert.equal(T.sizeClass({left: 0, right: 200}), '');
});
