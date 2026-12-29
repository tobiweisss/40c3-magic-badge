import json

import pytest
from badge_magic import catalogue
from badge_magic import timeline as tl
from badge_magic.games import ENDINGS
from badge_magic.generators import GENERATORS
from badge_magic.patterns import GOSPER_GUN
from badge_magic.protocol import H, MAX_BYTES, W
from badge_magic.show import compile_show


def test_every_option_has_a_label():
    assert catalogue.check() == []


def test_info_is_json_and_knows_the_limits():
    info = json.loads(json.dumps(catalogue.info()))
    assert (info["width"], info["height"], info["maxBytes"]) == (W, H, MAX_BYTES)
    assert info["maxAnimationFrames"] == 42 and info["maxShowFrames"] == 123
    assert info["ranges"]["generations"][1] >= info["maxShowFrames"]
    assert set(info["blockDefaults"]) == set(info["blockInfo"]) and set(info["laneDefaults"]) == set(info["lanes"])


def test_simulations_have_their_own_group():
    info = catalogue.info()
    groups = dict(info["contentGroups"])
    assert groups["Simulations"] == ["life", "pong", "snake"] and "generator" in groups["Content"]
    assert info["blockInfo"]["life"]["group"] == "Simulations"


def _variants(kind):
    """The settings of a block type that could decide whether it is random, each changed alone."""
    if kind == "text":
        options = {"motion": tl.TEXT_MOTIONS, "second": ("none", *tl.SECOND_TEXTS)}
    elif kind == "generator":
        options = {"effect": GENERATORS}
    elif kind in ("pong", "snake"):
        options = {"ending": ENDINGS}
    else:
        options = {key: choices for key, (_, choices) in tl.TRANSITION_OPTIONS.get(kind, {}).items()}
    return [{}] + [{key: choice} for key, choices in options.items() for choice in choices]


@pytest.mark.parametrize("kind", [k for k in tl.BLOCK_TYPES if k != "life"])
def test_the_editor_shows_the_seed_exactly_when_it_matters(kind):
    def frames(seed, settings):
        block = {"type": kind, "seed": seed, "hold": 30, "text2": "XY"} | settings
        texts = [{"type": "text", "text": t} for t in ("HELLO WORLD", "BADGE")]
        return compile_show({"timeline": {"blocks": [texts[0], {"text": "HELLO"} | block, texts[1]]}}).frames

    for settings in _variants(kind):
        runs = [frames(seed, settings) for seed in ("1", "1", "2", "some text", "4")]
        shown = any(when.items() <= settings.items() for when in catalogue.RANDOM_WHEN.get(kind, []))
        assert runs[0] == runs[1]  # reproducible
        assert any(run != runs[0] for run in runs) == shown, settings


def test_the_largest_show_fits_into_the_badge():
    frames = catalogue.info()["maxShowFrames"]
    still = {"type": "text", "text": "", "hold": frames}
    assert compile_show({"timeline": {"blocks": [still]}}).problems == []
    assert compile_show({"timeline": {"blocks": [still | {"hold": frames + 1}]}}).problems != []


def test_the_glider_gun_loops_seamlessly():
    grid = ["".join("1" if (x - 1, y) in GOSPER_GUN else "0" for x in range(W)) for y in range(H)]
    gun = {"type": "life", "start": "own", "grid": grid, "generations": 30, "wrap": False, "skip": 120}
    frames = compile_show({"timeline": {"blocks": [gun]}}).frames
    assert len(frames) == 30
    assert compile_show({"timeline": {"blocks": [gun | {"generations": 60}]}}).frames == frames  # stops where it repeats


def test_random_pictures():
    a = catalogue.random_picture(0.3, "7")["rows"]
    assert len(a) == H and all(len(r) == W and set(r) <= {"0", "1"} for r in a)
    assert a == catalogue.random_picture(0.3, " 7 ")["rows"] != catalogue.random_picture(0.3, "8")["rows"]
    assert catalogue.random_picture(0.3, "hello") == catalogue.random_picture(0.3, "hello")
    lively = catalogue.random_picture(0.25)
    assert sum(r.count("1") for r in lively["rows"]) > 0
    assert catalogue.random_picture(0.25, lively["seed"]) == lively  # its seed makes it again
    assert catalogue.random_picture(0.3, "hello")["seed"] == "hello"


def test_seeds():
    assert catalogue.seed_from("42") == 42 and catalogue.seed_from("-1") == 2**32 - 1
    assert catalogue.seed_from("abc") == catalogue.seed_from("abc") != catalogue.seed_from("abd")
    for odd in ("--5", "²", "1.5", "♥", "9" * 5000):
        assert 0 <= catalogue.seed_from(odd) < 2**32


def test_stamps_are_rectangles():
    for stamp in catalogue.STAMPS:
        assert len({len(r) for r in stamp["rows"]}) == 1 and set("".join(stamp["rows"])) <= {"#", "."}
