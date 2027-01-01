<div align="center">

# 40c3 Magic Badge

**Animated shows for the Badge Magic LED name badge, built in your browser.**<br>
Text, games, effects and transitions, uploaded over USB or Bluetooth with the stock firmware: no flashing.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-3776ab.svg)
[![uv](https://img.shields.io/badge/runs%20with-uv-de5fe9.svg)](https://docs.astral.sh/uv/)
![Stock firmware](https://img.shields.io/badge/firmware-stock-ff3b30.svg)

<img src="docs/images/collapse-and-rise.gif" alt="A text collapses into sand, the grains juggle, and the next text rises from the pile" width="480">

[Getting started](#getting-started) · [Badge Studio](#badge-studio) · [Command line](#command-line) · [Contributing](#contributing)

</div>

---

A small fun project, started during [40C3](https://events.ccc.de/congress/2026/infos/startpage.html), the 40th Chaos Communication Congress: do more with a [Badge Magic](https://badgemagic.fossasia.org) LED name badge (11×44 pixels) than the Android app offers. **Badge Studio**, a web app on your own computer, lets you build animated shows out of text, games, effects and transitions, and uploads them to the badge.

<p align="center">
  <img src="docs/images/badge-studio.png" alt="Badge Studio: the preview of the badge, the timeline with blocks and look lanes, and the settings of the selected block">
</p>

## Getting started

You need [uv](https://docs.astral.sh/uv/) (it brings Python ≥ 3.14 along) and a Badge Magic badge (USB ID `0416:5020`; over Bluetooth it advertises as `LSLED`).

1. Start Badge Studio:

   ```sh
   uv run badge-web
   ```
2. Open <http://127.0.0.1:8000>.
3. Pick a ready-made show from the *File* menu, or start your own.
4. Click **Upload to badge**.

**USB:** use a data cable. On Linux, allow your user to access the badge once, then plug it in again:

```sh
sudo cp udev/99-badge-magic.rules /etc/udev/rules.d/
sudo udevadm control --reload
```

**Bluetooth:** Linux with BlueZ, or another OS that [bleak](https://github.com/hbldh/bleak) supports. Press the badge button when Badge Studio asks for it: the badge is only visible for a few seconds.

## Badge Studio

You build one **show**: a row of **blocks** on a timeline, with **look lanes** below them. The show loops: after the last block comes the first. The preview above the timeline plays it as the badge will.

<table>
  <tr>
    <td align="center"><img src="docs/images/party.gif" alt="Fireworks, a bouncing text and an equalizer" width="260"><br><sub>Party</sub></td>
    <td align="center"><img src="docs/images/arcade.gif" alt="Pong and Snake that play themselves" width="260"><br><sub>Arcade</sub></td>
    <td align="center"><img src="docs/images/glider-gun.gif" alt="Conway's Game of Life: a glider gun" width="260"><br><sub>Glider gun</sub></td>
  </tr>
</table>

### Blocks

| Block | What it does |
| --- | --- |
| **Text** | Four fonts, letter gap and an outline (solid, marching ants, blinking). It stands still, scrolls, is typed, its letters run in and out, jump, bob in a wave or glitch now and then, or single pixels jump out of them. A second text can take turns with the first, or be a second line. |
| **Drawing** | Your own frames, drawn pixel by pixel, with lines, rectangles, fill, stamps and text. |
| **Game of Life** | From your own or a random start picture, from the last picture of the block before, or one of three streams of gliders. Several generations per frame, or backwards. |
| **Pong and Snake** | Games that play themselves. Optionally a player fails shortly before the end of the block, and the loser blinks. |
| **Breakout** | The ball eats the picture before pixel by pixel, or a text, or a wall, and is done just when the block ends. Or the paddle misses it. |
| **Tetris** | For a badge that is held upright: the board lies on its side. An endless game that loops, one that is won (from an empty board to an empty board), or one that is lost (the pieces pile up to the top). At the top you see the next piece. |
| **Dino run** | The dinosaur of the offline browser jumps over cacti and ducks under birds, in a seamless loop or until it runs into one. |
| **Sorting** | Bars that get sorted by one of eight algorithms, from quicksort to bubble sort. |
| **Maze** | A maze that builds itself in front of your eyes, and then somebody finds the way through. Either the walls are lit or the ways. |
| **Effects** | Matrix rain, fireworks, a starfield, an equalizer, eyes that look around and blink, a Nyan cat and other animals that cross the display. Each loops without a jump. |
| **Sand and snow** | The picture before collapses into a pile, or the next picture rises from its pile. Fast sand, slow sand or snow, with wind if you like. |
| **Transitions** | Wipe, push, dissolve, morph, juggle (the pixels hop to their new places), blinds, iris, flash, glitch, or letter rain. Most have settings, e.g. the edge of a wipe: straight, jagged, soft, an arrow, or Pac-Man, who eats the old picture. |
| **Pause** | Holds how the block before ended, or how the block after begins. |

Transitions, sand and snow take their pictures from the blocks next to them (the marks < and > on a block show which), so they can follow each other directly: text, sand collapse, juggle, sand rise and back to the text needs no pauses in between.

Texts, simulations and effects can keep up to 3 pixels away from the edge (the **playing field**), for example to leave room for a border. Whatever is random in a block is decided by its **seed**: the same seed and settings always give the same animation, and *Shuffle* takes a new one.

### Look lanes

A **border** (solid, moving dashes, blinking, on some or all sides), **inversion** (always, blinking, a sweeping band) and **blinking** of the whole display. A look covers the whole show, some blocks or some frames, stays with its blocks when they move, and runs on smoothly across them. A transition can *take the looks along*, so a border falls with the sand.

### Working with the timeline

| To | Do |
| --- | --- |
| Add a block | Click + between two blocks (or press A) and pick one in the panel on the right |
| Move blocks | Drag them, or Ctrl+Shift+Left/Right |
| Change a block's length | Drag its right end, or type it in the panel on the right |
| Add a look | Drag across a lane, or click it to cover one block; drag the look or its ends to change it |
| Select several blocks | Ctrl+click, Shift+click, Ctrl+A; then move, copy (Ctrl+C, Ctrl+V), duplicate (Ctrl+D), loop or delete them together |
| Play and step | Space; the arrow keys step through frames, with Ctrl through blocks |
| Everything else | Right-click a block, a look or a lane (or Shift+F10), e.g. to split a block at a frame |
| Undo and redo | Ctrl+Z, Ctrl+Shift+Z |

Problems that prevent the upload are shown above the timeline, with a button that repairs them, e.g. *Fit to badge* when the show is too long. The show's speed and brightness are set below the timeline. If the preview runs faster or slower than your badge, open *Preview faster or slower than the badge?* and tap along with it.

### Uploading and show files

**Upload to badge** sends the show over USB if the badge is plugged in, else over Bluetooth; the menu next to the button chooses one of them, or a certain badge. Your show is kept in the browser. The *File* menu exports and imports **show files** (`{"version": 1, "ledColor": ..., "show": {...}}`), which the command line plays as well.

> [!TIP]
> **Long shows.** A badge message holds at most 42 frames, so longer shows are split into several messages automatically. Press the badge button until it briefly shows `M1-8`: then it plays the messages one after the other without a pause, and the split is invisible.

> [!NOTE]
> A whole show must fit into 8 KB, about 123 frames. Long scrolling texts need many of them: every frame is drawn by Badge Studio, the badge's own scrolling is not used.

## Command line

Everything Badge Studio uploads can also be sent from the terminal:

```sh
uv run badge show badge-show.json               # a show file exported from Badge Studio
uv run badge text "Hello" --motion jump --border ants
uv run badge text "Hello" --collapse sand_slow --rise snow
uv run badge life crossing --brightness 50      # or gun, squadron, opposing; without one a random start
uv run badge text "Hello" --dry-run             # preview in the terminal, no upload
```

`uv run badge --help` and `uv run badge text --help` (or `life`, `show`) list all options, e.g. speed, brightness, borders, inversion, and USB or Bluetooth.

## Contributing

Contributions and feature requests are welcome: open an [issue](https://github.com/tobiweisss/40c3-magic-badge/issues) with your idea, or a pull request.

- Run the tests with `uv run pytest` (it also runs the JavaScript tests in `tests/studio/web`, if node is installed). The tests are laid out like the code in `src/badge_magic`.
- [CONTEXT.md](CONTEXT.md) explains the words used in the code (block, look lane, playing field, ...), and [docs/adr](docs/adr) the main design decisions.
- A new effect or transition needs no JavaScript: declare its settings in `show/settings.py`, draw it in a new file in `drawing/effects/` or `drawing/transitions/`, and give its options labels in `studio/catalogue.py`; Badge Studio builds its options from them. The same goes for a simulation whose settings are all choices, whole numbers or switches. Every kind of block is declared in `show/kinds.py`.

<details>
<summary><b>Project layout</b></summary>

```
src/badge_magic/
  cli.py            `badge` command
  device/           talking to the badge
    protocol.py       the badge's data format: the payload of messages
    ble.py, usb.py    uploads over Bluetooth (paced) and USB
    uploader.py       getting a payload onto the badge: USB or Bluetooth, waiting, retries
  drawing/          how frames are drawn
    picture.py        the display, pictures and the playing field
    seeds.py          how a seed decides what is random
    font.py           bitmap fonts
    text.py           text blocks: letters laid out in a font, and how they move
    transitions/      one file per kind: the plain ones (wipe, push, morph, ...), sand and snow, juggle, letter rain
    glitches.py       glitching texts and the glitch transition
    looks.py          look lanes: border, inversion, blink, and a text's outline
    patterns.py       Game of Life, glider scenes
    sorting.py        sorting algorithms at work
    maze.py           a maze that builds itself and is solved
    games/            games that play themselves, one file each: Pong, Snake, Breakout, Tetris, the dinosaur
    effects/          Matrix rain, starfield and fireworks (particles), equalizer, eyes, the Nyan cat, animals
  show/             a show: its file, its settings, and how it becomes frames
    showfile.py       the show file shared by Badge Studio and the command line: format version, opening it
    settings.py       the settings of every block and look, and parsing a show
    kinds.py          every kind of block: its name, which neighbours it takes, when its seed matters, how it draws
    timeline.py       resolves what each block takes from its neighbours: blocks and look lanes -> frames
    compile.py        a show -> frames, badge messages and the exact payload
  studio/           Badge Studio
    server.py         `badge-web` backend (FastAPI)
    catalogue.py      options, labels, limits and defaults that Badge Studio offers
    samples.py        ready-made shows and the previews in the block picker
    web/              the frontend (plain HTML/CSS/JS modules, no build step)
      model.js          the show model without the page: blocks, looks, saving, undo, timing
      api.js            every request to the server
      track.js          where frames and blocks are on the timeline track
      editor.js         the pixel editor
      menu.js           right-click menus and the menus of buttons
      thumbs.js         the small animations in the block picker and the ready-made shows
      state.js          the page's state: the show, selection, clipboard, names from the server, saving, undo
      compile.js        asking the server for the frames, and the memory and frame budget
      preview.js        the LEDs, the preview of the badge and playback
      timeline.js       drawing the timeline: blocks, frames, look lanes, playhead, zoom
      timeline-input.js dragging blocks, their ends, looks and the playhead
      edit.js           selecting, moving, copying, adding and deleting blocks and looks
      picker.js         the block picker
      inspector.js      the settings of the selected block
      look-panel.js     the settings of the selected look
      context-menus.js  right-click menus
      files.js          the File menu: import, export, ready-made shows
      timing.js         timing the badge's speed
      keys.js           keyboard shortcuts
      upload.js         choosing the badge and uploading
      app.js            what happens after a change, and starting the page
tests/              uv run pytest
udev/               USB access on Linux
docs/               ADRs and the pictures of this README
```

</details>

## Credits

The data format follows FOSSASIA's [led-name-badge-ls32](https://github.com/fossasia/led-name-badge-ls32) and the [Badge Magic app](https://github.com/fossasia/badgemagic-app).

## License

[MIT](LICENSE)
