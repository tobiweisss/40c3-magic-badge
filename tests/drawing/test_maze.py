"""The maze: it has one way from every place to every other, and the way through is found (drawing/maze.py)."""

import itertools
import random

import pytest
from badge_magic.drawing import maze
from badge_magic.drawing.picture import H, W, field_size, to_pixels

CHOSEN = {key: default for key, (default, _) in maze.OPTIONS.items()} | {"length": 60, "seed": "1"}
WAYS = (1, 2, 3)
LIT = maze.OPTIONS["lit"][1]


def neighbours(cell):
    return {(cell[0] + dx, cell[1] + dy) for dx, dy in maze._SIDES}


@pytest.mark.parametrize("how", maze.BUILDS)
@pytest.mark.parametrize("cols, rows", [(21, 5), (14, 3), (10, 2), (18, 2)])
def test_every_place_of_a_maze_can_be_reached_in_one_way(how, cols, rows):
    for seed in range(8):
        states, walls = maze.build(cols, rows, how, random.Random(seed))
        assert states[-1].walls == walls and not states[-1].dug & walls
        free = {(x, y) for x in range(2 * cols + 1) for y in range(2 * rows + 1)} - walls
        reached, todo = {(1, 1)}, [(1, 1)]
        while todo:
            new = neighbours(todo.pop()) & free - reached
            reached |= new
            todo += new
        assert reached == free
        assert sum((x + dx, y + dy) in free for x, y in free for dx, dy in ((1, 0), (0, 1))) == len(free) - 1  # no circles


@pytest.mark.parametrize("ways", WAYS)
@pytest.mark.parametrize("solver", maze.SOLVERS)
@pytest.mark.parametrize("lit", LIT)
def test_only_the_way_through_is_left_in_the_end(solver, ways, lit):
    for seed in range(5):
        last = to_pixels(maze.frames(CHOSEN | {"solver": solver, "seed": seed, "way_width": ways, "lit": lit}, 0)[-1])
        assert {x for x, _ in last} == set(range(W))  # from the left edge to the right one
        reached, todo = set(), [min(last)]
        while todo:
            cell = todo.pop()
            reached.add(cell)
            todo += neighbours(cell) & last - reached
        assert reached == last  # in one piece


@pytest.mark.parametrize("enter, leave", list(itertools.product(maze.PLACES, repeat=2)))
def test_start_and_exit_are_where_they_should_be(enter, leave):
    cols, rows = 14, 3
    for seed in range(4):
        ends = maze.doors(cols, rows, enter, leave, random.Random(seed))
        assert ends[0][-1] != ends[1][-1]  # different rooms, even if the places are the same
        for place, end in zip((enter, leave), ends):
            x, y = end[0]
            if place == leave == enter and end is ends[1] and place not in ("left", "right", "top", "bottom"):
                continue  # as far away as possible
            assert (x == 0) == ("left" in place) and (x == 2 * cols) == ("right" in place)
            assert ("top" not in place or y <= 1) and ("bottom" not in place or y >= 2 * rows - 1)
            assert len(end) == (1 if place == "middle" else 2)


@pytest.mark.parametrize("enter, edge", [("left", 0), ("top_left", 0), ("right", W - 1), ("bottom_right", W - 1)])
def test_the_way_begins_at_the_edge_of_the_display(enter, edge):
    last = to_pixels(maze.frames(CHOSEN | {"enter": enter, "leave": "middle"}, 0)[-1])
    assert any(x == edge for x, _ in last) and not any(x == W - 1 - edge for x, _ in last)


def test_the_ways_are_as_wide_as_asked_if_there_is_room():
    assert [maze._Plan(W, H, ways, "walls").rows for ways in WAYS] == [5, 3, 2]
    assert [maze._Plan(W, H, ways, "ways").rows for ways in WAYS] == [6, 4, 3]  # without a wall around them
    assert all(maze._Plan(*field_size(3), 3, lit).rows == 2 for lit in LIT)  # narrower ways, so that it still is a maze


@pytest.mark.parametrize("lit", LIT)
def test_the_digger_digs_out_of_the_dark(lit):
    shown = [len(to_pixels(f)) for f in maze.frames(CHOSEN | {"lit": lit}, 0)]
    assert shown[0] < 120 < max(shown[:25])


@pytest.mark.parametrize("ways", WAYS)
@pytest.mark.parametrize("solver", maze.SOLVERS)
def test_the_walls_stay_while_somebody_looks_for_the_way(ways, solver):
    """Nothing goes dark but what somebody has lit: a wall that is there stays until the maze crumbles."""
    settings = CHOSEN | {"way_width": ways, "solver": solver, "build": "finished"}
    fs = [to_pixels(f) for f in maze.frames(settings | {"lit": "walls"}, 0)]
    assert len(fs[0]) > 100 and all(fs[0] <= f for f in fs[:48]) and len(fs[47]) > len(fs[0])
    fs = [to_pixels(f) for f in maze.frames(settings | {"lit": "ways"}, 0)]  # a dark wall stays dark, but for the two doors
    assert len(set().union(*fs[:48]) - fs[0]) <= 6 and len(fs[47]) < len(fs[0])


@pytest.mark.parametrize("ways", WAYS)
@pytest.mark.parametrize("lit", LIT)
def test_the_trail_has_no_gaps(ways, lit):
    plan = maze._Plan(W, H, ways, lit)
    rng = random.Random(3)
    ends = maze.doors(plan.cols, plan.rows, "left", "right", rng)
    walls = maze.build(plan.cols, plan.rows, "digger", rng)[1] - {ends[0][0], ends[1][0]}
    for trail in maze._search(walls, ends[0][0], ends[1][0], plan.size, rng):
        line = plan.line(trail, ends)
        reached, todo = set(), [min(line)] if line else []  # at first it may still be off the display
        while todo:
            cell = todo.pop()
            reached.add(cell)
            todo += neighbours(cell) & line - reached
        assert reached == line <= plan.pixels(trail) | {(x, y) for x, y in line if x in (0, W - 2, W - 1)}


@pytest.mark.parametrize("ways", WAYS)
def test_what_the_digger_has_left_stays(ways):
    plan = maze._Plan(W, H, ways, "walls")
    states, _ = maze.build(plan.cols, plan.rows, "digger", random.Random(1))
    for a, b in itertools.pairwise(states):
        assert a.dug <= b.dug and len(a.walls - b.walls) <= 1  # only the wall it has broken through on its way to the next room


def test_the_trail_is_as_wide_as_the_way_if_that_is_two_pixels():
    thick = []
    for ways in WAYS:
        plan = maze._Plan(W, H, ways, "walls")
        thick.append(len({y for x, y in plan.line([(1, 1), (2, 1), (3, 1)], [])}))
    assert thick == [1, 2, 1]


@pytest.mark.parametrize("lit", LIT)
@pytest.mark.parametrize("build", maze.BUILDS)
def test_the_finished_maze_is_shown_for_a_while(build, lit):
    def longest(pause):
        fs = maze.frames(CHOSEN | {"pause": pause, "build": build, "lit": lit}, 0)
        assert len(fs) == 60
        return max(len(list(same)) for _, same in itertools.groupby(fs[:-6]))  # not at the end, when only the way is left

    assert longest(0) < 6 and 15 <= longest(15) <= 19
    assert longest(100) <= 28  # there is time left for the rest


@pytest.mark.parametrize("lit", LIT)
def test_nothing_blinks_while_the_maze_is_shown(lit):
    for leave in ("right", "middle"):
        fs = maze.frames(CHOSEN | {"leave": leave, "lit": lit, "build": "finished", "pause": 20}, 0)
        assert all(f == fs[2] for f in fs[2:22])
