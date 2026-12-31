"""Matrix rain, starfield and fireworks (drawing/effects/particles.py)."""

import pytest
from badge_magic.drawing.picture import H, W
from badge_magic.show.timeline import compile_timeline


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | options]}})[0]


def lit(frame):
    return sum(map(sum, frame))


@pytest.mark.parametrize("kind", ["matrix", "starfield", "fireworks"])
def test_more_is_more(kind):
    def average(amount):
        return sum(sum(map(lit, frames(effect=kind, seed=seed, length=60, amount=amount))) for seed in range(4))

    assert average("few") < average("medium") < average("many")


def test_sideways_stars_do_not_repeat_on_a_row():
    for f in frames(effect="starfield", motion="left", tempo="slow", seed=1, length=40):
        for row in f:
            gaps = [x for x, v in enumerate(row) if v]
            assert len(gaps) < 4  # not a row of evenly spaced copies


@pytest.mark.parametrize("tempo", ["slow", "medium", "fast"])
@pytest.mark.parametrize("length", [20, 40, 120])
def test_fireworks_can_begin_on_a_dark_display(tempo, length):
    for seed in range(8):
        for amount in ("few", "many"):
            fs = frames(effect="fireworks", begin="dark", tempo=tempo, amount=amount, size="large", seed=seed, length=length)
            assert len(fs) == length and lit(fs[0]) == 0
            second = [(x, y) for y in range(H) for x in range(W) if fs[1][y][x]]
            assert second and all(y == H - 1 for _, y in second)  # a rocket on the ground
            if length >= 60 / {"slow": 0.5, "medium": 1, "fast": 2}[tempo]:
                assert lit(fs[-1]) == 0  # all burnt out


def test_fireworks_are_in_full_swing_by_default():
    assert frames(effect="fireworks", seed=1) == frames(effect="fireworks", begin="running", seed=1)
    assert any(lit(frames(effect="fireworks", seed=seed)[0]) for seed in range(4))


def test_mixed_bursts_lie_between_the_sizes_they_mix():
    def average(size):
        return sum(sum(map(lit, frames(effect="fireworks", seed=seed, length=60, size=size))) for seed in range(24))

    assert average("small") < average("small_medium") < average("medium") < average("medium_large") < average("large")
    assert average("small") < average("mixed") < average("large")
