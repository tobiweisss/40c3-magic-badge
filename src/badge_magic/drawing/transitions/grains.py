"""Sand and snow: a picture collapses into a pile; a rise is a collapse played backwards."""

import random
from collections.abc import Callable
from typing import NamedTuple

from ..picture import H, W, Grid, Pixels, in_field, on_display, to_grid


def _fall(falling: Pixels, blocked: Pixels, w: int, h: int, rng: random.Random, spreads: bool) -> Pixels:
    """Move every falling pixel by one step: down, else diagonally; if it spreads like water, also sideways."""
    done: Pixels = set()
    taken = falling | blocked

    def free(px: int, py: int) -> bool:
        return 0 <= px < w and py < h and (px, py) not in taken

    for x, y in sorted(falling, key=lambda p: (-p[1], p[0])):
        taken.discard((x, y))
        side = rng.choice((-1, 1))
        target = (x, y)
        if free(x, y + 1):
            target = (x, y + 1)
        else:
            for dx in (side, -side):
                if free(x + dx, y) and free(x + dx, y + 1):
                    target = (x + dx, y + 1)
                    break
            else:
                if spreads and (x, y + 1) in taken and free(x + side, y):
                    target = (x + side, y)
        done.add(target)
        taken.add(target)
    return done


def _blow(loose: Pixels, blocked: Pixels, w: int, wind: int, rng: random.Random) -> Pixels:
    """The wind (-1: to the left, 1: to the right) moves pixels with nothing above them sideways."""
    if not wind:
        return loose
    for _ in range(2):
        taken = loose | blocked
        for x, y in sorted(loose, key=lambda p: (p[1], -wind * p[0])):
            to = x + wind
            if (x, y - 1) not in taken and 0 <= to < w and (to, y) not in taken and rng.random() < 0.75:
                taken = taken - {(x, y)} | {(to, y)}
        loose = taken - blocked
    return loose


def _lateness(picture: Pixels, start: str, share: float, rng: random.Random) -> dict[tuple[int, int], float]:
    """When each pixel begins to move, from 0 to 1: how far it is from the side where it starts, and chance."""
    xs, ys = [x for x, _ in picture], [y for _, y in picture]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    lateness = {}
    for x, y in sorted(picture):
        if start == "random":
            lateness[x, y] = rng.random()
            continue
        distance = {"top": y - top, "bottom": bottom - y, "left": x - left, "right": right - x}[start]
        size = max(1, right - left if start in ("left", "right") else bottom - top)
        lateness[x, y] = share * (distance / size) + (1 - share) * rng.random()
    return lateness


class Material(NamedTuple):
    """What a picture falls apart into. Everything falls by the same rules; the materials differ in these settings."""

    order: float | None  # how much the place of a grain decides when it lets go (the rest is chance); None: all at once
    first: str = "bottom"  # the side that usually lets go first
    flows: bool = False  # spreads out like water instead of piling up
    melts: bool = False  # only a share of it stays
    # Attempts for n frames: (steps per frame, steps until the last grain lets go). The first one that settles is taken.
    paces: Callable[[int], list[tuple[int, float]]] = lambda n: [(1, 0)]


MATERIALS = {
    "sand": Material(order=None),
    # As slow as possible, but the heaps must be complete in the end.
    "sand_slow": Material(order=0.6, paces=lambda n: [(s, n * s * share) for s in range(1, 9) for share in (0.9, 0.8, 0.7, 0.6)]),
    "snow": Material(order=0.55, first="top", flows=True, melts=True,
                     paces=lambda n: [(s, n * s - 3) for s in [1 if n >= 20 else 2 if n >= 8 else 4]]),
}  # fmt: skip


def _crumble(
    picture: Pixels, n: int, w: int, h: int, rng: random.Random, material: Material, wind: int, start: str, stays: float
) -> list[Pixels]:
    """The picture falls apart grain by grain. If all fall at once, it ends as soon as they have settled."""
    at_once = material.order is None
    lateness = dict.fromkeys(picture, 0.0) if at_once else _lateness(picture, start, material.order, rng)
    pictures: list[Pixels] = []
    for substeps, span in material.paces(n):
        still, loose, pictures, settled = picture, set(), [], False
        for step in range(n * substeps):
            released = {p for p in still if lateness[p] * span <= step}
            still = still - released
            if material.melts:
                released = {p for p in sorted(released) if rng.random() < stays}
            before = loose | released
            loose = _blow(_fall(before, still, w, h, rng, material.flows), still, w, wind, rng)
            settled = not still and loose == before
            if at_once and settled:
                break
            if step % substeps == substeps - 1:
                pictures.append(still | loose)
        if settled:
            break
    return pictures or [picture]


def collapse(
    material: str, a: Grid, n: int, rng: random.Random, margin: int = 0, wind: int = 0, start: str = "auto", stays: float = 0.35
) -> list[Grid]:
    """The picture falls apart; the last frame shows what is left on the ground of the playing field.

    `wind` blows to the left (-1) or right (1), `start` is the side that falls first ("auto": as usual for the
    material), and `stays` is the share that is left of a material that melts.
    """
    picture = in_field(a, margin)
    if not picture:
        return [to_grid(set())]
    grains = MATERIALS[material]
    start = grains.first if start == "auto" else start
    pictures = _crumble(picture, n, W - 2 * margin, H - 2 * margin, rng, grains, wind, start, stays)
    return [on_display(p, margin) for p in pictures]
