"""Snake: it eats, grows and does not crash by itself, until it should (drawing/games/snake.py)."""

import random
from collections import deque

from badge_magic.drawing.games import snake
from badge_magic.drawing.games.common import MIN_BLINK
from badge_magic.drawing.picture import H, W
from badge_magic.show.timeline import compile_timeline


SEEDS = range(6)


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [options]}})[0]


def blinks_at_the_end(fs, count=MIN_BLINK):
    """The last frames alternate between two pictures."""
    end = fs[-count:]
    return all(a != b for a, b in zip(end, end[1:])) and all(a == b for a, b in zip(end, end[2:]))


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


def test_the_snake_does_not_always_turn_the_same_way():
    """Food diagonally ahead: both ways there are equally short, and the seed picks one."""
    first_moves = set()
    for seed in range(30):
        game = snake._Snake(W, H, 4, random.Random(seed))
        x, y = game.body[0]
        game.food = (x + 5, y + 3)
        first_moves.add(game.choose())
    assert first_moves == {(1, 0), (0, 1)}


def test_a_trapped_snake_takes_the_move_with_the_most_room():
    # ....H.   It can reach neither food (there is none) nor its tail T, which is shut in by its body #.
    # ....##   To the right is room for one move, to the left for many: it turns left, the way with the most room.
    # ....##
    # ....#T
    game = snake._Snake(6, 4, 2, random.Random(0))
    game.body, game.heading, game.food = deque([(4, 0), (4, 1), (5, 1), (5, 2), (4, 2), (4, 3), (5, 3)]), (0, -1), None
    assert game.choose() == (-1, 0)
