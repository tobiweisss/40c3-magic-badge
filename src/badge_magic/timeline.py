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

Each clip's "transition" leads into that clip from the previous one.
"""

import math
import random

from .font import render_text
from .patterns import life_step, sand_step
from .protocol import H, W, Grid

MAX_CLIPS = 40
MAX_TOTAL_FRAMES = 400  # generous editing limit; the badge itself plays fewer
MAX_TEXT = 200

CLIP_TYPES = ("text", "drawing", "life", "hold")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter")
TRANSITIONS = ("cut", "wipe", "push", "dissolve", "sand", "morph", "life", "blinds", "iris", "flash")
DIRECTIONS = ("left", "right", "up", "down")
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "sand": 12, "morph": 6,
                             "life": 6, "blinds": 4, "iris": 5, "flash": 2}  # fmt: skip


def blank() -> Grid:
    return [[0] * W for _ in range(H)]


def _int(d: dict, key: str, default: int, lo: int, hi: int) -> int:
    try:
        v = int(d.get(key, default))
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def _grid(rows) -> Grid:
    if not isinstance(rows, list) or len(rows) != H or any(
        not isinstance(r, str) or len(r) != W or set(r) - {"0", "1"} for r in rows
    ):
        raise ValueError(f"a frame must be {H} strings of {W} '0'/'1'")
    return [[int(c) for c in r] for r in rows]


# ---------------------------------------------------------------- text
def text_image(text: str, bold: bool = False, raise_: int = 0) -> Grid:
    """Rendered text, as wide as needed; raise_ > 0 moves it up."""
    g = render_text(text or " ")
    if bold:
        g = [[v | (r[x - 1] if x else 0) for x, v in enumerate(r + [0])] for r in g]
    if raise_:
        w = len(g[0])
        g = [g[y + raise_] if 0 <= y + raise_ < H else [0] * w for y in range(H)]
    return g


def place(img: Grid, x_off: int) -> Grid:
    """Put img into a W-wide frame with its left edge at x_off (may be off-screen)."""
    w = len(img[0])
    return [[img[y][x - x_off] if 0 <= x - x_off < w else 0 for x in range(W)] for y in range(H)]


def _text_clip(c: dict) -> list[Grid]:
    text = str(c.get("text", ""))[:MAX_TEXT]
    img = text_image(text, bool(c.get("bold")), _int(c, "raise", 0, -3, 3))
    tw = len(img[0])
    center = (W - tw) // 2
    motion = c.get("motion", "still")
    step = _int(c, "step", 3, 1, 8)
    hold = _int(c, "hold", 6, 0, 200)
    if motion == "still":
        return [place(img, center)] * max(1, hold)
    if motion == "scroll_in":
        xs = list(range(W, center, -step)) + [center]
        return [place(img, x) for x in xs] + [place(img, center)] * hold
    if motion == "scroll_through":
        return [place(img, x) for x in range(W, -tw - 1, -step)]
    if motion == "typewriter":
        frames = []
        for i in range(1, len(text) + 1):
            part = text_image(text[:i], bool(c.get("bold")), _int(c, "raise", 0, -3, 3))
            if text[i - 1] != " ":
                frames.append(place(part, center))
        return (frames or [place(img, center)]) + [place(img, center)] * hold
    raise ValueError(f"unknown text motion {motion!r}")


# ---------------------------------------------------------------- life
def _life_clip(c: dict, previous: Grid | None) -> list[Grid]:
    from_previous = c.get("start", "own") == "previous" and previous is not None
    start = previous if from_previous else _grid(c.get("grid", ["0" * W] * H))
    gens = _int(c, "generations", 20, 1, MAX_TOTAL_FRAMES)
    wrap = bool(c.get("wrap", True))
    skip = _int(c, "skip", 0, 0, 2000)
    stop = bool(c.get("stop_on_repeat", True))
    p = 0 if wrap else 60  # hidden border so patterns can leave the view
    grid = [row[:] for row in start] if wrap else (
        [[0] * (W + 2 * p) for _ in range(p)]
        + [[0] * p + row + [0] * p for row in start]
        + [[0] * (W + 2 * p) for _ in range(p)]
    )
    frames, seen = [], set()
    gen = 0
    while len(frames) < gens and gen < skip + gens + 1:
        view = grid if wrap else [r[p : p + W] for r in grid[p : p + H]]
        if gen >= skip and not (from_previous and gen == 0):
            key = tuple(map(tuple, view))
            if stop and key in seen:
                break
            seen.add(key)
            frames.append([r[:] for r in view])
        grid = life_step(grid, wrap)
        gen += 1
    return frames or [start]


# ---------------------------------------------------------------- transitions
def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def _lit(g: Grid) -> list[tuple[int, int]]:
    return [(x, y) for y in range(H) for x in range(W) if g[y][x]]


def transition(t: dict, a: Grid, b: Grid) -> list[Grid]:
    """Frames strictly between a (last frame before) and b (first frame after)."""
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
    elif kind == "sand":
        g = a
        while len(out) < n and (g := sand_step(g, rng)) is not None:
            out.append(g)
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
def compile_timeline(timeline: dict) -> tuple[list[Grid], list[dict]]:
    """Return (frames, segments). Segments map frame ranges back to clips/transitions."""
    clips = timeline.get("clips", [])
    if not isinstance(clips, list) or not 1 <= len(clips) <= MAX_CLIPS:
        raise ValueError(f"a timeline needs 1..{MAX_CLIPS} clips")
    frames: list[Grid] = []
    segments: list[dict] = []

    def add(kind: str, index: int, new: list[Grid]):
        segments.append({"kind": kind, "index": index, "start": len(frames), "length": len(new)})
        frames.extend(new)
        if len(frames) > MAX_TOTAL_FRAMES:
            raise ValueError(f"more than {MAX_TOTAL_FRAMES} frames")

    for i, c in enumerate(clips):
        if not isinstance(c, dict) or c.get("type") not in CLIP_TYPES:
            raise ValueError(f"clip {i + 1}: unknown type")
        previous = frames[-1] if frames else None
        trans = c.get("transition") if previous is not None and isinstance(c.get("transition"), dict) else None
        if c["type"] == "hold":
            # A pause holds whatever its transition ends on, e.g. the pile of a sand fall.
            between = transition(trans, previous, previous) if trans else []
            add("transition", i, between)
            last = between[-1] if between else (previous or blank())
            add("clip", i, [last] * _int(c, "frames", 4, 1, 200))
            continue
        if c["type"] == "text":
            body = _text_clip(c)
        elif c["type"] == "drawing":
            body = [_grid(f) for f in c.get("frames", [])][:MAX_TOTAL_FRAMES] or [blank()]
        else:  # life
            body = _life_clip(c, previous)
        if trans:
            add("transition", i, transition(trans, previous, body[0]))
        add("clip", i, body)

    loop = timeline.get("loop")
    if isinstance(loop, dict) and len(frames) > 1:
        add("loop", -1, transition(loop, frames[-1], frames[0]))
    return [[r[:] for r in f] for f in frames], segments
