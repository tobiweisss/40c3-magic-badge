// Prints what rules of the editor (web/model.js) say, for tests/studio/test_editor_parity.py: reads the server's /api/info
// from the file named by BADGE_INFO and {rule, ...} from stdin.
//   {rule: "lookSpan", blocks, spans, segments}: [{start, length}] for each look segment
//   {rule: "conflicts", shows: [blocks]}: for each show the blocks whose next block waits for them in a circle
//   {rule: "opened", files: [{ledColor, show}]}: each show as the editor saves it after opening it (as /api/open hands it over)
import {readFileSync} from 'node:fs';
import * as M from '../../../src/badge_magic/studio/web/model.js';

M.init(JSON.parse(readFileSync(process.env.BADGE_INFO, 'utf8')));
const ask = JSON.parse(readFileSync(0, 'utf8'));
const answers = {
  lookSpan: ({blocks, spans, segments}) => segments.map(seg => M.lookSpan(seg, blocks, spans)),
  conflicts: ({shows}) => shows.map(blocks => M.conflicts(blocks)),
  opened: ({files}) => files.map(file => M.showToJSON(M.projectFrom(file).show)),
};
process.stdout.write(JSON.stringify(answers[ask.rule](ask)));
