"""Blocks that make their pictures by themselves: Matrix rain, a starfield, fireworks, an equalizer, eyes, the
Nyan cat and other animals.

Every block loops without a jump. Drops, stars and rockets appear at random moments on a circle of
`length` frames: what a particle shows only depends on its age, counted around that circle, so one
that is still on its way at the end of the block carries on at its start. The bars of the equalizer
move with waves that fit a whole number of times into the block.

Fireworks can also begin and end on a dark display: then no rocket goes past the end.

The same seed always makes the same pictures.

One file per effect (particles.py has the three made of particles); shapes.py has what they share.
"""

import random
from collections.abc import Callable

from ..picture import H, W, Grid, on_display
from ..seeds import rng as seeded
from . import animals, equalizer, eyes, nyan, particles
from .shapes import TEMPO, Cells

Maker = Callable[[int, int, int, random.Random, dict], list[Cells]]
_MAKE: dict[str, Maker] = {"matrix": particles.matrix, "starfield": particles.starfield, "fireworks": particles.fireworks,
                           "equalizer": equalizer.make, "eyes": eyes.make, "nyan": nyan.make, "animals": animals.make}  # fmt: skip
GENERATORS = tuple(_MAKE)
_TEMPOS = tuple(TEMPO)
_WAY = {"path": ("across", ("across", "stays")), "facing": ("right", ("right", "left")), "tempo": ("medium", _TEMPOS)}
# Settings by kind of generator: name -> (default, choices)
GENERATOR_OPTIONS = {
    "matrix": {"amount": ("medium", particles.AMOUNTS), "tempo": ("medium", _TEMPOS), "trail": ("medium", ("short", "medium", "long"))},
    "starfield": {"motion": ("warp", ("warp", "left", "right")), "amount": ("medium", particles.AMOUNTS), "tempo": ("medium", _TEMPOS)},
    "fireworks": {"amount": ("medium", particles.AMOUNTS), "tempo": ("medium", _TEMPOS), "size": ("medium", tuple(particles.BURSTS)),
                  "begin": ("running", ("running", "dark"))},
    "equalizer": {"bars": ("2", ("1", "2", "3", "4")), "tempo": ("medium", _TEMPOS), "peaks": ("on", ("on", "off"))},
    "eyes": {"eyes": ("human", eyes.EYES), "gaze": ("around", tuple(eyes.GAZES)), "blinks": ("sometimes", tuple(eyes.BLINKS))},
    "nyan": _WAY,
    "animals": {"animal": ("cat", animals.ANIMALS), **_WAY, "scenery": ("on", ("on", "off"))},
}  # fmt: skip


def generate(c: dict, length: int, margin: int) -> list[Grid]:
    """The frames of a generator block as settings.parse_block() returns it, inside a playing field `margin`
    pixels from the edge of the display."""
    kind = c["effect"]
    w, h = W - 2 * margin, H - 2 * margin
    options = {key: c[key] for key in GENERATOR_OPTIONS[kind]}
    return [on_display(cells, margin) for cells in _MAKE[kind](length, w, h, seeded(c["seed"], kind), options)]
