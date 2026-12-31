"""Letter rain (drawing/transitions/rain.py)."""

import itertools

import pytest
from badge_magic.drawing.picture import to_pixels
from badge_magic.drawing.transitions.rain import _letters_of
from badge_magic.show import settings
from badge_magic.drawing.font import FONTS
from badge_magic.drawing.picture import H, W
from show_helpers import (
    BLANK, change, lit, picture, plan, text, whole,
)  # fmt: skip


OPTIONS = [(kind, key, value) for kind, options in settings.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


def middle(frame):
    columns = [x for row in frame for x, v in enumerate(row) if v]
    return sum(columns) / len(columns)


def parts_of(frame):
    return [len(line) for line in _letters_of(to_pixels(frame))]


@pytest.mark.parametrize("font", FONTS)
def test_letters_are_found_in_pictures(font):
    assert parts_of(plan(text("Hi jÄ!", font=font)).frames[0]) == [0, 5]
    for border in ("solid", "dashes") if font != "large" else ():  # its outline lies on the border
        taken = plan(text("HELLO", font=font, outline="solid"), looks=whole("border", style=border)).frames[0]
        assert parts_of(taken) == [1, 5]  # as a transition gets it that takes the looks along


def test_letters_are_found_in_two_lines():
    assert parts_of(plan(text("HELLO", second="line", text2="YOU")).frames[0]) == [0, 3, 5]
    assert parts_of(BLANK) == [0, 0]


@pytest.mark.parametrize("by, start, old", list(itertools.product(*(settings.TRANSITION_OPTIONS["rain"][k][1] for k in ("by", "start", "old")))))
def test_rain_fills_the_new_picture(by, start, old):
    a, b = picture("HELLO"), picture("BADGE")
    for before in (a, BLANK):
        frames = change("rain", before, b, 30, by=by, start=start, old=old, bounces="0")
        assert len(frames) == 30
        assert sum(x != y for row, other in zip(frames[-1], b) for x, y in zip(row, other)) <= 40  # the last ones are landing
        missing = [sum(y > x for row, other in zip(f, b) for x, y in zip(row, other)) for f in frames]
        assert missing[0] > missing[-1]
    first = change("rain", a, b, 30, by=by, start=start, old=old)[0]
    assert (first == BLANK) == (old == "gone")


def test_rain_begins_at_the_chosen_side():
    for by in ("letters", "grains"):
        first = {}
        for side in ("left", "right", "middle"):
            frames = change("rain", BLANK, picture("HELLO HI"), 40, by=by, start=side)
            first[side] = middle([[int(any(f[y][x] for f in frames[:7])) for x in range(W)] for y in range(H)])
        assert first["left"] < W / 3 < first["middle"] < W * 2 / 3 < first["right"]


def test_the_lower_line_falls_first():
    whole = plan(text("HELLO", second="line", text2="WORLD")).frames[0]
    frames = change("rain", BLANK, whole, 40, bounces="0") + [whole]
    done = [next(i for i, f in enumerate(frames) if f[rows] == whole[rows]) for rows in (slice(6, H), slice(0, 5))]
    assert done[0] < done[1]


def test_a_covered_picture_leaves_nothing_behind():
    full = [[1] * W for _ in range(H)]
    for by in ("letters", "grains"):
        frames = change("rain", full, picture("HELLO"), 40, by=by, old="covered", bounces="0")
        left = [lit(f) for f in frames]
        assert left[0] > W * H * 0.8 and left[-1] < lit(picture("HELLO")) + W * H / 8  # the last one is landing
