import itertools

import pytest
from badge_magic.drawing import creatures
from badge_magic.drawing import generators as gen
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


def test_settings_of_other_effects_are_refused():
    with pytest.raises(ValueError, match="unknown setting 'trail'"):  # one of the Matrix rain
        frames(effect="equalizer", trail="long")


def test_an_effect_is_remembered_between_compiles():
    block = {"effect": "equalizer", "seed": "remembered"}
    first = frames(**block)
    hits = _remembered.cache_info().hits
    assert frames(**block) == first and _remembered.cache_info().hits == hits + 1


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


def mirrored(frame):
    return [row[::-1] for row in frame]


@pytest.mark.parametrize("settings", [{"effect": "nyan"}, *({"effect": "animals", "animal": a} for a in creatures.ANIMALS)])
@pytest.mark.parametrize("path", ["across", "stays"])
def test_animals_face_the_way_they_go(settings, path):
    right, left = (frames(**settings, path=path, facing=facing, seed=1) for facing in ("right", "left"))
    assert [mirrored(f) for f in right] == left != right


@pytest.mark.parametrize("animal", creatures.ANIMALS)
def test_animals_cross_the_whole_display(animal):
    fs = frames(effect="animals", animal=animal, scenery="off", length=120, seed=1)
    for x in range(W):
        assert any(f[y][x] for f in fs for y in range(H - 2)), x  # above the water


@pytest.mark.parametrize("kind", creatures.EYES)
def test_eyes_look_around_and_blink(kind):
    fs = frames(effect="eyes", eyes=kind, length=60, seed=3)
    assert len({str(f) for f in fs}) >= 4
    assert min(map(lit, fs)) < 0.6 * lit(fs[0])  # shut
    ahead = frames(effect="eyes", eyes=kind, length=60, seed=3, gaze="ahead", blinks="rarely")
    assert len({str(f) for f in ahead}) <= 6  # open, half open, shut, and a beating heart


def test_eyes_blink_more_often_if_asked():
    def blinks(setting):
        fs = frames(effect="eyes", gaze="ahead", blinks=setting, length=120, seed=1)
        return sum(f != fs[0] for f in fs)

    assert blinks("rarely") < blinks("sometimes") < blinks("often")


@pytest.mark.parametrize("kind", creatures.EYES)
def test_all_eyes_follow_the_chosen_look(kind):
    runs = [frames(effect="eyes", eyes=kind, gaze=gaze, length=60, seed=3) for gaze in creatures.GAZES]
    assert runs[0] != runs[1] != runs[2] != runs[0]
