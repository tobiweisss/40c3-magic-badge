"""Pictures on the badge's display, and the playing field.

A picture is 11 rows of 44 pixels. It is kept as a grid of 0/1 (`Grid`), as the set of its lit pixels
(`Pixels`), or, in show files and for the web app, as 11 texts of '0' and '1' ("rows").

The playing field is the display minus `margin` pixels on every side. Games, effects,
sand and snow, and jumping texts move inside it; its own corner is (0, 0).
"""

from collections.abc import Iterable

W, H = 44, 11

Grid = list[list[int]]
Cell = tuple[int, int]
Pixels = set[Cell]


def blank() -> Grid:
    """A dark picture."""
    return [[0] * W for _ in range(H)]


def to_pixels(grid: Grid) -> Pixels:
    return {(x, y) for y, row in enumerate(grid) for x, v in enumerate(row) if v}


def to_grid(pixels: Iterable[Cell]) -> Grid:
    """The lit pixels as a picture; pixels off the display are left out."""
    grid = blank()
    for x, y in pixels:
        if 0 <= x < W and 0 <= y < H:
            grid[y][x] = 1
    return grid


def shifted(pixels: Iterable[Cell], dx: int, dy: int = 0) -> Pixels:
    return {(x + dx, y + dy) for x, y in pixels}


def to_rows(grid: Grid) -> list[str]:
    return ["".join(map(str, row)) for row in grid]


def from_rows(rows) -> Grid:
    """A picture from rows; raises ValueError unless they are 11 texts of 44 '0' or '1'."""
    if not isinstance(rows, list) or len(rows) != H or any(
        not isinstance(r, str) or len(r) != W or set(r) - {"0", "1"} for r in rows
    ):
        raise ValueError(f"a frame must be {H} strings of {W} '0'/'1'")
    return [[int(c) for c in r] for r in rows]


def field_size(margin: int) -> tuple[int, int]:
    """Width and height of the playing field."""
    return W - 2 * margin, H - 2 * margin


def in_field(grid: Grid, margin: int) -> Pixels:
    """The lit pixels of a picture that lie in the playing field, with the field's corner as (0, 0)."""
    w, h = field_size(margin)
    return {(x - margin, y - margin) for x, y in to_pixels(grid) if 0 <= x - margin < w and 0 <= y - margin < h}


def on_display(pixels: Iterable[Cell], margin: int) -> Grid:
    """Pixels of the playing field as a picture of the whole display. A pixel may lie outside the field, e.g. one
    that hops up into the margin; only pixels off the display are left out."""
    return to_grid(shifted(pixels, margin, margin))


def join(parts) -> Pixels:
    """All lit pixels of several pictures."""
    return set().union(*parts)


def middle(picture: Pixels) -> float:
    """The column in the middle of a picture, e.g. of a letter."""
    xs = [x for x, _ in picture]
    return (min(xs) + max(xs)) / 2


def hop(step: float, duration: float, height: int) -> int:
    """Height above the ground of something that started to hop `step` frames ago."""
    u = step / duration
    return round(4 * height * u * (1 - u)) if 0 < u < 1 else 0


def sampled(states: list, n: int) -> list:
    """`n` of the states of something that was computed step by step, evenly spread, with the first and the last one.
    With fewer states than that, some are repeated."""
    return [states[round(k * (len(states) - 1) / max(1, n - 1))] for k in range(n)] if n > 1 else states[-1:] * n
