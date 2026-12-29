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

Open <http://127.0.0.1:8000>. You build one **show**: a timeline of **clips** joined by **transitions**.

- **Clips**
  - *Text:* four fonts, letter gap, outline (solid, marching ants, blinking). It stands still, scrolls, is typed, the letters run in and out or jump one after the other, single pixels jump out of them, the letters bob in a wave, or glitch now and then. A second text can take turns with the first, or be a second line (in the small font).
  - *Drawing:* your own frames
  - *Game of Life:* from your own or a random start picture, from the last picture of the previous clip, or one of three streams of gliders that never collide. It can show several generations per frame and play backwards.
  - *Pause:* holds how the previous clip ended, or how the next clip begins. Its border and inversion are like those of that clip, or its own.
  - *Scrolling text:* scrolled by the badge itself, so long texts need no frames
  - *Pong* and *Snake:* games that play themselves. Optionally the player fails shortly before the end of the clip (a paddle misses, the snake crashes) and the loser blinks. The same seed always plays the same game.
  - *Effect:* Matrix rain, a starfield (warp or sideways), fireworks, or an equalizer. Each loops without a jump; amount, tempo and a few more settings are yours to choose.
- **Look of a clip:** a border (solid, moving dashes, blinking) and inversion (always, blinking, sweeping band). You choose the length, gap, direction and speed of the dashes (marching ants and chasing lines are presets), and how fast things blink and sweep. A transition changes one finished picture into the other, including their looks; a border or inversion that both have stays in place. Scrolling texts can only have the badge's own border.
- **Transitions:** cut, wipe, push, dissolve, morph, juggle (the pixels hop to their new places), life, blinds, iris, flash, glitch, letter rain (the new letters fall from above into their places), plus an optional loop transition back to the start. Most have settings, e.g. the edge of a wipe, the shape of an iris, the path of morphing pixels, or how high, in which order and how often juggled pixels hop and bounce.
  - *Collapse:* the picture falls down as fast sand, slow sand or snow. Follow it with a pause to show the pile. You choose what falls first, how much snow stays, and whether wind blows it to one side.
  - *Resurrection:* the same three backwards, so the next picture rises from a pile. To turn one pile into the other, put a second pause in between that shows how the next clip begins, and juggle (or morph) into it.
- **Whole show:** speed, brightness, blinking
- **Preview speed:** the published frame rates are rough. If your badge plays faster or slower, open *Preview faster or slower than the badge?* below the timeline and tap along with the badge; the preview then uses the measured speed.

The timeline shows the clips and transitions, each with its frames, below the badge messages that they are stored in. Drag clips to rearrange them, click + between two clips to add a transition, and click or drag along the frames to stop there. The arrow keys step through the frames, with Ctrl through the clips and transitions. Settings of the whole show are below the timeline.

Templates get you started. Click **Upload to badge**: if the badge is plugged in, the show is sent over USB, else over Bluetooth (press the badge button when asked). The menu at the top selects one of them, or a certain badge.

On upload the show is split into badge messages: automatically, or at breaks you set yourself (manual mode).

### Command line

```sh
uv run badge text "Hello" --motion jump --border ants
uv run badge text "Hello" --collapse sand_slow --rise snow
uv run badge text "Hello" --alternate "World" --swap 4
uv run badge text "Hello" --motion wave     # or glitch
uv run badge text "Two" --second-line "lines" --motion typewriter
uv run badge text "Hello" --border dashes --border-dash 8 --border-gap 4 --border-speed 2 --border-direction counterclockwise
uv run badge life                               # a lively random start
uv run badge life crossing --brightness 50      # or gun, squadron, opposing
uv run badge show badge-show.json               # exported from the web app (Project)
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
| `--border-direction` | clockwise, counterclockwise | clockwise |
| `-I`, `--invert` | solid, blink, wipe | none |
| `--border-blink`, `--invert-blink`, `--invert-sweep` | frames per blink or sweep | 8, 8, 32 |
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
- **Messages and frames.** The badge stores up to 8 *messages*. An animation message holds at most **42 frames** (single 44×11 pictures); longer ones make the badge blink instead of playing. A scrolling text is one message of any length.
- **Long shows.** Shows longer than 42 frames are split into several messages. Press the badge button until it briefly shows `M1-8`: then it plays each message once and moves on without a pause, so the split is invisible. In manual mode the button can instead switch between the messages.
- **Memory.** The whole show must fit into 8 KB, about 123 frames.

## Project layout

```
src/badge_magic/
  protocol.py   badge data format and paced BLE upload
  usb.py        USB upload
  font.py       bitmap fonts
  effects.py    moving letters, falling and rising pictures, outline, border, inversion
  patterns.py   Game of Life, glider scenes
  games.py      Pong and Snake that play themselves
  generators.py Matrix rain, starfield, fireworks, equalizer
  timeline.py   clips + transitions -> frames
  show.py       a show -> frames, badge messages and the exact payload
  uploader.py   getting a payload onto the badge: USB or Bluetooth, waiting, retries
  catalogue.py  options, labels, limits and templates that the web app offers
  cli.py        `badge` command
  server.py     `badge-web` backend (FastAPI)
  web/          Badge Studio frontend (plain HTML/CSS/JS modules, no build step)
    model.js    the show model without the page: clips, saving, undo, timing
    app.js      the page
tests/          run them with `uv run pytest` (also runs tests/js with node, if installed)
udev/           USB access on Linux
```

## Credits

The data format follows FOSSASIA's [led-name-badge-ls32](https://github.com/fossasia/led-name-badge-ls32) and the [Badge Magic app](https://github.com/fossasia/badgemagic-app).

## License

[MIT](LICENSE)
