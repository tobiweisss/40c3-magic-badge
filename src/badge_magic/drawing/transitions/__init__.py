"""Transitions: the frames that lead from one picture (the end of the block before) into another (the start of the
block after), and the sand and snow that collapses into a pile or rises from one.

Pictures are sets of lit pixels (x, y) here, which may lie outside the display while something moves in or out.
Functions that need randomness take a seeded generator, so the same show always gives the same frames.

One file per kind of transition (simple.py has the plain ones); common.py has what they share.
"""

import math

from ..glitches import glitch_over
from ..picture import H, W, Grid
from ..seeds import rng as seeded
from .common import lit, mix
from .grains import MATERIALS, collapse
from .juggle import juggle
from .rain import rain
from .simple import OPPOSITE, flash, iris, morph, pacman, push, wipe

__all__ = ["MATERIALS", "transition"]


def transition(t: dict, a: Grid, b: Grid, margin: int = 0) -> list[Grid]:
    """Frames strictly between a (the previous end) and b (the next start), of a transition block as
    settings.parse_block() returns it.

    Pictures collapse, rise and juggle in the playing field, `margin` pixels in from the edge.
    """
    kind, n, direction = t["type"], t["frames"], t["direction"]
    rng = seeded(t["seed"])
    if kind == "grains":
        rises, start = t["way"] == "rises", t["start"]
        if rises:  # what appears first is what would fall last
            start = OPPOSITE.get(start, start)
        wind = {"none": 0, "left": -1, "right": 1}[t["wind"]]
        stays = {"little": 0.15, "medium": 0.35, "all": 1}[t["stays"]]
        pictures = collapse(t["material"], b if rises else a, n, rng, margin, wind, start, stays)
        return pictures[::-1] if rises else pictures  # a rise is a collapse backwards
    if kind == "juggle":
        return juggle(a, b, n, rng, margin, height=t["height"], air=t["air"], order=t["order"], path=t["path"], bounces=int(t["bounces"]))
    if kind == "glitch":
        return glitch_over(a, b, n, rng, strength=t["strength"], change=t["change"])
    if kind == "rain":
        return rain(a, b, n, rng, by=t["by"], start=t["start"], bounces=int(t["bounces"]), old=t["old"])
    ts = [(k + 1) / (n + 1) for k in range(n)]
    if kind == "wipe":
        if t["edge"] == "pacman":
            return pacman(a, b, ts, direction, t["lanes"] == "alternating", int(t["clearance"]))
        return wipe(a, b, ts, direction, t["edge"], t["front"], int(t["clearance"]), rng)
    if kind == "push":
        return push(a, b, ts, direction)
    if kind == "dissolve":
        cells = [(x, y) for y in range(H) for x in range(W)]
        rng.shuffle(cells)
        order = {cell: i for i, cell in enumerate(cells)}
        return [mix(a, b, lambda x, y: order[x, y] < round(t_ * len(cells))) for t_ in ts]
    if kind == "morph":
        if not lit(a) or not lit(b):
            return transition({**t, "type": "dissolve"}, a, b)
        return morph(a, b, ts, t["path"], t["timing"] == "one_by_one")
    if kind == "blinds":
        width = int(t["width"])
        vertical = t["stripes"] == "vertical"
        return [mix(a, b, lambda x, y: (x if vertical else y) % width < math.ceil(t_ * width)) for t_ in ts]
    if kind == "iris":
        return iris(a, b, ts, t["shape"], t["motion"] == "close")
    return flash(a, b, n, t["flashes"])
