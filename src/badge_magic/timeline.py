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
clip set its look (see effects.py); a transition keeps the look of the clip before it.

A "hold" clip holds the last picture. In a "juggle" clip, the pixels of the last picture hop over
into the pile that the next clip rises from (transitions "rise_..."), so that both fit together.

A "ticker" clip is a scrolling text that the badge scrolls by itself (no frame limit).
It becomes its own badge message, so transitions into and out of it are always cuts.

A show is a timeline plus playback settings; `show_messages` splits it into badge
messages (at most 42 frames each). In M1-8 mode the badge plays every message once and
moves on without a pause, so the split is invisible.

    {"speed": 4, "brightness": 100, "blink": false, "messages": "auto", "timeline": {...}}

With "messages": "manual", a clip with "new_message": true starts a new badge message and
nothing else is split; each message may then hold at most 42 frames.
"""

import math
import random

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

CLIP_TYPES = ("text", "drawing", "life", "hold", "juggle", "ticker")
TICKER_DIRECTIONS = ("left", "right")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter", "run", "jump", "pixels")
RISES = tuple(f"rise_{kind}" for kind in FALLS)
TRANSITIONS = ("cut", "wipe", "push", "dissolve", "morph", "life", "blinds", "iris", "flash", *FALLS, *RISES)
DIRECTIONS = ("left", "right", "up", "down")
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "morph": 6, "life": 6, "blinds": 4,
                             "iris": 5, "flash": 2, "sand": 12, "sand_slow": 14, "snow": 14,
                             "rise_sand": 12, "rise_sand_slow": 14, "rise_snow": 14}  # fmt: skip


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
    rng = random.Random(_int(t, "seed", 1, 0, 2**31))
    if kind in FALLS:
        return effects.collapse(kind, a, n, rng, inset)
    if kind in RISES:
        return effects.collapse(kind.removeprefix("rise_"), b, n, rng, inset)[::-1]
    ts = [(k + 1) / (n + 1) for k in range(n)]
    out: list[Grid] = []

    if kind == "wipe":
        for t_ in ts:
            f = blank()
            for y in range(H):
                for x in range(W):
                    pos = {"left": (W - 1 - x) / W, "right": x / W, "up": (H - 1 - y) / H, "down": y / H}[direction]
                    f[y][x] = b[y][x] if pos < _ease(t_) else a[y][x]
            out.append(f)
    elif kind == "push":
        horizontal = direction in ("left", "right")
        size = W if horizontal else H
        for t_ in ts:
            off = round(_ease(t_) * size)
            f = blank()
            for y in range(H):
                for x in range(W):
                    if direction == "left":
                        sx = x + off
                        f[y][x] = a[y][sx] if sx < W else b[y][sx - W]
                    elif direction == "right":
                        sx = x - off
                        f[y][x] = a[y][sx] if sx >= 0 else b[y][sx + W]
                    elif direction == "up":
                        sy = y + off
                        f[y][x] = a[sy][x] if sy < H else b[sy - H][x]
                    else:
                        sy = y - off
                        f[y][x] = a[sy][x] if sy >= 0 else b[sy + H][x]
            out.append(f)
    elif kind == "dissolve":
        cells = [(x, y) for y in range(H) for x in range(W)]
        rng.shuffle(cells)
        for t_ in ts:
            f = [r[:] for r in a]
            for x, y in cells[: round(t_ * len(cells))]:
                f[y][x] = b[y][x]
            out.append(f)
    elif kind == "morph":
        pa, pb = sorted(_lit(a)), sorted(_lit(b))
        if not pa or not pb:
            return transition({**t, "type": "dissolve"}, a, b)
        m = max(len(pa), len(pb))
        pairs = [(pa[i * len(pa) // m], pb[i * len(pb) // m]) for i in range(m)]
        for t_ in ts:
            e = _ease(t_)
            f = blank()
            for (ax, ay), (bx, by) in pairs:
                f[round(ay + (by - ay) * e)][round(ax + (bx - ax) * e)] = 1
            out.append(f)
    elif kind == "life":
        g = a
        for _ in range(n):
            g = life_step(g, True)
            out.append(g)
    elif kind == "blinds":
        band = 3
        for t_ in ts:
            shown = math.ceil(t_ * band)
            out.append([(b[y] if y % band < shown else a[y])[:] for y in range(H)])
    elif kind == "iris":
        cx, cy = (W - 1) / 2, (H - 1) / 2
        rmax = math.hypot(cx, cy) + 1
        for t_ in ts:
            r = _ease(t_) * rmax
            out.append([[b[y][x] if math.hypot(x - cx, (y - cy) * 2) <= r * 1.2 else a[y][x]
                         for x in range(W)] for y in range(H)])  # fmt: skip
    elif kind == "flash":
        inv = lambda g: [[1 - v for v in r] for r in g]  # noqa: E731
        seq = [inv(a), blank(), inv(b)]
        out = [seq[i % len(seq)] for i in range(n)]
    return out


# ---------------------------------------------------------------- compile
def _clip_body(show: dict, c: dict, previous: Grid | None) -> list[Grid]:
    if c["type"] == "text":
        return _text_clip(c, _inset(show, c) > 0)
    if c["type"] == "life":
        return _life_clip(c, previous)
    drawn = c.get("frames") or []
    if not isinstance(drawn, list):
        raise ValueError("the frames of a drawing must be a list")
    return [_grid(f) for f in drawn[:MAX_TOTAL_FRAMES]] or [blank()]


def _inset(show: dict, c: dict) -> int:
    """Width of the clip's border."""
    return int(clip_look(show, c)[0] is not None)


def _next_pile(show: dict, i: int, first: Grid | None) -> Grid | None:
    """The pile from which a picture rises after clip i, if there are only pauses in between."""
    clips, loop = show["timeline"]["clips"], show["timeline"].get("loop")

    def pile(trans, picture: Grid, before: dict) -> Grid:
        return transition(trans, blank(), picture, _inset(show, before))[0]

    for before, c in zip(clips[i:], clips[i + 1 :]):
        trans = c.get("transition")
        kind = trans.get("type", "cut") if isinstance(trans, dict) else "cut"
        if kind in RISES and (c["type"] in ("text", "drawing") or c["type"] == "life" and c.get("start") != "previous"):
            return pile(trans, _clip_body(show, c, None)[0], before)
        if kind != "cut" or c["type"] != "hold":
            return None
    if isinstance(loop, dict) and loop.get("type") in RISES and first and clips[0]["type"] != "ticker":
        return pile(loop, first, clips[-1])
    return None


def compile_timeline(show: dict) -> tuple[list[Grid], list[dict]]:
    """Return (frames, segments). Segments map frame ranges back to clips/transitions."""
    timeline = show["timeline"]
    clips = timeline.get("clips", [])
    if not isinstance(clips, list) or not 1 <= len(clips) <= MAX_CLIPS:
        raise ValueError(f"a timeline needs 1..{MAX_CLIPS} clips")
    for i, c in enumerate(clips, 1):
        if not isinstance(c, dict) or c.get("type") not in CLIP_TYPES:
            raise ValueError(f"clip {i}: unknown type")
    frames: list[Grid] = []
    segments: list[dict] = []

    def add(kind: str, index: int, new: list[Grid], look: tuple):
        segments.append({"kind": kind, "index": index, "start": len(frames), "length": len(new)})
        if kind == "clip":
            segments[-1]["last"] = ["".join(map(str, row)) for row in new[-1]]  # without border and inversion
        looks.extend([look] * len(new))
        frames.extend(new)
        if len(frames) > MAX_TOTAL_FRAMES:
            raise ValueError(f"more than {MAX_TOTAL_FRAMES} frames")

    looks: list[tuple[str | None, str | None]] = []  # border and inversion of each frame
    previous: Grid | None = None  # last frame shown; None at the start and after a ticker
    old = look = (None, None)
    for i, c in enumerate(clips):
        old, look = look, clip_look(show, c)
        if c["type"] == "ticker":
            ticker_image(c)  # validate
            segments.append({"kind": "clip", "index": i, "start": len(frames), "length": 0, "ticker": True})
            previous = None
            continue
        trans = c.get("transition") if previous is not None and isinstance(c.get("transition"), dict) else None
        if c["type"] in ("hold", "juggle"):
            # These go on with whatever the transition ends on, e.g. the pile of a sand fall.
            between = transition(trans, previous, previous, int(old[0] is not None)) if trans else []
            add("transition", i, between, old)
            last = between[-1] if between and trans.get("type") not in RISES else (previous or blank())
            n = _int(c, "frames", 4, 1, 200)
            if c["type"] == "hold":
                body = [last] * n
            else:
                rng = random.Random(_int(c, "seed", 1, 0, 2**31))
                body = effects.juggle(last, _next_pile(show, i, frames[0] if frames else None), n, rng, _inset(show, c))
            add("clip", i, body, look)
            previous = frames[-1]
            continue
        body = _clip_body(show, c, previous)
        if trans:
            add("transition", i, transition(trans, previous, body[0], int(old[0] is not None)), old)
        add("clip", i, body, look)
        previous = frames[-1]

    loop = timeline.get("loop")
    ends_with_ticker = clips[0].get("type") == "ticker" or clips[-1].get("type") == "ticker"
    if isinstance(loop, dict) and len(frames) > 1 and not ends_with_ticker:
        add("loop", -1, transition(loop, frames[-1], frames[0], int(look[0] is not None)), look)
    return with_looks(frames, looks), segments


def clip_look(show: dict, c: dict) -> tuple[str | None, str | None]:
    """Border and inversion of a clip. Older projects have one "marquee" border for the whole show."""
    border = _choice(c, "border", BORDERS) or ("ants" if show.get("marquee") else None)
    return border, _choice(c, "invert", INVERSIONS)


def with_looks(frames: list[Grid], looks: list[tuple[str | None, str | None]]) -> list[Grid]:
    """Draw borders and inversions. Each runs on smoothly as long as consecutive clips use the same style."""

    def draw(frames: list[Grid], styles: list[str | None], layer) -> list[Grid]:
        n = len(frames)
        # Start where the style changes, so a style that is used at the end and at the beginning runs on, too.
        first = next((i for i in range(n) if styles[i] != styles[i - 1]), 0)
        out, i = frames[:], 0
        while i < n:
            style, length = styles[(first + i) % n], 1
            while i + length < n and styles[(first + i + length) % n] == style:
                length += 1
            if style:
                for k in range(length):
                    j = (first + i + k) % n
                    out[j] = layer(frames[j], style, k, length)
            i += length
        return out

    frames = draw(frames, [border for border, _ in looks], effects.with_border)
    return draw(frames, [invert for _, invert in looks], effects.inverted)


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
