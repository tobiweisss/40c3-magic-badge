"""The resolver: which pictures blocks take from their neighbours, and binding problems (timeline.py)."""

import pytest
from badge_magic import settings
from badge_magic import timeline as tl
from show_helpers import (
    BLANK, block, fall, frames_of, pause, plan, rise, text, whole,
)  # fmt: skip


def test_a_pause_shows_the_previous_end_or_the_next_start():
    abc, xyz = plan(text("ABC")).frames[0], plan(text("XYZ")).frames[0]
    assert frames_of(plan(text("ABC"), pause(), text("XYZ")), 1) == [abc] * 2
    assert frames_of(plan(text("ABC"), pause("next"), text("XYZ")), 1) == [xyz] * 2
    assert frames_of(plan(text("ABC"), pause("next"), pause("next"), text("XYZ")), 1) == [xyz] * 2  # through another pause
    assert frames_of(plan(text("ABC"), text("XYZ"), pause("next")), 2) == [abc] * 2  # the show starts again
    with pytest.raises(ValueError, match="unknown show"):
        plan(text(), {"type": "hold", "show": "sparkles"})


@pytest.mark.parametrize("follower", [pause(), fall("snow"), block("wipe"), block("life", start="previous")])
def test_bindings_in_a_circle_are_reported(follower):
    result = plan(text("ABC"), pause("next"), follower)
    assert result.spans[1].issue == "next" and result.spans[2].issue == "previous"
    assert len(result.problems) == 2 and all("circle" in p for p in result.problems)
    alone = plan(pause())
    assert alone.spans[0].issue == "previous" and alone.frames == [BLANK] * 2


def test_two_transitions_need_an_own_picture_between_them():
    assert plan(text("A"), block("morph"), block("wipe"), text("B")).spans[2].issue
    fine = plan(text("A"), fall(), block("morph"), rise(), text("B"))
    assert not fine.problems and [list(s.needs) for s in fine.spans] == [[], ["previous"], ["previous", "next"], ["next"], []]


def test_juggling_between_texts_and_in_place():
    result = plan(text("ABC", hold=1), block("juggle", frames=20), text("XYZ", hold=1))
    assert len(frames_of(result, 1)) == 20 and len({str(f) for f in result.frames}) > 18
    assert len(plan(text("ABC"), block("juggle")).frames) > 3  # from the text back into it


def test_the_last_picture_of_a_block_has_no_looks():
    result = plan(text(), looks=whole("border", style="solid") | whole("invert", style="solid"))
    assert result.spans[0].last == plan(text()).frames[0]


@pytest.mark.parametrize("former", settings.FORMER_TYPES)
def test_older_shows_still_play(former):
    now = settings.FORMER_TYPES[former]
    old = plan(text("ABC"), block(former, seed=5, wind="left"), text("XYZ"))
    assert old == plan(text("ABC"), now | {"seed": 5, "wind": "left"}, text("XYZ")) and not old.problems
    assert old.spans[1].needs == ("next" if former.startswith("rise") else "previous",)


def test_computing_a_show_again_gives_the_same_frames():
    """Transitions are remembered, so nothing may modify them."""
    blocks = [text("ABC"), fall(), block("juggle", frames=9), rise("snow", frames=9, take_looks=True), text("XYZ")]
    looks = whole("border", style="ants") | whole("invert", style="wipe")
    first = plan(*blocks, looks=looks)
    assert first == plan(*blocks, looks=looks)
    tl._remembered.cache_clear()
    assert first == plan(*blocks, looks=looks)
