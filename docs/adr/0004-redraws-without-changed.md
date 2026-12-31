# Parts of the page redraw others directly, not only through changed()

Two architecture reviews proposed that the page modules in `studio/web/` ask for every redraw through `changed()` in `app.js`, so that only `app.js` knows the render functions and the cycles between the modules shrink. We decided against it. `changed()` is for a change of the show: it also compiles, saves, rebuilds the playlist and redraws every part of the page. Most direct redraws are not such a change, and the frequent ones must stay cheap:

- the pixel editor calls the lighter `pictureEdited()` while drawing, and redraws its own canvas, so that a stroke stays smooth;
- dragging on the timeline redraws only the timeline, and only when the drag is dropped does the show change (through `edit()`); a cancelled drag or one that ends where it began changes nothing;
- a compile result that arrives updates the playlist, the timeline, the memory and the preview, and the inspector when a block has a problem; the show itself did not change, so nothing is compiled or saved again (`compile.js`);
- opening or closing the block picker redraws the timeline and the inspector; nothing is compiled or saved.

Routing these through `changed()` would compile and save on every one of them, or `changed()` would need an option for each case, which moves the same knowledge into its arguments.

## Consequences

- A module that changes the show calls `edit()` or `changed()`; a module that only shows something new calls the render function of the part it affects.
- If redraws become a source of bugs (a part of the page that does not update), revisit this with a list of the cases above as the test.
