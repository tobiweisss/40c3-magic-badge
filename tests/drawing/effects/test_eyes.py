"""Eyes that look around and blink (drawing/effects/eyes.py)."""

import pytest
from badge_magic.drawing.effects import eyes
from badge_magic.show.timeline import compile_timeline


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | options]}})[0]


def lit(frame):
    return sum(map(sum, frame))


@pytest.mark.parametrize("kind", eyes.EYES)
def test_eyes_look_around_and_blink(kind):
    fs = frames(effect="eyes", eyes=kind, length=60, seed=3)
    assert len({str(f) for f in fs}) >= 4
    assert min(map(lit, fs)) < 0.6 * lit(fs[0])  # shut
    ahead = frames(effect="eyes", eyes=kind, length=60, seed=3, gaze="ahead", blinks="rarely")
    assert len({str(f) for f in ahead}) <= 6  # open, half open, shut, and a beating heart


def test_eyes_blink_more_often_if_asked():
    def blinks(setting):
        fs = frames(effect="eyes", gaze="ahead", blinks=setting, length=120, seed=1)
        return sum(f != fs[0] for f in fs)

    assert blinks("rarely") < blinks("sometimes") < blinks("often")


@pytest.mark.parametrize("kind", eyes.EYES)
def test_all_eyes_follow_the_chosen_look(kind):
    runs = [frames(effect="eyes", eyes=kind, gaze=gaze, length=60, seed=3) for gaze in eyes.GAZES]
    assert runs[0] != runs[1] != runs[2] != runs[0]
