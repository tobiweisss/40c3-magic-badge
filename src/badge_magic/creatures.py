"""Eyes, the Nyan cat and other animals. They are made like the effects of generators.py.

Every function gets the number of frames, the size of the playing field, a seeded generator and its
settings, and returns the lit pixels of each frame. All of them loop without a jump.
"""

import math
import random
from collections.abc import Callable, Iterable

Cell = tuple[int, int]
Cells = set[Cell]

TEMPO = {"slow": 0.5, "medium": 1.0, "fast": 2.0}


def _sprite(rows: str) -> Cells:
    """The pixels of a drawing: '#' is lit."""
    return {(x, y) for y, row in enumerate(rows.strip("\n").split("\n")) for x, c in enumerate(row) if c == "#"}


def _size(cells: Iterable[Cell]) -> tuple[int, int]:
    cells = list(cells)
    return max(x for x, _ in cells) + 1, max(y for _, y in cells) + 1


def _moved(cells: Cells, dx: int, dy: int) -> Cells:
    return {(x + dx, y + dy) for x, y in cells}


def _inside(cells: Cells, w: int, h: int) -> Cells:
    return {(x, y) for x, y in cells if 0 <= x < w and 0 <= y < h}


# ---------------------------------------------------------------- eyes
EYES = ("human", "cute", "cat", "robot", "heart", "angry", "sleepy")
GAZES = {  # places that eyes look at, in shares of the room that they have
    "around": [(-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1), (0, -1)],
    "sideways": [(-1, 0), (1, 0)],
    "ahead": [(0, 0)],
}
BLINKS = {"rarely": 24, "sometimes": 14, "often": 8}  # frames from one blink to the next
_HEARTS = (
    _sprite("""
.###...###.
#####.#####
###########
###########
.#########.
..#######..
...#####...
....###....
.....#....."""),
    _sprite("""
...........
..##...##..
.####.####.
.#########.
..#######..
...#####...
....###....
.....#.....
..........."""),
)


def _ellipse(a: float, b: float) -> Cells:
    return {(x, y) for x in range(-math.ceil(a), math.ceil(a) + 1) for y in range(-math.ceil(b), math.ceil(b) + 1)
            if (x / a) ** 2 + (y / b) ** 2 <= 1}  # fmt: skip


def _line(cells: Cells) -> Cells:
    """The outline of a filled shape."""
    return {(x, y) for x, y in cells if not {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} <= cells}


def _eye(kind: str, opened: float, gaze: tuple[float, float], side: int, tall: int, beat: int) -> Cells:
    """One eye around (0, 0). `side` is -1 for the left one and 1 for the right one, `tall` how far it reaches up
    and down, `opened` is from 0 (shut) to 1, and `beat` counts the frames for hearts."""
    gx, gy = gaze
    if kind == "heart":
        if not opened:
            return {(x, 0) for x in range(-5, 6)}
        heart = _moved(_HEARTS[beat // 2 % 2], -5, -4)
        return {(x + round(3 * gx), round(y * opened) + round(gy)) for x, y in heart}
    if kind == "robot":
        half = max(0, round((tall - 0.5) * opened))
        frame = {(x, y) for x in range(-7, 8) for y in range(-half, half + 1) if abs(x) == 7 or abs(y) == half}
        px, py = round(3 * gx), round(gy * max(0, half - 3))
        pupil = {(px + x, py + y) for x in range(-2, 3) for y in range(-1, 2)} if half > 2 else set()
        return frame | pupil
    if kind == "cute":
        if opened < 0.3:  # shut with a smile
            return {(x, -1 + round(x * x / 12)) for x in range(-5, 6)}
        shape, shine = _ellipse(5.4, (tall + 0.3) * opened), {(-3, 0), (-2, 0), (-2, -1)}
        if opened == 1:  # a large light and a small one
            shine = {(x, y) for x in (-3, -2, -1) for y in (-3, -2, -1)} | {(2, 2), (2, 3), (1, 2), (1, 3)}
        return _moved(shape - shine, round(3 * gx), round(gy) if tall < 5 else 0)
    if kind == "cat":
        if opened < 0.3:
            return {(x, round(x * x / 30) - 1) for x in range(-7, 8)}
        shape = {(x, y) for x in range(-8, 9) for y in range(-tall, tall + 1)
                 if abs(y) <= (tall + 0.4) * opened * (1 - (abs(x) / 8.6) ** 2.2)}  # fmt: skip
        slit = {(round(4 * gx) + x, y) for y in range(-tall + 1, tall) for x in ((-1, 0, 1) if abs(y) <= 1 else (0,))}
        return shape - slit
    if kind == "angry":
        if opened < 0.3:
            return {(x, round(-side * x * 0.4)) for x in range(-7, 8)}
        shape = {(x, y) for x, y in _ellipse(7.6, tall + 0.4) if y >= -side * x * 0.5 - 1 and y >= tall * (1 - 2 * opened)}
        px, py = round(3 * gx) + side, 2 + (gy > 0)
        return shape - {(px + x, py + y) for x in (-1, 0, 1) for y in (-1, 0)}
    # human and sleepy: a white of the eye between two lids
    if opened < 0.3:
        return {(x, 2 - round(x * x / 24)) for x in range(-7, 8)} | {(-5, 3), (0, 4), (5, 3)}
    up, down = (1, 0.9) if kind == "human" else (0.2, 0.9)  # how far the lids reach
    white = set()
    for x in range(-8, 9):
        curve = (tall + 0.4) * (1 - (abs(x) / 8.4) ** 2)
        white |= {(x, y) for y in range(-tall, tall + 1) if -curve * up * opened <= y <= curve * down * max(0.5, opened)}
    px, py = round(4 * gx), round(gy * 1.5) if kind == "human" else 1
    iris = _moved(_ellipse(2.5, 2.5), px, py) - ({(px, py), (px + 1, py - 1)} if kind == "human" else set())
    return _line(white) | (iris & white)


def eyes(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[Cells]:
    """Two eyes that look around and blink. They begin and end wide open, looking ahead."""
    kind, every = o["eyes"], BLINKS[o["blinks"]]
    opened, gaze = [1.0] * n, [(0.0, 0.0)] * n
    t = rng.randint(2, 5)
    while t < n - 3 and o["gaze"] != "ahead":  # look somewhere, then ahead or somewhere else
        stay = rng.randint(4, 9)
        there = rng.choice(GAZES[o["gaze"]])
        for k in range(t, min(t + stay, n - 2)):
            gaze[k] = there
        t += stay + (rng.randint(3, 6) if rng.random() < 0.5 else 0)
    count = max(1, round(n / every))
    for i in range(count):  # one blink in each part
        lo, hi = 2 + (n - 6) * i // count, 2 + (n - 6) * (i + 1) // count
        at = rng.randint(lo, max(lo, hi - 3))
        shut = [0.5, 0.0, 0.5] if kind != "sleepy" else [0.5, 0.0, 0.0, 0.5]
        for k, value in enumerate(shut):
            if at + k < n - 1:
                opened[at + k] = value
    tall, middle, apart = (h - 1) // 2, (w - 1) / 2, 11
    beats = max(1, round(n / 4)) * 4  # a whole number of heartbeats
    out = []
    for t in range(n):
        cells = set()
        for side in (-1, 1):
            cells |= _moved(_eye(kind, opened[t], gaze[t], side, tall, t * beats // n), round(middle + side * apart), h // 2)
        out.append(_inside(cells, w, h))
    return out


# ---------------------------------------------------------------- nyan cat
_NYAN_BODY = _sprite("""
.#############.
#.............#
#..#....#...#.#
#......#......#
#.#..#........#
#.......#.#...#
#..#..#.......#
#.............#
.#############.""")
_NYAN_HEAD = _sprite("""
##.....##
###...###
#########
##.###.##
#########
###...###
.#######.""")
_NYAN_LEGS = (_sprite(".##.##...##.##"), _sprite("##.##...##.##."))
_NYAN_TAILS = (_sprite("""
##..
.##.
..##"""), _sprite("""
....
####
...."""), _sprite("""
..##
.##.
##.."""), _sprite("""
....
####
...."""))


def nyan(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[Cells]:
    """The cat with the body of a pastry, its rainbow, and stars that rush past."""
    tempo = TEMPO[o["tempo"]]
    bw = 20
    steps = max(1, round(n * tempo / 4)) * 4  # whole rounds of legs, tail and rainbow
    flies = o["path"] == "across"
    rounds = max(1, round(n * 1.5 * tempo / (w + bw + 26))) if flies else 0
    distance = max(8, round(n * 2 * tempo))  # that the stars fly in the loop
    stars = [(rng.randrange(distance), rng.randrange(h), rng.randrange(4)) for _ in range(max(1, round(distance / 9)))]
    out = []
    for t in range(n):
        step = t * steps // n
        x0 = -bw + round((t * rounds / n % 1) * (w + bw + 26)) if flies else round(w * 0.62) - bw // 2
        bob = step // 2 % 2
        y0 = (h - 11) // 2 + bob
        cells = set()
        for sx, sy, phase in stars:  # they twinkle: a dot, a plus, a ring
            for x in range((sx - t * distance // n) % distance, w, distance):
                shape = (step // 2 + phase) % 3
                cells |= {(x, sy)} if shape == 0 else {(x - 1, sy), (x + 1, sy), (x, sy - 1), (x, sy + 1)}
        box = {(x, y) for x in range(x0 - 1, x0 + bw + 1) for y in range(y0 - 1, y0 + 11)}
        trail = {(x, y) for x in range(x0 - (26 if flies else x0), x0) for y in range(-1, h + 1)}
        cells -= box | trail
        for x in range(max(0, x0 - 26) if flies else 0, min(w, x0)):  # the rainbow: stripes with steps in them
            wave = ((x - x0) // 4 + step // 2) % 2
            cells |= {(x, y0 - bob + 1 + wave + 2 * k) for k in range(4)}
        tail = _moved(_NYAN_TAILS[step % 4], x0 - 4, y0 + 3)
        cells -= {(x + dx, y + dy) for x, y in tail for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        head = _moved(_NYAN_HEAD, x0 + 11, y0 + 2 - step // 4 % 2)
        body = _moved(_NYAN_BODY, x0, y0) | _moved(_NYAN_LEGS[step // 2 % 2], x0 + 1, y0 + 9)
        cells |= tail | (body - {(x + dx, y + dy) for x, y in head for dx in (-1, 0, 1) for dy in (-1, 0, 1)}) | head
        if o["facing"] == "left":
            cells = {(w - 1 - x, y) for x, y in cells}
        out.append(_inside(cells, w, h))
    return out


# ---------------------------------------------------------------- animals
# name -> (pictures of one round of steps, where it lives, height of its hops, pixels per frame)
_ANIMALS: dict[str, tuple[tuple[Cells, ...], str, int, float]] = {
    "cat": ((
        _sprite("""
#.........#.#.
#.........###.
.#.......#.#.#
.#########.###
..##########..
..#########...
..##.....##...
.#..#...#..#.."""),
        _sprite("""
.#........#.#.
#.........###.
#........#.#.#
.#########.###
..##########..
..#########...
...##...##....
...##...##...."""),
    ), "ground", 0, 1.0),
    "dog": ((
        _sprite("""
.........###...
#.......#.####.
.#......#.#.###
.########.#####
.##########....
.##########....
.##.#...#.##...
.#...#.#...#..."""),
        _sprite("""
.#.......###...
#.......#.####.
#.......#.#.###
.########.#####
.##########....
.##########....
..##.....##....
...##...##....."""),
    ), "ground", 0, 1.25),
    "bunny": ((
        _sprite("""
......#.#..
......#.#..
......###..
.....####..
..#####.##.
.#########.
##########.
.########..
.###..###.."""),
        _sprite("""
....##.....
.....###...
......####.
..#####.##.
.#########.
###########
.#######.##
##........."""),
    ), "ground", 3, 1.25),
    "duck": ((
        _sprite("""
.......###..
......##.#..
......######
#.....###...
###########.
.##########.
..########.."""),
    ), "water", 1, 0.5),
    "fish": ((
        _sprite("""
.....###....
#..#######..
##########.#
.###########
##.########.
#...#####...
......#....."""),
        _sprite("""
.....###....
.#.#######..
.#########.#
.###########
.#.########.
.#..#####...
......#....."""),
    ), "sea", 1, 0.75),
    "bird": ((
        _sprite("""
....##.......
....###......
.....###..##.
#....#####.##
############.
..########...
....####.....
............."""),
        _sprite("""
.............
.............
..........##.
#....#####.##
############.
..########...
....####.....
............."""),
        _sprite("""
.............
.............
..........##.
#....#####.##
############.
..########...
...####......
...##........"""),
        _sprite("""
.............
.............
..........##.
#....#####.##
############.
..########...
....####.....
............."""),
    ), "sky", 1, 1.0),
    "snail": ((
        _sprite("""
...####...#.#
..#....#..#.#
.#..##..#..#.
.#.#..#.#.##.
.#..#.#.#.##.
..#...#.####.
.###########.
############."""),
        _sprite("""
...####...#.#
..#....#..#.#
.#..##..#..#.
.#.#..#.#.##.
.#..#.#.#.##.
..#...#.####.
..##########.
.##########.."""),
    ), "ground", 0, 0.35),
}  # fmt: skip
ANIMALS = tuple(_ANIMALS)
_TUFTS = (_sprite("#.#\n.#."), _sprite(".#.\n###\n.#."), _sprite("#"), _sprite("#..#\n.##."))


def animals(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[Cells]:
    """An animal that runs, swims or flies past, or on the spot while the world moves past it."""
    pictures, home, hop, speed = _ANIMALS[o["animal"]]
    speed *= TEMPO[o["tempo"]]
    aw, ah = _size(set().union(*pictures))
    across = o["path"] == "across"
    way = w + aw
    rounds = max(1, round(n * speed / way))
    distance = max(6, round(n * speed))  # that the world moves in the loop, if the animal stays
    per_step = 2 if home != "water" else 4  # frames of one picture
    steps = max(1, round(n * max(0.5, TEMPO[o["tempo"]]) / per_step / len(pictures))) * len(pictures)
    hops = max(1, round(n * TEMPO[o["tempo"]] / (6 if home == "ground" else 14)))
    span = w if across else distance
    things = [(rng.randrange(span), rng.randrange(4), rng.uniform(0, 1), rng.randint(1, 2)) for _ in range(max(1, round(span / 12)))]
    out = []
    for t in range(n):
        x0 = -aw + round((t * rounds / n % 1) * way) if across else (w - aw) // 2
        turn = t * hops / n % 1
        up = round(hop * 4 * turn * (1 - turn)) if home == "ground" else round(hop * math.sin(2 * math.pi * turn))
        floor = h - ah - (0 if home != "water" else 1)
        y0 = floor - up if home in ("ground", "water") else (h - ah) // 2 - up
        frame = pictures[(1 if 0.15 < turn < 0.85 else 0) if hop > 1 else t * steps // n % len(pictures)]
        moved = 0 if across else t * distance // n
        world: Cells = set()
        if o["scenery"] == "on":
            for sx, kind, phase, size in things:
                for x in range((sx - moved) % span, w, span) if not across else (sx,):
                    if home == "ground":  # grass and flowers
                        tuft = _TUFTS[kind]
                        world |= _moved(tuft, x, h - _size(tuft)[1])
                    elif home != "sea":  # small clouds
                        y = kind * (h - 3) // 3 if home == "sky" else 0
                        world |= {(x + k, y + 1) for k in range(-size - 1, size + 2)} | {(x + k, y) for k in range(-size + 1, size)}
                    elif home == "sea":  # bubbles rise
                        world.add((x, round((1 - (t / n * max(1, round(n / 14)) + phase) % 1) * (h - 1))))
        body = _moved(frame, x0, y0)
        world -= {(x + dx, y + dy) for x, y in body for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        if home == "water":  # always, the duck swims on it
            drift = t * max(1, round(n / 16)) * 8 // n + moved
            world |= {(x, h - 1 - (1 if (x + drift) % 8 in (0, 1, 2) else 0)) for x in range(w)}
            body = {(x, y) for x, y in body if y < h - 1}
        cells = world | body
        if o["facing"] == "left":
            cells = {(w - 1 - x, y) for x, y in cells}
        out.append(_inside(cells, w, h))
    return out


Maker = Callable[[int, int, int, random.Random, dict], list[Cells]]
CREATURES: dict[str, Maker] = {"eyes": eyes, "nyan": nyan, "animals": animals}
_WAY = {"path": ("across", ("across", "stays")), "facing": ("right", ("right", "left")), "tempo": ("medium", tuple(TEMPO))}
CREATURE_OPTIONS = {  # name -> (default, choices)
    "eyes": {"eyes": ("human", EYES), "gaze": ("around", tuple(GAZES)), "blinks": ("sometimes", tuple(BLINKS))},
    "nyan": _WAY,
    "animals": {"animal": ("cat", ANIMALS), **_WAY, "scenery": ("on", ("on", "off"))},
}
