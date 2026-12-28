"""Frame generators: Game of Life variants and falling-sand text."""

import random

from .font import center, render_text
from .protocol import ANIMATION_FPS, MAX_ANIMATION_FRAMES, H, W, Grid

GOSPER_GUN = [
    (24, 0), (22, 1), (24, 1), (12, 2), (13, 2), (20, 2), (21, 2), (34, 2), (35, 2),
    (11, 3), (15, 3), (20, 3), (21, 3), (34, 3), (35, 3), (0, 4), (1, 4), (10, 4),
    (16, 4), (20, 4), (21, 4), (0, 5), (1, 5), (10, 5), (14, 5), (16, 5), (17, 5),
    (22, 5), (24, 5), (10, 6), (16, 6), (24, 6), (11, 7), (15, 7), (12, 8), (13, 8),
]  # fmt: skip
GUN_PERIOD = 30
GUN_PAD = 60  # hidden border so gliders leave the view instead of wrapping


def empty() -> Grid:
    return [[0] * W for _ in range(H)]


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
    for gen in range(warmup + GUN_PERIOD):
        if gen >= warmup:
            frames.append([row[p : p + W] for row in grid[p : p + H]])
        grid = life_step(grid, wrap=False)
    return frames


def sand_step(grid: Grid, rng: random.Random) -> Grid | None:
    """Every grain falls one cell (down, else diagonal). None if nothing moved."""
    g = [row[:] for row in grid]
    moved = False
    for y in range(H - 2, -1, -1):  # bottom-up: each grain moves at most once
        xs = list(range(W))
        rng.shuffle(xs)
        for x in xs:
            if not g[y][x]:
                continue
            if not g[y + 1][x]:
                tx = x
            else:
                opts = [d for d in (x - 1, x + 1) if 0 <= d < W and not g[y + 1][d]]
                if not opts:
                    continue
                tx = rng.choice(opts)
            g[y][x], g[y + 1][tx] = 0, 1
            moved = True
    return g if moved else None


def sand_text(
    text: str,
    speed: int,
    hold_s: float = 3.0,
    pile_s: float = 1.5,
    rewind: bool = False,
    seed: int | None = None,
    max_frames: int = MAX_ANIMATION_FRAMES,
) -> list[Grid]:
    """Show text for hold_s, let it collapse like sand, rest pile_s; optionally flow back.

    Hold times are shortened if needed so the result fits in max_frames.
    """
    fps = ANIMATION_FPS[speed - 1]
    rng = random.Random(seed)
    start = grid = center(render_text(text), W)
    fall = []
    while (nxt := sand_step(grid, rng)) is not None:
        grid = nxt
        fall.append(grid)
    hold_n, pile_n = fit_holds(
        max(1, round(hold_s * fps)), max(1, round(pile_s * fps)),
        max_frames - len(fall) * (2 if rewind else 1),
    )
    frames = [start] * hold_n + fall + [grid] * pile_n
    if rewind:
        frames += fall[::-1]
    return frames[:max_frames]


def fit_holds(hold_n: int, pile_n: int, budget: int) -> tuple[int, int]:
    """Shrink both hold phases proportionally to fit budget frames (at least 1 each)."""
    if hold_n + pile_n <= budget:
        return hold_n, pile_n
    budget = max(2, budget)
    hold = max(1, budget * hold_n // (hold_n + pile_n))
    return hold, max(1, budget - hold)
