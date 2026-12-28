# 40c3 Magic Badge

Do more with a [Badge Magic](https://badgemagic.fossasia.com) LED name badge (11×44 pixels) than the Android app offers: Conway's Game of Life, text that collapses into sand, and a web editor for your own animations. Everything is uploaded over Bluetooth Low Energy with the **stock firmware**: no flashing.

## Requirements

- Linux with BlueZ (or another OS supported by [bleak](https://github.com/hbldh/bleak))
- [uv](https://docs.astral.sh/uv/) and Python ≥ 3.14
- A Badge Magic badge with Bluetooth (advertises as `LSLED`)

## Quick start

### Web app (Badge Studio)

```sh
uv run badge-web
```

Open <http://127.0.0.1:8000>. An animation is a **timeline of clips** joined by **transitions**:

- **Clips:** text (still, scroll in, scroll through, typewriter), drawing (your own frames), Game of Life (from your own start picture or the previous clip), pause
- **Transitions:** cut, wipe, push, dissolve, sand, morph, life, blinds, iris, flash, plus an optional loop transition back to the start

Templates (text → sand, Game of Life, glider gun) get you started. For long texts there is a separate *scrolling text* message that uses the badge's own scroll effect. Click **Upload to badge** and press the badge button when asked.

### Command line

```sh
uv run badge --pattern gun                     # Gosper glider gun, seamless loop
uv run badge --pattern random --density 0.15 --seed 1
uv run badge --pattern sand --text "Hello" --hold 5
uv run badge --pattern sand --dry-run          # preview in the terminal, no upload
uv run badge --pattern timeline --timeline badge-timeline.json   # exported from the web app (Extras)
```

Press the badge button right before running a command. To skip the scan and always use your badge:

```sh
export BADGE_ADDRESS=AA:BB:CC:DD:EE:FF   # your badge's Bluetooth address
```

## Good to know

- **Bluetooth mode is short.** The badge is only visible for a few seconds after you press its button.
- **Messages vs. frames.** The badge stores up to 8 *messages*. An animation is one message made of *frames* (single 44×11 pictures). Keep animations at **42 frames or fewer**. Longer ones make the badge blink instead of playing.
- **Showing all messages.** After an upload the badge shows message 1. Press its button until it briefly shows `M1-8` to loop through all messages.
- **Memory.** All messages together must fit into 8 KB.

## Project layout

```
src/badge_magic/
  protocol.py   badge data format and paced BLE upload
  font.py       7 px bitmap font
  patterns.py   Game of Life, glider gun, falling sand
  timeline.py   clips + transitions -> frames (shared by web app and CLI)
  cli.py        `badge` command
  server.py     `badge-web` backend (FastAPI)
  web/          Badge Studio frontend (plain HTML/CSS/JS, no build step)
```

## Credits

The data format follows FOSSASIA's [led-name-badge-ls32](https://github.com/fossasia/led-name-badge-ls32) and the [Badge Magic app](https://github.com/fossasia/badgemagic-app).

## License

[MIT](LICENSE)
