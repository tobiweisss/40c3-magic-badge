"""Compile a timeline of clips and transitions into animation frames.

A timeline is plain JSON so the web app and the CLI share it:

    {
      "clips": [
        {"type": "text", "text": "Hello", "motion": "scroll_in", "hold": 6},
        {"type": "life", "start": "previous", "generations": 20,
         "transition": {"type": "dissolve", "frames": 5}},
        ...
      ],
      "loop": {"type": "sand"}          # optional: last frame back to the first
    }

Each clip's "transition" leads into that clip from the previous one. "border" and "invert" of a
clip set its look (see effects.py), with settings such as "border_speed" or "invert_blink"
(LOOK_DEFAULTS). A transition changes one finished picture into the other,
including their looks; only what both have in common stays in place meanwhile, e.g. the same border.

A "text" clip can have a second text, "text2". With "second": "alternate", both take turns: every
"swap" frames, while the text stands in its place, jumps, or scrolls through. With "second": "line",
it is a second line. Two lines need the small font and fill the display, so there is no outline.

The motions of a text and their settings: "hold" and "move" are frames in which it stands and moves;
"wave" and "glitch" have more (TEXT_OPTIONS and RANGES). "seed" changes what is random.

A "hold" clip is a pause. It shows the last picture, or with "show": "next" the first picture of what
follows: if that rises from a pile (transitions "rise_..."), this pile, else its first frame. With
"follow_border" and "follow_invert", its look is that of the clip it shows, else its own. If they are
not set, only pauses that show what follows have the look of that clip. ("inverted": false is an
older way to say that such a pause is not inverted.)

A "pong" or "snake" clip is a game that plays itself (see games.py). With "ending": "fails" the player
fails at the end of the clip. A "generator" clip makes Matrix rain, a starfield, fireworks or an
equalizer that loops without a jump (see generators.py).

A "ticker" clip is a scrolling text that the badge scrolls by itself (no frame limit).
It becomes its own badge message, so transitions into and out of it are always cuts.

A show is a timeline plus playback settings; show.py compiles it into badge messages.
"""

import json
import math
import random
from collections.abc import Callable
from functools import lru_cache

from . import effects, games, generators
from .effects import (
    BORDER_DIRECTIONS, BORDER_PRESETS, BORDERS, FALLS, INVERSIONS, OUTLINES, Border, Inversion, Pixels, join, shifted,
    to_grid,
)  # fmt: skip
from .font import FONTS, render_letters
from .patterns import SCENES, life_step, scene
from .protocol import H, W, Grid

MAX_CLIPS = 40
MAX_TOTAL_FRAMES = 400  # generous editing limit; the badge itself plays fewer
MAX_TEXT = 200
MAX_TICKER_TEXT = 500
MAX_TICKER_W = 2000
# Number settings: name -> (lowest, highest). The web app offers the same ranges.
RANGES = {
    "gap": (0, 8), "raise": (-3, 3), "step": (1, 8), "hold": (0, 200), "move": (4, 120), "frames": (1, 200),
    "generations": (1, MAX_TOTAL_FRAMES), "every": (1, 8), "skip": (0, 2000), "speed": (1, 8),
    "transition_frames": (1, 60), "swap": (1, 100), "outline_blink": (2, 60), "border_dash": (1, 50),
    "border_gap": (1, 50), "border_speed": (0, 8), "border_blink": (2, 60), "invert_blink": (2, 60),
    "invert_sweep": (8, 120),
    "wave_height": (1, 5), "wave_length": (8, 120), "wave_every": (4, 60), "glitch_every": (4, 100),
    "length": (20, MAX_TOTAL_FRAMES), "paddle": (2, 5), "start_length": (2, 20),
}  # fmt: skip
# Settings of the look: lengths in pixels, border_speed in pixels per frame, the rest in frames per blink or sweep.
LOOK_DEFAULTS = {"border_dash": 2, "border_gap": 2, "border_speed": 1, "border_direction": "clockwise", "border_blink": 8,
                 "invert_blink": 8, "invert_sweep": 32}  # fmt: skip

GAMES = ("pong", "snake")
MADE = (*GAMES, "generator")  # clips that make their frames by themselves from a few settings
CLIP_TYPES = ("text", "drawing", "life", "hold", "ticker", *MADE)
TICKER_DIRECTIONS = ("left", "right")
SECOND_TEXTS = ("alternate", "line")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter", "run", "jump", "pixels", "wave", "glitch")
# Settings of text motions with a choice: name -> (default, choices)
TEXT_OPTIONS = {
    "glitch_strength": ("medium", tuple(effects.GLITCHES)),
}
RISES = tuple(f"rise_{kind}" for kind in FALLS)
TRANSITIONS = ("cut", "wipe", "push", "dissolve", "morph", "juggle", "life", "blinds", "iris", "flash", "glitch", "rain", *FALLS, *RISES)
LEAVES_PICTURE = (*FALLS, "life")  # a pause that shows the last picture shows what these leave, e.g. a pile
DIRECTIONS = ("left", "right", "up", "down")
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "morph": 6, "juggle": 16, "life": 6, "blinds": 4,
                             "iris": 5, "flash": 2, "glitch": 8, "rain": 16, "sand": 12, "sand_slow": 14, "snow": 14,
                             "rise_sand": 12, "rise_sand_slow": 14, "rise_snow": 14}  # fmt: skip

# Further settings by type of transition: name -> (default, choices)
_WIND = {"wind": ("none", ("none", "left", "right"))}
_STAYS = {"stays": ("medium", ("little", "medium", "all"))}
_SIDES = ("top", "bottom", "left", "right", "random")
OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left", "random": "random"}
TRANSITION_OPTIONS = {
    "wipe": {"edge": ("straight", ("straight", "diagonal", "jagged", "soft"))},
    "morph": {"path": ("straight", ("straight", "arc", "swirl")), "timing": ("together", ("together", "one_by_one"))},
    "juggle": {
        "height": ("medium", ("low", "medium", "high")),
        "air": ("medium", ("few", "medium", "many")),
        "order": ("top", ("top", "left", "right", "middle", "random")),
        "path": ("mixed", ("mixed", "near", "across")),
        "bounces": ("0", ("0", "1", "2")),
    },
    "blinds": {"stripes": ("horizontal", ("horizontal", "vertical")), "width": ("3", ("2", "3", "4", "5", "8"))},
    "iris": {"motion": ("open", ("open", "close")), "shape": ("circle", ("circle", "diamond", "rectangle"))},
    "flash": {"flashes": ("classic", ("classic", "1", "2", "3", "4", "5"))},
    "glitch": {"change": ("torn", ("torn", "flicker", "once")), "strength": ("medium", tuple(effects.GLITCHES))},
    "rain": {
        "by": ("letters", ("letters", "grains")),
        "start": ("left", ("left", "right", "middle", "random")),
        "bounces": ("1", ("0", "1", "2")),
        "old": ("falls", ("falls", "covered", "gone")),
    },
    # "start" is the part of the picture that falls first, or appears first
    "sand": _WIND,
    "sand_slow": {"start": ("bottom", _SIDES)} | _WIND,
    "snow": {"start": ("top", _SIDES)} | _WIND | _STAYS,
    "rise_sand": _WIND,
    "rise_sand_slow": {"start": ("top", _SIDES)} | _WIND,
    "rise_snow": {"start": ("bottom", _SIDES)} | _WIND | _STAYS,
}


def blank() -> Grid:
    return [[0] * W for _ in range(H)]


def _int(d: dict, key: str, default: int, lo: int, hi: int) -> int:
    try:
        v = int(d.get(key, default))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def _float(d: dict, key: str, default: float, lo: float, hi: float) -> float:
    try:
        v = float(d.get(key, default))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def _choice(d: dict, key: str, options: tuple[str, ...]) -> str | None:
    """One of the options, or None if it is not set."""
    value = d.get(key) or "none"
    if value != "none" and value not in options:
        raise ValueError(f"unknown {key} {value!r}")
    return None if value == "none" else value


def _options(d: dict, known: dict[str, tuple[str, tuple[str, ...]]]) -> dict[str, str]:
    """Settings that always have a value: name -> (default, choices)."""
    options = {}
    for key, (default, choices) in known.items():
        options[key] = str(d.get(key) or default)
        if options[key] not in choices:
            raise ValueError(f"unknown {key} {options[key]!r}")
    return options


def _grid(rows) -> Grid:
    if not isinstance(rows, list) or len(rows) != H or any(
        not isinstance(r, str) or len(r) != W or set(r) - {"0", "1"} for r in rows
    ):
        raise ValueError(f"a frame must be {H} strings of {W} '0'/'1'")
    return [[int(c) for c in r] for r in rows]


# ---------------------------------------------------------------- text
def _letters(c: dict, text: str, room: int | None = None) -> tuple[list[Pixels], int]:
    """Lit pixels of each letter and the width of the text. An automatic gap makes outlined letters fit into `room`."""
    font = c.get("font") or "normal"
    if font not in FONTS:
        raise ValueError(f"unknown font {font!r}")
    if c.get("gap") not in (None, ""):
        letters, width = render_letters(text, font, _int(c, "gap", 1, *RANGES["gap"]))
    else:
        for gap in (3, 2, 1) if _choice(c, "outline", OUTLINES) else (1,):
            letters, width = render_letters(text, font, gap)
            if room is None or width <= room:
                break
    up = _int(c, "raise", 0, *RANGES["raise"])
    return [shifted(letter, 0, -up) for letter in letters], width


def _centered(c: dict, text: str, room: int | None) -> tuple[list[Pixels], int, int]:
    """The letters in the middle of the display, and the text's first column and the one after its last."""
    letters, width = _letters(c, text[:MAX_TEXT], room)
    left = (W - width) // 2
    return [shifted(letter, left) for letter in letters], left, left + width


def _two_lines(c: dict, texts: list[str], room: int | None) -> tuple[list[Pixels], int, int]:
    """Two centered lines of the small font. They fill the display exactly, with one row between them."""
    c = {**c, "font": "small", "raise": 0}
    (upper, *a), (lower, *b) = (_centered(c, text, room) for text in texts)
    return [shifted(p, 0, -3) for p in upper] + [shifted(p, 0, 3) for p in lower], min(a[0], b[0]), max(a[1], b[1])


def _text_clip(c: dict, border: bool) -> list[Grid]:
    motion = c.get("motion", "still")
    if motion not in TEXT_MOTIONS:
        raise ValueError(f"unknown text motion {motion!r}")
    second = _choice(c, "second", SECOND_TEXTS)
    style = _choice(c, "outline", OUTLINES)
    texts = [str(c.get("text", "")), str(c.get("text2", ""))]
    room = None if motion == "scroll_through" else W - 2
    if second == "line":
        c, style = {**c, "outline": None}, None  # no room for an outline
        arranged = [_two_lines(c, texts, room)]
        if motion != "typewriter":
            arranged[0][0].sort(key=lambda letter: min(letter))  # both lines move together
    else:
        arranged = [_centered(c, text, room) for text in (texts if second else texts[:1])]
    letters = [a[0] for a in arranged]  # of each text that takes turns
    left, right = min(a[1] for a in arranged), max(a[2] for a in arranged)
    whole = [join(ls) for ls in letters]
    around = 1 if style else 0
    inset = 0 if second == "line" else border + around

    step, hold, move = _int(c, "step", 3, *RANGES["step"]), _int(c, "hold", 6, *RANGES["hold"]), _int(c, "move", 24, *RANGES["move"])
    swap = _int(c, "swap", 6, *RANGES["swap"])
    rng = random.Random(_int(c, "seed", 1, 0, 2**31))
    options = _options(c, TEXT_OPTIONS)
    from_right = _choice(c, "from", TICKER_DIRECTIONS) != "left"
    start = W - left + around if from_right else -(right + around)  # just outside the display
    towards = -step if from_right else step

    def turn(frame: int) -> int:
        """Which text is shown in a frame, if they take turns from frame 0 on."""
        return frame // swap % len(letters)

    def standing(n: int) -> list[Pixels]:
        return [whole[turn(i)] for i in range(n)]

    if motion in ("still", "glitch") or not letters[0]:
        pictures = standing(max(1, hold))
    elif motion == "scroll_in":
        pictures = [shifted(whole[0], dx) for dx in range(start, 0, towards)] + standing(hold + 1)
    elif motion == "scroll_through":
        end = -(right + around) if from_right else W - left + around
        pictures = [shifted(whole[turn(i)], dx) for i, dx in enumerate(range(start, end + towards // step, towards))]
    elif motion == "typewriter":
        pictures = [join(letters[0][: i + 1]) for i in range(len(letters[0]))] + standing(hold)
    elif motion == "run":
        runs = [effects.run(ls, hold, move, from_right) for ls in letters]
        leaving = move // 2 + hold
        pictures = runs[0][: move // 2] + standing(hold) + runs[turn(max(0, hold - 1))][leaving:]
    else:
        def moved(ls: list[Pixels]) -> list[Pixels]:
            if not ls:
                return [set()] * (hold + move)
            if motion == "jump":
                return effects.jump(ls, hold, move, inset)
            if motion == "wave":
                high = None if c.get("wave_height") in (None, "") else _int(c, "wave_height", 2, *RANGES["wave_height"])
                length, every = _int(c, "wave_length", 30, *RANGES["wave_length"]), _int(c, "wave_every", 12, *RANGES["wave_every"])
                return effects.wave(ls, hold, move, inset, high, length, every, from_right)
            return effects.pixels(ls, hold, move, inset, random.Random(_int(c, "seed", 1, 0, 2**31)))

        both = [moved(ls) for ls in letters]
        pictures = [both[turn(i)][i] for i in range(hold + move)]
    if style:
        blink = _int(c, "outline_blink", 8, *RANGES["outline_blink"])
        pictures = [effects.outline(p, style, i, len(pictures), blink) for i, p in enumerate(pictures)]
    if motion == "glitch":
        changes = [i for i in range(1, len(pictures)) if turn(i) != turn(i - 1)]
        pictures = effects.glitch(pictures, _int(c, "glitch_every", 10, *RANGES["glitch_every"]), options["glitch_strength"], rng, changes)
    return [to_grid(p) for p in pictures]


def ticker_image(c: dict) -> Grid:
    """Picture of a ticker clip: a hand-edited image, or the rendered text."""
    rows = c.get("image")
    if c.get("custom") and rows:
        if not isinstance(rows, list) or len(rows) != H or not rows[0] or len(rows[0]) > MAX_TICKER_W or any(
            not isinstance(r, str) or len(r) != len(rows[0]) or set(r) - {"0", "1"} for r in rows
        ):
            raise ValueError(f"a ticker picture must be {H} equal-length strings of '0'/'1'")
        return [[int(ch) for ch in r] for r in rows]
    letters, width = _letters({**c, "outline": None}, str(c.get("text", ""))[:MAX_TICKER_TEXT])
    lit = join(letters)
    return [[int((x, y) in lit) for x in range(max(1, width))] for y in range(H)]


# ---------------------------------------------------------------- life
def _life_clip(c: dict, previous: Grid | None) -> list[Grid]:
    start = c.get("start", "own")
    if start not in ("own", "previous", *SCENES):
        raise ValueError(f"unknown start {start!r}")
    from_previous = start == "previous" and previous is not None
    count = _int(c, "generations", 20, *RANGES["generations"])  # shown ones, so this is the number of frames
    every = _int(c, "every", 1, *RANGES["every"])
    skip = _int(c, "skip", 0, *RANGES["skip"])
    stop = bool(c.get("stop_on_repeat", True))
    wrap = bool(c.get("wrap", True))
    p = 0
    if start in SCENES:
        grid, wrap = scene(start), True
    else:
        grid = previous if from_previous else _grid(c.get("grid", ["0" * W] * H))
        if not wrap:
            p = 60  # hidden border so patterns can leave the view
            side, above = [0] * p, [[0] * (W + 2 * p)] * p
            grid = above + [side + row + side for row in grid] + above
    for _ in range(skip or (every if from_previous else 0)):  # the previous clip has shown the start already
        grid = life_step(grid, wrap)
    frames, seen = [], set()
    while True:
        view = [row[p : p + W] for row in grid[p : p + H]]
        key = tuple(map(tuple, view))
        if stop and key in seen:
            break
        seen.add(key)
        frames.append(view)
        if len(frames) == count:
            break
        for _ in range(every):
            grid = life_step(grid, wrap)
    return frames + frames[-2::-1] if c.get("backwards") and len(frames) > 1 else frames


# ---------------------------------------------------------------- games and generators
GAME_SETTINGS = ("type", "length", "every", "paddle", "net", "ending", "loser", "seed", "start_length")


def _made_clip(c: dict, border: bool) -> list[Grid]:
    """A game that plays itself or a generator; with a border, inside it. Fast if its settings have not changed,
    since every edit compiles the whole show again. The frames must not be modified."""
    if c["type"] == "generator":
        kind = c.get("effect", "matrix")
        keys = ("type", "effect", "length", "seed", *generators.GENERATOR_OPTIONS.get(kind, ()))
    else:
        keys = GAME_SETTINGS
    return list(_remembered_clip(json.dumps({k: c.get(k) for k in keys if k in c}, sort_keys=True), border))


@lru_cache(maxsize=64)
def _remembered_clip(settings: str, border: bool) -> list[Grid]:
    c = json.loads(settings)
    if c["type"] == "generator":
        return generators.generate(c, _int(c, "length", 40, *RANGES["length"]), int(border))
    _choice(c, "ending", games.ENDINGS)
    length = _int(c, "length", 60, *RANGES["length"])
    every = _int(c, "every", 1, *RANGES["every"])
    inset = int(border)
    if c["type"] == "pong":
        _choice(c, "loser", games.LOSERS)
        return games.pong(c, length, every, inset, paddle=_int(c, "paddle", 3, *RANGES["paddle"]), net=bool(c.get("net", True)))
    return games.snake(c, length, every, inset, start_length=_int(c, "start_length", 4, *RANGES["start_length"]))


# ---------------------------------------------------------------- transitions
def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def _lit(g: Grid) -> list[tuple[int, int]]:
    return [(x, y) for y in range(H) for x in range(W) if g[y][x]]


def transition_options(t: dict, kind: str) -> dict[str, str]:
    """The settings of a transition besides frames, direction and seed."""
    return _options(t, TRANSITION_OPTIONS.get(kind, {}))


def transition(t: dict, a: Grid, b: Grid, inset: int = 0) -> list[Grid]:
    """Frames strictly between a (last frame before) and b (first frame after).

    Pictures collapse and rise inside a border of `inset` pixels.
    """
    kind = t.get("type", "cut")
    if kind not in TRANSITIONS:
        raise ValueError(f"unknown transition {kind!r}")
    if kind == "cut":
        return []
    n = _int(t, "frames", DEFAULT_TRANSITION_FRAMES[kind], *RANGES["transition_frames"])
    direction = t.get("direction", "left")
    if direction not in DIRECTIONS:
        raise ValueError(f"unknown direction {direction!r}")
    options = transition_options(t, kind)
    rng = random.Random(_int(t, "seed", 1, 0, 2**31))
    if kind in FALLS or kind in RISES:
        options["wind"] = {"none": 0, "left": -1, "right": 1}[options["wind"]]
        if "stays" in options:
            options["stays"] = {"little": 0.15, "medium": 0.35, "all": 1}[options["stays"]]
        if kind in FALLS:
            return effects.collapse(kind, a, n, rng, inset, **options)
        if "start" in options:  # what appears first is what would fall last
            options["start"] = OPPOSITE[options["start"]]
        return effects.collapse(kind.removeprefix("rise_"), b, n, rng, inset, **options)[::-1]
    if kind == "juggle":
        return effects.juggle(a, b, n, rng, inset, **options | {"bounces": int(options["bounces"])})
    if kind == "glitch":
        return effects.glitch_over(a, b, n, rng, **options)
    if kind == "rain":
        return effects.rain(a, b, n, rng, **options | {"bounces": int(options["bounces"])})
    ts = [(k + 1) / (n + 1) for k in range(n)]
    if kind == "wipe":
        return _wipe(a, b, ts, direction, options["edge"], rng)
    if kind == "push":
        return _push(a, b, ts, direction)
    if kind == "dissolve":
        cells = [(x, y) for y in range(H) for x in range(W)]
        rng.shuffle(cells)
        order = {cell: i for i, cell in enumerate(cells)}
        return [_mix(a, b, lambda x, y: order[x, y] < round(t_ * len(cells))) for t_ in ts]
    if kind == "morph":
        if not _lit(a) or not _lit(b):
            return transition({**t, "type": "dissolve"}, a, b)
        return _morph(a, b, ts, options["path"], options["timing"] == "one_by_one")
    if kind == "life":
        out = [life_step(a, True)]
        while len(out) < n:
            out.append(life_step(out[-1], True))
        return out
    if kind == "blinds":
        width = int(options["width"])
        vertical = options["stripes"] == "vertical"
        return [_mix(a, b, lambda x, y: (x if vertical else y) % width < math.ceil(t_ * width)) for t_ in ts]
    if kind == "iris":
        return _iris(a, b, ts, options["shape"], options["motion"] == "close")
    return _flash(a, b, n, options["flashes"])


@lru_cache(maxsize=500)
def _remembered(t: str, a: tuple, b: tuple, inset: int) -> list[Grid]:
    return transition(json.loads(t), [list(row) for row in a], [list(row) for row in b], inset)


def _transition(t: dict, a: Grid, b: Grid, inset: int) -> list[Grid]:
    """Like transition(), but fast if nothing has changed. The frames must not be modified."""
    return list(_remembered(json.dumps(t, sort_keys=True), tuple(map(tuple, a)), tuple(map(tuple, b)), inset))


def _mix(a: Grid, b: Grid, new: Callable[[int, int], bool]) -> Grid:
    """b where new(x, y), else a."""
    return [[(b if new(x, y) else a)[y][x] for x in range(W)] for y in range(H)]


def _wipe(a: Grid, b: Grid, ts: list[float], direction: str, edge: str, rng: random.Random) -> list[Grid]:
    size = W if direction in ("left", "right") else H
    when = {}  # share of the way at which the edge reaches a pixel
    for y in range(H):
        for x in range(W):
            along = {"left": W - 1 - x, "right": x, "up": H - 1 - y, "down": y}[direction]
            across = y if size == W else x
            late, latest = 0.0, 0.0  # pixels by which the edge arrives later here, and at most
            if edge == "diagonal":
                late, latest = (across, H) if size == W else (across / 4, W / 4)
            elif edge == "jagged":
                depth = 2 if size == W else 1
                late, latest = abs(across % 4 - 2) * depth, 2 * depth
            elif edge == "soft":
                latest = size / 3
                late = rng.random() * latest
            when[x, y] = (along + late) / (size + latest)
    return [_mix(a, b, lambda x, y: when[x, y] < _ease(t)) for t in ts]


def _push(a: Grid, b: Grid, ts: list[float], direction: str) -> list[Grid]:
    out = []
    for t in ts:
        if direction in ("left", "right"):
            off = round(_ease(t) * W)
            rows = [(ra + rb)[off : off + W] if direction == "left" else (rb + ra)[W - off : 2 * W - off]
                    for ra, rb in zip(a, b)]  # fmt: skip
        else:
            off = round(_ease(t) * H)
            rows = (a + b)[off : off + H] if direction == "up" else (b + a)[H - off : 2 * H - off]
        out.append([row[:] for row in rows])
    return out


def _morph(a: Grid, b: Grid, ts: list[float], path: str, one_by_one: bool) -> list[Grid]:
    """Lit pixels travel to their places in the new picture."""
    pa, pb = sorted(_lit(a)), sorted(_lit(b))
    m = max(len(pa), len(pb))
    pairs = [(pa[i * len(pa) // m], pb[i * len(pb) // m]) for i in range(m)]
    cx, cy, stretch = (W - 1) / 2, (H - 1) / 2, W / H
    out = []
    for t in ts:
        f = blank()
        for i, ((ax, ay), (bx, by)) in enumerate(pairs):
            # One by one, each pixel takes half of the time.
            e = _ease(min(1, max(0, 2 * t - i / m))) if one_by_one else _ease(t)
            x, y = ax + (bx - ax) * e, ay + (by - ay) * e
            if path == "arc":
                height = min((ay + by) / 2, 2 + math.hypot(bx - ax, by - ay) / 3)  # not above the display
                y -= 4 * height * e * (1 - e)
            elif path == "swirl":  # once around the middle, on an ellipse
                turn = 2 * math.pi * e
                dx, dy = x - cx, (y - cy) * stretch
                x = cx + dx * math.cos(turn) - dy * math.sin(turn)
                y = cy + (dx * math.sin(turn) + dy * math.cos(turn)) / stretch
            if 0 <= round(x) < W and 0 <= round(y) < H:
                f[round(y)][round(x)] = 1
        out.append(f)
    return out


def _iris(a: Grid, b: Grid, ts: list[float], shape: str, closes: bool) -> list[Grid]:
    """A shape with the new picture opens, or one with the old picture closes."""
    cx, cy = (W - 1) / 2, (H - 1) / 2
    distance, largest = {
        "circle": (lambda dx, dy: math.hypot(dx, dy * 2), (math.hypot(cx, cy) + 1) * 1.2),
        "diamond": (lambda dx, dy: dx + 2 * dy, cx + 2 * cy),
        "rectangle": (lambda dx, dy: max(dx, dy * cx / cy), cx),
    }[shape]
    out = []
    for t in ts:
        size = (1 - _ease(t) if closes else _ease(t)) * largest
        out.append(_mix(a, b, lambda x, y: (distance(abs(x - cx), abs(y - cy)) <= size) != closes))
    return out


def _flash(a: Grid, b: Grid, n: int, flashes: str) -> list[Grid]:
    def inverse(g: Grid) -> Grid:
        return [[1 - v for v in row] for row in g]

    if flashes == "classic":
        sequence = [inverse(a), blank(), inverse(b)]
        return [sequence[i % 3] for i in range(n)]
    parts = 2 * min(int(flashes), (n + 1) // 2) - 1  # inverted, normal, inverted, ...
    out = []
    for i in range(n):
        picture = a if 2 * i + 1 < n else b
        out.append(picture if i * parts // n % 2 else inverse(picture))
    return out


# ---------------------------------------------------------------- compile
Look = tuple[Border | None, Inversion | None]
Phase = tuple[int, int]  # a frame's number in a run of frames with the same style, and the length of this run


def clip_look(c: dict) -> Look:
    """The look that is set for a clip."""
    style, invert = _choice(c, "border", (*BORDERS, *BORDER_PRESETS)), _choice(c, "invert", INVERSIONS)
    c = LOOK_DEFAULTS | BORDER_PRESETS.get(style, {}) | c

    def number(key: str) -> int:
        return _int(c, key, LOOK_DEFAULTS[key], *RANGES[key])

    border = None
    if style == "dashes" or style in BORDER_PRESETS:
        direction = _choice(c, "border_direction", BORDER_DIRECTIONS)
        speed = _float(c, "border_speed", 1, *RANGES["border_speed"])
        border = Border("dashes", number("border_dash"), number("border_gap"), -speed if direction == "counterclockwise" else speed)
    elif style:
        border = Border(style, blink=number("border_blink") if style == "blink" else 0)
    period = {"blink": "invert_blink", "wipe": "invert_sweep"}.get(invert)
    return border, Inversion(invert, number(period) if period else 0) if invert else None


def _shared_look(a: Look, b: Look) -> Look:
    """What stays in place during a transition. A border is inverted, too, so it cannot stay if the inversion changes."""
    if a[1] != b[1]:
        return None, None
    return a[0] if a[0] == b[0] else None, a[1]


def _dressed(picture: Grid, look: Look, without: Look = (None, None), phases: tuple[Phase, Phase] = ((0, 1), (0, 1))) -> Grid:
    """Draw the border and the inversion into a picture, except for those in `without`."""
    if look[0] != without[0] and look[0]:
        picture = effects.with_border(picture, look[0], *phases[0])
    if look[1] != without[1] and look[1]:
        picture = effects.inverted(picture, look[1], *phases[1])
    return picture


def _phases(looks: list[Look]) -> list[tuple[Phase, Phase]]:
    """Animated borders and inversions run on smoothly as long as consecutive frames have the same style."""

    def phases(styles: list) -> list[Phase]:
        n = len(styles)
        # Start where the style changes, so a style that is used at the end and at the beginning runs on, too.
        first = next((i for i in range(n) if styles[i] != styles[i - 1]), 0)
        out: list[Phase] = [(0, 1)] * n
        i = 0
        while i < n:
            length = 1
            while i + length < n and styles[(first + i + length) % n] == styles[(first + i) % n]:
                length += 1
            for k in range(length):
                out[(first + i + k) % n] = k, length
            i += length
        return out

    return list(zip(phases([border for border, _ in looks]), phases([invert for _, invert in looks])))


class _Compiler:
    def __init__(self, show: dict):
        self.timeline = show["timeline"]
        self.clips = clips = self.timeline.get("clips", [])
        if not isinstance(clips, list) or not 1 <= len(clips) <= MAX_CLIPS:
            raise ValueError(f"a timeline needs 1..{MAX_CLIPS} clips")
        for i, c in enumerate(clips, 1):
            if not isinstance(c, dict) or c.get("type") not in CLIP_TYPES:
                raise ValueError(f"clip {i}: unknown type")
        self.looks = [self.look(i) for i in range(len(clips))]
        self.bodies: dict = {}
        self.tickers: dict[int, Grid] = {}

    def ticker(self, i: int) -> Grid:
        """The picture of ticker clip i, rendered once per compile."""
        if i not in self.tickers:
            self.tickers[i] = ticker_image(self.clips[i])
        return self.tickers[i]

    def look(self, i: int, onward: bool = False, depth: int = 0) -> Look:
        """The look of clip i. A pause can have that of the clip before or after it, which may be a pause, too.

        `onward`: a pause before this one asks for the look of what follows, so do not go back to it.
        """
        c = self.clips[i]
        own = clip_look(c)
        ahead = c["type"] == "hold" and self.shows_next(i)
        if c["type"] != "hold" or ahead and not self.following(i):
            return own
        if ahead and c.get("inverted") is False:
            c, own = c | {"follow_invert": False}, (own[0], None)
        follow_border, follow_invert = c.get("follow_border", ahead), c.get("follow_invert", ahead)
        if not follow_border and not follow_invert:
            return own
        if depth > len(self.clips):  # there are only pauses
            return clip_look(self.clips[0])
        onward = onward or ahead
        if onward:
            shown = self.look((i + 1) % len(self.clips), True, depth + 1)
        elif i == 0:
            shown = None, None
        else:
            shown = self.look(i - 1, False, depth + 1)
            if self.clips[i - 1]["type"] == "ticker":
                shown = shown[0], None  # scrolling texts cannot be inverted
        invert = shown[1] if follow_invert else own[1]
        border = shown[0] if follow_border else own[0]
        if ahead and follow_border and invert != shown[1] and self.following(i)[1] in RISES:
            border = None  # the pile contains the pixels of the border already if the inversion differs
        return border, invert

    def shows_next(self, i: int) -> bool:
        c = self.clips[i]
        return c["type"] == "hold" and _choice(c, "show", ("previous", "next")) == "next"

    def following(self, i: int) -> tuple[dict, str] | None:
        """The transition after clip i and its type; None if the next clip has no first picture that a pause can show."""
        last = i + 1 == len(self.clips)
        c = self.clips[0 if last else i + 1]
        trans = self.timeline.get("loop") if last else c.get("transition")
        trans = trans if isinstance(trans, dict) else {}
        kind = trans.get("type", "cut")
        if c["type"] == "ticker":
            return None
        if not last and (  # these depend on the pause itself
            c["type"] == "life" and c.get("start") == "previous"
            or c["type"] == "hold" and kind in LEAVES_PICTURE and not self.shows_next(i + 1)
        ):
            return None
        return trans, kind

    def body(self, i: int, previous: Grid | None) -> list[Grid]:
        """The frames of a clip that is no pause, without its look."""
        c = self.clips[i]
        if c["type"] == "life":
            key = i, str(previous) if c.get("start") == "previous" else None
        else:
            key = i, None
        if key not in self.bodies:
            if c["type"] == "text":
                self.bodies[key] = _text_clip(c, self.looks[i][0] is not None)
            elif c["type"] == "life":
                self.bodies[key] = _life_clip(c, previous)
            elif c["type"] in MADE:
                self.bodies[key] = _made_clip(c, self.looks[i][0] is not None)
            else:
                drawn = c.get("frames") or []
                if not isinstance(drawn, list):
                    raise ValueError(f"clip {i + 1}: frames must be a list")
                self.bodies[key] = [_grid(f) for f in drawn[:MAX_TOTAL_FRAMES]] or [blank()]
        return self.bodies[key]

    def next_picture(self, i: int, first: Grid | None) -> Grid | None:
        """The first picture after clip i, without its look. After the last clip, the show starts again with `first`."""
        following = self.following(i)
        if not following:
            return None
        trans, kind = following
        j = (i + 1) % len(self.clips)
        if j == 0:
            picture = first
        elif self.clips[j]["type"] == "hold":  # another pause shows the same, or what comes after it
            picture = self.next_picture(j, first)
        else:
            picture = self.body(j, None)[0]
        if picture and kind in RISES:
            shared = _shared_look(self.looks[i], self.looks[j])
            return _transition(trans, blank(), _dressed(picture, self.looks[j], shared), int(shared[0] is not None))[0]
        return picture

    def run(self, known: list[Look]) -> tuple[list[Grid], list[dict], list[Look]]:
        """Frames without looks, segments, and the look of each frame. `known` are the looks found by the run before."""
        frames: list[Grid] = []
        segments: list[dict] = []
        looks: list[Look] = []
        phases = _phases(known)

        def add(kind: str, index: int, new: list[Grid], look: Look):
            segments.append({"kind": kind, "index": index, "start": len(frames), "length": len(new)})
            if kind == "clip":
                segments[-1]["last"] = ["".join(map(str, row)) for row in new[-1]]  # without border and inversion
            looks.extend([look] * len(new))
            frames.extend(new)
            if len(frames) > MAX_TOTAL_FRAMES:
                raise ValueError(f"more than {MAX_TOTAL_FRAMES} frames")

        def change(kind: str, index: int, trans: dict, i: int, picture: Grid, j: int) -> list[Grid]:
            """Add the transition from clip i, which has just ended, to a picture of clip j."""
            now = len(frames) - 1
            shared = _shared_look(self.looks[i], self.looks[j])
            a = _dressed(frames[now], self.looks[i], shared, phases[now] if now < len(phases) else ((0, 1), (0, 1)))
            new = _transition(trans, a, _dressed(picture, self.looks[j], shared), int(shared[0] is not None))
            add(kind, index, new, shared)
            return new

        previous: Grid | None = None  # last frame shown; None at the start and after a ticker
        for i, c in enumerate(self.clips):
            if c["type"] == "ticker":
                self.ticker(i)  # validate
                segments.append({"kind": "clip", "index": i, "start": len(frames), "length": 0, "ticker": True})
                previous = None
                continue
            trans = c.get("transition") if previous is not None and isinstance(c.get("transition"), dict) else None
            if c["type"] == "hold":
                following = self.next_picture(i, frames[0] if frames else None) if self.shows_next(i) else None
                picture = following or previous or blank()
                between = change("transition", i, trans, i - 1, picture, i) if trans else []
                if between and not self.shows_next(i) and trans.get("type") in LEAVES_PICTURE:
                    picture = between[-1]
                body = [picture] * _int(c, "frames", 4, *RANGES["frames"])
            else:
                body = self.body(i, previous)
                if trans:
                    change("transition", i, trans, i - 1, body[0], i)
            add("clip", i, body, self.looks[i])
            previous = frames[-1]

        loop = self.timeline.get("loop")
        ends_with_ticker = self.clips[0]["type"] == "ticker" or self.clips[-1]["type"] == "ticker"
        if isinstance(loop, dict) and len(frames) > 1 and not ends_with_ticker:
            change("loop", -1, loop, len(self.clips) - 1, frames[0], 0)
        return frames, segments, looks


def compile_timeline(show: dict) -> tuple[list[Grid], list[dict]]:
    """Return (frames, segments). Segments map frame ranges back to clips/transitions."""
    frames, segments, _ = compile_with_tickers(show)
    return frames, segments


def compile_with_tickers(show: dict) -> tuple[list[Grid], list[dict], dict[int, Grid]]:
    """Like compile_timeline, plus the picture of each ticker clip by clip index."""
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        raise ValueError("a show needs a timeline")
    compiler, known = _Compiler(show), []
    # How far an animated border has moved when a transition begins depends on the length of the show,
    # and some transitions end early, depending on the picture. So repeat until the lengths are known.
    for _ in range(4):
        frames, segments, looks = compiler.run(known)
        if looks == known:
            break
        known = looks
    frames = [_dressed(frame, look, phases=p) for frame, look, p in zip(frames, looks, _phases(looks))]
    return frames, segments, {i: compiler.ticker(i) for i, c in enumerate(compiler.clips) if c["type"] == "ticker"}
