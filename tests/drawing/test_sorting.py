"""Sorting: every algorithm sorts, and the block shows it from the first order to the last (drawing/sorting.py)."""

import random

import pytest
from badge_magic.drawing import sorting
from badge_magic.drawing.picture import H, W

CHOSEN = {key: default for key, (default, _) in sorting.OPTIONS.items()} | {"length": 60, "seed": "1"}


def heights(frame):
    return [sum(row[x] for row in frame) for x in range(W)]


@pytest.mark.parametrize("algorithm", sorting.ALGORITHMS)
def test_every_algorithm_sorts(algorithm):
    for n in (2, 9, 44):
        for order in sorting.ORDERS:
            first = sorting.start(n, order, random.Random(n))
            states = sorting.sort(first, algorithm)
            assert states[0][0] == first and states[-1][0] == list(range(n))
            # Merging copies numbers, so one may be there twice for a moment; all others only swap or shift.
            assert all(0 <= i < n for _, marks in states for i in marks)


def test_the_orders_at_the_start():
    assert sorting.start(5, "reversed", random.Random(1)) == [4, 3, 2, 1, 0]
    nearly, mixed = (sorting.start(44, order, random.Random(1)) for order in ("nearly", "random"))
    off = [sum(abs(i - number) for i, number in enumerate(a)) for a in (nearly, mixed)]
    assert sorted(nearly) == sorted(mixed) == list(range(44)) and 0 < off[0] < off[1] / 3


def test_it_ends_sorted_or_goes_back_to_the_start():
    stays = sorting.frames(CHOSEN | {"ending": "stays"}, 0)
    assert heights(stays[-1]) == sorted(heights(stays[-1])) and max(heights(stays[-1])) == H
    back = [heights(f) for f in sorting.frames(CHOSEN, 0)]
    jump = max(abs(a - b) for a, b in zip(back[-1], back[0]))  # from the last frame to the first, when it loops
    assert jump <= 2 and back[0] != sorted(back[0])


@pytest.mark.parametrize("wide", [1, 2, 3, 4])
def test_the_bars_are_as_wide_as_asked(wide):
    last = heights(sorting.frames(CHOSEN | {"bar_width": wide, "ending": "stays"}, 0)[-1])
    left = next(x for x, height in enumerate(last) if height)
    assert len(set(last[left : left + wide])) == 1
    if wide > 1:
        assert last[left + wide] == 0  # a gap between two bars
