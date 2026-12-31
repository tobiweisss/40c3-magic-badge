"""What Pong and Snake share: how long a game lasts, its seed and playing field, and how it ends (drawing/games/)."""

import pytest
from badge_magic.drawing.games import pong, snake
from badge_magic.drawing.games.common import MIN_BLINK
from badge_magic.drawing.picture import W
from badge_magic.show.compile import compile_show
from badge_magic.show.timeline import compile_timeline


SEEDS = range(6)


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [options]}})[0]


def column(frame, x):
    return [row[x] for row in frame]


def blinks_at_the_end(fs, count=MIN_BLINK):
    """The last frames alternate between two pictures."""
    end = fs[-count:]
    return all(a != b for a, b in zip(end, end[1:])) and all(a == b for a, b in zip(end, end[2:]))


@pytest.mark.parametrize("kind, ending", [("pong", "fails"), ("snake", "fails"), ("snake", "plays_on")])
@pytest.mark.parametrize("every", [1, 2, 3])
def test_a_game_lasts_as_long_as_asked(kind, ending, every):
    for seed in SEEDS:
        assert len(frames(type=kind, seed=seed, ending=ending, every=every, length=60)) == 60


@pytest.mark.parametrize("kind", ["pong", "snake"])
def test_the_same_seed_plays_the_same_game(kind):
    assert frames(type=kind, seed="a") == frames(type=kind, seed="a")
    assert frames(type=kind, seed="a") != frames(type=kind, seed="b")


@pytest.mark.parametrize("kind", ["pong", "snake"])
def test_a_clip_too_short_for_a_mistake_gets_longer(kind):
    fs = frames(type=kind, seed=1, length=20, every=1)
    assert len(fs) >= 20 and blinks_at_the_end(fs)


@pytest.mark.parametrize("kind", ["pong", "snake"])
def test_with_a_margin_the_game_stays_inside(kind):
    for seed in SEEDS:
        game = pong.frames if kind == "pong" else snake.frames
        extra = {"paddle": 3, "net": True} if kind == "pong" else {"start_length": 4}
        for f in game({"seed": seed}, 60, 2, 1, **extra):
            ring = f[0] + f[-1] + column(f, 0) + column(f, W - 1)
            assert not any(ring)


@pytest.mark.parametrize("kind", ["pong", "snake"])
def test_unknown_endings_are_refused(kind):
    with pytest.raises(ValueError, match="ending"):
        frames(type=kind, ending="explodes")


def test_games_fit_into_a_show():
    show = {"timeline": {"blocks": [{"type": "pong", "seed": 1}, {"type": "snake", "seed": 1}]}}
    result = compile_show(show)
    assert not result.problems and len(result.frames) == 120


def test_games_are_remembered_between_compiles():
    from badge_magic.show.timeline import _remembered

    block = {"type": "snake", "seed": "remembered", "length": 40}
    first = frames(**block)
    hits = _remembered.cache_info().hits
    again = frames(**block | {"seed": "remembered"})
    assert again == first and _remembered.cache_info().hits == hits + 1
    assert frames(**block | {"seed": "other"}) != first
