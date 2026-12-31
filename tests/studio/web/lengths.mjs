// Prints what the editor's withLength() predicts, for tests/studio/test_lengths.py: reads the server's /api/info from
// the file named by BADGE_INFO and [{block, now, target}] from stdin, and prints [{changes, frames, about, note}].
import {readFileSync} from 'node:fs';
import * as M from '../../../src/badge_magic/studio/web/model.js';

M.init(JSON.parse(readFileSync(process.env.BADGE_INFO, 'utf8')));
const cases = JSON.parse(readFileSync(0, 'utf8'));
// The editor holds the frames of a drawing as grids of numbers; shows have them as rows of '0'/'1'.
const grids = frames => frames.map(rows => rows.map(row => [...row].map(Number)));
const rows = frames => frames.map(grid => grid.map(row => row.join('')));
process.stdout.write(JSON.stringify(cases.map(({block, now, target}) => {
  const r = M.withLength(block.type === 'drawing' ? {...block, frames: grids(block.frames)} : block, now, target);
  return block.type === 'drawing' ? {...r, changes: {...r.changes, frames: rows(r.changes.frames)}} : r;
})));
