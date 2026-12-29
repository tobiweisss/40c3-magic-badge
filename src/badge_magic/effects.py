"""Moving letters, falling and rising pictures, and layers (outline, border, inversion).

Pictures are sets of lit pixels (x, y) here, which may lie outside the display while something moves in or out.
Functions that need randomness take a seeded generator, so the same show always gives the same frames.
"""

import random
from typing import NamedTuple

from .protocol import H, W, Grid

Pixels = set[tuple[int, int]]

BORDERS = ("solid", "dashes", "blink")
# Names for certain moving dashes; settings of the clip take precedence.
BORDER_PRESETS = {
    "ants": {"border_dash": 2, "border_gap": 2, "border_speed": 1},
    "chase": {"border_dash": 16, "border_gap": 37, "border_speed": 3.25},
}
BORDER_DIRECTIONS = ("clockwise", "counterclockwise")
OUTLINES = ("solid", "ants", "blink")
INVERSIONS = ("solid", "blink", "wipe")
FALLS = ("sand", "sand_slow", "snow")


def to_pixels(grid: Grid) -> Pixels:
    return {(x, y) for y, row in enumerate(grid) for x, v in enumerate(row) if v}


def to_grid(pixels: Pixels) -> Grid:
    return [[int((x, y) in pixels) for x in range(W)] for y in range(H)]


def shifted(pixels: Pixels, dx: int, dy: int = 0) -> Pixels:
    return {(x + dx, y + dy) for x, y in pixels}


def join(parts) -> Pixels:
    return set().union(*parts)


# ---------------------------------------------------------------- letters
def run(letters: list[Pixels], hold: int, move: int, from_right: bool) -> list[Pixels]:
    """The letters run in one after the other, stay, and run out on the other side."""
    order = letters if from_right else letters[::-1]  # the one that goes furthest starts
    sign = -1 if from_right else 1
    entering = move // 2
    leaving = move - entering

    def progress(step: int, steps: int, number: int) -> float:
        duration = max(3, steps // 2) if len(order) > 1 else steps
        start = (steps - duration) * number / max(1, len(order) - 1)
        return min(1.0, max(0.0, (step - start) / duration))

    def distance(letter: Pixels, incoming: bool) -> int:
        xs = [x for x, _ in letter]
        return W + 1 - min(xs) if incoming == from_right else max(xs) + 2  # with room for an outline

    came_in = [
        join(shifted(p, round(-sign * distance(p, True) * (1 - progress(t, entering, i)))) for i, p in enumerate(order))
        for t in range(entering)
    ]
    goes_out = [
        join(shifted(p, round(sign * distance(p, False) * progress(t, leaving, i))) for i, p in enumerate(order))
        for t in range(1, leaving + 1)
    ]
    return came_in + [join(letters)] * hold + goes_out


def _hop(step: float, duration: float, height: int) -> int:
    """Height above the ground of something that started to hop `step` frames ago."""
    u = step / duration
    return round(4 * height * u * (1 - u)) if 0 < u < 1 else 0


def _on_ground(letters: list[Pixels], inset: int) -> list[Pixels]:
    """Move the text down to make room for hops."""
    low = max(y for letter in letters for _, y in letter)
    return [shifted(letter, 0, H - 1 - inset - low) for letter in letters]


def jump(letters: list[Pixels], hold: int, move: int, inset: int) -> list[Pixels]:
    """The letters stand on the ground and jump one after the other, like a wave."""
    letters = _on_ground(letters, inset)
    room = max(2, min(y for letter in letters for _, y in letter) - inset)  # high letters leave the display a little
    duration = max(3, min(8, move // 2))
    delay = (move - duration) / max(1, len(letters) - 1)
    pictures = [
        join(shifted(p, 0, -_hop(t - i * delay, duration, room)) for i, p in enumerate(letters)) for t in range(move)
    ]
    return [join(letters)] * hold + pictures


def pixels(letters: list[Pixels], hold: int, move: int, inset: int, rng: random.Random) -> list[Pixels]:
    """The text stands on the ground; single pixels jump out of it and fall back."""
    text = join(_on_ground(letters, inset))
    hops = []
    for x, y in sorted(text):
        duration = min(move, rng.randint(4, 7))
        hops.append((x, y, rng.uniform(0, move - duration), duration, rng.randint(2, 5)))
    pictures = [{(x, y - _hop(t - start, n, height)) for x, y, start, n, height in hops} for t in range(move)]
    return [text] * hold + pictures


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


def _sand(picture: Pixels, n: int, w: int, h: int, rng: random.Random, wind: int = 0) -> list[Pixels]:
    """Everything falls at once. Stops as soon as the heap has settled, so it can take less than n frames."""
    pictures: list[Pixels] = []
    while len(pictures) < n:
        after = _blow(_fall(picture, set(), w, h, rng, spreads=False), set(), w, wind, rng)
        if after == picture:
            break
        pictures.append(after)
        picture = after
    return pictures or [picture]


def _sand_slow(
    picture: Pixels, n: int, w: int, h: int, rng: random.Random, wind: int = 0, start: str = "bottom"
) -> list[Pixels]:
    """The picture drips down grain by grain and piles up in heaps."""
    lot = _lateness(picture, start, 0.6, rng)
    pictures: list[Pixels] = []
    # As slow as possible, but the heaps must be complete in the end.
    for substeps, share in ((s, share) for s in range(1, 9) for share in (0.9, 0.8, 0.7, 0.6)):
        total = n * substeps
        still, falling, pictures, before = picture, set(), [], None
        for step in range(total):
            loose = {p for p in still if lot[p] * total * share <= step}
            still, before = still - loose, falling | loose
            falling = _blow(_fall(before, still, w, h, rng, spreads=False), still, w, wind, rng)
            if step % substeps == substeps - 1:
                pictures.append(still | falling)
        if not still and falling == before:
            break
    return pictures


def _snow(
    picture: Pixels, n: int, w: int, h: int, rng: random.Random, wind: int = 0, start: str = "top", stays: float = 0.35
) -> list[Pixels]:
    """The picture melts like snow: it gets thinner, drips, and leaves a flat puddle of a share of its pixels."""
    substeps = 1 if n >= 20 else 2 if n >= 8 else 4
    total = n * substeps
    melting = {p: late * (total - 3) for p, late in _lateness(picture, start, 0.55, rng).items()}
    snowy, water, pictures = picture, set(), []
    for step in range(total):
        melted = {p for p in snowy if melting[p] <= step}
        snowy = snowy - melted
        water |= {p for p in sorted(melted) if rng.random() < stays}  # snow is mostly air
        water = _blow(_fall(water, snowy, w, h, rng, spreads=True), snowy, w, wind, rng)
        if step % substeps == substeps - 1:
            pictures.append(snowy | water)
    return pictures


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
            hop = _hop(t - start, 6, high)
            if hop:
                picture = picture - {(x, y)} | {(x, y - hop)}
        for start, _, (x, y), high in jumps if bounces else ():
            start += duration
            for share, lower in zip(shares[1:], (0.4, 0.15)):
                hop = _hop(t - start, duration * share, max(1, round(high * lower)))
                if hop and (x, y - 1) not in picture:  # nothing has landed on it yet
                    picture = picture - {(x, y)} | {(x, max(0, y - hop))}
                start += duration * share
        for start, (x0, y0), (x1, y1), high in jumps:
            u = (t - start) / duration
            if 0 < u < 1:
                y = y0 + (y1 - y0) * u - 4 * high * u * (1 - u)
                picture = picture | {(round(x0 + (x1 - x0) * u), max(0, round(y)))}
        pictures.append(picture)
    return pictures


def _inside(grid: Grid, inset: int) -> Pixels:
    """What a border of `inset` pixels leaves of a picture, with (0, 0) as its corner."""
    return {
        (x - inset, y - inset) for x, y in to_pixels(grid) if inset <= x < W - inset and inset <= y < H - inset
    }


def collapse(kind: str, a: Grid, n: int, rng: random.Random, inset: int = 0, **options) -> list[Grid]:
    """The picture falls apart; the last frame shows what is left on the ground (inside the border, if any).

    Options: wind (-1, 0, 1), start (not for "sand") and stays (only for "snow").
    """
    picture = _inside(a, inset)
    if not picture:
        return [to_grid(set())]
    simulate = {"sand": _sand, "sand_slow": _sand_slow, "snow": _snow}[kind]
    return [to_grid(shifted(p, inset, inset)) for p in simulate(picture, n, W - 2 * inset, H - 2 * inset, rng, **options)]


def juggle(a: Grid, b: Grid, n: int, rng: random.Random, inset: int = 0, **options) -> list[Grid]:
    """n frames in which the pixels of `a` hop to their places in `b`; those that have a place already hop there."""
    pictures = _hopping_change(_inside(a, inset), _inside(b, inset), n, W - 2 * inset, rng, **options)
    return [to_grid(shifted(p, inset, inset)) for p in pictures]


# ---------------------------------------------------------------- layers
class Border(NamedTuple):
    """A line around the display. Settings that its style does not use are 0, so equal borders look the same."""

    style: str
    dash: int = 0  # lengths in pixels
    gap: int = 0
    speed: float = 0  # pixels per frame, clockwise; negative: counterclockwise
    blink: int = 0  # frames from one blink to the next


class Inversion(NamedTuple):
    style: str
    period: int = 0  # frames from one blink or sweep to the next


def _dash(position: float, period: float, frame: int, frames: int, share: float = 0.5) -> bool:
    """A moving dashed line. It moves by about a pixel per frame, and by whole periods per loop, so it is seamless."""
    periods = max(1, round(frames / period))
    return (position / period - periods * frame / frames) % 1 < share


def _blink(frame: int, frames: int, every: int) -> bool:
    """Whether something that blinks about every `every` frames, but a whole number of times per loop, is on."""
    return _dash(0, every, frames - frame, frames)


RING = (
    [(x, 0) for x in range(W - 1)]
    + [(W - 1, y) for y in range(H - 1)]
    + [(x, H - 1) for x in range(W - 1, 0, -1)]
    + [(0, y) for y in range(H - 1, 0, -1)]
)  # the outermost pixels, clockwise


def outline(picture: Pixels, style: str, frame: int, frames: int, blink: int = 8) -> Pixels:
    """Replace the letters by a line around them."""
    if style == "blink" and not _blink(frame, frames, blink):
        return picture
    line = {(x + dx, y + dy) for x, y in picture for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - picture
    if style == "ants":
        return {(x, y) for x, y in line if _dash(x + y, 8, frame, frames, share=0.75)}
    return line


def _moving_dashes(border: Border, frame: int, frames: int) -> Pixels:
    """The lit part of the ring: a whole number of dashes, which move by whole periods per loop."""
    count = max(1, round(len(RING) / (border.dash + border.gap)))
    period, share = len(RING) / count, border.dash / (border.dash + border.gap)
    turns = max(1, round(abs(border.speed) * frames / period)) if border.speed else 0
    moved = (turns if border.speed > 0 else -turns) * frame / frames
    # The tiny offset keeps rounding errors from changing the length of a dash.
    return {p for i, p in enumerate(RING) if (i / period - moved + 1e-9) % 1 < share}


def with_border(grid: Grid, border: Border, frame: int, frames: int) -> Grid:
    """Draw a line around the display. The badge's own marquee would restart with every message of a split show."""
    if border.style == "solid":
        lit = set(RING)
    elif border.style == "blink":
        lit = set(RING) if _blink(frame, frames, border.blink) else set()
    else:
        lit = _moving_dashes(border, frame, frames)
    out = [row[:] for row in grid]
    for x, y in RING:
        out[y][x] = int((x, y) in lit)
    return out


def blinked(grid: Grid, every: int, frame: int, frames: int) -> Grid:
    """Dark about every `every` frames, a whole number of times per run of frames."""
    return [[0] * W for _ in range(H)] if _blink(frame, frames, every) else grid


def inverted(grid: Grid, inversion: Inversion, frame: int, frames: int) -> Grid:
    """Swap lit and dark pixels: always, now and then, or in a band that sweeps across the display."""
    if inversion.style == "blink" and not _blink(frame, frames, inversion.period):
        return grid
    left, right = 0, W
    if inversion.style == "wipe":
        right = 2 * W * (frame * max(1, round(frames / inversion.period)) / frames % 1)
        left = right - W
    return [[1 - v if left <= x < right else v for x, v in enumerate(row)] for row in grid]
