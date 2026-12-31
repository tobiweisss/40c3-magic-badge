"""The Nyan cat."""

import random

from .shapes import TEMPO, Cells, inside, offset, sprite


_NYAN_BODY = sprite("""
.#############.
#.............#
#..#....#...#.#
#......#......#
#.#..#........#
#.......#.#...#
#..#..#.......#
#.............#
.#############.""")
_NYAN_HEAD = sprite("""
##.....##
###...###
#########
##.###.##
#########
###...###
.#######.""")
_NYAN_LEGS = (sprite(".##.##...##.##"), sprite("##.##...##.##."))
_NYAN_TAILS = (sprite("""
##..
.##.
..##"""), sprite("""
....
####
...."""), sprite("""
..##
.##.
##.."""), sprite("""
....
####
...."""))


def make(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[Cells]:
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
        tail = offset(_NYAN_TAILS[step % 4], x0 - 4, y0 + 3)
        cells -= {(x + dx, y + dy) for x, y in tail for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        head = offset(_NYAN_HEAD, x0 + 11, y0 + 2 - step // 4 % 2)
        body = offset(_NYAN_BODY, x0, y0) | offset(_NYAN_LEGS[step // 2 % 2], x0 + 1, y0 + 9)
        cells |= tail | (body - {(x + dx, y + dy) for x, y in head for dx in (-1, 0, 1) for dy in (-1, 0, 1)}) | head
        if o["facing"] == "left":
            cells = {(w - 1 - x, y) for x, y in cells}
        out.append(inside(cells, w, h))
    return out
