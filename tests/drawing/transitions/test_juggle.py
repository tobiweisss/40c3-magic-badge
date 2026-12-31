"""Juggling one pile of pixels into the next (drawing/transitions/juggle.py)."""

import pytest
from badge_magic.drawing.transitions import MATERIALS
from badge_magic.show import settings
from badge_magic.drawing.picture import W
from show_helpers import (
    BLANK, block, change, differences, fall, frames_of, pause, plan, rise, text,
)  # fmt: skip


@pytest.mark.parametrize("kind", MATERIALS)
@pytest.mark.parametrize("margin", [0, 1])
def test_juggling_turns_one_pile_into_the_next(kind, margin):
    field = {"margin": margin}
    piles = [fall("sand_slow", **field), block("juggle", **field)]
    direct = plan(text("ABC"), *piles, rise(kind, seed=7, **field), text("XYZ"))
    paused = plan(text("ABC"), *piles, pause("next"), rise(kind, seed=7, **field), text("XYZ"))
    looped = plan(text("XYZ"), text("ABC"), *piles, rise(kind, seed=7, **field))  # rises into the first block
    for result, down, up in ((direct, 1, 3), (paused, 1, 4), (looped, 2, 4)):
        pile = frames_of(result, up)[0]  # where the text begins to rise
        hops = frames_of(result, down + 1)
        assert len(hops) == 16 and len({str(f) for f in hops}) > 12 and differences(hops[-1], pile) <= 12
        assert differences(hops[0], frames_of(result, down)[-1]) <= 12
        assert not result.problems
    assert frames_of(paused, 3) == [frames_of(paused, 4)[0]] * 2


OPTIONS = [(kind, key, value) for kind, options in settings.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


def middle(frame):
    columns = [x for row in frame for x, v in enumerate(row) if v]
    return sum(columns) / len(columns)


@pytest.mark.parametrize("path", ["mixed", "near", "across"])
def test_juggling_a_small_pile_into_a_big_one_follows_the_order(path):
    """The small pile is a part of the big one, so no pixel has to leave its place."""
    layer = [int(4 <= x < 40) for x in range(W)]
    small, big = BLANK[:-1] + [layer], BLANK[:-4] + [layer] * 4

    def grown(order):  # the lower layers of the new pile after half of the time
        return middle(change("juggle", small, big, 24, order=order, path=path, height="low")[11][-3:-1])

    if path == "across":  # they land on the other side
        assert grown("left") > 21.5 > grown("right")
    else:
        assert grown("left") < 21.5 < grown("right")
