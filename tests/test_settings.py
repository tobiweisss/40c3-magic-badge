import pytest

from badge_magic.studio import catalogue

from badge_magic.show import settings
from badge_magic.studio import samples
from badge_magic.show.settings import BLOCK_TYPES, editor_defaults, parse_block, parse_show


@pytest.mark.parametrize("kind", BLOCK_TYPES)
def test_a_block_has_all_its_settings_after_parsing(kind):
    parsed = parse_block({"type": kind})
    assert set(parsed) == {"type", *settings.settings_of(parsed)}
    assert parse_block(parsed) == parsed


@pytest.mark.parametrize("kind", BLOCK_TYPES)
def test_parsing_twice_changes_nothing(kind):
    block = parse_block(catalogue.BLOCK_DEFAULTS[kind] | {"type": kind})
    assert parse_block(block) == block


def test_the_ready_made_shows_parse_to_themselves():
    for sample in samples.ready_made():
        once = parse_show(sample["show"])
        assert parse_show(once) == once


def test_a_missing_or_empty_setting_means_its_default():
    assert parse_block({"type": "hold"})["frames"] == 4
    assert parse_block({"type": "hold", "frames": ""})["frames"] == 4
    assert parse_block({"type": "text", "motion": ""})["motion"] == "still"
    assert parse_block({"type": "text"})["gap"] is None  # automatic
    assert parse_block({"type": "text", "outline": "none"})["outline"] is None


def test_numbers_are_clamped_into_their_range():
    lo, hi = settings.RANGES["frames"]
    assert parse_block({"type": "hold", "frames": 10_000})["frames"] == hi
    assert parse_block({"type": "hold", "frames": "-3"})["frames"] == lo


def test_errors_name_the_block():
    with pytest.raises(ValueError, match="block 2: unknown motion 'sideways'"):
        parse_show({"timeline": {"blocks": [{"type": "hold"}, {"type": "text", "motion": "sideways"}]}})
    with pytest.raises(ValueError, match="block 1: frames must be a number"):
        parse_show({"timeline": {"blocks": [{"type": "hold", "frames": "many"}]}})
    with pytest.raises(ValueError, match="block 1: wrap must be true or false"):
        parse_show({"timeline": {"blocks": [{"type": "life", "wrap": "false"}]}})
    with pytest.raises(ValueError, match="block 1: unknown type"):
        parse_show({"timeline": {"blocks": [{"type": "fog"}]}})


@pytest.mark.parametrize("block, error", [
    ({"type": "hold", "motion": "wave"}, "block 1: unknown setting 'motion'"),  # one of another kind of block
    ({"type": "text", "hodl": 8}, "block 1: unknown setting 'hodl'"),  # a typo
    ({"type": "generator", "effect": "eyes", "trail": "long"}, "block 1: unknown setting 'trail'"),  # of another effect
])  # fmt: skip
def test_settings_a_block_does_not_have_are_named(block, error):
    with pytest.raises(ValueError, match=error):
        parse_show({"timeline": {"blocks": [block]}})
    with pytest.raises(ValueError, match="unknown setting 'id'"):  # the editor's name of a block is not saved
        parse_block({"type": "hold", "id": "b7"})


def test_a_generator_has_the_settings_of_its_effect():
    parsed = parse_block({"type": "generator", "effect": "equalizer"})
    assert set(settings.GENERATOR_OPTIONS["equalizer"]) <= set(parsed)
    assert not set(settings.GENERATOR_OPTIONS["animals"]) - set(settings.GENERATOR_OPTIONS["equalizer"]) & set(parsed)


def test_a_show_has_its_playback_settings_after_parsing():
    show = parse_show({"timeline": {"blocks": [{"type": "hold"}]}})
    assert (show["speed"], show["brightness"], show["messages"]) == (4, 100, "auto")
    assert show["timeline"]["looks"] == {"border": [], "invert": [], "blink": []}
    with pytest.raises(ValueError, match="unknown messages"):
        parse_show({"messages": "some", "timeline": {"blocks": [{"type": "hold"}]}})


def test_the_editor_starts_some_blocks_unlike_a_missing_setting():
    new, missing = editor_defaults(), {kind: parse_block({"type": kind}) for kind in BLOCK_TYPES}
    assert (new["text"]["text"], missing["text"]["text"]) == ("Hello", "")
    assert (new["text"]["hold"], missing["text"]["hold"]) == (8, 6)
    assert (new["hold"]["frames"], missing["hold"]["frames"]) == (6, 4)
    assert (new["life"]["start"], missing["life"]["start"]) == ("previous", "own")
    assert (new["pong"]["every"], missing["pong"]["every"]) == (2, 1)
    assert "grid" not in new["life"] and "frames" not in new["drawing"] and "new_message" not in new["text"]


def looks_of(*segments, lane="border", blocks=2):
    return settings.parse_looks({lane: list(segments)}, blocks)[lane]


def test_a_look_segment_has_all_its_settings_after_parsing():
    [seg] = looks_of({"style": "dashes"})
    assert seg == {"style": "dashes", "border_dash": 2, "border_gap": 2, "border_speed": 1, "border_direction": "clockwise",
                   "border_blink": 8, "border_sides": ("top", "bottom", "left", "right"), "from": None, "to": None}  # fmt: skip
    [ends] = looks_of({"style": "solid", "from": {"block": 1}, "to": {"block": 1, "edge": "start", "offset": -2}})
    assert (ends["from"], ends["to"]) == ({"block": 1, "edge": "start", "offset": 0}, {"block": 1, "edge": "start", "offset": -2})
    assert looks_of({}, lane="invert")[0]["style"] is None and looks_of({}, lane="blink")[0]["blink_every"] == 8


def test_a_border_preset_gives_the_defaults_of_its_style():
    [chase] = looks_of({"style": "chase"})
    assert (chase["border_dash"], chase["border_gap"], chase["border_speed"]) == (16, 37, 3.25)
    [own] = looks_of({"style": "chase", "border_gap": 5})
    assert (own["border_dash"], own["border_gap"]) == (16, 5)


@pytest.mark.parametrize("looks, error", [
    ({"glow": []}, "looks must have the lanes"), ({"border": {"style": "solid"}}, "must be a list of segments"), ({"border": [7]}, "must be a list of segments"),
    ({"border": [{"style": "sparkles"}]}, "unknown style"), ({"border": [{"border_sides": ["middle"]}]}, "border_sides must be a list"),
    ({"invert": [{"invert_blink": "fast"}]}, "invert_blink must be a number"), ({"border": [{"to": {"block": 2}}]}, "one of the 2 blocks"),
    ({"border": [{"from": 1}]}, "must be an object"), ({"border": [{"from": {"block": 0, "edge": "middle"}}]}, "unknown edge"),
])  # fmt: skip
def test_broken_look_segments_are_named(looks, error):
    with pytest.raises(ValueError, match=error):
        settings.parse_looks(looks, 2)


@pytest.mark.parametrize("show, error", [
    ({"speeed": 4}, "unknown show setting 'speeed'"), ({"timeline": {"blocks": [{"type": "hold"}], "lanes": {}}}, "unknown part of the timeline 'lanes'"),
    ({"timeline": {"blocks": [{"type": "hold"}], "looks": {"blink": [{"blink_evry": 4}]}}}, "unknown setting 'blink_evry'"),
    ({"timeline": {"blocks": [{"type": "hold"}], "looks": {"blink": [{"from": {"block": 0, "egde": "end"}}]}}}, "unknown entry of from 'egde'"),
])  # fmt: skip
def test_unknown_parts_of_a_show_are_named(show, error):
    with pytest.raises(ValueError, match=error):
        parse_show({"timeline": {"blocks": [{"type": "hold"}]}} | show)


def test_parsing_looks_twice_changes_nothing():
    show = {"timeline": {"blocks": [{"type": "hold"}, {"type": "hold"}], "looks": {
        "border": [{"style": "ants", "border_sides": ["left", "top"], "from": {"block": 1, "edge": ""}}],
        "invert": [{"style": "wipe", "to": {"block": 0, "offset": 3}}], "blink": [{"blink_every": 4}]}}}
    once = parse_show(show)
    assert parse_show(once) == once


def test_new_look_segments_start_as_before():
    assert settings.look_defaults() == {
        "border": {"style": "ants", "border_dash": 2, "border_gap": 2, "border_speed": 1, "border_direction": "clockwise",
                   "border_blink": 8, "border_sides": ["top", "bottom", "left", "right"]},
        "invert": {"style": "solid", "invert_blink": 8, "invert_sweep": 32},
        "blink": {"blink_every": 8},
    }  # fmt: skip

