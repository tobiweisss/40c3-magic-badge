"""What every transition does: it leads to the next start, and every setting has an effect (drawing/transitions/)."""

import itertools

import pytest
from badge_magic.drawing.transitions import MATERIALS
from badge_magic.show import settings
from badge_magic.drawing.picture import H, W
from show_helpers import (
    BLANK, block, change, differences, frames_of, picture, plan, rise, text,
)  # fmt: skip


@pytest.mark.parametrize("kind", ["wipe", "dissolve", "juggle", "morph", "sand_slow", "snow"])
def test_transitions_lead_to_the_next_start(kind):
    change = rise(kind, frames=30) if kind in MATERIALS else block(kind, frames=30)
    result = plan(text("ABC"), change, text("XYZ", outline="solid"))
    assert differences(frames_of(result, 1)[-1], frames_of(result, 2)[0]) <= 12


OPTIONS = [(kind, key, value) for kind, options in settings.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


@pytest.mark.parametrize("kind, key, value", OPTIONS)
def test_every_setting_of_a_transition_has_an_effect(kind, key, value):
    a, b = picture("HELLO"), picture("BADGE")
    others = {"material": "snow"} if key in ("start", "stays") and kind == "grains" else {}  # it has all settings
    others |= {"edge": "pacman", "direction": "up"} if key in ("lanes", "clearance") else {}
    default = settings.TRANSITION_OPTIONS[kind][key][0]
    frames = change(kind, a, b, **others | {key: value})
    assert (frames == change(kind, a, b, **others)) == (value == default or (default, value) == ("auto", "top"))
    for n in (1, 2, 60):
        for before, after in itertools.product((a, b, BLANK), repeat=2):
            got = change(kind, before, after, n, **others | {key: value})
            assert 1 <= len(got) <= n and all(len(f) == H and {len(row) for row in f} == {W} for f in got)
            assert len(got) == n or kind == "grains" or BLANK in (before, after)


@pytest.mark.parametrize("kind", settings.TRANSITION_OPTIONS)
def test_unknown_settings_of_transitions_are_refused(kind):
    for key in settings.TRANSITION_OPTIONS[kind]:
        with pytest.raises(ValueError, match=key):
            change(kind, BLANK, BLANK, **{key: "magic"})
