import itertools

import pytest
from badge_magic import generators as gen
from badge_magic.protocol import H, W
from badge_magic.timeline import _remembered_block, compile_timeline


def frames(**clip):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | clip]}})[0]


def lit(frame):
    return sum(map(sum, frame))


def changed(a, b):
    return sum(x != y for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def every_setting(kind):
    options = gen.GENERATOR_OPTIONS[kind]
    for values in itertools.product(*(choices for _, choices in options.values())):
        yield dict(zip(options, values))


@pytest.mark.parametrize("kind", gen.GENERATORS)
def test_every_setting_makes_a_clip_as_long_as_asked(kind):
    for settings in every_setting(kind):
        fs = frames(effect=kind, seed=1, length=24, **settings)
        assert len(fs) == 24 and sum(map(lit, fs)) > 0, settings


@pytest.mark.parametrize("kind", gen.GENERATORS)
@pytest.mark.parametrize("length", [20, 41, 120])
def test_the_loop_has_no_jump(kind, length):
    """From the last frame back to the first, about as many changes as from one frame to the next: a loop that
    started afresh would change much more there, as all drops, stars or sparks would be gone at once."""
    seams, steps = [], []
    for seed in range(16):
        fs = frames(effect=kind, seed=seed, length=length)
        seams.append(changed(fs[-1], fs[0]))
        steps += [changed(a, b) for a, b in zip(fs, fs[1:])]
    assert sum(seams) / len(seams) <= 1.5 * sum(steps) / len(steps)


def test_a_loop_that_started_afresh_would_be_caught():
    """The test above notices a jump: a clip cut out of a longer one does not fit its own start."""
    seams, steps = [], []
    for seed in range(16):
        fs = frames(effect="matrix", seed=seed, length=80)[:40]
        seams.append(changed(fs[-1], fs[0]))
        steps += [changed(a, b) for a, b in zip(fs, fs[1:])]
    assert sum(seams) / len(seams) > 1.5 * sum(steps) / len(steps)


@pytest.mark.parametrize("kind", gen.GENERATORS)
def test_the_same_seed_makes_the_same_pictures(kind):
    assert frames(effect=kind, seed="a") == frames(effect=kind, seed="a")
    assert frames(effect=kind, seed="a") != frames(effect=kind, seed="b")


@pytest.mark.parametrize("kind", gen.GENERATORS)
def test_with_a_margin_it_stays_inside(kind):
    for seed in range(4):
        for f in gen.generate({"effect": kind, "seed": seed}, 40, 1):
            assert not any(f[0] + f[-1] + [row[0] for row in f] + [row[W - 1] for row in f])
            assert len(f) == H and len(f[0]) == W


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


def test_the_equalizer_has_bars_from_the_bottom_up():
    for f in frames(effect="equalizer", peaks="off", seed=2):
        for x in range(W):
            column = [f[y][x] for y in range(H)]
            top = column.index(1) if 1 in column else H
            assert all(column[top:])


@pytest.mark.parametrize("setting", [{"effect": "rainbow"}, {"effect": "matrix", "trail": "endless"}])
def test_unknown_settings_are_refused(setting):
    with pytest.raises(ValueError, match="unknown"):
        frames(**setting)


def test_settings_of_other_effects_do_not_make_it_again():
    clip = {"effect": "equalizer", "seed": "remembered"}
    first = frames(**clip)
    hits = _remembered_block.cache_info().hits
    assert frames(**clip, trail="long", motion="left") == first  # matrix and starfield settings
    assert _remembered_block.cache_info().hits == hits + 1
