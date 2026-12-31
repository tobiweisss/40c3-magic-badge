"""Game of Life."""

import random

from .picture import H, W, Grid, from_rows
from .seeds import rng as seeded

GOSPER_GUN = [
    (24, 0), (22, 1), (24, 1), (12, 2), (13, 2), (20, 2), (21, 2), (34, 2), (35, 2),
    (11, 3), (15, 3), (20, 3), (21, 3), (34, 3), (35, 3), (0, 4), (1, 4), (10, 4),
    (16, 4), (20, 4), (21, 4), (0, 5), (1, 5), (10, 5), (14, 5), (16, 5), (17, 5),
    (22, 5), (24, 5), (10, 6), (16, 6), (24, 6), (11, 7), (15, 7), (12, 8), (13, 8),
]  # fmt: skip
GLIDER = (".#.", "..#", "###")  # travels down and right


def life_step(grid: Grid, wrap: bool = True) -> Grid:
    """One generation; torus if wrap, else dead cells beyond the border.

    Counts neighbours only around live cells, so sparse patterns on big grids are fast.
    """
    h, w = len(grid), len(grid[0])
    counts: dict[tuple[int, int], int] = {}
    live = set()
    for y, row in enumerate(grid):
        for x, v in enumerate(row):
            if not v:
                continue
            live.add((x, y))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if not (dx or dy):
                        continue
                    xx, yy = x + dx, y + dy
                    if wrap:
                        xx, yy = xx % w, yy % h
                    elif not (0 <= xx < w and 0 <= yy < h):
                        continue
                    counts[(xx, yy)] = counts.get((xx, yy), 0) + 1
    new = [[0] * w for _ in range(h)]
    for (x, y), n in counts.items():
        if n == 3 or (n == 2 and (x, y) in live):
            new[y][x] = 1
    return new


def to_bits(grid: Grid) -> tuple[int, ...]:
    """Rows as numbers; bit x is cell x."""
    return tuple(sum(v << x for x, v in enumerate(row)) for row in grid)


def bits_step(rows: tuple[int, ...], w: int) -> tuple[int, ...]:
    """One generation on a torus, like life_step(wrap=True), for rows as numbers: much faster."""
    full = (1 << w) - 1

    def left(r: int) -> int:  # neighbour on the left of each cell
        return ((r << 1) | (r >> (w - 1))) & full

    def right(r: int) -> int:
        return ((r >> 1) | (r << (w - 1))) & full

    h, out = len(rows), []
    for y, row in enumerate(rows):
        up, down = rows[y - 1], rows[(y + 1) % h]
        # add up the 8 neighbours bit by bit: ones, twos and fours of the count
        ones = twos = fours = 0
        for n in (left(up), up, right(up), left(row), right(row), left(down), down, right(down)):
            carry = ones & n
            ones ^= n
            carry2 = twos & carry
            twos ^= carry
            fours |= carry2
        three = ones & twos & ~fours
        two = ~ones & twos & ~fours
        out.append((three | (two & row)) & full)
    return tuple(out)


def random_grid(density: float, seed) -> Grid:
    """The start picture for a seed."""
    rng = seeded(seed)
    return [[int(rng.random() < density) for _ in range(W)] for _ in range(H)]


def random_start(density: float, seed=None) -> tuple[Grid, object]:
    """A random start picture and its seed: the one given, or else a lively new one."""
    if seed is None or not str(seed).strip():
        seed = lively_seed(density)
    return random_grid(density, seed), seed


def lively_seed(density: float) -> int:
    """A new seed: the one out of 30 whose start picture lives longest."""

    def generations(seed: int) -> int:
        """How long it takes until something repeats."""
        rows, seen = to_bits(random_grid(density, seed)), set()
        while rows not in seen and len(seen) < 60:
            seen.add(rows)
            rows = bits_step(rows, W)
        return len(seen)

    return max((random.randrange(10**6) for _ in range(30)), key=generations)


def _squadron() -> tuple[int, int, list]:
    """Every glider takes the place of the next one, 5 cells further down and right, in 20 generations."""
    return 55, 55, [(GLIDER, x + i, i) for i in range(0, 55, 5) for x in range(0, 55, 11)]


def _crossing() -> tuple[int, int, list]:
    """Two dense streams cross at 90 degrees without hitting: one travels down and right, the other up and right.

    Columns of both alternate every 5 cells, the closest they can get, and slide through each other.
    """
    down, up = ("..#", "#.#", ".##"), (".#.", ".##", "#.#")
    starts = [(x, y) for x in range(0, 80, 10) for y in range(0, 40, 8)]
    return 80, 40, [g for x, y in starts for g in ((down, x, x + y), (up, x + 5, y - x + 6))]


def _opposing() -> tuple[int, int, list]:
    """Dense streams in alternating directions, in diagonal lanes side by side.

    The lanes are 7 columns apart, the closest they can get: with 6, the gliders would collide.
    """
    back = tuple(row[::-1] for row in GLIDER[::-1])  # travels up and left
    starts = [(x + i, i) for x in range(0, 56, 14) for i in range(0, 42, 6)]
    return 56, 42, [g for x, y in starts for g in ((GLIDER, x, y), (back, x + 6, y))]


# Glider streams on a torus that is bigger than the display, and the generations until they repeat.
SCENES = {"squadron": (_squadron, 20), "crossing": (_crossing, 40), "opposing": (_opposing, 24)}


def scene(name: str) -> Grid:
    """Start of a scene; the display shows its top left corner."""
    w, h, gliders = SCENES[name][0]()
    grid = [[0] * w for _ in range(h)]
    for pattern, x, y in gliders:
        for dy, row in enumerate(pattern):
            for dx, cell in enumerate(row):
                if cell == "#":
                    grid[(y + dy) % h][(x + dx) % w] = 1
    return grid


# ---------------------------------------------------------------- the frames of a Game of Life block
def life_frames(c: dict, previous: Grid | None) -> list[Grid]:
    """The frames of a Game of Life block as settings.parse_block() returns it; `previous` is the end of the
    block before, if it starts from there."""
    start = c["start"]
    from_previous = start == "previous" and previous is not None
    count = c["generations"]  # shown ones, so this is the number of frames
    every, skip, stop, wrap = c["every"], c["skip"], c["stop_on_repeat"], c["wrap"]
    p = 0
    if start in SCENES:
        grid, wrap = scene(start), True
    else:
        grid = previous if from_previous else from_rows(c["grid"])
        if not wrap:
            p = 60  # hidden border so patterns can leave the view
            side, above = [0] * p, [[0] * (W + 2 * p)] * p
            grid = above + [side + row + side for row in grid] + above
    for _ in range(skip or (every if from_previous else 0)):  # the previous block has shown the start already
        grid = life_step(grid, wrap)
    frames, seen = [], set()
    while True:
        view = [row[p : p + W] for row in grid[p : p + H]]
        key = tuple(map(tuple, view))
        if stop and key in seen:
            break
        seen.add(key)
        frames.append(view)
        if len(frames) == count:
            break
        for _ in range(every):
            grid = life_step(grid, wrap)
    return frames + frames[-2::-1] if c["backwards"] and len(frames) > 1 else frames
