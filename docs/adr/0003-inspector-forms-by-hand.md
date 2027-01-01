# The inspector's forms stay written by hand

An architecture review proposed building the editor's forms for blocks from the settings schema, so that a new kind of block would need no JavaScript. We tried it as declared forms in `kinds.py` (labels and units per setting, the form built from the schema) and dropped it. The existing forms show settings only when others make them matter (e.g. "Who misses" only when a game ends with a miss), change labels and hints with the settings, use several groups, and have buttons of their own (Game of Life's start picture); declaring that would need a small form language of conditions, groups and hints, and Text and Game of Life would stay hand-written anyway. Declared forms without those would have served only a kind of block that does not exist, while new effects and transitions already need no form code: their options are built from their settings.

## Consequences

- A new kind of block gets its form in `studio/web/inspector.js` (`blockFields`).
- If a new kind with a simple form comes along, declared forms can be built then, fitted to that kind; Pause, Pong and Snake are the existing kinds that could follow, once the forms can express conditions and hints per choice.
- This happened for the simulations whose settings are all choices, whole numbers or switches (Breakout, Tetris, Dino run, Sorting, Maze): they declare them as `OPTIONS`, like effects and transitions, the catalogue has their labels, hints and conditions, and `simulationFields` builds one form for all of them. Pong, Snake and Game of Life keep their forms.
