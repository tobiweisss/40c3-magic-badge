/* The geometry of the timeline track: where its frames and blocks are, in pixels from its left side.
 * One layout places the badge messages, the blocks, the frames and the look lanes, so every block encloses
 * its own frames and everything scrolls together. Pure: app.js draws the track from it. */

export const ZOOMS = [14, 26, 48, 70, 92], NORMAL_ZOOM = 48; // width of a frame; its picture is 4 pixels narrower
export const WAITING_W = 110, MESSAGE_GAP = 10; // WAITING_W: a block whose frames are not computed yet
export const GHOST_W = 120; // where a new block will go while the picker is open
export const GUTTER = 96; // room on the left for the names of the look lanes

/** Places on the track. `segments`: for each block its compiled segment ({start, length}), or null while its
 * frames are not computed; `messageStarts`: the first frames of the badge messages, which get a gap before them;
 * `ghostAt`: the place where the block picker will insert a block, if it is open.
 * Returns {fw, frames: left side of each frame, blocks: {left, right} of each block, ghost: {left, right} | null, end}. */
export function layout(fw, segments, messageStarts, ghostAt) {
  const starts = new Set(messageStarts);
  const at = {fw, frames: [], blocks: [], ghost: null, end: GUTTER};
  const leaveRoom = i => { if (ghostAt === i) { at.ghost = {left: at.end, right: at.end + GHOST_W}; at.end += GHOST_W; } };
  segments.forEach((seg, i) => {
    leaveRoom(i);
    const left = at.end;
    if (!seg?.length) { at.end += WAITING_W; at.blocks[i] = {left, right: at.end}; return; }
    for (let f = seg.start; f < seg.start + seg.length; f++) {
      if (at.end > GUTTER && starts.has(f)) at.end += MESSAGE_GAP;
      at.frames[f] = at.end;
      at.end += fw;
    }
    at.blocks[i] = {left: at.frames[seg.start], right: at.end};
  });
  leaveRoom(segments.length);
  return at;
}

export const placeCss = ({left, right}) => `left:${left + 1}px;width:${Math.max(2, right - left - 2)}px`;
export const place = box => `style="${placeCss(box)}"`;
export const sizeClass = ({left, right}) => (right - left < 34 ? 'tiny' : right - left < 84 ? 'narrow' : '');

/** The place of boundary k on the track: the start of block k, or the end of the last block. */
export function boundaryX(at, k) {
  const n = at.blocks.length;
  return k < n ? at.blocks[k].left : at.blocks[n - 1].right;
}
/** Where frame boundary f is on the track: the left side of frame f, or with `right` the right side of the one before. */
export const frameX = (at, f, right = false) => ((right && f > 0) || at.frames[f] === undefined ? at.frames[f - 1] + at.fw : at.frames[f]);
export const spanBox = (at, a, b) => ({left: frameX(at, a), right: frameX(at, b, true)});
/** The frame boundary nearest to a place on the track. */
export function boundaryNear(at, x) {
  let best = 0;
  for (let f = 1; f <= at.frames.length; f++) if (Math.abs(frameX(at, f) - x) < Math.abs(frameX(at, best) - x)) best = f;
  return best;
}
/** The frame at a place on the track, or the nearest one. */
export function frameUnder(at, x) {
  const next = at.frames.findIndex(left => left > x);
  return Math.max(0, (next < 0 ? at.frames.length : next) - 1);
}
