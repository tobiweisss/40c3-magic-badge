"""Eyes that look around and blink."""

import math
import random

from .shapes import Cells, inside, offset, sprite


EYES = ("human", "cute", "cat", "robot", "heart", "angry", "sleepy")
GAZES = {  # places that eyes look at, in shares of the room that they have
    "around": [(-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1), (0, -1)],
    "sideways": [(-1, 0), (1, 0)],
    "ahead": [(0, 0)],
}
BLINKS = {"rarely": 24, "sometimes": 14, "often": 8}  # frames from one blink to the next
_HEARTS = (
    sprite("""
.###...###.
#####.#####
###########
###########
.#########.
..#######..
...#####...
....###....
.....#....."""),
    sprite("""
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
        heart = offset(_HEARTS[beat // 2 % 2], -5, -4)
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
        return offset(shape - shine, round(3 * gx), round(gy) if tall < 5 else 0)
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
    iris = offset(_ellipse(2.5, 2.5), px, py) - ({(px, py), (px + 1, py - 1)} if kind == "human" else set())
    return _line(white) | (iris & white)


def make(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[Cells]:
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
            cells |= offset(_eye(kind, opened[t], gaze[t], side, tall, t * beats // n), round(middle + side * apart), h // 2)
        out.append(inside(cells, w, h))
    return out
