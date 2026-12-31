"""Glitching texts and the glitch transition (glitches.py)."""
import itertools

import pytest
from badge_magic.drawing.glitches import GLITCHES
from show_helpers import (
    change, picture, plan, text,
)  # fmt: skip


@pytest.mark.parametrize("strength", GLITCHES)
def test_glitches_are_short_and_leave_the_ends_clear(strength):
    still = plan(text()).frames[0]
    for seed in range(20):
        frames = plan(text(motion="glitch", hold=60, glitch_strength=strength, seed=seed)).frames
        disturbed = [f != still for f in frames]
        assert len(frames) == 60 and not disturbed[0] and not disturbed[-1] and 6 <= sum(disturbed) <= 24
    assert plan(text(motion="glitch", hold=1)).frames == [still]


def test_strong_glitches_disturb_more_than_light_ones():
    still = plan(text()).frames[0]

    def changed(strength):
        frames = plan(text(motion="glitch", hold=200, glitch_strength=strength)).frames
        return sum(a != b for f in frames for r, s in zip(f, still) for a, b in zip(r, s))

    assert changed("light") < changed("medium") < changed("strong")


def test_texts_change_during_a_glitch():
    first, second = (plan(text(content)).frames[0] for content in ("ABC", "WXYZ"))
    frames = plan(text("ABC", motion="glitch", second="alternate", text2="WXYZ", swap=20, hold=40, glitch_every=100)).frames
    assert frames[0] == first and frames[-1] == second and frames[19] != first and frames[20] != second


def test_a_glitch_leads_from_one_picture_to_the_other():
    a, b = picture("HELLO"), picture("BADGE")

    def differing(frame, other):
        return sum(x != y for row, o in zip(frame, other) for x, y in zip(row, o))

    for way, seed in itertools.product(("torn", "flicker", "once"), range(10)):
        frames = change("glitch", a, b, 40, change=way, seed=seed, strength="light")
        assert all(differing(f, a) < differing(f, b) for f in frames[:3])
        assert all(differing(f, b) < differing(f, a) for f in frames[-3:])
        assert frames == change("glitch", a, b, 40, change=way, seed=seed, strength="light")
        assert frames != change("glitch", a, b, 40, change=way, seed=seed + 1, strength="light")
        nearer = [differing(f, b) < differing(f, a) for f in frames]
        assert way != "once" or nearer == [False] * 20 + [True] * 20
        assert way != "flicker" or sum(x != y for x, y in zip(nearer, nearer[1:])) > 1
