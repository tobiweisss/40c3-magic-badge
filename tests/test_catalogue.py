import json

import pytest
from badge_magic import catalogue
from badge_magic.protocol import H, MAX_BYTES, W
from badge_magic.show import compile_show


def test_every_option_has_a_label():
    assert catalogue.check() == []


def test_info_is_json_and_knows_the_limits():
    info = json.loads(json.dumps(catalogue.info()))
    assert (info["width"], info["height"], info["maxBytes"]) == (W, H, MAX_BYTES)
    assert info["maxAnimationFrames"] == 42 and info["maxShowFrames"] == 123
    assert info["ranges"]["generations"][1] >= info["maxShowFrames"]
    assert set(info["clipDefaults"]) == set(info["clipInfo"])
    assert set(info["templates"]) == set(catalogue.TEMPLATES)


def test_games_have_their_own_group():
    groups = dict(catalogue.info()["clipGroups"])
    assert groups["Games"] == ["life", "pong", "snake"] and not set(groups["Games"]) & set(groups[""])


def test_the_largest_show_fits_into_the_badge():
    frames = catalogue.info()["maxShowFrames"]
    pause = {"type": "hold", "frames": frames}
    assert compile_show({"timeline": {"clips": [pause]}}).problems == []
    assert compile_show({"timeline": {"clips": [pause | {"frames": frames + 1}]}}).problems != []


@pytest.mark.parametrize("name", catalogue.TEMPLATES)
def test_templates_make_shows_that_fit(name):
    t = catalogue.template(name)
    compiled = compile_show({"speed": t["speed"], "timeline": {"clips": t["clips"], "loop": t["loop"]}})
    assert compiled.problems == [] and len(compiled.frames) > 1


def test_the_glider_gun_template_loops_seamlessly():
    t = catalogue.template("gun")
    frames = compile_show({"timeline": {"clips": t["clips"], "loop": None}}).frames
    assert len(frames) == 30
    clip = dict(t["clips"][0], generations=60)  # stops where the picture repeats
    assert compile_show({"timeline": {"clips": [clip]}}).frames == frames


def test_unknown_template():
    with pytest.raises(ValueError):
        catalogue.template("nope")


def test_random_pictures():
    a = catalogue.random_picture(0.3, "7")
    assert len(a) == H and all(len(r) == W and set(r) <= {"0", "1"} for r in a)
    assert a == catalogue.random_picture(0.3, " 7 ") != catalogue.random_picture(0.3, "8")
    assert catalogue.random_picture(0.3, "hello") == catalogue.random_picture(0.3, "hello")
    lively = catalogue.random_picture(0.25)
    assert sum(r.count("1") for r in lively) > 0


def test_seeds():
    assert catalogue.seed_from("42") == 42 and catalogue.seed_from("-1") == 2**32 - 1
    assert catalogue.seed_from("abc") == catalogue.seed_from("abc") != catalogue.seed_from("abd")


def test_stamps_are_rectangles():
    for stamp in catalogue.STAMPS:
        assert len({len(r) for r in stamp["rows"]}) == 1 and set("".join(stamp["rows"])) <= {"#", "."}
