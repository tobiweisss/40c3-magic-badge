"""Compile a timeline of blocks and look lanes into animation frames.

A timeline is plain JSON so the web app and the CLI share it:

    {
      "blocks": [
        {"type": "text", "text": "Hello", "motion": "scroll_in", "hold": 6},
        {"type": "grains", "way": "falls", "material": "sand_slow", "frames": 14},
        {"type": "juggle", "frames": 16},
        {"type": "grains", "way": "rises", "material": "snow", "frames": 14},
        {"type": "text", "text": "Badge"},
        ...
      ],
      "looks": {
        "border": [{"style": "ants", "from": {"block": 0}, "to": {"block": 2, "edge": "start", "offset": -4}}],
        "invert": [{"style": "blink", "invert_blink": 8, "from": {"block": 4}}],
        "blink": []
      }
    }

Every block has a start and an end picture (see CONTEXT.md). Most blocks make both themselves.
Some take one from a neighbour: sand and snow ("grains") either collapse ("way": "falls"), which starts
with the end of the previous block and leaves a pile, or rise ("rises"), which begins with the pile of
the next block's start and leads into it; the transitions lead from the previous end into the next start; a pause ("hold") shows
the previous end, or with "show": "next" the next start; Game of Life with "start": "previous" goes on
from the previous end. The timeline loops, so the block after the last one is the first. Bindings may
chain, but a chain that goes round in a circle cannot be resolved: such a block gets a blank picture
and its segment an "issue".

Games, effects, sand and snow, juggling and jumping texts play in a playing field: the display
minus "margin" pixels on each side.

Looks are drawn over the finished frames by lanes of segments that do not overlap (a later one wins).
Each end of a segment is the "start" or "end" ("edge") of a block, shifted by "offset" frames; without
an edge, "from" is the start of its block and "to" the end of its block, and without an end at all the
segment reaches to the start or end of the show. A transition with "take_looks" makes the
looks at its start and end part of its pictures (e.g. the border falls with the sand); the border and
inversion lanes are not drawn over it then.

A "text" block can have a second text, "text2". With "second": "alternate", both take turns: every
"swap" frames, while the text stands in its place, jumps, or scrolls through. With "second": "line",
it is a second line. Two lines need the small font and fill the display, so there is no outline.

The motions of a text and their settings: "hold" and "move" are frames in which it stands and moves;
"wave" and "glitch" have more (TEXT_OPTIONS and RANGES).

A "seed" decides everything random in a block; the same seed always makes the same frames. It is a number
or any other text.

A "pong" or "snake" block is a game that plays itself (see games.py). With "ending": "fails" the player
fails at the end of the block. A "generator" block makes Matrix rain, a starfield, fireworks, an
equalizer, eyes or animals that loop without a jump (see generators.py).

A show is a timeline plus playback settings; show.py compiles it into badge messages.
"""

import json
import math
import random
from collections.abc import Callable
from functools import lru_cache
from typing import NamedTuple

from . import effects, games, generators
from .effects import (
    BORDER_DIRECTIONS, BORDER_PRESETS, BORDER_SIDES, BORDERS, INVERSIONS, MATERIALS, OUTLINES, Border, Inversion, Pixels, join,
    shifted, to_grid,
)  # fmt: skip
from .font import FONTS, render_letters
from .patterns import SCENES, life_step, scene
from .protocol import H, W, Grid

MAX_BLOCKS = 60
MAX_TOTAL_FRAMES = 400  # generous editing limit; the badge itself plays fewer
MAX_TEXT = 200
# Number settings: name -> (lowest, highest). The web app offers the same ranges.
RANGES = {
    "gap": (0, 8), "raise": (-3, 3), "step": (1, 8), "hold": (0, 200), "move": (4, 120), "frames": (1, 200),
    "generations": (1, MAX_TOTAL_FRAMES), "every": (1, 8), "skip": (0, 2000), "speed": (1, 8),
    "transition_frames": (1, 60), "swap": (1, 100), "outline_blink": (2, 60), "border_dash": (1, 50),
    "border_gap": (1, 50), "border_speed": (0, 8), "border_blink": (2, 60), "invert_blink": (2, 60),
    "invert_sweep": (8, 120),
    "wave_height": (1, 5), "wave_length": (8, 120), "wave_every": (4, 60), "glitch_every": (4, 100),
    "length": (20, MAX_TOTAL_FRAMES), "paddle": (2, 5), "start_length": (2, 20), "margin": (0, 3),
    "offset": (-MAX_TOTAL_FRAMES, MAX_TOTAL_FRAMES), "blink_every": (2, 60),
}  # fmt: skip
# Settings of look segments: lengths in pixels, border_speed in pixels per frame, the rest in frames per blink or sweep.
LOOK_DEFAULTS = {"border_dash": 2, "border_gap": 2, "border_speed": 1, "border_direction": "clockwise", "border_blink": 8,
                 "border_sides": list(BORDER_SIDES),
                 "invert_blink": 8, "invert_sweep": 32, "blink_every": 8}  # fmt: skip
LANES = ("border", "invert", "blink")

GAMES = ("pong", "snake")
MADE = (*GAMES, "generator")  # blocks that make their frames by themselves from a few settings
CONTENT_TYPES = ("text", "drawing", "life", "hold", *MADE)
SIDES = ("left", "right")  # where a text comes from
EDGES = ("start", "end")  # where an end of a look segment is attached to its block
SECOND_TEXTS = ("alternate", "line")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter", "run", "jump", "pixels", "wave", "glitch")
# Settings of text motions with a choice: name -> (default, choices)
TEXT_OPTIONS = {
    "glitch_strength": ("medium", tuple(effects.GLITCHES)),
}
WAYS = ("falls", "rises")  # of sand and snow: the previous picture collapses, or the next one rises
# from the previous into the next
CHANGES = ("wipe", "push", "dissolve", "morph", "juggle", "blinds", "iris", "flash", "glitch", "rain")
TRANSITIONS = (*CHANGES, "grains")
BLOCK_TYPES = (*CONTENT_TYPES, *TRANSITIONS)
DIRECTIONS = ("left", "right", "up", "down")
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "morph": 6, "juggle": 16, "blinds": 4,
                             "iris": 5, "flash": 2, "glitch": 8, "rain": 16, "grains": 14}  # fmt: skip
# Block types of older shows: what they are now.
FORMER_TYPES = {
    prefix + material: {"type": "grains", "way": way, "material": material, "frames": 12 if material == "sand" else 14}
    for prefix, way in (("", "falls"), ("rise_", "rises"))
    for material in MATERIALS
}

# Further settings by type of transition: name -> (default, choices)
OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
TRANSITION_OPTIONS = {
    "wipe": {
        "edge": ("straight", ("straight", "diagonal", "jagged", "soft", "arrow", "chevron", "pacman")),
        "front": ("hidden", ("hidden", "line", "solid")),  # how the edge itself is drawn
        "lanes": ("together", ("together", "alternating")),  # the ways of the four Pac-Men that go up or down
        "clearance": ("1", ("0", "1", "2", "3", "4", "6", "8")),  # dark pixels between the shape and the pictures
    },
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
    "grains": {
        "way": ("falls", WAYS),
        "material": ("sand", tuple(MATERIALS)),
        "start": ("auto", ("auto", "top", "bottom", "left", "right", "random")),  # what falls first, or appears first
        "wind": ("none", ("none", "left", "right")),
        "stays": ("medium", ("little", "medium", "all")),
    },
}


def blank() -> Grid:
    return [[0] * W for _ in range(H)]


def _int(d: dict, key: str, default: int, lo: int, hi: int) -> int:
    try:
        v = int(d.get(key, default))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def _bool(d: dict, key: str, default: bool) -> bool:
    """A setting that is on or off. A text such as "false" is an error, not a non-empty text that counts as on."""
    v = d.get(key)
    if v is None:
        return default
    if not isinstance(v, bool):
        raise ValueError(f"{key} must be true or false")
    return v


def _float(d: dict, key: str, default: float, lo: float, hi: float) -> float:
    try:
        v = float(d.get(key, default))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def seed_from(text) -> int:
    """A seed from what was typed: a number as it is, other text hashed."""
    s = str(text).strip()
    try:
        return int(s) % 2**32
    except ValueError:
        h = 2166136261
        for ch in s:
            h = ((h ^ ord(ch)) * 16777619) % 2**32
        return h


def seed_of(d: dict) -> int:
    seed = d.get("seed")
    return 1 if seed is None or not str(seed).strip() else seed_from(seed)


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


def _text_block(c: dict, margin: int) -> list[Grid]:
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
    inset = 0 if second == "line" else margin + around

    step, hold, move = _int(c, "step", 3, *RANGES["step"]), _int(c, "hold", 6, *RANGES["hold"]), _int(c, "move", 24, *RANGES["move"])
    swap = _int(c, "swap", 6, *RANGES["swap"])
    options = _options(c, TEXT_OPTIONS)
    from_right = _choice(c, "from", SIDES) != "left"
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
            return effects.pixels(ls, hold, move, inset, random.Random(seed_of(c)))

        both = [moved(ls) for ls in letters]
        pictures = [both[turn(i)][i] for i in range(hold + move)]
    if style:
        blink = _int(c, "outline_blink", 8, *RANGES["outline_blink"])
        pictures = [effects.outline(p, style, i, len(pictures), blink) for i, p in enumerate(pictures)]
    if motion == "glitch":
        changes = [i for i in range(1, len(pictures)) if turn(i) != turn(i - 1)]
        pictures = effects.glitch(pictures, _int(c, "glitch_every", 10, *RANGES["glitch_every"]), options["glitch_strength"], random.Random(seed_of(c)), changes)
    return [to_grid(p) for p in pictures]


def text_picture(c: dict) -> Grid:
    """A text as one picture as wide as the text, e.g. to stamp it into a drawing."""
    letters, width = _letters({**c, "outline": None}, str(c.get("text", ""))[:MAX_TEXT])
    lit = join(letters)
    return [[int((x, y) in lit) for x in range(max(1, width))] for y in range(H)]


# ---------------------------------------------------------------- life
def _life_block(c: dict, previous: Grid | None) -> list[Grid]:
    start = c.get("start", "own")
    if start not in ("own", "previous", *SCENES):
        raise ValueError(f"unknown start {start!r}")
    from_previous = start == "previous" and previous is not None
    count = _int(c, "generations", 20, *RANGES["generations"])  # shown ones, so this is the number of frames
    every = _int(c, "every", 1, *RANGES["every"])
    skip = _int(c, "skip", 0, *RANGES["skip"])
    stop = _bool(c, "stop_on_repeat", True)
    wrap = _bool(c, "wrap", True)
    p = 0
    if start in SCENES:
        grid, wrap = scene(start), True
    else:
        grid = previous if from_previous else _grid(c.get("grid", ["0" * W] * H))
        if not wrap:
            p = 60  # hidden border so patterns can leave the view
            side, above = [0] * p, [[0] * (W + 2 * p)] * p
            grid = above + [side + row + side for row in grid] + above
    for _ in range(skip or (every if from_previous else 0)):  # the previous block has shown the start already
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
    return frames + frames[-2::-1] if _bool(c, "backwards", False) and len(frames) > 1 else frames


# ---------------------------------------------------------------- games and generators
GAME_SETTINGS = ("type", "length", "every", "paddle", "net", "ending", "loser", "seed", "start_length")


def _made_block(c: dict, margin: int) -> list[Grid]:
    """A game that plays itself or a generator, in its playing field. Fast if its settings have not changed,
    since every edit compiles the whole show again. The frames must not be modified."""
    if c["type"] == "generator":
        kind = c.get("effect", "matrix")
        keys = ("type", "effect", "length", "seed", *generators.GENERATOR_OPTIONS.get(kind, ()))
    else:
        keys = GAME_SETTINGS
    return list(_remembered_block(json.dumps({k: c.get(k) for k in keys if k in c}, sort_keys=True), margin))


@lru_cache(maxsize=64)
def _remembered_block(settings: str, inset: int) -> list[Grid]:
    c = json.loads(settings)
    if c["type"] == "generator":
        return generators.generate(c, _int(c, "length", 40, *RANGES["length"]), inset)
    _choice(c, "ending", games.ENDINGS)
    length = _int(c, "length", 60, *RANGES["length"])
    every = _int(c, "every", 1, *RANGES["every"])
    if c["type"] == "pong":
        _choice(c, "loser", games.LOSERS)
        return games.pong(c, length, every, inset, paddle=_int(c, "paddle", 3, *RANGES["paddle"]), net=_bool(c, "net", True))
    return games.snake(c, length, every, inset, start_length=_int(c, "start_length", 4, *RANGES["start_length"]))


# ---------------------------------------------------------------- transitions
def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def _lit(g: Grid) -> list[tuple[int, int]]:
    return [(x, y) for y in range(H) for x in range(W) if g[y][x]]


def transition(t: dict, a: Grid, b: Grid, inset: int = 0) -> list[Grid]:
    """Frames strictly between a (the previous end) and b (the next start).

    Pictures collapse, rise and juggle inside a margin of `inset` pixels.
    """
    kind = t.get("type")
    if kind not in TRANSITIONS:
        raise ValueError(f"unknown transition {kind!r}")
    n = _int(t, "frames", DEFAULT_TRANSITION_FRAMES[kind], *RANGES["transition_frames"])
    direction = t.get("direction", "left")
    if direction not in DIRECTIONS:
        raise ValueError(f"unknown direction {direction!r}")
    options = _options(t, TRANSITION_OPTIONS.get(kind, {}))  # the settings besides frames, direction and seed
    rng = random.Random(seed_of(t))
    if kind == "grains":
        rises, start = options["way"] == "rises", options["start"]
        if rises:  # what appears first is what would fall last
            start = OPPOSITE.get(start, start)
        wind = {"none": 0, "left": -1, "right": 1}[options["wind"]]
        stays = {"little": 0.15, "medium": 0.35, "all": 1}[options["stays"]]
        pictures = effects.collapse(options["material"], b if rises else a, n, rng, inset, wind, start, stays)
        return pictures[::-1] if rises else pictures  # a rise is a collapse backwards
    if kind == "juggle":
        return effects.juggle(a, b, n, rng, inset, **options | {"bounces": int(options["bounces"])})
    if kind == "glitch":
        return effects.glitch_over(a, b, n, rng, **options)
    if kind == "rain":
        return effects.rain(a, b, n, rng, **options | {"bounces": int(options["bounces"])})
    ts = [(k + 1) / (n + 1) for k in range(n)]
    if kind == "wipe":
        if options["edge"] == "pacman":
            return _pacman(a, b, ts, direction, options["lanes"] == "alternating", int(options["clearance"]))
        return _wipe(a, b, ts, direction, options["edge"], options["front"], int(options["clearance"]), rng)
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


def _ways(direction: str) -> dict[tuple[int, int], tuple[int, int]]:
    """Of each pixel: how far along the direction of a wipe it lies, and where across it."""
    return {
        (x, y): {"left": (W - 1 - x, y), "right": (x, y), "up": (H - 1 - y, x), "down": (y, x)}[direction]
        for y in range(H) for x in range(W)
    }  # fmt: skip


def _wipe(
    a: Grid, b: Grid, ts: list[float], direction: str, edge: str, front: str, clearance: int, rng: random.Random
) -> list[Grid]:
    """The new picture comes behind an edge that runs across the display. The edge can be drawn, as a line or as
    a solid shape, with `clearance` dark pixels on both sides."""
    size, breadth = (W, H) if direction in ("left", "right") else (H, W)
    behind, latest = {}, 0.0  # pixels that the edge goes until it reaches a pixel; how much later it arrives at most
    ways = _ways(direction)
    for y in range(H):
        for x in range(W):
            along, across = ways[x, y]
            late = 0.0
            if edge == "diagonal":
                late, latest = (across, H) if size == W else (across / 4, W / 4)
            elif edge == "jagged":
                depth = 2 if size == W else 1
                late, latest = abs(across % 4 - 2) * depth, 2 * depth
            elif edge == "soft":
                latest = size / 3
                late = rng.random() * latest
            elif edge in ("arrow", "chevron"):  # the tip leads in the middle, or the outer ends do
                slope = 2 if size == W else 1 / 3
                latest = (breadth - 1) / 2 * slope
                late = abs(across - (breadth - 1) / 2) * slope
                if edge == "chevron":
                    late = latest - late
            behind[x, y] = along + late
    if front == "hidden" or edge == "soft":
        when = {cell: way / (size + latest) for cell, way in behind.items()}
        return [_mix(a, b, lambda x, y: when[x, y] < _ease(t)) for t in ts]
    steep = size == W and edge != "straight" and edge != "diagonal"  # rows are far apart along the edge
    flat = front == "solid" and edge in ("arrow", "chevron", "jagged")  # filled up to a straight back
    if flat:
        thick = latest + (2 if edge == "arrow" else 3)
    else:
        thick = (4 if edge != "jagged" and steep else 2) if front == "line" else 4 if size == W else 3
    before = clearance * (2 if steep else 1)
    after = clearance if flat else before
    out = []
    for t in ts:
        reached = _ease(t) * (before + size + latest * (not flat) + thick + after) - before
        frame = blank()
        for (x, y), way in behind.items():
            into = reached - way  # pixels that the edge has passed; negative ahead of it
            left = into - thick if not flat else reached - ways[x, y][0] - thick  # and that its back has passed
            if into <= -before:
                frame[y][x] = a[y][x]
            elif left >= after:
                frame[y][x] = b[y][x]
            else:
                frame[y][x] = int(into > 0 and left <= 0)
        out.append(frame)
    return out


def _pacman(a: Grid, b: Grid, ts: list[float], direction: str, alternating: bool, clearance: int) -> list[Grid]:
    """Pac-Man eats the old picture and leaves the new one behind. Upwards and downwards there are four of them, side
    by side; `alternating` sends every other one the opposite way."""
    size = W if direction in ("left", "right") else H
    middle = (H - 1) // 2
    radius = middle if size == W else middle - 1  # side by side they need a gap
    reach = radius + 1.5 + clearance  # from its center to where nothing is seen of it any more
    ways = _ways(direction)
    if alternating and size == H:
        ways = {cell: (size - 1 - along if across // H % 2 else along, across) for cell, (along, across) in ways.items()}
    out = []
    for k, t in enumerate(ts):
        center = t * (size - 1 + 2 * reach) - reach
        mouth = (0.85, 0.4, 0.0, 0.4)[k % 4]  # how far it is open: pixels up and down per pixel ahead
        frame = blank()
        for (x, y), (along, across) in ways.items():
            u, v = along - center, across % H - middle
            away = math.hypot(u, v)
            if away <= radius + 0.4:
                eye, bite = abs(u - 0.5) <= 0.5 and v == 2 - radius, u > -0.5 and abs(v) < (u + 1) * mouth
                frame[y][x] = int(not eye and not bite)
            elif away > radius + 0.5 + clearance:  # the ring around it is dark
                frame[y][x] = (a if u > 0 else b)[y][x]
        out.append(frame)
    return out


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


# ---------------------------------------------------------------- looks
class Blink(NamedTuple):
    every: int  # frames from one blink to the next


Look = tuple[Border | None, Inversion | None, Blink | None]  # one per lane
Phase = tuple[int, int]  # a frame's number in a run of frames with the same style, and the length of this run


def border_style(seg: dict) -> Border | None:
    """The border a look segment draws."""
    style = _choice(seg, "style", (*BORDERS, *BORDER_PRESETS))
    seg = LOOK_DEFAULTS | BORDER_PRESETS.get(style, {}) | seg
    if style == "dashes" or style in BORDER_PRESETS:
        direction = _choice(seg, "border_direction", BORDER_DIRECTIONS)
        speed = _float(seg, "border_speed", 1, *RANGES["border_speed"])
        dash, gap = (_int(seg, k, LOOK_DEFAULTS[k], *RANGES[k]) for k in ("border_dash", "border_gap"))
        return Border("dashes", dash, gap, -speed if direction == "counterclockwise" else speed, sides=_border_sides(seg))
    if style == "blink":
        return Border(style, blink=_int(seg, "border_blink", 8, *RANGES["border_blink"]), sides=_border_sides(seg))
    return Border(style, sides=_border_sides(seg)) if style else None


def _border_sides(seg: dict) -> tuple[str, ...]:
    sides = seg["border_sides"]
    if not isinstance(sides, list) or any(side not in BORDER_SIDES for side in sides):
        raise ValueError(f"border_sides must be a list of {', '.join(BORDER_SIDES)}")
    return tuple(side for side in BORDER_SIDES if side in sides)


def inversion_style(seg: dict) -> Inversion | None:
    style = _choice(seg, "style", INVERSIONS)
    period = {"blink": "invert_blink", "wipe": "invert_sweep"}.get(style)
    return Inversion(style, _int(seg, period, LOOK_DEFAULTS[period], *RANGES[period]) if period else 0) if style else None


def blink_style(seg: dict) -> Blink:
    return Blink(_int(seg, "blink_every", 8, *RANGES["blink_every"]))


LANE_STYLES = {"border": border_style, "invert": inversion_style, "blink": blink_style}


def _anchor(seg: dict, key: str, spans: list[tuple[int, int]], total: int) -> int:
    """The frame at which a segment begins ("from") or ends ("to", exclusive): an edge of a block, shifted."""
    where = seg.get(key)
    if where is None:
        return 0 if key == "from" else total
    if not isinstance(where, dict):
        raise ValueError(f"a look segment's {key} must be an object")
    i = _int(where, "block", -1, -1, len(spans))
    if not 0 <= i < len(spans):  # the editor leaves such an end out when it opens the show
        raise ValueError(f"a look segment's {key} must name one of the {len(spans)} blocks")
    start, length = spans[i]
    edge = _choice(where, "edge", EDGES) if "edge" in where else ("start" if key == "from" else "end")
    return max(0, min(total, (start if edge == "start" else start + length) + _int(where, "offset", 0, *RANGES["offset"])))


def _phases(styles: list) -> list[Phase]:
    """Animated looks run on smoothly as long as consecutive frames have the same style, also across the loop."""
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


def _dressed(picture: Grid, look: Look, phases: tuple[Phase, Phase, Phase]) -> Grid:
    """Draw the looks into a picture."""
    border, inversion, blink = look
    if border:
        picture = effects.with_border(picture, border, *phases[0])
    if inversion:
        picture = effects.inverted(picture, inversion, *phases[1])
    if blink:
        picture = effects.blinked(picture, blink.every, *phases[2])
    return picture


# ---------------------------------------------------------------- compile
class _Circle(Exception):
    """A block waits for itself through its bindings."""


def needs(b: dict) -> tuple[bool, bool]:
    """Whether a block takes the previous block's end, and whether it takes the next block's start."""
    kind = b["type"]
    if kind == "grains":
        rises = _choice(b, "way", WAYS) == "rises"
        return not rises, rises
    if kind in CHANGES:
        return True, True
    if kind == "hold":
        shows = _choice(b, "show", ("previous", "next")) or "previous"
        return shows == "previous", shows == "next"
    return kind == "life" and b.get("start") == "previous", False


class TooLong(ValueError):
    """The show has more frames than the editor handles."""

    def __init__(self, lengths: list[int]):
        super().__init__(f"more than {MAX_TOTAL_FRAMES} frames")
        self.lengths = lengths  # of the blocks


def modern(b):
    """A block of an older show as it is written now."""
    former = FORMER_TYPES.get(str(b.get("type"))) if isinstance(b, dict) else None
    return {**former, **b, "type": former["type"]} if former else b


class _Compiler:
    def __init__(self, show: dict):
        timeline = show["timeline"]
        blocks = timeline.get("blocks", [])
        if not isinstance(blocks, list) or not 1 <= len(blocks) <= MAX_BLOCKS:
            raise ValueError(f"a timeline needs 1..{MAX_BLOCKS} blocks")
        self.blocks = blocks = [modern(b) for b in blocks]
        for i, b in enumerate(blocks, 1):
            if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
                raise ValueError(f"block {i}: unknown type")
        lanes = timeline.get("looks") or {}
        if not isinstance(lanes, dict) or set(lanes) - set(LANES):
            raise ValueError(f"looks must have the lanes {', '.join(LANES)}")
        self.lanes: dict[str, list[tuple[dict, object]]] = {}
        for lane in LANES:
            segments = lanes.get(lane) or []
            if not isinstance(segments, list) or not all(isinstance(seg, dict) for seg in segments):
                raise ValueError(f"the {lane} lane must be a list of segments")
            self.lanes[lane] = [(seg, LANE_STYLES[lane](seg)) for seg in segments]
        self.bodies: dict = {}

    def takes_looks(self, i: int) -> bool:
        b = self.blocks[i]
        return b["type"] in TRANSITIONS and _bool(b, "take_looks", False)

    def run(self, known: tuple | None) -> tuple[list[list[Grid]], dict[int, str]]:
        """The frames of each block without looks, and the blocks whose bindings go round in a circle.
        `known`: the spans and the looks of each frame found by the run before, for blocks that take looks along."""
        self.known, self.done, self.waiting, self.issues = known, {}, set(), {}
        self.asking: list[tuple[int, str]] = []  # blocks waiting for a neighbour, and for which one
        return [self.frames(i) for i in range(len(self.blocks))], self.issues

    def frames(self, i: int) -> list[Grid]:
        if i in self.done:
            return self.done[i]
        if i in self.waiting:  # every block from i on waits for the next one in the circle
            circle = self.asking[next(k for k, (j, _) in enumerate(self.asking) if j == i) :]
            for j, side in circle:
                self.issues.setdefault(j, side)
            raise _Circle
        self.waiting.add(i)
        try:
            previous, following = needs(self.blocks[i])
            a = self.neighbour(i, -1) if previous else None
            z = self.neighbour(i, 1) if following else None
            self.done[i] = self.body(i, a, z)
        finally:
            self.waiting.discard(i)
        return self.done[i]

    def neighbour(self, i: int, step: int) -> Grid:
        """The end of the block before i (step -1) or the start of the one after it (step 1)."""
        j = (i + step) % len(self.blocks)
        self.asking.append((i, "previous" if step < 0 else "next"))
        try:
            frames = self.frames(j)
        except _Circle:
            return blank()
        finally:
            self.asking.pop()
        picture = frames[-1] if step < 0 else frames[0]
        if self.takes_looks(i) and self.known:
            spans, looks, phases = self.known
            start, length = spans[i]
            at = (start - 1 if step < 0 else start + length) % len(looks)
            picture = _dressed(picture, looks[at][:2] + (None,), phases[at])
        return picture

    def body(self, i: int, a: Grid | None, z: Grid | None) -> list[Grid]:
        b = self.blocks[i]
        key = i, str(a), str(z)
        if key in self.bodies:
            return self.bodies[key]
        kind, margin = b["type"], _int(b, "margin", 0, *RANGES["margin"])
        if kind == "text":
            out = _text_block(b, margin)
        elif kind == "life":
            out = _life_block(b, a)
        elif kind in MADE:
            out = _made_block(b, margin)
        elif kind == "hold":
            out = [a if a is not None else z] * _int(b, "frames", 4, *RANGES["frames"])
        elif kind in TRANSITIONS:
            # A collapse leaves its own pile behind, a rise begins with its own pile.
            out = _transition(b, a if a is not None else blank(), z if z is not None else blank(), margin) or [a or z]
        else:
            drawn = b.get("frames") or []
            if not isinstance(drawn, list):
                raise ValueError(f"block {i + 1}: frames must be a list")
            out = [_grid(f) for f in drawn[:MAX_TOTAL_FRAMES]] or [blank()]
        self.bodies[key] = out
        return out

    def looks(self, spans: list[tuple[int, int]], total: int) -> list[Look]:
        """The look of each frame: what the lanes draw there."""
        styles: dict[str, list] = {lane: [None] * total for lane in LANES}
        for lane, segments in self.lanes.items():
            for seg, style in segments:
                for f in range(_anchor(seg, "from", spans, total), _anchor(seg, "to", spans, total)):
                    styles[lane][f] = style
        for i, (start, length) in enumerate(spans):
            if self.takes_looks(i):  # its pictures have the looks already
                for lane in ("border", "invert"):
                    styles[lane][start : start + length] = [None] * length
        return list(zip(*(styles[lane] for lane in LANES)))


def _segments(compiler: _Compiler, bodies: list[list[Grid]], spans, issues: dict[int, str]) -> list[dict]:
    out = []
    for i, (frames, (start, length)) in enumerate(zip(bodies, spans)):
        previous, following = needs(compiler.blocks[i])
        seg = {"index": i, "type": compiler.blocks[i]["type"], "start": start, "length": length,
               "needs": [side for side, needed in (("previous", previous), ("next", following)) if needed],
               "last": ["".join(map(str, row)) for row in frames[-1]]}  # fmt: skip
        if i in issues:
            seg["issue"] = issues[i]
        out.append(seg)
    return out


def compile_timeline(show: dict) -> tuple[list[Grid], list[dict]]:
    """Return (frames, segments). A segment tells where a block's frames are, which neighbours it takes
    pictures from ("needs"), its last picture without looks, and an "issue" if a binding goes round in a circle."""
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        raise ValueError("a show needs a timeline")
    compiler, known = _Compiler(show), None
    # Blocks that take looks along need the looks at their ends, which depend on where the blocks are,
    # and some transitions end early depending on the picture. So repeat until nothing changes.
    for _ in range(4):
        bodies, issues = compiler.run(known)
        spans, start = [], 0
        for frames in bodies:
            spans.append((start, len(frames)))
            start += len(frames)
        if start > MAX_TOTAL_FRAMES:
            raise TooLong([length for _, length in spans])
        looks = compiler.looks(spans, start)
        phases = list(zip(*(_phases([look[k] for look in looks]) for k in range(len(LANES)))))
        found = spans, looks, phases
        if not any(compiler.takes_looks(i) for i in range(len(bodies))) or known and found[:2] == known[:2]:
            break
        known = found
    frames = [_dressed(f, look, p) for f, look, p in zip((f for body in bodies for f in body), looks, phases)]
    return frames, _segments(compiler, bodies, spans, issues)
