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
clip set its look (see effects.py). A transition changes one finished picture into the other,
including their looks; only what both have in common stays in place meanwhile, e.g. the same border.

A "hold" clip is a pause. It shows the last picture, or with "show": "next" the first picture of what
follows, in the look of that clip: if it rises from a pile (transitions "rise_..."), this pile, else
its first frame. With "inverted": false, it is not inverted even if that clip is; the transition
after the pause then leads from the normal picture or pile to the inverted clip.

A "ticker" clip is a scrolling text that the badge scrolls by itself (no frame limit).
It becomes its own badge message, so transitions into and out of it are always cuts.

A show is a timeline plus playback settings; `show_messages` splits it into badge
messages (at most 42 frames each). In M1-8 mode the badge plays every message once and
moves on without a pause, so the split is invisible.

    {"speed": 4, "brightness": 100, "blink": false, "messages": "auto", "timeline": {...}}

With "messages": "manual", a clip with "new_message": true starts a new badge message and
nothing else is split; each message may then hold at most 42 frames.
"""

import json
import math
import random
from collections.abc import Callable
from functools import lru_cache

from . import effects
from .effects import BORDERS, FALLS, INVERSIONS, OUTLINES, Pixels, join, shifted, to_grid
from .font import FONTS, render_letters
from .patterns import SCENES, life_step, scene
from .protocol import (
    FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, MODES, W, Grid,
    Message, build_payload, frames_to_strip, grid_to_bitmap,
)  # fmt: skip

MAX_CLIPS = 40
MAX_TOTAL_FRAMES = 400  # generous editing limit; the badge itself plays fewer
MAX_TEXT = 200
MAX_TICKER_TEXT = 500
MAX_TICKER_W = 2000
FRAME_BYTES = FRAME_W // 8 * H

CLIP_TYPES = ("text", "drawing", "life", "hold", "ticker")
TICKER_DIRECTIONS = ("left", "right")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter", "run", "jump", "pixels")
RISES = tuple(f"rise_{kind}" for kind in FALLS)
TRANSITIONS = ("cut", "wipe", "push", "dissolve", "morph", "juggle", "life", "blinds", "iris", "flash", *FALLS, *RISES)
LEAVES_PICTURE = (*FALLS, "life")  # a pause that shows the last picture shows what these leave, e.g. a pile
DIRECTIONS = ("left", "right", "up", "down")
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "morph": 6, "juggle": 16, "life": 6, "blinds": 4,
                             "iris": 5, "flash": 2, "sand": 12, "sand_slow": 14, "snow": 14,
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


def _choice(d: dict, key: str, options: tuple[str, ...]) -> str | None:
    """One of the options, or None if it is not set."""
    value = d.get(key) or "none"
    if value != "none" and value not in options:
        raise ValueError(f"unknown {key} {value!r}")
    return None if value == "none" else value


def _grid(rows) -> Grid:
    if not isinstance(rows, list) or len(rows) != H or any(
        not isinstance(r, str) or len(r) != W or set(r) - {"0", "1"} for r in rows
    ):
        raise ValueError(f"a frame must be {H} strings of {W} '0'/'1'")
    return [[int(c) for c in r] for r in rows]


# ---------------------------------------------------------------- text
def _letters(c: dict, text: str, room: int | None = None) -> tuple[list[Pixels], int]:
    """Lit pixels of each letter and the width of the text. An automatic gap makes outlined letters fit into `room`."""
    font = c.get("font") or ("bold" if c.get("bold") else "normal")  # "bold": from older projects
    if font not in FONTS:
        raise ValueError(f"unknown font {font!r}")
    if c.get("gap") not in (None, ""):
        letters, width = render_letters(text, font, _int(c, "gap", 1, 0, 8))
    else:
        for gap in (3, 2, 1) if _choice(c, "outline", OUTLINES) else (1,):
            letters, width = render_letters(text, font, gap)
            if room is None or width <= room:
                break
    up = _int(c, "raise", 0, -3, 3)
    return [shifted(letter, 0, -up) for letter in letters], width


def _text_clip(c: dict, border: bool) -> list[Grid]:
    motion = c.get("motion", "still")
    style = _choice(c, "outline", OUTLINES)
    around = 1 if style else 0
    letters, width = _letters(c, str(c.get("text", ""))[:MAX_TEXT], None if motion == "scroll_through" else W - 2)
    left = (W - width) // 2
    letters = [shifted(letter, left) for letter in letters]
    text = join(letters)
    step, hold, move = _int(c, "step", 3, 1, 8), _int(c, "hold", 6, 0, 200), _int(c, "move", 24, 4, 120)
    from_right = _choice(c, "from", TICKER_DIRECTIONS) != "left"
    start = W - left + around if from_right else -(left + width + around)  # just outside the display
    towards = -step if from_right else step
    inset = border + around

    if motion not in TEXT_MOTIONS:
        raise ValueError(f"unknown text motion {motion!r}")
    if motion == "still" or not letters:
        pictures = [text] * max(1, hold)
    elif motion == "scroll_in":
        pictures = [shifted(text, dx) for dx in range(start, 0, towards)] + [text] * (hold + 1)
    elif motion == "scroll_through":
        end = -(left + width + around) if from_right else W - left + around
        pictures = [shifted(text, dx) for dx in range(start, end + towards // step, towards)]
    elif motion == "typewriter":
        pictures = [join(letters[: i + 1]) for i in range(len(letters))] + [text] * hold
    elif motion == "run":
        pictures = effects.run(letters, hold, move, from_right)
    elif motion == "jump":
        pictures = effects.jump(letters, hold, move, inset)
    else:
        pictures = effects.pixels(letters, hold, move, inset, random.Random(1))
    if style:
        pictures = [effects.outline(p, style, i, len(pictures)) for i, p in enumerate(pictures)]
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


def ticker_bytes(img: Grid) -> int:
    return -(-len(img[0]) // 8) * H


# ---------------------------------------------------------------- life
def _life_clip(c: dict, previous: Grid | None) -> list[Grid]:
    start = c.get("start", "own")
    if start not in ("own", "previous", *SCENES):
        raise ValueError(f"unknown start {start!r}")
    from_previous = start == "previous" and previous is not None
    count = _int(c, "generations", 20, 1, MAX_TOTAL_FRAMES)  # shown ones, so this is the number of frames
    every = _int(c, "every", 1, 1, 8)
    skip = _int(c, "skip", 0, 0, 2000)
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


# ---------------------------------------------------------------- transitions
def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def _lit(g: Grid) -> list[tuple[int, int]]:
    return [(x, y) for y in range(H) for x in range(W) if g[y][x]]


def transition_options(t: dict, kind: str) -> dict[str, str]:
    """The settings of a transition besides frames, direction and seed."""
    options = {}
    for key, (default, choices) in TRANSITION_OPTIONS.get(kind, {}).items():
        options[key] = str(t.get(key) or default)
        if options[key] not in choices:
            raise ValueError(f"unknown {key} {options[key]!r}")
    return options


def transition(t: dict, a: Grid, b: Grid, inset: int = 0) -> list[Grid]:
    """Frames strictly between a (last frame before) and b (first frame after).

    Pictures collapse and rise inside a border of `inset` pixels.
    """
    kind = t.get("type", "cut")
    if kind not in TRANSITIONS:
        raise ValueError(f"unknown transition {kind!r}")
    if kind == "cut":
        return []
    n = _int(t, "frames", DEFAULT_TRANSITION_FRAMES[kind], 1, 60)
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
Look = tuple[str | None, str | None]  # border and inversion
Phase = tuple[int, int]  # a frame's number in a run of frames with the same style, and the length of this run


def clip_look(show: dict, c: dict) -> Look:
    """The look that is set for a clip. Older projects have one "marquee" border for the whole show."""
    border = _choice(c, "border", BORDERS) or ("ants" if show.get("marquee") else None)
    return border, _choice(c, "invert", INVERSIONS)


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

    def phases(styles: list[str | None]) -> list[Phase]:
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
        self.looks = [clip_look(show, c) for c in clips]
        for i in [*reversed(range(len(clips)))] * 2:  # twice, because the first clip follows the last one
            if self.shows_next(i) and self.following(i):
                border, invert = self.looks[(i + 1) % len(clips)]
                if invert and clips[i].get("inverted") is False:
                    # A pile of an inverted clip that is not inverted itself contains the pixels of the border, too.
                    border, invert = None if self.following(i)[1] in RISES else border, None
                self.looks[i] = border, invert
        self.bodies: dict = {}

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
                ticker_image(c)  # validate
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
                body = [picture] * _int(c, "frames", 4, 1, 200)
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
    compiler, known = _Compiler(show), []
    # How far an animated border has moved when a transition begins depends on the length of the show,
    # and some transitions end early, depending on the picture. So repeat until the lengths are known.
    for _ in range(4):
        frames, segments, looks = compiler.run(known)
        if looks == known:
            break
        known = looks
    return [_dressed(frame, look, phases=p) for frame, look, p in zip(frames, looks, _phases(looks))], segments


# ---------------------------------------------------------------- show -> badge messages
def _chunks(start: int, n: int) -> list[tuple[int, int]]:
    """Split n frames into as few, evenly sized pieces of at most 42 frames as possible."""
    k = -(-n // MAX_ANIMATION_FRAMES)
    sizes = [n // k + (j < n % k) for j in range(k)]
    out, pos = [], start
    for size in sizes:
        out.append((pos, size))
        pos += size
    return out


def plan_show(show: dict) -> dict:
    """Compile a show and lay it out as badge messages.

    Returns frames, segments, parts (one per badge message, in playback order) and the
    memory use. Limits are reported in "problems" instead of raised, so an editor can
    still preview a show that is too long.
    """
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        raise ValueError("a show needs a timeline")
    timeline = show["timeline"]
    frames, segments = compile_timeline(show)
    clips = timeline["clips"]
    manual = show.get("messages", "auto") == "manual"
    breaks = set()
    if manual:
        for i, c in enumerate(clips[1:], 1):
            if c.get("new_message"):
                breaks.add(min(sg["start"] for sg in segments if sg["index"] == i and sg["kind"] != "loop"))
    parts: list[dict] = []
    run_start = 0

    def flush(end: int):
        if end <= run_start:
            return
        if not manual:
            parts.extend({"kind": "animation", "start": s, "length": n} for s, n in _chunks(run_start, end - run_start))
            return
        cuts = [run_start] + sorted(b for b in breaks if run_start < b < end) + [end]
        parts.extend({"kind": "animation", "start": a, "length": b - a} for a, b in zip(cuts, cuts[1:]))

    for seg in segments:
        if seg.get("ticker"):
            flush(seg["start"])
            run_start = seg["start"]
            img = ticker_image(clips[seg["index"]])
            parts.append({"kind": "ticker", "index": seg["index"], "width": len(img[0]), "bytes": ticker_bytes(img)})
    flush(len(frames))

    data = 64 + len(frames) * FRAME_BYTES + sum(p["bytes"] for p in parts if p["kind"] == "ticker")
    used = data + (-data % 64)
    ticker_total = sum(p["bytes"] for p in parts if p["kind"] == "ticker")
    problems = []
    for n, p in enumerate(parts, 1):
        if p["kind"] == "animation" and p["length"] > MAX_ANIMATION_FRAMES:
            problems.append(f"Badge message {n} has {p['length']} frames, the badge plays at most "
                            f"{MAX_ANIMATION_FRAMES} per message. Start a new message earlier or switch to automatic.")
    if len(parts) > MAX_MESSAGES:
        problems.append(f"The show needs {len(parts)} badge messages, the badge holds {MAX_MESSAGES}. "
                        "Use fewer scrolling texts or fewer frames.")
    if used > MAX_BYTES:
        problems.append(f"The show needs {used} bytes, the badge holds {MAX_BYTES}. Shorten it.")
    return {
        "frames": frames,
        "segments": segments,
        "parts": parts,
        "bytes": used,
        "maxFrames": (MAX_BYTES - 64 - ticker_total) // FRAME_BYTES,
        "problems": problems,
    }


def show_messages(show: dict, plan: dict | None = None) -> list[Message]:
    """Badge messages for a show; raises ValueError if it does not fit."""
    plan = plan or plan_show(show)
    if plan["problems"]:
        raise ValueError(" ".join(plan["problems"]))
    speed = _int(show, "speed", 4, 1, 8)
    blink = bool(show.get("blink"))
    clips = show["timeline"]["clips"]
    messages = []
    for p in plan["parts"]:
        if p["kind"] == "animation":
            frames = plan["frames"][p["start"] : p["start"] + p["length"]]
            m = Message(grid_to_bitmap(frames_to_strip(frames)), MODES["animation"], speed)
            m.blink = blink
        else:
            c = clips[p["index"]]
            direction = c.get("direction", "left")
            if direction not in TICKER_DIRECTIONS:
                raise ValueError(f"unknown scroll direction {direction!r}")
            m = Message(grid_to_bitmap(ticker_image(c)), MODES[direction], _int(c, "speed", 4, 1, 8))
            m.blink = blink
            m.marquee = clip_look(show, c)[0] is not None  # scrolling texts can only have the badge's own border
        messages.append(m)
    return messages


def show_payload(show: dict, plan: dict | None = None) -> bytes:
    """The complete upload for a show; raises ValueError if it does not fit."""
    return build_payload(show_messages(show, plan), _int(show, "brightness", 100, 0, 100))
