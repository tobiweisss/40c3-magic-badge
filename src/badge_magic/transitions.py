"""Transitions: the frames that lead from one picture (the end of the block before) into another (the start of the
block after), and the sand and snow that collapses into a pile or rises from one.

Pictures are sets of lit pixels (x, y) here, which may lie outside the display while something moves in or out.
Functions that need randomness take a seeded generator, so the same show always gives the same frames.
"""

import math
import random
from collections.abc import Callable
from typing import NamedTuple

from .glitches import glitch_over
from .picture import H, W, Grid, Pixels, blank, hop, in_field, middle, on_display, shifted, to_grid, to_pixels
from .seeds import rng as seeded


OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def _lit(g: Grid) -> list[tuple[int, int]]:
    return [(x, y) for y in range(H) for x in range(W) if g[y][x]]


def transition(t: dict, a: Grid, b: Grid, margin: int = 0) -> list[Grid]:
    """Frames strictly between a (the previous end) and b (the next start), of a transition block as
    settings.parse_block() returns it.

    Pictures collapse, rise and juggle in the playing field, `margin` pixels in from the edge.
    """
    kind, n, direction = t["type"], t["frames"], t["direction"]
    rng = seeded(t["seed"])
    if kind == "grains":
        rises, start = t["way"] == "rises", t["start"]
        if rises:  # what appears first is what would fall last
            start = OPPOSITE.get(start, start)
        wind = {"none": 0, "left": -1, "right": 1}[t["wind"]]
        stays = {"little": 0.15, "medium": 0.35, "all": 1}[t["stays"]]
        pictures = collapse(t["material"], b if rises else a, n, rng, margin, wind, start, stays)
        return pictures[::-1] if rises else pictures  # a rise is a collapse backwards
    if kind == "juggle":
        return juggle(a, b, n, rng, margin, height=t["height"], air=t["air"], order=t["order"], path=t["path"], bounces=int(t["bounces"]))
    if kind == "glitch":
        return glitch_over(a, b, n, rng, strength=t["strength"], change=t["change"])
    if kind == "rain":
        return rain(a, b, n, rng, by=t["by"], start=t["start"], bounces=int(t["bounces"]), old=t["old"])
    ts = [(k + 1) / (n + 1) for k in range(n)]
    if kind == "wipe":
        if t["edge"] == "pacman":
            return _pacman(a, b, ts, direction, t["lanes"] == "alternating", int(t["clearance"]))
        return _wipe(a, b, ts, direction, t["edge"], t["front"], int(t["clearance"]), rng)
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
        return _morph(a, b, ts, t["path"], t["timing"] == "one_by_one")
    if kind == "blinds":
        width = int(t["width"])
        vertical = t["stripes"] == "vertical"
        return [_mix(a, b, lambda x, y: (x if vertical else y) % width < math.ceil(t_ * width)) for t_ in ts]
    if kind == "iris":
        return _iris(a, b, ts, t["shape"], t["motion"] == "close")
    return _flash(a, b, n, t["flashes"])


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


# ---------------------------------------------------------------- letter rain


def _letters_of(picture: Pixels) -> list[list[Pixels]]:
    """The parts of a finished picture that look like letters, by line: first what spans the display (a border),
    then the lower line, then the upper one."""
    rest, wide, small = set(picture), [], []
    edge_pixels = {(x, y) for x, y in rest if x in (0, W - 1) or y in (0, H - 1)}
    if len(edge_pixels) > (W + H) / 2 and any(x in (0, W - 1) for x, _ in edge_pixels):  # a border, which may touch outlines
        wide.append(edge_pixels)
        rest -= edge_pixels
    while rest:
        piece, edge = set(), [rest.pop()]
        while edge:
            x, y = edge.pop()
            piece.add((x, y))
            near = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} & rest
            rest -= near
            edge += near
        xs = [x for x, _ in piece]
        side = len(piece) == H and set(xs) in ({0}, {W - 1})  # of a border
        (wide if side or max(xs) - min(xs) > W * 0.9 else small).append(piece)
    rows = sorted({y for piece in small for _, y in piece})
    gaps = [(a, b) for a, b in zip(rows, rows[1:]) if b > a + 1]
    lines = [small]
    if len(gaps) == 1 and gaps[0][0] - rows[0] >= 3 and rows[-1] - gaps[0][1] >= 3:  # not just the dot of an i
        lines = [[p for p in small if min(y for _, y in p) >= gaps[0][1]], [p for p in small if max(y for _, y in p) <= gaps[0][0]]]
    out = [wide]
    for line in lines:
        letters: list[Pixels] = []
        for piece in sorted(line, key=lambda p: min(x for x, _ in p)):  # what shares a column is one letter
            if letters and min(x for x, _ in piece) <= max(x for x, _ in letters[-1]):
                letters[-1] |= piece
            else:
                letters.append(set(piece))
        out.append(letters)
    return out


def _falling_order(picture: Pixels, by: str, start: str, rng: random.Random) -> list[tuple[Pixels, float]]:
    """Letters or grains and when they fall: 0 is first, 1 is last."""

    def place(x: float) -> float:
        if start == "random":
            return rng.random()
        return {"left": x / W, "right": 1 - x / W, "middle": abs(x - (W - 1) / 2) / (W / 2)}[start]

    if by == "letters":
        parts = [p for line in _letters_of(picture) for p in sorted(line, key=lambda p: place(middle(p)))]
        return [(p, i / max(1, len(parts) - 1)) for i, p in enumerate(parts)]
    late = {(x, y): 0.5 * place(x) + 0.3 * (H - 1 - y) / H + 0.2 * rng.random() for x, y in sorted(picture)}
    for x in {x for x, _ in late}:  # each column fills from the bottom
        column = sorted((p for p in late if p[0] == x), key=lambda p: -p[1])
        late |= dict(zip(column, sorted(late[p] for p in column)))
    first, last = min(late.values(), default=0), max(late.values(), default=0)
    return [({p}, (t - first) / (last - first or 1)) for p, t in late.items()]


def rain(a: Grid, b: Grid, n: int, rng: random.Random, by: str, start: str, bounces: int, old: str) -> list[Grid]:
    """n frames in which the letters or grains of `b` fall from above to their places.

    `old` is what happens to `a`: it "falls" out of the display, is "covered" bit by bit, or is "gone" at once.
    """
    before, last = to_pixels(a), n + 1  # at frame `last`, everything is in place
    shares = (1, 0.6, 0.4)[: 1 + bounces] if by == "letters" else (1,)  # duration of the fall and of each bounce
    fall = min(max(4, min(8, last / 3)), last / sum(shares))
    spread = last - fall * sum(shares)
    lead = min(fall * 0.6, spread) if old == "falls" and before else 0  # the old picture goes first
    spread -= lead
    parts = _falling_order(to_pixels(b), by, start, rng)
    leaving = _falling_order(before, by, start, rng) if old == "falls" else []
    lowest = [max(y for _, y in part) for part, _ in parts]
    above = {}  # column -> the parts that cover the old picture there
    if old == "covered" and parts:
        spans = [(min(x for x, _ in part), max(x for x, _ in part)) for part, _ in parts]
        for x in range(W):
            away = [max(0, lo - x, x - hi) for lo, hi in spans]
            above[x] = [i for i, d in enumerate(away) if d == min(away)]
    reached = [-1] * len(parts)  # the lowest row each part has come to

    def height(i: int, t: float) -> int:
        """Pixels above its place, t frames after the part began to fall."""
        if t < fall:
            return round((lowest[i] + 2) * (1 - (t / fall) ** 2))  # from above the display
        t -= fall
        for share, high in zip(shares[1:], (3, 1)):
            if t < fall * share:
                return hop(t, fall * share, high)
            t -= fall * share
        return 0

    out = []
    for t in range(1, last):
        picture: Pixels = set()
        for part, late in leaving:
            u = max(0, t - late * spread) / fall
            picture |= shifted(part, 0, round(H * u * u))
        for i, (part, late) in enumerate(parts):
            if (since := t - lead - late * spread) > 0:
                up = height(i, since)
                reached[i] = max(reached[i], lowest[i] - up)
                picture |= shifted(part, 0, -up)
        if above:
            picture |= {(x, y) for x, y in before if y > max(reached[i] if reached[i] < lowest[i] else H for i in above[x])}
        out.append(to_grid(picture))
    return out


# ---------------------------------------------------------------- falling and rising


def _fall(falling: Pixels, blocked: Pixels, w: int, h: int, rng: random.Random, spreads: bool) -> Pixels:
    """Move every falling pixel by one step: down, else diagonally; if it spreads like water, also sideways."""
    done: Pixels = set()
    taken = falling | blocked

    def free(px: int, py: int) -> bool:
        return 0 <= px < w and py < h and (px, py) not in taken

    for x, y in sorted(falling, key=lambda p: (-p[1], p[0])):
        taken.discard((x, y))
        side = rng.choice((-1, 1))
        target = (x, y)
        if free(x, y + 1):
            target = (x, y + 1)
        else:
            for dx in (side, -side):
                if free(x + dx, y) and free(x + dx, y + 1):
                    target = (x + dx, y + 1)
                    break
            else:
                if spreads and (x, y + 1) in taken and free(x + side, y):
                    target = (x + side, y)
        done.add(target)
        taken.add(target)
    return done


def _blow(loose: Pixels, blocked: Pixels, w: int, wind: int, rng: random.Random) -> Pixels:
    """The wind (-1: to the left, 1: to the right) moves pixels with nothing above them sideways."""
    if not wind:
        return loose
    for _ in range(2):
        taken = loose | blocked
        for x, y in sorted(loose, key=lambda p: (p[1], -wind * p[0])):
            to = x + wind
            if (x, y - 1) not in taken and 0 <= to < w and (to, y) not in taken and rng.random() < 0.75:
                taken = taken - {(x, y)} | {(to, y)}
        loose = taken - blocked
    return loose


def _lateness(picture: Pixels, start: str, share: float, rng: random.Random) -> dict[tuple[int, int], float]:
    """When each pixel begins to move, from 0 to 1: how far it is from the side where it starts, and chance."""
    xs, ys = [x for x, _ in picture], [y for _, y in picture]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    lateness = {}
    for x, y in sorted(picture):
        if start == "random":
            lateness[x, y] = rng.random()
            continue
        distance = {"top": y - top, "bottom": bottom - y, "left": x - left, "right": right - x}[start]
        size = max(1, right - left if start in ("left", "right") else bottom - top)
        lateness[x, y] = share * (distance / size) + (1 - share) * rng.random()
    return lateness


class Material(NamedTuple):
    """What a picture falls apart into. Everything falls by the same rules; the materials differ in these settings."""

    order: float | None  # how much the place of a grain decides when it lets go (the rest is chance); None: all at once
    first: str = "bottom"  # the side that usually lets go first
    flows: bool = False  # spreads out like water instead of piling up
    melts: bool = False  # only a share of it stays
    # Attempts for n frames: (steps per frame, steps until the last grain lets go). The first one that settles is taken.
    paces: Callable[[int], list[tuple[int, float]]] = lambda n: [(1, 0)]


MATERIALS = {
    "sand": Material(order=None),
    # As slow as possible, but the heaps must be complete in the end.
    "sand_slow": Material(order=0.6, paces=lambda n: [(s, n * s * share) for s in range(1, 9) for share in (0.9, 0.8, 0.7, 0.6)]),
    "snow": Material(order=0.55, first="top", flows=True, melts=True,
                     paces=lambda n: [(s, n * s - 3) for s in [1 if n >= 20 else 2 if n >= 8 else 4]]),
}  # fmt: skip


def _crumble(
    picture: Pixels, n: int, w: int, h: int, rng: random.Random, material: Material, wind: int, start: str, stays: float
) -> list[Pixels]:
    """The picture falls apart grain by grain. If all fall at once, it ends as soon as they have settled."""
    at_once = material.order is None
    lateness = dict.fromkeys(picture, 0.0) if at_once else _lateness(picture, start, material.order, rng)
    pictures: list[Pixels] = []
    for substeps, span in material.paces(n):
        still, loose, pictures, settled = picture, set(), [], False
        for step in range(n * substeps):
            released = {p for p in still if lateness[p] * span <= step}
            still = still - released
            if material.melts:
                released = {p for p in sorted(released) if rng.random() < stays}
            before = loose | released
            loose = _blow(_fall(before, still, w, h, rng, material.flows), still, w, wind, rng)
            settled = not still and loose == before
            if at_once and settled:
                break
            if step % substeps == substeps - 1:
                pictures.append(still | loose)
        if settled:
            break
    return pictures or [picture]


def _lowest_first(targets: list) -> list:
    """Reorder the places where pixels land one after the other, so that each column fills from the bottom."""
    columns: dict[int, list] = {}
    for x, y in targets:
        columns.setdefault(x, []).append((x, y))
    for column in columns.values():
        column.sort(key=lambda p: p[1])  # the last one is taken first
    return [columns[x].pop() for x, _ in targets]


def _hopping_change(
    before: Pixels, after: Pixels, n: int, w: int, rng: random.Random,
    height: str = "medium", air: str = "medium", order: str = "top", path: str = "mixed", bounces: int = 0,
) -> list[Pixels]:  # fmt: skip
    """n frames between two pictures: pixels jump from where there are too many to where some are missing."""
    steps = n + 1
    # The longer a jump takes, the more pixels are in the air at the same time.
    duration = {"few": max(3, steps // 8), "medium": max(5, min(10, steps // 4)), "many": max(5, steps * 3 // 4)}[air]
    shares = (1, 0.6, 0.4)[: 1 + bounces]  # duration of the jump and of each bounce after it
    duration = min(duration, steps / sum(shares))
    busy = duration * sum(shares)
    common = before & after
    leaves = {
        "top": lambda p: p[1], "left": lambda p: p[0], "right": lambda p: -p[0],
        "middle": lambda p: abs(p[0] - (w - 1) / 2), "random": lambda p: 0,
    }[order]  # fmt: skip
    surplus = sorted(before - after, key=lambda p: (leaves(p), rng.random()))
    missing = sorted(after - before, key=lambda p: (-p[1], rng.random()))  # the new pile grows from the bottom
    if order != "top":
        missing = _lowest_first(sorted(missing, key=lambda p: (leaves(p), rng.random())))
    # If the piles differ in size, some pixels split up or merge on the way.
    count = max(len(surplus), len(missing))
    sources = [surplus[i * len(surplus) // count] for i in range(count)] if surplus else missing
    targets = [missing[i * len(missing) // count] for i in range(count)] if missing else surplus
    if path != "mixed" and before and after:
        # Give each source a target in about the same column, or in the mirrored one. If one of the pictures
        # contains the other, there is nothing to leave or to fill: pixels split off or merge then.
        first = surplus or sorted(before, key=lambda p: (leaves(p), rng.random()))
        last = missing or sorted(after)
        sources = [first[i * len(first) // count] for i in range(count)]
        ends = sorted((last[i * len(last) // count] for i in range(count)), key=lambda p: -p[0] if path == "across" else p[0])
        nearest = dict(zip(sorted(range(count), key=lambda i: (sources[i][0], i)), ends))
        targets = _lowest_first([nearest[i] for i in range(count)])
    jumps = []  # start, from, to, height
    left: dict[tuple[int, int], float] = {}
    landed: dict[tuple[int, int], float] = {}
    for i, (source, target) in enumerate(zip(sources, targets)):
        start = (steps - busy) * i / max(1, count - 1)
        share = rng.uniform(0.5, 1)  # 1: up to the top edge
        share = {"low": 0.4 * share, "medium": share, "high": 0.8 + 0.2 * share}[height]
        jumps.append((start, source, target, share * (source[1] + target[1]) / 2))
        left.setdefault(source, start)
        landed.setdefault(target, start + duration)

    # Pixels of the surface that stay in place hop, too, while nothing lies on them.
    hops = []
    highest = {"low": 2, "medium": 5, "high": H}[height]
    for x in range(w):
        column = [y for px, y in common if px == x]
        if not column:
            continue
        begin = max((left[p] for p in surplus if p[0] == x), default=0)
        end = min((landed[p] for p in missing if p[0] == x), default=steps)
        start = begin + rng.uniform(0, 12)
        while start + 6 <= end:
            hops.append((x, min(column), start, rng.randint(2, max(2, min(highest, min(column))))))
            start += rng.uniform(8, 20)

    pictures = []
    for t in range(1, steps):
        picture = common | {p for p in surplus if t <= left[p]} | {p for p in missing if t >= landed[p]}
        for x, y, start, high in hops:
            lift = hop(t - start, 6, high)
            if lift:
                picture = picture - {(x, y)} | {(x, y - lift)}
        for start, _, (x, y), high in jumps if bounces else ():
            start += duration
            for share, lower in zip(shares[1:], (0.4, 0.15)):
                lift = hop(t - start, duration * share, max(1, round(high * lower)))
                if lift and (x, y - 1) not in picture:  # nothing has landed on it yet
                    picture = picture - {(x, y)} | {(x, max(0, y - lift))}
                start += duration * share
        for start, (x0, y0), (x1, y1), high in jumps:
            u = (t - start) / duration
            if 0 < u < 1:
                y = y0 + (y1 - y0) * u - 4 * high * u * (1 - u)
                picture = picture | {(round(x0 + (x1 - x0) * u), max(0, round(y)))}
        pictures.append(picture)
    return pictures


def collapse(
    material: str, a: Grid, n: int, rng: random.Random, margin: int = 0, wind: int = 0, start: str = "auto", stays: float = 0.35
) -> list[Grid]:
    """The picture falls apart; the last frame shows what is left on the ground of the playing field.

    `wind` blows to the left (-1) or right (1), `start` is the side that falls first ("auto": as usual for the
    material), and `stays` is the share that is left of a material that melts.
    """
    picture = in_field(a, margin)
    if not picture:
        return [to_grid(set())]
    grains = MATERIALS[material]
    start = grains.first if start == "auto" else start
    pictures = _crumble(picture, n, W - 2 * margin, H - 2 * margin, rng, grains, wind, start, stays)
    return [on_display(p, margin) for p in pictures]


def juggle(a: Grid, b: Grid, n: int, rng: random.Random, margin: int = 0, **options) -> list[Grid]:
    """n frames in which the pixels of `a` hop to their places in `b`; those that have a place already hop there."""
    pictures = _hopping_change(in_field(a, margin), in_field(b, margin), n, W - 2 * margin, rng, **options)
    return [on_display(p, margin) for p in pictures]
