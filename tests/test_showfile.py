"""Show files: their format version, the file that the web app and the command line share, and what a show
leaves out (showfile.py, settings.complete and settings.open_file)."""

import pytest
from badge_magic.show import showfile
from badge_magic.show.settings import complete, open_file
from badge_magic.show.compile import compile_show


def file_of(*blocks, **file):
    return {"show": {"timeline": {"blocks": list(blocks)}}} | file


def test_a_file_without_a_version_is_of_version_1():
    assert showfile.migrate(file_of({"type": "hold"}))["version"] == 1 == showfile.VERSION


@pytest.mark.parametrize("version, error", [(showfile.VERSION + 1, "newer version of Badge Magic"), (0, "whole number"),
                                            ("1", "whole number"), (True, "whole number")])  # fmt: skip
def test_versions_this_one_does_not_know_are_refused(version, error):
    with pytest.raises(ValueError, match=error):
        open_file(file_of({"type": "hold"}, version=version))


def test_every_version_has_a_step_from_the_one_before():
    assert sorted(showfile.MIGRATIONS) == list(range(2, showfile.VERSION + 1))


def test_a_file_is_brought_up_to_date_step_by_step(monkeypatch):
    monkeypatch.setattr(showfile, "VERSION", 3)
    monkeypatch.setattr(showfile, "MIGRATIONS", {2: lambda f: f | {"two": True}, 3: lambda f: f | {"shows": [f["show"]]}})
    new = showfile.migrate(file_of({"type": "hold"}))
    assert (new["version"], new["two"], new["shows"]) == (3, True, [new["show"]])
    assert "two" not in showfile.migrate(file_of({"type": "hold"}, version=2))


def test_opening_writes_what_a_show_leaves_out_and_keeps_the_frames():
    file = file_of({"type": "text", "text": "Hi"}, {"type": "pong", "length": 20}, {"type": "hold"}, ledColor="#00ff00")
    file["show"]["timeline"]["looks"] = {"border": [{"style": "chase"}], "invert": [{}]}
    opened = open_file(file)
    show = opened["show"]
    text, pong, pause = show["timeline"]["blocks"]
    assert (opened["version"], opened["ledColor"], show["speed"], show["brightness"], show["messages"]) == (1, "#00ff00", 4, 100, "auto")
    assert (text["hold"], pong["every"], pong["seed"], pause["frames"]) == (6, 1, "", 4)  # what a missing setting means
    border = show["timeline"]["looks"]["border"][0]
    assert (border["border_dash"], border["border_gap"], border["border_speed"]) == (16, 37, 3.25)  # the preset's
    assert show["timeline"]["looks"]["invert"][0]["style"] == "none"
    assert compile_show(show).frames == compile_show(file["show"]).frames and complete(show) == show
    assert open_file(file_of({"type": "hold"}))["ledColor"] is None


def test_broken_parts_are_left_for_parsing_to_name():
    show = {"timeline": {"blocks": [{"type": "nope"}, {"type": "generator", "effect": "sparkles"}, 7]}}
    assert complete(show)["timeline"]["blocks"] == [{"type": "nope"}, {"type": "generator", "effect": "sparkles"}, 7]


@pytest.mark.parametrize("file", [{"timeline": {"blocks": []}}, {"blocks": []}, {"show": 3}, [], None])
def test_other_files_are_refused(file):
    with pytest.raises(ValueError, match="not a Badge Magic show file"):
        open_file(file)


@pytest.mark.parametrize("file, error", [
    ({"show": {"timeline": {"blocks": [{"type": "text", "hodl": 8}]}}}, "block 1: unknown setting 'hodl'"),
    ({"show": {"timeline": {"blocks": [{"type": "nope"}]}}}, "block 1: unknown type"),
    ({"show": {"timeline": {"blocks": []}}, "colour": "red"}, "unknown entry of the file 'colour'"),
])  # fmt: skip
def test_a_file_with_unknown_parts_is_refused_when_it_is_opened(file, error):
    with pytest.raises(ValueError, match=error):
        open_file(file)


def test_a_show_without_blocks_opens():
    assert open_file({"show": {"timeline": {"blocks": []}}})["show"]["timeline"]["blocks"] == []

