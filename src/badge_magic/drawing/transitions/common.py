"""What the transitions share: easing, lit pixels, and mixing two pictures."""

from collections.abc import Callable

from ..picture import H, W, Grid


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def lit(g: Grid) -> list[tuple[int, int]]:
    return [(x, y) for y in range(H) for x in range(W) if g[y][x]]


def mix(a: Grid, b: Grid, new: Callable[[int, int], bool]) -> Grid:
    """b where new(x, y), else a."""
    return [[(b if new(x, y) else a)[y][x] for x in range(W)] for y in range(H)]
