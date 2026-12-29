import json

from badge_magic import catalogue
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
