import itertools
import json

import pytest
from badge_magic import catalogue, samples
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


def test_the_picker_has_three_groups_with_one_color_each():
    picker = dict(catalogue.info()["picker"])
    names = {title: [entry["name"] for entry in entries] for title, entries in picker.items()}
    assert names == {
        "Content": ["Drawing", "Text", "Matrix rain", "Fireworks", "Starfield", "Equalizer", "Eyes", "Nyan cat", "Animals"],
        "Simulations": ["Game of Life", "Pong", "Snake", "Sand and snow"],
        "Between blocks": ["Transition", "Pause"],
    }
    colors = [{entry["color"] for entry in entries} for entries in picker.values()]
    assert [len(c) for c in colors] == [1, 1, 1] and len(set.union(*colors)) == 3
    for kind in tl.CHANGES:  # also those that have no entry of their own
        assert catalogue.BLOCK_INFO[kind]["color"] == picker["Between blocks"][0]["color"]


def test_every_entry_of_the_picker_makes_a_block():
    texts = [{"type": "text", "text": t} for t in ("HELLO", "BADGE")]
    for _, entries in catalogue.info()["picker"]:
        for entry in entries:
            block = catalogue.BLOCK_DEFAULTS[entry["type"]] | {"type": entry["type"]} | entry["settings"]
            assert compile_show({"timeline": {"blocks": [texts[0], block, texts[1]]}}).problems == [], entry["name"]


def _matters(kind, key, settings):
    """Whether the editor shows a setting of a transition."""
    return any(when.items() <= settings.items() for when in catalogue.OPTION_WHEN.get(kind, {}).get(key, [{}]))


@pytest.mark.parametrize("kind", catalogue.OPTION_WHEN)
def test_the_editor_hides_settings_that_do_nothing(kind):
    options = tl.TRANSITION_OPTIONS[kind]
    a, b = (compile_show({"timeline": {"blocks": [{"type": "text", "text": t}]}}).frames[0] for t in ("HELLO", "BADGE"))
    choices = {key: values for key, (_, values) in options.items()} | {"direction": tl.DIRECTIONS}
    for key, cases in catalogue.OPTION_WHEN[kind].items():
        others = sorted({k for when in cases for k in when})
        for values in itertools.product(*(choices[other] for other in others)):
            settings = {k: default for k, (default, _) in options.items()} | {"direction": "left"} | dict(zip(others, values))
            looks = {str(tl.transition({"type": kind, "frames": 20} | settings | {key: v}, a, b)) for v in options[key][1]}
            assert (len(looks) > 1) == _matters(kind, key, settings), (key, values)


def _variants(kind):
    """The settings of a block type that could decide whether it is random, each changed alone."""
    if kind == "text":
        options = {"motion": tl.TEXT_MOTIONS, "second": ("none", *tl.SECOND_TEXTS)}
    elif kind == "generator":
        options = {"effect": GENERATORS, "scenery": ("off",)}
    elif kind in ("pong", "snake"):
        options = {"ending": ENDINGS}
    else:
        options = {key: choices for key, (_, choices) in tl.TRANSITION_OPTIONS.get(kind, {}).items()}
    alone = {"effect": "animals"} if kind == "generator" else {}
    return [{}] + [(alone if key != "effect" else {}) | {key: choice} for key, choices in options.items() for choice in choices]


@pytest.mark.parametrize("kind", [k for k in tl.BLOCK_TYPES if k != "life"])
def test_the_editor_shows_the_seed_exactly_when_it_matters(kind):
    def frames(seed, settings):
        block = {"type": kind, "seed": seed, "hold": 30, "text2": "XY"} | settings
        texts = [{"type": "text", "text": t} for t in ("HELLO WORLD", "BADGE")]
        return compile_show({"timeline": {"blocks": [texts[0], {"text": "HELLO"} | block, texts[1]]}}).frames

    for settings in _variants(kind):
        runs = [frames(seed, settings) for seed in ("1", "1", "2", "some text", "4")]
        shown = any(when.items() <= (catalogue.BLOCK_DEFAULTS[kind] | settings).items() for when in catalogue.RANDOM_WHEN.get(kind, []))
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


def test_page_knows_what_the_blocks_take_from_their_neighbours():
    for kind in tl.BLOCK_TYPES:
        for settings in ({}, {"way": "falls"}, {"way": "rises"}, {"show": "previous"}, {"show": "next"}, {"start": "previous"}, {"start": "own"}):
            block = catalogue.BLOCK_DEFAULTS[kind] | {"type": kind} | settings
            told = tuple(
                any(all(block.get(k) == v for k, v in case.items()) for case in catalogue.NEEDS_WHEN[side].get(kind, []))
                for side in ("previous", "next")
            )
            assert told == tl.needs(block), (kind, settings)


def test_ready_made_shows_fit_on_the_badge():
    shows = samples.ready_made()
    assert len({s["name"] for s in shows}) == len(shows) == 9
    for s in shows:
        plan = compile_show(s["show"])
        assert not plan.problems and len(plan.frames) == len(s["frames"]) <= 123, s["name"]


def test_previews_show_every_entry_of_the_picker():
    entries = [entry for _, group in catalogue.info()["picker"] for entry in group]
    picture = ["1" * W] * H
    for pictures in ((None, None), (picture, None), (picture, picture), (["0" * W] * H, picture)):
        previews = samples.previews(*pictures)
        assert len(previews) == len(entries)
        assert all(frames and all(len(f) == H and len(f[0]) == W for f in frames) for frames in previews)
    wipe = [e["type"] for e in entries].index("wipe")
    assert samples.previews(picture, None)[wipe][0] == picture
