"""What the effects share: pixels, drawings of them, and the tempos."""

from collections.abc import Iterable


Cell = tuple[int, int]
Cells = set[Cell]
TEMPO = {"slow": 0.5, "medium": 1.0, "fast": 2.0}


def sprite(rows: str) -> Cells:
    """The pixels of a drawing: '#' is lit."""
    return {(x, y) for y, row in enumerate(rows.strip("\n").split("\n")) for x, c in enumerate(row) if c == "#"}


def extent(cells: Iterable[Cell]) -> tuple[int, int]:
    cells = list(cells)
    return max(x for x, _ in cells) + 1, max(y for _, y in cells) + 1


def offset(cells: Cells, dx: int, dy: int) -> Cells:
    return {(x + dx, y + dy) for x, y in cells}


def inside(cells: Cells, w: int, h: int) -> Cells:
    return {(x, y) for x, y in cells if 0 <= x < w and 0 <= y < h}
