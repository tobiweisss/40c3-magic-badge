"""Animals that cross the display, or stay in the middle while the world moves past."""

import math
import random

from .shapes import TEMPO, Cells, extent, inside, offset, sprite


# name -> (pictures of one round of steps, where it lives, height of its hops, pixels per frame)
_ANIMALS: dict[str, tuple[tuple[Cells, ...], str, int, float]] = {
    "cat": ((
        sprite("""
#.........#.#.
#.........###.
.#.......#.#.#
.#########.###
..##########..
..#########...
..##.....##...
.#..#...#..#.."""),
        sprite("""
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
        sprite("""
.........###...
#.......#.####.
.#......#.#.###
.########.#####
.##########....
.##########....
.##.#...#.##...
.#...#.#...#..."""),
        sprite("""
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
        sprite("""
......#.#..
......#.#..
......###..
.....####..
..#####.##.
.#########.
##########.
.########..
.###..###.."""),
        sprite("""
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
        sprite("""
.......###..
......##.#..
......######
#.....###...
###########.
.##########.
..########.."""),
    ), "water", 1, 0.5),
    "fish": ((
        sprite("""
.....###....
#..#######..
##########.#
.###########
##.########.
#...#####...
......#....."""),
        sprite("""
.....###....
.#.#######..
.#########.#
.###########
.#.########.
.#..#####...
......#....."""),
    ), "sea", 1, 0.75),
    "bird": ((
        sprite("""
....##.......
....###......
.....###..##.
#....#####.##
############.
..########...
....####.....
............."""),
        sprite("""
.............
.............
..........##.
#....#####.##
############.
..########...
....####.....
............."""),
        sprite("""
.............
.............
..........##.
#....#####.##
############.
..########...
...####......
...##........"""),
        sprite("""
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
        sprite("""
...####...#.#
..#....#..#.#
.#..##..#..#.
.#.#..#.#.##.
.#..#.#.#.##.
..#...#.####.
.###########.
############."""),
        sprite("""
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
_TUFTS = (sprite("#.#\n.#."), sprite(".#.\n###\n.#."), sprite("#"), sprite("#..#\n.##."))


def make(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[Cells]:
    """An animal that runs, swims or flies past, or on the spot while the world moves past it."""
    pictures, home, hop, speed = _ANIMALS[o["animal"]]
    speed *= TEMPO[o["tempo"]]
    aw, ah = extent(set().union(*pictures))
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
                        world |= offset(tuft, x, h - extent(tuft)[1])
                    elif home != "sea":  # small clouds
                        y = kind * (h - 3) // 3 if home == "sky" else 0
                        world |= {(x + k, y + 1) for k in range(-size - 1, size + 2)} | {(x + k, y) for k in range(-size + 1, size)}
                    elif home == "sea":  # bubbles rise
                        world.add((x, round((1 - (t / n * max(1, round(n / 14)) + phase) % 1) * (h - 1))))
        body = offset(frame, x0, y0)
        world -= {(x + dx, y + dy) for x, y in body for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        if home == "water":  # always, the duck swims on it
            drift = t * max(1, round(n / 16)) * 8 // n + moved
            world |= {(x, h - 1 - (1 if (x + drift) % 8 in (0, 1, 2) else 0)) for x in range(w)}
            body = {(x, y) for x, y in body if y < h - 1}
        cells = world | body
        if o["facing"] == "left":
            cells = {(w - 1 - x, y) for x, y in cells}
        out.append(inside(cells, w, h))
    return out
