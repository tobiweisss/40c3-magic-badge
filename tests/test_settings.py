import pytest

from badge_magic import catalogue, samples, settings
from badge_magic.settings import BLOCK_TYPES, editor_defaults, parse_block, parse_show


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


def test_settings_a_block_does_not_have_are_dropped():
    assert "motion" not in parse_block({"type": "hold", "motion": "wave"})


def test_a_generator_has_the_settings_of_its_effect():
    parsed = parse_block({"type": "generator", "effect": "equalizer"})
    assert set(settings.GENERATOR_OPTIONS["equalizer"]) <= set(parsed)
    assert not set(settings.GENERATOR_OPTIONS["animals"]) - set(settings.GENERATOR_OPTIONS["equalizer"]) & set(parsed)


def test_older_block_types_are_read():
    assert parse_block({"type": "rise_snow"}) | {} == parse_block({"type": "grains", "way": "rises", "material": "snow"})


def test_a_show_has_its_playback_settings_after_parsing():
    show = parse_show({"timeline": {"blocks": [{"type": "hold"}]}})
    assert (show["speed"], show["brightness"], show["messages"], show["timeline"]["looks"]) == (4, 100, "auto", {})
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
