# 40c3 Magic Badge

Do more with a [Badge Magic](https://badgemagic.fossasia.com) LED name badge (11×44 pixels) than the Android app offers: Conway's Game of Life, jumping letters, text that collapses into sand and rises again, and a web editor for your own animations. Everything is uploaded over USB or Bluetooth Low Energy with the **stock firmware**: no flashing.

## Requirements

- For Bluetooth: Linux with BlueZ (or another OS supported by [bleak](https://github.com/hbldh/bleak))
- For USB: a data cable. On Linux, allow your user to access the badge once, then plug it in again:

  ```sh
  sudo cp udev/99-badge-magic.rules /etc/udev/rules.d/
  sudo udevadm control --reload
  ```
- [uv](https://docs.astral.sh/uv/) and Python ≥ 3.14
- A Badge Magic badge (USB ID `0416:5020`; over Bluetooth it advertises as `LSLED`)

## Quick start

### Web app (Badge Studio)

```sh
uv run badge-web
```

Open <http://127.0.0.1:8000>. You build one **show**: a row of **blocks**, with **look lanes** below them. The show loops: after the last block comes the first.

- **Content blocks**
  - *Text:* four fonts, letter gap, outline (solid, marching ants, blinking). It stands still, scrolls, is typed, the letters run in and out or jump one after the other, single pixels jump out of them, the letters bob in a wave, or glitch now and then. A second text can take turns with the first, or be a second line (in the small font). Long scrolling texts need many frames; the badge's own scrolling is not used.
  - *Drawing:* your own frames
  - *Effects:* Matrix rain, fireworks, a starfield (warp or sideways), or an equalizer. Each loops without a jump; amount, tempo and a few more settings are yours to choose. Fireworks can mix bursts of different sizes, and begin and end on a dark display.
  - *Eyes* that look around and blink: human, cute, a cat's, a robot's, hearts, angry or sleepy.
  - *Nyan cat* and other *animals:* a cat, dog, bunny, duck, fish, bird or snail. They cross the display, or stay in the middle while the world moves past.
- **Simulations**
  - *Game of Life:* from your own or a random start picture, from the last picture of the block before, or one of three streams of gliders that never collide. It can show several generations per frame and play backwards.
  - *Pong* and *Snake:* games that play themselves. Optionally the player fails shortly before the end of the block (a paddle misses, the snake crashes) and the loser blinks. The same seed always plays the same game.
  - *Sand and snow:* the picture before collapses into a pile, or the next picture rises from its pile. It is made of fast sand, slow sand or snow. You choose what falls or appears first, how much snow stays, and whether wind blows it to one side.
- **Between blocks**
  - *Pause:* holds how the block before ended, or how the block after begins.
  - *Transition:* add one, then choose its kind: wipe, push, dissolve, morph, juggle (the pixels hop to their new places), blinds, iris, flash, glitch, or letter rain (the new letters fall from above into their places). Most have settings, e.g. the shape of an iris, the path of morphing pixels, or how high, in which order and how often juggled pixels hop and bounce. A wipe can have a straight, diagonal, jagged or soft edge, or be an arrow, a chevron or Pac-Man, who eats the old picture; all of them face the direction of the wipe. The edge can be invisible, a line or solid, with a gap of your choice around it. Up and down there are four Pac-Men, which can also take turns in going up and down.

  Transitions, like sand and snow, take their pictures from the blocks next to them (the marks < and > on the block show which), so transitions can follow each other directly, as long as there is a picture to go to. Text, sand collapse, juggle, sand rise and back to the text needs no pauses in between. If blocks wait for each other in a circle (for example a wipe straight into a collapse), the block is marked and the upload is blocked.
- **Playing field:** texts, games, effects, sand and snow, and juggling can keep 0 to 3 pixels away from the edge, for example to leave room for a border.
- **Look lanes:** a border (solid, moving dashes, blinking), inversion (always, blinking, sweeping band) and blinking of the whole display. A look is shown on the whole show, on some blocks, or on some frames; it stays with its blocks when they move or change their length. For a look on some frames, two pins in the timeline show which block edge each end moves with: the nearest one, or another one that you drag the pin to. The look runs on smoothly across the blocks. You choose the length, gap, direction and speed of the dashes (marching ants and chasing lines are presets), on which sides the border appears (e.g. only top and bottom, around a scrolling text), and how fast things blink and sweep. A transition can *take the looks along*, so a border falls with the sand.
- **Seeds:** whatever is random in a block (games, effects, glitches, falling grains, ...) is decided by its seed, which you can see and edit. The same seed and settings always give the same animation, so note it down to get a certain one again; *Shuffle* takes a new one.
- **Whole show:** speed, brightness
- **Preview speed:** the published frame rates are rough. If your badge plays faster or slower, open *Preview faster or slower than the badge?* below the timeline and tap along with the badge; the preview then uses the measured speed.

The timeline shows the blocks, each with its frames, below the badge messages that they are stored in, and the look lanes below the frames. Drag blocks to rearrange them (or press Ctrl+Shift+Left or Right), or the right end of a block to change how long it lasts (or type its length in the panel on the right). Click + between two blocks (or press A) and pick a block in the panel on the right; a dashed block shows where it will go. Drag across a lane to add a look on those frames, or click to cover one block. Drag a look to move it, or its ends to any frame; hold Shift to cover whole blocks. Drag the handle of the playhead to move through the show, or click a frame to stop there. Space plays and pauses, the arrow keys step through the frames, with Ctrl through the blocks, and Del deletes the selected blocks or look. Settings of the whole show are below the timeline.

- **Several blocks:** Ctrl+click adds a block to the selection, Shift+click selects all up to it, Ctrl+A selects every block. You can then move, copy (Ctrl+C, Ctrl+V), duplicate (Ctrl+D), loop or delete them together, or give them all the same length; blocks of the same kind can also share their other settings. Looks that lie on copied blocks come along.
- **Right-click** a block, a look or an empty spot in a lane (or press Shift+F10) for everything else, such as splitting a block at a frame or a look over the whole show.
- **Undo and redo** with the two arrows next to the play button (Ctrl+Z, Ctrl+Shift+Z).
- **Problems** that prevent the upload are shown above the timeline, with a button that repairs them: *Fit to badge* shortens all blocks by about the same share, *Fix it* resolves a circle of waiting blocks, and *Other ways* offers alternatives.
- **File menu:** ready-made shows to open or to add to yours, starting over, and importing and exporting show files. A show file is `{"version": 1, "ledColor": ..., "show": {...}}`; the command line plays the same files (`badge show`).

Click **Upload to badge**: if the badge is plugged in, the show is sent over USB, else over Bluetooth (press the badge button when asked). The menu next to the button selects one of them, or a certain badge.

On upload the show is split into badge messages: automatically, or at breaks you set yourself (manual mode).

### Command line

```sh
uv run badge text "Hello" --motion jump --border ants
uv run badge text "Hello" --collapse sand_slow --rise snow
uv run badge text "Hello" --border solid --blink 20
uv run badge text "A long text" --motion scroll_through --border solid --border-sides top,bottom
uv run badge text "Hello" --alternate "World" --swap 4
uv run badge text "Hello" --motion wave     # or glitch
uv run badge text "Two" --second-line "lines" --motion typewriter
uv run badge text "Hello" --border dashes --border-dash 8 --border-gap 4 --border-speed 2 --border-direction counterclockwise
uv run badge life                               # a lively random start
uv run badge life crossing --brightness 50      # or gun, squadron, opposing
uv run badge show badge-show.json               # a show file exported from the web app (File menu)
uv run badge text "Hello" --dry-run             # preview in the terminal, no upload
```

`uv run badge text --help` (or `life`, `show`) lists all options. These work with every command:

| Option | Values | Default |
| --- | --- | --- |
| `-s`, `--speed` | 1 (slow) to 8 (fast) | text 7, life 6, show: as in the file |
| `-b`, `--brightness` | 25, 50, 75, 100 | 100 |
| `-B`, `--border` | solid, dashes, blink, or the presets ants and chase | none |
| `--border-dash`, `--border-gap` | pixels, 1 to 50 | 2 |
| `--border-speed` | pixels per frame, 0 to 8 | 1 |
| `--border-sides` | top, bottom, left, right, separated by commas | all |
| `--border-direction` | clockwise, counterclockwise | clockwise |
| `-I`, `--invert` | solid, blink, wipe | none |
| `--border-blink`, `--invert-blink`, `--invert-sweep` | frames per blink or sweep | 8, 8, 32 |
| `--blink` | the whole display goes dark every so many frames | off |
| `-c`, `--connection` | auto (USB if plugged in, else Bluetooth), usb, ble | auto |
| `--address` | Bluetooth address of your badge | `$BADGE_ADDRESS`, else the first one found |
| `-n`, `--dry-run` | | |

The commands replace the former `--pattern` option:

| Before | Now |
| --- | --- |
| `badge --pattern random` | `badge life` |
| `badge --pattern gun` | `badge life gun` |
| `badge --pattern sand --text "Hello"` | `badge text "Hello" --collapse sand` |
| `badge --pattern sand --text "Hello" --rewind` | `badge text "Hello" --collapse sand --rise sand` |
| `badge --pattern timeline --timeline FILE` | `badge show FILE` |

`--hold` now counts frames instead of seconds.

## Good to know

- **Bluetooth mode is short.** The badge is only visible for a few seconds after you press its button.
- **Messages and frames.** The badge stores up to 8 *messages*. An animation message holds at most **42 frames** (single 44×11 pictures); longer ones make the badge blink instead of playing.
- **Long shows.** Shows longer than 42 frames are split into several messages. Press the badge button until it briefly shows `M1-8`: then it plays each message once and moves on without a pause, so the split is invisible. In manual mode the button can instead switch between the messages.
- **Memory.** The whole show must fit into 8 KB, about 123 frames.

## Project layout

```
src/badge_magic/
  protocol.py   badge data format: the payload of messages
  ble.py        Bluetooth upload, paced
  usb.py        USB upload
  picture.py    the display, pictures and the playing field
  seeds.py      how a seed decides what is random
  font.py       bitmap fonts
  text.py       text blocks: letters laid out in a font, and how they move
  transitions.py transitions, sand and snow, juggling, letter rain
  glitches.py   glitching texts and the glitch transition
  looks.py      look lanes: border, inversion, blink, and a text's outline
  patterns.py   Game of Life, glider scenes
  games.py      Pong and Snake that play themselves
  generators.py Matrix rain, starfield, fireworks, equalizer
  creatures.py  eyes, the Nyan cat and other animals
  settings.py   the settings of every block and look, parsing and opening a show
  kinds.py      every kind of block: its name, which neighbours it takes, when its seed matters, how it draws
  timeline.py   resolves what each block takes from its neighbours: blocks and look lanes -> frames
  showfile.py   the show file shared by the web app and the command line, and its format version
  show.py       a show -> frames, badge messages and the exact payload
  uploader.py   getting a payload onto the badge: USB or Bluetooth, waiting, retries
  catalogue.py  options, labels, limits and defaults that the web app offers
  samples.py    ready-made shows and the previews in the block picker
  cli.py        `badge` command
  server.py     `badge-web` backend (FastAPI)
  web/          Badge Studio frontend (plain HTML/CSS/JS modules, no build step)
    model.js    the show model without the page: blocks, looks, saving, undo, timing
    api.js      every request to the server
    track.js    where frames and blocks are on the timeline track
    editor.js   the pixel editor
    menu.js     right-click menus and the menus of buttons
    thumbs.js   the small animations in the block picker and the ready-made shows
    app.js      the page: timeline, inspector, preview and upload, and how they work together
tests/          run them with `uv run pytest` (also runs tests/js with node, if installed)
udev/           USB access on Linux
```

## Credits

The data format follows FOSSASIA's [led-name-badge-ls32](https://github.com/fossasia/led-name-badge-ls32) and the [Badge Magic app](https://github.com/fossasia/badgemagic-app).

## License

[MIT](LICENSE)
