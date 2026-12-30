import random

import pytest
from badge_magic.drawing import patterns
from badge_magic.drawing.picture import H, W
from badge_magic.show.timeline import compile_timeline


def life(**options):
    block = {"type": "life", "start": "own", "generations": 30} | options
    return compile_timeline({"timeline": {"blocks": [block]}})[0]


def rows(*pattern):
    """The pattern somewhere in the middle of an empty picture."""
    lines = ["0" * 20 + row.replace(".", "0").replace("#", "1") for row in pattern]
    return [line.ljust(W, "0") for line in ["", "", "", *lines] + [""] * (H - 3 - len(lines))]


R_PENTOMINO = rows(".##", "##.", ".#.")


@pytest.mark.parametrize("name", patterns.SCENES)
def test_scenes_never_collide_and_repeat(name):
    start = grid = patterns.scene(name)
    period = patterns.SCENES[name][1]
    alive = sum(map(sum, start))
    for generation in range(1, period + 1):
        grid = patterns.life_step(grid)
        assert sum(map(sum, grid)) == alive and (grid == start) == (generation == period)
    assert len(life(start=name, generations=200)) == period


def test_generations_per_frame():
    assert life(grid=R_PENTOMINO, every=3, generations=10) == life(grid=R_PENTOMINO, generations=30)[::3]


def test_backwards_ends_at_the_start():
    there, both = life(grid=R_PENTOMINO), life(grid=R_PENTOMINO, backwards=True)
    assert both[:30] == there and both[29:] == there[::-1]


def test_start_from_the_previous_picture_does_not_repeat_it():
    drawing = {"type": "drawing", "frames": [R_PENTOMINO]}
    block = {"type": "life", "start": "previous", "generations": 10}
    frames, _ = compile_timeline({"timeline": {"blocks": [drawing, block]}})
    assert frames == life(grid=R_PENTOMINO, generations=11)


def test_open_edges_and_repetition():
    glider = rows(".#.", "..#", "###")
    assert not any(map(any, life(grid=glider, wrap=False, generations=60, stop_on_repeat=False)[-1]))
    assert any(map(any, life(grid=glider, generations=60)[-1]))
    assert len(life(grid=rows("###"))) == 2 and len(life(grid=rows("###"), stop_on_repeat=False)) == 30


def test_the_fast_step_is_the_same_on_a_torus():
    for seed in range(100):
        rng = random.Random(seed)
        density = rng.random()
        grid = [[int(rng.random() < density) for _ in range(W)] for _ in range(H)]
        assert patterns.bits_step(patterns.to_bits(grid), W) == patterns.to_bits(patterns.life_step(grid))
