"""What every effect does: its length, a loop without a jump, its seed, playing field and settings (drawing/effects/)."""

import itertools

import pytest
from badge_magic.drawing import effects as gen
from badge_magic.drawing.picture import H, W
from badge_magic.show.settings import parse_block
from badge_magic.show.timeline import _remembered, compile_timeline


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | options]}})[0]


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
    """The test above notices a jump: a block cut out of a longer one does not fit its own start."""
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
        for f in gen.generate(parse_block({"type": "generator", "effect": kind, "seed": seed}), 40, 1):
            assert not any(f[0] + f[-1] + [row[0] for row in f] + [row[W - 1] for row in f])
            assert len(f) == H and len(f[0]) == W


@pytest.mark.parametrize("setting", [{"effect": "rainbow"}, {"effect": "matrix", "trail": "endless"}])
def test_unknown_settings_are_refused(setting):
    with pytest.raises(ValueError, match="unknown"):
        frames(**setting)


def test_settings_of_other_effects_are_refused():
    with pytest.raises(ValueError, match="unknown setting 'trail'"):  # one of the Matrix rain
        frames(effect="equalizer", trail="long")


def test_an_effect_is_remembered_between_compiles():
    block = {"effect": "equalizer", "seed": "remembered"}
    first = frames(**block)
    hits = _remembered.cache_info().hits
    assert frames(**block) == first and _remembered.cache_info().hits == hits + 1
