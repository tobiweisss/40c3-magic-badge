"""Digital glitches: a text that is disturbed now and then, and a transition that tears one picture into the next.

Functions that need randomness take a seeded generator, so the same show always gives the same frames.
"""

import math
import random

from .picture import H, W, Grid, Pixels, to_grid, to_pixels


GLITCHES = {  # strength -> shifted bands, by how many pixels, lost rows, stray dashes, inverted blocks
    "light": (1, 3, 0, 1, 0),
    "medium": (2, 7, 1, 4, 0),
    "strong": (4, 14, 2, 8, 1),
}


def _distorted(picture: Pixels, strength: str, rng: random.Random, share: float = 1) -> Pixels:
    """`share` is the part of the strength to use, above 0."""
    bands, furthest, lost, dashes, blocks = (math.ceil(v * share) for v in GLITCHES[strength])
    rows = sorted({y for _, y in picture if 0 <= y < H}) or list(range(H))
    for _ in range(bands):
        top, dx = rng.choice(rows), rng.choice((-1, 1)) * rng.randint(1, furthest)
        band = range(top, top + rng.randint(1, 3))
        picture = {(x + dx if y in band else x, y) for x, y in picture}
    for y in rng.sample(rows, min(lost, len(rows) - 1)):
        picture = {p for p in picture if p[1] != y}
    for _ in range(dashes):
        x, y = rng.randrange(W), rng.randrange(H)
        picture = picture | {(x + k, y) for k in range(rng.randint(1, 5))}
    for _ in range(blocks):
        x, y, w, h = rng.randrange(W - 6), rng.randrange(H - 2), rng.randint(6, 16), rng.randint(2, 4)
        picture = picture ^ {(x + i, y + j) for i in range(w) for j in range(h)}
    return picture


def glitch(pictures: list[Pixels], every: int, strength: str, rng: random.Random, changes: list[int]) -> list[Pixels]:
    """Disturb the pictures about every `every` frames for a moment, and also at `changes`, where another text appears.

    The first and the last picture stay as they are, so transitions begin and end with a clear text."""
    n, disturbed = len(pictures), set()
    count = max(1, round(n / every))
    for i in range(count):
        start, end = 1 + (n - 2) * i // count, 1 + (n - 2) * (i + 1) // count  # one glitch somewhere in this part
        size = min(rng.choice((1, 2, 2, 3)), max(1, end - start - 1))
        begin = rng.randint(start, max(start, end - size))
        disturbed |= set(range(begin, begin + size))
    disturbed |= {k for change in changes for k in (change - 1, change)}
    return [_distorted(p, strength, rng) if i in disturbed and 0 < i < n - 1 else p for i, p in enumerate(pictures)]


def glitch_over(a: Grid, b: Grid, n: int, rng: random.Random, strength: str, change: str) -> list[Grid]:
    """n distorted frames in which `a` becomes `b`; the distortion is strongest in the middle.

    `change` is how: "torn" shows rows of both, "flicker" one or the other, "once" switches in the middle.
    """
    old, new = to_pixels(a), to_pixels(b)
    out = []
    for k in range(n):
        t = (k + 1) / (n + 1)
        chance = t * t * (3 - 2 * t)  # of seeing the new picture
        if change == "torn":
            rows: list[bool] = []
            while len(rows) < H:
                rows += [rng.random() < chance] * rng.randint(1, 3)
        else:
            rows = [rng.random() < chance if change == "flicker" else t >= 0.5] * H
        picture = {p for p in old if not rows[p[1]]} | {p for p in new if rows[p[1]]}
        out.append(to_grid(_distorted(picture, strength, rng, 0.4 + 0.6 * (1 - abs(2 * t - 1)))))
    return out
