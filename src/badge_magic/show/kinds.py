"""The kinds of blocks: for each type of block, what it is called, which pictures of its neighbours it takes,
when its seed matters, and how it draws its frames.

A kind's settings are declared in settings.SETTINGS, because they are part of the show file's format (see ADR
0002). Adding a kind of block takes: its settings there, a Kind here, its place in the block picker and the
labels of its options in catalogue.py, and its form in the editor's inspector (studio/web/inspector.js).

The inspector's forms are written by hand, not built from the settings: they show settings only when others make
them matter, change labels and hints with the settings, and have buttons of their own (see ADR 0003). The options
of effects, transitions and the simulations in settings.SIMULATION_OPTIONS are built from their settings, so a new
one needs no form.

Rules such as "takes the previous block's end" are given as cases: the rule holds for a block if all settings of
one of the cases are as there. ALWAYS holds for every block of the kind; no cases: for none. The editor reads the
same cases (see catalogue.info).
"""

from collections.abc import Callable
from dataclasses import dataclass

from .settings import CHANGES, SETTINGS
from ..drawing import effects, maze, sorting, text, transitions
from ..drawing.effects import GENERATORS
from ..drawing.games import breakout, dino, pong, snake, tetris
from ..drawing.patterns import life_frames
from ..drawing.picture import Grid, blank, from_rows

Cases = tuple[dict, ...]
ALWAYS: Cases = ({},)
NEVER: Cases = ()

# Draws the frames of a block as settings.parse_block() returns it: (block, a, z, margin), where `a` is the end
# of the block before and `z` the start of the block after, if the block takes them (else None), and margin
# that of its playing field.
Draw = Callable[[dict, Grid | None, Grid | None, int], list[Grid]]


@dataclass(frozen=True)
class Kind:
    name: str
    description: str
    draw: Draw
    previous: Cases = NEVER  # when it takes the end of the block before
    next: Cases = NEVER  # when it takes the start of the block after
    random: Cases = NEVER  # when its frames depend on its seed
    own_seed: bool = False  # a new block of this kind in the editor gets a seed of its own
    remember: bool = True  # its frames are worth remembering between compiles (see timeline.render)


def holds(cases: Cases, b: dict) -> bool:
    """Whether a rule given as cases holds for a block."""
    return any(all(b.get(key) == value for key, value in case.items()) for case in cases)


def _change(b: dict, a: Grid | None, z: Grid | None, margin: int) -> list[Grid]:
    # A collapse leaves its own pile behind, a rise begins with its own pile.
    return transitions.transition(b, a if a is not None else blank(), z if z is not None else blank(), margin) or [a or z]


CONTENT = {
    "text": Kind("Text", "Stands still, scrolls, is typed, glitches, or its letters move.",
                 lambda b, a, z, margin: text.frames(b, margin), random=({"motion": "pixels"}, {"motion": "glitch"})),
    "drawing": Kind("Drawing", "Your own frames, drawn pixel by pixel.",
                    lambda b, a, z, margin: [from_rows(f) for f in b["frames"]], remember=False),
    # Its seed makes a random start picture in the editor (see catalogue.random_picture), not its frames.
    "life": Kind("Game of Life", "Cells live and die, from your picture or the one before.",
                 lambda b, a, z, margin: life_frames(b, a), previous=({"start": "previous"},)),
    "hold": Kind("Pause", "Holds the picture before, or shows the one after.",
                 lambda b, a, z, margin: [a if a is not None else z] * b["frames"],
                 previous=({"show": "previous"},), next=({"show": "next"},), remember=False),
    "pong": Kind("Pong", "A game of Pong that plays itself.",
                 lambda b, a, z, margin: pong.frames(b, b["length"], b["every"], margin, paddle=b["paddle"], net=b["net"]),
                 random=ALWAYS, own_seed=True),
    "snake": Kind("Snake", "A snake that hunts for food by itself.",
                  lambda b, a, z, margin: snake.frames(b, b["length"], b["every"], margin, start_length=b["start_length"]),
                  random=ALWAYS, own_seed=True),
    "breakout": Kind("Breakout", "A ball breaks the picture before, a text or a wall, pixel by pixel.",
                     lambda b, a, z, margin: breakout.frames(b, margin, a),
                     previous=({"bricks": "previous"},), random=ALWAYS, own_seed=True),
    "tetris": Kind("Tetris", "Plays by itself on a board that lies on its side.",
                   lambda b, a, z, margin: tetris.frames(b, margin), random=ALWAYS, own_seed=True),
    "dino": Kind("Dino run", "The dinosaur of the offline browser jumps over cacti and ducks under birds.",
                 lambda b, a, z, margin: dino.frames(b, margin), random=ALWAYS, own_seed=True),
    "sorting": Kind("Sorting", "Bars get sorted, by quicksort, heapsort, bubble sort and others.",
                    lambda b, a, z, margin: sorting.frames(b, margin),
                    random=({"order": "random"}, {"order": "nearly"}), own_seed=True),
    "maze": Kind("Maze", "A maze builds itself, then the way through is found.",
                 lambda b, a, z, margin: maze.frames(b, margin), random=ALWAYS, own_seed=True),
    "generator": Kind("Effect", "Matrix rain, fireworks, eyes, animals and more.",
                      lambda b, a, z, margin: effects.generate(b, b["length"], margin),
                      random=(*({"effect": effect} for effect in GENERATORS if effect != "animals"), {"effect": "animals", "scenery": "on"}),
                      own_seed=True),
}  # fmt: skip


def _transition(name: str, description: str, random: Cases = NEVER) -> Kind:
    return Kind(name, description, _change, previous=ALWAYS, next=ALWAYS, random=random, own_seed=True)


TRANSITION_KINDS = {
    "wipe": _transition("Wipe", "The new picture wipes over the old one: with a plain edge, an arrow, or Pac-Man.", ({"edge": "soft"},)),
    "push": _transition("Push", "The old picture slides out, the new one slides in."),
    "dissolve": _transition("Dissolve", "Random pixels switch over.", ALWAYS),
    "morph": _transition("Morph", "Lit pixels travel to their place in the new picture."),
    "juggle": _transition("Juggle", "The pixels hop to their places in the new picture.", ALWAYS),
    "blinds": _transition("Blinds", "Horizontal or vertical stripes switch over."),
    "iris": _transition("Iris", "A circle, diamond or rectangle opens to the new picture, or closes on the old one."),
    "flash": _transition("Flash", "An inverted flash between the pictures."),
    "glitch": _transition("Glitch", "The picture breaks up and comes back as the new one.", ALWAYS),
    "rain": _transition("Letter rain", "The letters of the new picture fall from above into their places.",
                        ({"by": "grains"}, {"start": "random"})),
    # It takes one neighbour only: a collapse the picture before, a rise the one after.
    "grains": Kind("Sand and snow", "The picture before collapses into a pile, or the next one rises from it.", _change,
                   previous=({"way": "falls"},), next=({"way": "rises"},), random=ALWAYS, own_seed=True),
}  # fmt: skip

KINDS: dict[str, Kind] = CONTENT | TRANSITION_KINDS

assert set(KINDS) == set(SETTINGS), "every kind of block needs its settings, and every settings a kind"
assert set(TRANSITION_KINDS) - {"grains"} == set(CHANGES)
