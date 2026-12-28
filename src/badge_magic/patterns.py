"""Game of Life."""

import random

from .protocol import H, W, Grid

GOSPER_GUN = [
    (24, 0), (22, 1), (24, 1), (12, 2), (13, 2), (20, 2), (21, 2), (34, 2), (35, 2),
    (11, 3), (15, 3), (20, 3), (21, 3), (34, 3), (35, 3), (0, 4), (1, 4), (10, 4),
    (16, 4), (20, 4), (21, 4), (0, 5), (1, 5), (10, 5), (14, 5), (16, 5), (17, 5),
    (22, 5), (24, 5), (10, 6), (16, 6), (24, 6), (11, 7), (15, 7), (12, 8), (13, 8),
]  # fmt: skip
GLIDER = (".#.", "..#", "###")  # travels down and right
GUN_PAD = 60  # hidden border so gliders leave the view instead of wrapping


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


def life(grid: Grid, max_frames: int) -> list[Grid]:
    """Run on a torus until a state repeats or max_frames is reached."""
    frames, seen = [], set()
    while len(frames) < max_frames:
        key = tuple(map(tuple, grid))
        if key in seen:
            break
        seen.add(key)
        frames.append(grid)
        grid = life_step(grid)
    return frames


def random_grid(density: float, seed: int | None = None) -> Grid:
    rng = random.Random(seed)
    return [[int(rng.random() < density) for _ in range(W)] for _ in range(H)]


def glider_gun(warmup: int = 120) -> list[Grid]:
    """Seamless loop of one gun period, after gliders have left the view."""
    p = GUN_PAD
    grid = [[0] * (W + 2 * p) for _ in range(H + 2 * p)]
    for x, y in GOSPER_GUN:
        grid[p + y][p + x + 1] = 1
    frames = []
    for gen in range(warmup + 30):
        if gen >= warmup:
            frames.append([row[p : p + W] for row in grid[p : p + H]])
        grid = life_step(grid, wrap=False)
    return frames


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
