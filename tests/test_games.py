import random

import pytest
from badge_magic.drawing.games import pong, snake
from badge_magic.drawing.games.common import MIN_BLINK
from badge_magic.drawing.picture import H, W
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


# ---------------------------------------------------------------- both games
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


# ---------------------------------------------------------------- pong
def run_pong(seed, steps=400, paddle=3):
    game = pong._Pong(W, H, paddle, seed, None)
    for _ in range(steps):
        game.step()
        yield game


def test_pong_stays_on_the_field_and_never_misses_by_itself():
    for seed in SEEDS:
        for paddle in (2, 3, 5):
            for game in run_pong(seed, paddle=paddle):
                assert not game.missed and 0 < game.x < W - 1 and 0 <= game.y < H
                assert all(0 <= game.top[side] <= H - paddle for side in ("left", "right"))


def test_pong_that_plays_on_always_shows_the_ball():
    for seed in SEEDS:
        for f in frames(type="pong", seed=seed, ending="plays_on", net=False, paddle=3):
            assert sum(map(sum, f)) == 2 * 3 + 1  # two paddles and the ball


def ball_and_paddles(frame):
    lit = {(x, y) for y, row in enumerate(frame) for x, v in enumerate(row) if v}
    ball = [(x, y) for x, y in lit if 0 < x < W - 1]
    return ball[0], min(y for x, y in lit if x == 0), min(y for x, y in lit if x == W - 1)


@pytest.mark.parametrize("every", [1, 2, 3])
def test_pong_that_plays_on_loops_without_a_jump(every):
    for seed in SEEDS:
        fs = frames(type="pong", seed=seed, ending="plays_on", net=False, every=every, length=60)
        assert abs(len(fs) - 60) <= 2 * (W - 2) // every // 2 + 1  # rounded to whole rounds of the ball
        states = [ball_and_paddles(f) for f in fs]
        for (ball, left, right), (ball2, left2, right2) in zip(states, states[1:] + states[:1]):  # back to the start, too
            assert max(abs(ball[0] - ball2[0]), abs(ball[1] - ball2[1])) <= every
            assert abs(left - left2) <= every and abs(right - right2) <= every


def test_the_cycle_ends_where_it_began():
    for aims in [(0,), (2,), (0, 2), (1, 0, 2)]:
        game = pong._Pong(W, H, 3, 0, None, aims=aims)
        cycle = pong._pong_cycle(W, H, 3, aims, 1, 400)
        for _ in range(500):
            if game.cells(net=False) == cycle[0]:
                break
            game.step()
        for picture in cycle + cycle[:1]:
            assert game.cells(net=False) == picture
            game.step()


def test_pong_loops_differ_by_seed():
    games_played = {str(frames(type="pong", seed=seed, ending="plays_on")) for seed in SEEDS}
    assert len(games_played) > 1


@pytest.mark.parametrize("loser", ["left", "right"])
def test_the_chosen_paddle_misses_and_blinks(loser):
    for seed in SEEDS:
        fs = frames(type="pong", seed=seed, loser=loser, net=False, paddle=3, length=60, every=1)
        x, other = (0, W - 1) if loser == "left" else (W - 1, 0)
        assert blinks_at_the_end(fs)
        assert sorted(sum(column(f, x)) for f in fs[-2:]) == [0, 3]  # the loser blinks
        assert all(sum(column(f, other)) == 3 for f in fs[-6:])  # the winner stays
        assert all(sum(map(sum, f)) <= 6 for f in fs[-MIN_BLINK :])  # the ball is gone


def test_a_miss_comes_shortly_before_the_end():
    for seed in SEEDS:
        for every in (1, 2, 3):
            fs = frames(type="pong", seed=seed, every=every, length=80)
            assert not blinks_at_the_end(fs, 12), (seed, every)


# ---------------------------------------------------------------- snake
def test_the_snake_does_not_crash_by_itself():
    for seed in SEEDS:
        game = snake._Snake(W, H, 4, random.Random(seed))
        eaten = 0
        for _ in range(600):
            food = game.food
            game.step()
            assert not game.crashed
            assert len(set(game.body)) == len(game.body) and all(map(game.inside, game.body))
            eaten += game.food != food
        assert eaten >= 5


def test_the_snake_grows_when_it_eats():
    game = snake._Snake(W, H, 4, random.Random(1))
    while game.food is not None and len(game.body) == 4:
        game.step()
    assert len(game.body) == 5


def test_the_crash_distance_is_exact():
    for seed in range(3):
        game = snake._Snake(W, H, 4, random.Random(seed))
        for _ in range(120):
            for heading in snake._MOVES:
                if heading == (-game.heading[0], -game.heading[1]):
                    continue
                probe = snake._Snake(W, H, 4, random.Random(0))
                probe.body, probe.heading, probe.food = type(game.body)(game.body), game.heading, game.food
                steps = 0
                while not probe.crashed:
                    probe.step(heading)
                    steps += 1
                assert snake._straight(game, heading) == steps
            game.step()


def test_the_snake_crashes_shortly_before_the_end():
    for seed in SEEDS:
        for every in (1, 2):
            fs = frames(type="snake", seed=seed, every=every, length=80)
            assert len(fs) == 80 and blinks_at_the_end(fs) and not blinks_at_the_end(fs, 12)
            assert fs[-MIN_BLINK - 1] != fs[0]  # it moved


def test_a_snake_that_plays_on_does_not_blink():
    for seed in SEEDS:
        assert not blinks_at_the_end(frames(type="snake", seed=seed, ending="plays_on"))


def test_a_paddle_gets_out_of_the_way_instead_of_letting_the_ball_through(monkeypatch):
    played = []

    class Recorded(pong._Pong):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            played.append(self)

    monkeypatch.setattr(pong, "_Pong", Recorded)
    for seed in range(20):
        for every in (1, 2, 3):
            for length in (20, 30, 60):
                played.clear()
                pong.frames({"seed": seed}, length, every, 0, paddle=3, net=True)
                assert played[-1].fail and played[-1].missed and played[-1].clean, (seed, every, length)


def test_the_ball_stays_visible_on_the_net():
    for seed in SEEDS:
        for game in run_pong(seed, 200):
            cells = game.cells(net=True)
            assert (game.x, game.y) in cells
            net = [(x, y) for x, y in cells if x == W // 2 and (x, y) != (game.x, game.y)]
            assert all(abs(x - game.x) > 1 or abs(y - game.y) > 1 for x, y in net)


def test_the_snake_does_not_always_turn_the_same_way():
    """Food diagonally ahead: both ways there are equally short, and the seed picks one."""
    first_moves = set()
    for seed in range(30):
        game = snake._Snake(W, H, 4, random.Random(seed))
        x, y = game.body[0]
        game.food = (x + 5, y + 3)
        first_moves.add(game.choose())
    assert first_moves == {(1, 0), (0, 1)}


def test_games_are_remembered_between_compiles():
    from badge_magic.show.timeline import _remembered

    block = {"type": "snake", "seed": "remembered", "length": 40}
    first = frames(**block)
    hits = _remembered.cache_info().hits
    again = frames(**block | {"seed": "remembered"})
    assert again == first and _remembered.cache_info().hits == hits + 1
    assert frames(**block | {"seed": "other"}) != first


@pytest.mark.parametrize("margin", range(4))
@pytest.mark.parametrize("paddle", [4, 5])
def test_pong_can_be_lost_in_every_field(margin, paddle):
    for seed in range(12):
        block = {"type": "pong", "length": 40, "every": 2, "ending": "fails", "seed": seed, "paddle": paddle, "margin": margin}
        assert len(compile_show({"timeline": {"blocks": [block]}}).frames) == 40
