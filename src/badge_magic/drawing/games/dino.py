"""The dinosaur of the browser that is offline: it runs, jumps over cacti and ducks under birds.

The ground is a circle that turns once per block, so a run that goes on loops without a jump. Whether the dinosaur is in
the air only depends on where the next obstacle is, so it never misses one by itself."""

import random

from ..picture import Cell, Grid, field_size, on_display
from ..seeds import rng as seeded
from .common import ENDINGS, MIN_BLINK, blinking

SPEED = {"slow": 1.5, "medium": 2.0, "fast": 3.0}  # pixels per frame
ROOM = {"few": 46, "medium": 32, "many": 24}  # pixels from one obstacle to the next, at least
# Settings with a choice: name -> (default, choices)
OPTIONS = {
    "obstacles": ("mixed", ("cacti", "mixed")),
    "amount": ("medium", tuple(ROOM)),
    "tempo": ("medium", tuple(SPEED)),
    "scenery": ("on", ("on", "off")),
    "ending": ("plays_on", ENDINGS),
}


def _sprite(*rows: str) -> list[Cell]:
    """The pixels of a picture that stands on the ground: y is 0 at the feet and negative above."""
    return [(x, y - len(rows) + 1) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "#"]


_BODY = ("...####", "...#.##", "#..####", "#####..", ".####..")
RUN = [_sprite(*_BODY, ".#..#.."), _sprite(*_BODY, "..##...")]
JUMP = _sprite(*_BODY, ".#.#...")
DUCK = [_sprite("#....###", "#####.##", ".######.", legs) for legs in (".#..#...", "..##....")]
CACTI = [_sprite("#.", "##", "#."), _sprite(".#.", "##.", ".##", ".#."), _sprite("#..#", "##.#", "#.##", "#..#")]
BIRD = [_sprite(".#..", "####", "...."), _sprite("....", "####", ".#..")]
BIRD_UP = 5  # how far above the ground a bird flies
CLOUD = _sprite(".##.", "####")
PLACE = 4  # the column where the dinosaur runs
PEAK, REACH = 5, 11  # how high it jumps, and over how many pixels before and after the middle of a cactus


def _width(sprite: list[Cell]) -> int:
    return max(x for x, _ in sprite) + 1


def _mix(count: int, rng: random.Random) -> list[str]:
    """Birds and cacti in random order, a few more cacti than birds, and never three of a kind in a row if that is
    possible, also not around the end of the circle."""
    birds = max(-(-count // 3), round(count * rng.uniform(0.34, 0.5))) if count > 1 else rng.randrange(2)
    kinds = ["bird"] * birds + ["cactus"] * (count - birds)
    for _ in range(50):
        rng.shuffle(kinds)
        if count < 4 or all(len({kinds[i - 2], kinds[i - 1], kinds[i]}) > 1 for i in range(count)):
            break
    return kinds


def _obstacles(around: int, c: dict, rng: random.Random, last: int | None = None) -> list[tuple[int, str, list[Cell]]]:
    """(place on the ground, kind, picture) of each obstacle. The ground is a circle of `around` pixels, or with `last`
    a line on which the last obstacle is a cactus at that place."""
    begin = 0 if last is None else PLACE + 24  # a line does not begin with a jump
    room, free = ROOM[c["amount"]], (around if last is None else last) - begin
    count = max(1 if last is None else 0, free // room)
    gaps = sorted(rng.randint(0, max(0, free - count * room)) for _ in range(count))
    first = rng.randrange(around) if last is None else begin
    places = [first + i * room + gap for i, gap in enumerate(gaps)]
    kinds = _mix(count, rng) if c["obstacles"] == "mixed" else ["cactus"] * count
    if last is None:
        places = [at % around for at in places]
    else:
        places, kinds = [*places, last], [*kinds, "cactus"]
    return [(at, kind, rng.choice(CACTI) if kind == "cactus" else []) for at, kind in zip(places, kinds)]


def _dino(ahead: list[tuple[int, str, list[Cell]]], k: int) -> list[Cell]:
    """The dinosaur in frame k. `ahead`: the obstacles by their place on the display."""
    middle = PLACE + 2.5
    for x, kind, sprite in ahead:
        if kind == "bird" and -9 <= x - middle <= 9:
            return [(PLACE + dx, dy) for dx, dy in DUCK[k // 2 % 2]]
        off = abs(x + (_width(sprite) - 1) / 2 - middle) / REACH if sprite else 1
        if off < 1:
            up = round(PEAK * (1 - off**2) ** 0.7)
            return [(PLACE + dx, dy - up) for dx, dy in (JUMP if up else RUN[k // 2 % 2])]
    return [(PLACE + dx, dy) for dx, dy in RUN[k // 2 % 2]]


def frames(c: dict, margin: int) -> list[Grid]:
    w, h = field_size(margin)
    length, rng = c["length"], seeded(c["seed"], "dino")
    fails = c["ending"] == "fails"
    run = length - MIN_BLINK - length // 15 if fails else length  # frames in which it runs
    around = round(SPEED[c["tempo"]] * run)  # pixels that the ground moves in them
    crash = PLACE + 6  # where the cactus is that it runs into: at its snout
    obstacles = _obstacles(around, c, rng, around - round(around / run) + crash if fails else None)
    pebbles = [(rng.randrange(around), rng.choice((1, 1, 2, 3))) for _ in range(max(2, around // 9))]
    sky = max(1, around // 3)  # the clouds are further away, so they move more slowly
    cloud = rng.randrange(sky) if c["scenery"] == "on" else None
    ground = h - 1

    def placed(at: int, moved: int, turn: int, wide: int) -> list[int]:
        """Where on the display something is that is at `at` on a circle of `turn` pixels."""
        first = (at - moved) % turn
        return [x for x in range(first - turn * (wide // turn + 1), w, turn) if x > -wide]

    def shown(cells: list[Cell]) -> list[Cell]:
        return [(x, y) for x, y in cells if 0 <= x < w and 0 <= y < h]

    out, still, dino = [], [], []
    for k in range(run):
        moved = round(k * around / run)
        if fails:
            ahead = [(at - moved, kind, sprite) for at, kind, sprite in obstacles]
        else:
            ahead = [(x, kind, sprite) for at, kind, sprite in obstacles for x in placed(at, moved, around, 30)]
        holes = {x + i for at, wide in pebbles for x in placed(at, moved, around, wide) for i in range(wide)}
        floor = [(x, ground) for x in range(w) if x not in holes]
        things = []
        for x, kind, sprite in ahead:
            up = 1 + (BIRD_UP if kind == "bird" else 0)
            things += [(x + dx, ground - up + dy) for dx, dy in (BIRD[k // 3 % 2] if kind == "bird" else sprite)]
        dodged = ahead[:-1] if fails else ahead
        dino = [(x, ground - 1 + y) for x, y in _dino(dodged, k)]
        # A cloud leaves a dark rim around what is in front of it.
        rim = {(x + a, y + b) for x, y in dino + things for a in (-1, 0, 1) for b in (-1, 0, 1)}
        at = [] if cloud is None else placed(cloud, round(k * sky / run), sky, 4)
        clouds = [cell for x in at for cell in ((x + dx, 1 + dy) for dx, dy in CLOUD) if cell not in rim]
        still = [*floor, *things, *clouds]
        out.append(on_display(shown(still + dino), margin))
    return out + blinking([cell for cell in shown(still) if cell not in dino], shown(dino), length - run, margin)

