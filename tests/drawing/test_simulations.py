"""What the simulations that are built from their options share: Breakout, Tetris, the dinosaur, sorting and the maze
(settings.SIMULATION_OPTIONS). Each has tests of its own, too."""

import pytest
from badge_magic.drawing.picture import W
from badge_magic.show.settings import SIMULATION_OPTIONS
from badge_magic.show.timeline import compile_timeline

ENDINGS = [(kind, {"ending": ending} if ending else {})
           for kind, options in SIMULATION_OPTIONS.items() for ending in options.get("ending", (None, (None,)))[1]]  # fmt: skip


def frames(kind, **settings):
    """The frames of a block of this kind after a text."""
    block = {"type": kind, "seed": "1"} | settings
    return compile_timeline({"timeline": {"blocks": [{"type": "text", "text": "HELLO", "hold": 1}, block]}})[0][1:]


@pytest.mark.parametrize("kind, ending", ENDINGS)
@pytest.mark.parametrize("length", [20, 47, 123])
def test_it_lasts_exactly_as_long_as_asked(kind, ending, length):
    for seed in ("1", "two"):
        for margin in (0, 3):
            assert len(frames(kind, length=length, seed=seed, margin=margin, **ending)) == length


@pytest.mark.parametrize("kind, ending", ENDINGS)
def test_it_stays_inside_the_playing_field(kind, ending):
    for f in frames(kind, margin=2, **ending):
        assert not any(map(any, (f[0], f[1], f[-1], f[-2])))
        assert not any(row[x] for row in f for x in (0, 1, W - 2, W - 1))


@pytest.mark.parametrize("kind, ending", ENDINGS)
def test_every_seed_plays_another_one(kind, ending):
    runs = {str(frames(kind, seed=seed, **ending)) for seed in range(8)}
    assert len(runs) >= 7
    assert frames(kind, seed="a", **ending) == frames(kind, seed="a", **ending)


@pytest.mark.parametrize("kind, ending", ENDINGS)
def test_something_moves_all_the_time(kind, ending):
    """Nothing stands still for long, so the block does not look as if the badge was stuck."""
    fs = frames(kind, length=60, **ending)
    still = longest = 0
    for a, b in zip(fs, fs[1:]):
        still = still + 1 if a == b else 0
        longest = max(longest, still)
    assert longest <= 7
