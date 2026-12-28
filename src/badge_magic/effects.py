"""Moving letters, falling and rising pictures, and layers (outline, border, inversion).

Pictures are sets of lit pixels (x, y) here, which may lie outside the display while something moves in or out.
Functions that need randomness take a seeded generator, so the same show always gives the same frames.
"""

import random

from .protocol import H, W, Grid

Pixels = set[tuple[int, int]]

BORDERS = ("solid", "ants", "chase", "blink")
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


def _hop(step: float, duration: int, height: int) -> int:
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


def _sand(picture: Pixels, n: int, w: int, h: int, rng: random.Random) -> list[Pixels]:
    """Everything falls at once. Stops as soon as the heap has settled, so it can take less than n frames."""
    pictures: list[Pixels] = []
    while len(pictures) < n:
        after = _fall(picture, set(), w, h, rng, spreads=False)
        if after == picture:
            break
        pictures.append(after)
        picture = after
    return pictures or [picture]


def _sand_slow(picture: Pixels, n: int, w: int, h: int, rng: random.Random) -> list[Pixels]:
    """The picture drips down grain by grain, beginning at the bottom, and piles up in heaps."""
    top, bottom = min(y for _, y in picture), max(y for _, y in picture)
    lot = {p: 0.6 * (bottom - p[1]) / max(1, bottom - top) + 0.4 * rng.random() for p in sorted(picture)}
    pictures: list[Pixels] = []
    # As slow as possible, but the heaps must be complete in the end.
    for substeps, share in ((s, share) for s in range(1, 9) for share in (0.9, 0.8, 0.7, 0.6)):
        total = n * substeps
        still, falling, pictures, before = picture, set(), [], None
        for step in range(total):
            loose = {p for p in still if lot[p] * total * share <= step}
            still, before = still - loose, falling | loose
            falling = _fall(before, still, w, h, rng, spreads=False)
            if step % substeps == substeps - 1:
                pictures.append(still | falling)
        if not still and falling == before:
            break
    return pictures


def _snow(picture: Pixels, n: int, w: int, h: int, rng: random.Random) -> list[Pixels]:
    """The picture melts like snow, beginning at the top: it gets thinner, drips, and leaves a flat puddle."""
    top, bottom = min(y for _, y in picture), max(y for _, y in picture)
    substeps = 1 if n >= 20 else 2 if n >= 8 else 4
    total = n * substeps
    melting = {}
    for x, y in sorted(picture):
        depth = (y - top) / max(1, bottom - top)
        melting[x, y] = (0.55 * depth + 0.45 * rng.random()) * (total - 3)
    snowy, water, pictures = picture, set(), []
    for step in range(total):
        melted = {p for p in snowy if melting[p] <= step}
        snowy = snowy - melted
        water |= {p for p in sorted(melted) if rng.random() < 0.35}  # snow is mostly air
        water = _fall(water, snowy, w, h, rng, spreads=True)
        if step % substeps == substeps - 1:
            pictures.append(snowy | water)
    return pictures


def _hopping_change(before: Pixels, after: Pixels, n: int, w: int, rng: random.Random) -> list[Pixels]:
    """n frames between two piles: pixels jump from where there are too many to where some are missing."""
    steps = n + 1
    duration = min(steps, max(5, min(10, steps // 4)))
    common = before & after
    surplus = sorted(before - after, key=lambda p: (p[1], rng.random()))  # the top of the pile leaves first
    missing = sorted(after - before, key=lambda p: (-p[1], rng.random()))  # and it grows from the bottom
    # If the piles differ in size, some pixels split up or merge on the way.
    count = max(len(surplus), len(missing))
    sources = [surplus[i * len(surplus) // count] for i in range(count)] if surplus else missing
    targets = [missing[i * len(missing) // count] for i in range(count)] if missing else surplus
    jumps = []  # start, from, to, height
    left: dict[tuple[int, int], float] = {}
    landed: dict[tuple[int, int], float] = {}
    for i, (source, target) in enumerate(zip(sources, targets)):
        start = (steps - duration) * i / max(1, count - 1)
        jumps.append((start, source, target, rng.uniform(0.5, 1) * (source[1] + target[1]) / 2))
        left.setdefault(source, start)
        landed.setdefault(target, start + duration)

    # Pixels of the surface that stay in place hop, too, while nothing lies on them.
    hops = []
    for x in range(w):
        column = [y for px, y in common if px == x]
        if not column:
            continue
        begin = max((left[p] for p in surplus if p[0] == x), default=0)
        end = min((landed[p] for p in missing if p[0] == x), default=steps)
        start = begin + rng.uniform(0, 12)
        while start + 6 <= end:
            hops.append((x, min(column), start, rng.randint(2, max(2, min(5, min(column))))))
            start += rng.uniform(8, 20)

    pictures = []
    for t in range(1, steps):
        picture = common | {p for p in surplus if t <= left[p]} | {p for p in missing if t >= landed[p]}
        for x, y, start, height in hops:
            hop = _hop(t - start, 6, height)
            if hop:
                picture = picture - {(x, y)} | {(x, y - hop)}
        for start, (x0, y0), (x1, y1), height in jumps:
            u = (t - start) / duration
            if 0 < u < 1:
                y = y0 + (y1 - y0) * u - 4 * height * u * (1 - u)
                picture = picture | {(round(x0 + (x1 - x0) * u), max(0, round(y)))}
        pictures.append(picture)
    return pictures


def _inside(grid: Grid, inset: int) -> Pixels:
    """What a border of `inset` pixels leaves of a picture, with (0, 0) as its corner."""
    return {
        (x - inset, y - inset) for x, y in to_pixels(grid) if inset <= x < W - inset and inset <= y < H - inset
    }


def collapse(kind: str, a: Grid, n: int, rng: random.Random, inset: int = 0) -> list[Grid]:
    """The picture falls apart; the last frame shows what is left on the ground (inside the border, if any)."""
    picture = _inside(a, inset)
    if not picture:
        return [to_grid(set())]
    simulate = {"sand": _sand, "sand_slow": _sand_slow, "snow": _snow}[kind]
    return [to_grid(shifted(p, inset, inset)) for p in simulate(picture, n, W - 2 * inset, H - 2 * inset, rng)]


def resurrect(kind: str, a: Grid, b: Grid, n: int, rng: random.Random, inset: int = 0) -> list[Grid]:
    """The pixels of `a` hop into a pile, and `b` rises from it: the collapse of `b`, played backwards."""
    before = _inside(a, inset)
    change = 0 if not before else n * 2 // 5
    fall = [_inside(g, inset) for g in collapse(kind, b, max(1, n - change), rng, inset)]
    if before:
        change = max(0, n - len(fall))  # sand settles early, which leaves more time for the hops
    pictures = _hopping_change(before, fall[-1], change, W - 2 * inset, rng) + fall[::-1]
    return [to_grid(shifted(p, inset, inset)) for p in pictures]


# ---------------------------------------------------------------- layers
def _dash(position: float, period: float, frame: int, frames: int, share: float = 0.5) -> bool:
    """A moving dashed line. It moves by about a pixel per frame, and by whole periods per loop, so it is seamless."""
    periods = max(1, round(frames / period))
    return (position / period - periods * frame / frames) % 1 < share


def _blink(frame: int, frames: int) -> bool:
    return _dash(0, 8, frames - frame, frames)


RING = (
    [(x, 0) for x in range(W - 1)]
    + [(W - 1, y) for y in range(H - 1)]
    + [(x, H - 1) for x in range(W - 1, 0, -1)]
    + [(0, y) for y in range(H - 1, 0, -1)]
)  # the outermost pixels, clockwise


def outline(picture: Pixels, style: str, frame: int, frames: int) -> Pixels:
    """Replace the letters by a line around them."""
    if style == "blink" and not _blink(frame, frames):
        return picture
    line = {(x + dx, y + dy) for x, y in picture for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - picture
    if style == "ants":
        return {(x, y) for x, y in line if _dash(x + y, 8, frame, frames, share=0.75)}
    return line


def with_border(grid: Grid, style: str, frame: int, frames: int) -> Grid:
    """Draw a line around the display. The badge's own marquee would restart with every message of a split show."""
    if style == "solid":
        lit = set(RING)
    elif style == "blink":
        lit = set(RING) if _blink(frame, frames) else set()
    elif style == "ants":
        period = len(RING) / 26  # about 4 pixels, and a whole number of dashes around the display
        lit = {p for i, p in enumerate(RING) if _dash(i, period, frame, frames)}
    else:  # chase: two opposite lines run around the display
        half, turns = len(RING) / 2, max(1, round(frames / 16))
        lit = {p for i, p in enumerate(RING) if (i / half - frame / frames * turns) % 1 < 0.3}
    out = [row[:] for row in grid]
    for x, y in RING:
        out[y][x] = int((x, y) in lit)
    return out


def inverted(grid: Grid, style: str, frame: int, frames: int) -> Grid:
    """Swap lit and dark pixels: always, now and then, or in a band that sweeps across the display."""
    if style == "blink" and not _blink(frame, frames):
        return grid
    left, right = 0, W
    if style == "wipe":
        right = 2 * W * (frame * max(1, round(frames / 32)) / frames % 1)
        left = right - W
    return [[1 - v if left <= x < right else v for x, v in enumerate(row)] for row in grid]
