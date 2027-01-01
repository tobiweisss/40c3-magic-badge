"""Breakout: the ball breaks the picture before, a text or a wall, just in time (drawing/games/breakout.py)."""

import pytest
from badge_magic.drawing.games import breakout
from badge_magic.drawing.picture import H, W, blank, to_grid, to_pixels
from badge_magic.show.timeline import compile_timeline
from .helpers import SEEDS, blinks_at_the_end

CHOSEN = {key: default for key, (default, _) in breakout.OPTIONS.items()} | {"length": 60, "seed": "1", "text": "HELLO"}
SIDES = breakout.OPTIONS["side"][1]


def picture(text="HELLO", font="small"):
    return compile_timeline({"timeline": {"blocks": [{"type": "text", "text": text, "font": font}]}})[0][0]


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("bricks", breakout.BRICKS)
def test_everything_is_broken_just_in_time(side, bricks):
    for seed in SEEDS:
        fs = breakout.frames(CHOSEN | {"side": side, "bricks": bricks, "seed": seed}, 0, picture())
        lit = [len(to_pixels(f)) for f in fs]
        assert lit[-1] == 0 and lit[0] > 40
        assert lit[-breakout.LEAVING - 2] > 3  # shortly before, there was still something to break


@pytest.mark.parametrize("side", SIDES)
def test_it_starts_with_the_picture_before(side):
    before = to_pixels(picture())
    first = to_pixels(breakout.frames(CHOSEN | {"side": side}, 0, picture())[0])
    assert before <= first and len(first - before) <= 8  # and the ball and the paddle


def test_bricks_never_come_back():
    """What is dark for a while stays dark, but for the ball and the paddle."""
    for seed in SEEDS:
        fs = [to_pixels(f) for f in breakout.frames(CHOSEN | {"seed": seed, "bricks": "text"}, 0, None)]
        assert all(len(b - a) <= 8 for a, b in zip(fs, fs[1:]))


def test_without_a_picture_or_text_it_gets_a_wall():
    wall = breakout.frames(CHOSEN | {"bricks": "wall"}, 0, None)
    assert breakout.frames(CHOSEN, 0, blank()) == breakout.frames(CHOSEN, 0, None) == wall
    assert breakout.frames(CHOSEN | {"bricks": "text", "text": " "}, 0, None) == wall


def test_the_paddle_misses_the_ball_when_it_fails():
    for side in SIDES:
        for seed in SEEDS:
            fs = breakout.frames(CHOSEN | {"side": side, "seed": seed, "ending": "fails"}, 0, picture())
            assert blinks_at_the_end(fs) and to_pixels(fs[-1])  # some bricks are left


def test_it_copes_with_any_picture():
    full, dot = [[1] * W for _ in range(H)], to_grid({(43, 10)})
    for before in (full, dot, picture("HELLO W", "large")):
        for side in SIDES:
            fs = breakout.frames(CHOSEN | {"side": side, "length": 20}, 0, before)
            assert len(fs) == 20 and not to_pixels(fs[-1])


@pytest.mark.parametrize("ending", breakout.ENDINGS)
def test_the_ball_never_waits_for_long(ending):
    """Even if there is so little to break that the game could be over at once."""
    for before in (picture("I"), picture("HELLO", "normal")):
        for side in ("bottom", "left"):
            for length in (40, 120):
                fs = breakout.frames(CHOSEN | {"side": side, "length": length, "ending": ending}, 0, before)
                assert all(any(f != fs[k] for f in fs[k : k + 7]) for k in range(length - 7))


def games(monkeypatch, **settings):
    """The games that are shown, as they were played."""
    played, real = [], breakout._fitting

    def watched(*args):
        played.append(real(*args))
        return played[-1]

    monkeypatch.setattr(breakout, "_fitting", watched)
    for seed in SEEDS:
        for side in ("bottom", "left"):
            breakout.frames(CHOSEN | {"seed": seed, "side": side} | settings, 0, picture("Hello", "normal"))
    return [game for game, _ in played]


def test_the_paddle_is_where_the_ball_comes_down_and_has_time_to_get_there(monkeypatch):
    for game in games(monkeypatch):
        assert all(abs(hit.ball - hit.paddle) <= game.size / 2 for hit in game.hits)
        assert all(abs(b.paddle - a.paddle) <= breakout.PADDLE * (b.step - a.step) + 0.5 for a, b in zip(game.hits, game.hits[1:]))


def test_the_ball_is_neither_too_fast_nor_too_slow(monkeypatch):
    for length in (60, 100):
        for game in games(monkeypatch, length=length):
            assert breakout.SLOWEST * 0.9 <= len(game.paths) / (length - breakout.LEAVING) <= breakout.FASTEST


def test_the_place_on_the_paddle_decides_where_the_ball_flies(monkeypatch):
    for game in games(monkeypatch):
        for hit in game.hits[:-1]:
            ball = game.paths[hit.step]  # one step later
            if 1 < ball.x < game.w - 1 and abs(hit.ball - hit.paddle) > 0.2:
                assert (ball.dx > 0) == (hit.ball > hit.paddle)


def test_there_is_a_frame_of_every_hit_of_the_paddle():
    assert breakout._in_frames([0, 11, 24], [], 40, 11) == [0, 4, 7, 11, 15, 20, 24, 28, 32, 36, 40]


def test_there_is_a_frame_of_a_brick_that_is_hit_unless_the_ball_would_jump():
    assert breakout._in_frames([0], [13], 40, 11) == [0, 4, 9, 13, 17, 21, 25, 28, 32, 36, 40]
    assert breakout._in_frames([0, 12], [14], 40, 11) == breakout._in_frames([0, 12], [], 40, 11)


def test_larger_hits_break_more_at_once():
    def most(hits):
        game = breakout.frames(CHOSEN | {"hits": hits, "length": 120}, 0, picture())
        lit = [len(to_pixels(f)) for f in game[:-breakout.LEAVING]]
        return sum(a - b > 2 for a, b in zip(lit, lit[1:])) and max(a - b for a, b in zip(lit, lit[1:]))

    assert most("small") < most("large")


def by_hand(monkeypatch, **settings):
    """What the paddle has to do, and how it is moved."""
    seen, real = [], breakout._played_by_hand

    def watched(hits, path, size, w, rng):
        seen.append((hits, real(hits, path, size, w, rng), size, w))
        return seen[-1][1]

    monkeypatch.setattr(breakout, "_played_by_hand", watched)
    games(monkeypatch, **settings)
    return seen


@pytest.mark.parametrize("ending", breakout.ENDINGS)
def test_the_paddle_is_in_time_for_every_hit_without_jumping(monkeypatch, ending):
    for hits, way, size, w in by_hand(monkeypatch, ending=ending):
        assert all(abs(way[hit.step] - hit.paddle) < 0.01 for hit in hits)
        assert all(abs(b - a) <= 1.5 for a, b in zip(way, way[1:])) and all(size / 2 <= at <= w - size / 2 for at in way)


def test_the_paddle_is_moved_like_by_a_nervous_player(monkeypatch):
    """It turns back on its way, and never rests for long, not even after it has hit the ball for the last time."""
    for hits, way, _, _ in by_hand(monkeypatch):
        frames = [round(at) for at in way[::3]]
        turns = sum((b - a) * (c - b) < 0 for a, b, c in zip(way[::3], way[3::3], way[6::3]))
        assert turns > len(hits)
        assert all(len(set(frames[k : k + 8])) > 1 for k in range(len(frames) - 7))
        assert len({round(at) for at in way[hits[-1].step :]}) > 1
