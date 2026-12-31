"""Collapse and rise of sand and snow (drawing/transitions/grains.py)."""

import pytest
from badge_magic.drawing.transitions import MATERIALS
from badge_magic.show import settings
from badge_magic.drawing.picture import H, W
from show_helpers import (
    BLANK, change, fall, frames_of, lit, pause, picture, plan, rise, text,
)  # fmt: skip


@pytest.mark.parametrize("kind", MATERIALS)
def test_collapse_ends_on_the_ground(kind):
    result = plan(text(hold=1), fall(kind, frames=20), pause())
    frames = result.frames
    assert frames[-1] == frames[-2] == frames[-3]  # the pause keeps the pile
    assert not any(map(any, frames[-1][:5])) and any(frames[-1][H - 1])
    if kind != "snow":  # sand keeps every grain
        assert lit(frames[-1]) == lit(frames[0])


@pytest.mark.parametrize("kind", MATERIALS)
def test_a_rise_is_a_collapse_backwards(kind):
    up = plan(text(hold=1), rise(kind, frames=20, seed=3))  # rises into the text, which follows again
    down = plan(text(hold=1), fall(kind, frames=20, seed=3))
    assert frames_of(up, 1) == frames_of(down, 1)[::-1]


@pytest.mark.parametrize("margin", [0, 2])
def test_a_collapse_stays_in_its_playing_field(margin):
    result = plan(text(hold=1), fall("sand", frames=30, margin=margin))
    pile = result.frames[-1]
    assert any(pile[H - 1 - margin]) and not any(map(any, pile[H - margin :]))
    assert not any(row[x] for row in pile for x in [*range(margin), *range(W - margin, W)])
    assert lit(pile) == lit(frames_of(result, 1)[0])  # sand keeps every grain of the field


OPTIONS = [(kind, key, value) for kind, options in settings.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


def middle(frame):
    columns = [x for row in frame for x, v in enumerate(row) if v]
    return sum(columns) / len(columns)


@pytest.mark.parametrize("kind", MATERIALS)
def test_wind_blows_the_pile_to_one_side(kind):
    a = picture("HELLO")
    left, calm, right = (middle(change("grains", a, BLANK, material=kind, wind=wind)[-1]) for wind in ("left", "none", "right"))
    assert left + 3 < calm < right - 3


@pytest.mark.parametrize("kind", ["sand_slow", "snow"])
def test_collapse_and_resurrection_start_at_the_chosen_side(kind):
    a = picture("HELLO")

    def still_there(frame, columns):
        return sum(frame[y][x] for y in range(6) for x in columns if a[y][x])

    falling = change("grains", a, BLANK, material=kind, start="left")[8]
    assert still_there(falling, range(22)) < still_there(falling, range(22, W))
    rising = change("grains", BLANK, a, way="rises", material=kind, start="left")[11]
    assert still_there(rising, range(22)) > still_there(rising, range(22, W))


def test_the_amount_of_snow_that_stays():
    a = picture("HELLO")
    little, medium, everything = (lit(change("grains", a, BLANK, material="snow", stays=s)[-1]) for s in ("little", "medium", "all"))
    assert little < medium < everything == lit(a)
