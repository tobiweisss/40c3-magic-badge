import pytest
from badge_magic.device.protocol import MAX_ANIMATION_FRAMES, MAX_BYTES, data_length
from badge_magic.show.compile import compile_show


def show(*blocks, **settings):
    return {"timeline": {"blocks": list(blocks)}} | settings


def still(frames, **options):
    return {"type": "text", "text": "", "hold": frames} | options


@pytest.mark.parametrize("frames, lengths", [(42, [42]), (43, [22, 21]), (85, [29, 28, 28]), (123, [41, 41, 41])])
def test_long_shows_are_split_evenly(frames, lengths):
    compiled = compile_show(show(still(frames)))
    assert [p.length for p in compiled.parts] == lengths and compiled.problems == []
    assert [p.start for p in compiled.parts] == [sum(lengths[:i]) for i in range(len(lengths))]


def test_size_is_exactly_the_payload():
    for compiled in (compile_show(show(still(5))), compile_show(show(still(60), still(3)))):
        payload = compiled.payload
        assert compiled.bytes == len(payload)
        assert data_length(payload) <= len(payload) < data_length(payload) + 64


def test_too_large_shows_report_problems_and_have_no_payload():
    compiled = compile_show(show(still(124)))
    assert compiled.bytes > MAX_BYTES and "bytes" in compiled.problems[0]
    with pytest.raises(ValueError, match="bytes"):
        compiled.payload


def test_manual_messages_start_where_set():
    blocks = [still(10), still(10, new_message=True), {"type": "wipe", "frames": 4}, still(10)]
    assert [p.length for p in compile_show(show(*blocks, messages="manual")).parts] == [10, 24]
    blocks[2]["new_message"] = True  # a transition can start one, too
    assert [p.length for p in compile_show(show(*blocks, messages="manual")).parts] == [10, 10, 14]
    assert [p.length for p in compile_show(show(*blocks)).parts] == [34]  # ignored in automatic mode


def test_manual_messages_may_not_be_too_long():
    compiled = compile_show(show(still(MAX_ANIMATION_FRAMES + 1), messages="manual"))
    assert "at most 42" in compiled.problems[0]


def test_bindings_in_a_circle_are_problems():
    compiled = compile_show(show(still(3), {"type": "morph"}, {"type": "wipe"}, still(3)))
    assert compiled.problems == ["Block 2 cannot show the start of the block after: the blocks wait for each other in a circle.",
                                 "Block 3 cannot show the end of the block before: the blocks wait for each other in a circle."]
    with pytest.raises(ValueError, match="circle"):
        compiled.payload


def test_everything_is_drawn_into_the_frames():
    compiled = compile_show(show(still(12), speed=8))
    assert compiled.messages[0].speed == 8 and compiled.payload[6:8] == b"\0\0"  # neither the badge's blink nor its marquee
    assert compiled.seconds == pytest.approx(12 / 15.0)
    assert compiled.describe() == ["message 1: speed=8 12 frames"]  # what the server logs on upload


def test_json_for_the_web_app():
    data = compile_show(show(still(2), {"type": "dissolve", "frames": 3})).to_json()
    assert set(data) == {"frames", "spans", "parts", "bytes", "problems"}
    assert data["frames"][0][0] == "0" * 44
    assert data["parts"] == [{"start": 0, "length": 5}]
    assert [(s["index"], s["type"], s["start"], s["length"], s["needs"]) for s in data["spans"]] == [
        (0, "text", 0, 2, []), (1, "dissolve", 2, 3, ["previous", "next"])]  # fmt: skip


def test_malformed_shows_raise():
    for bad in (None, {}, {"timeline": {"blocks": []}}, show(still(1), speed="fast"), show({"type": "ticker"}),
                {"timeline": {"blocks": [still(1)], "looks": {"sparkles": []}}}):  # fmt: skip
        with pytest.raises(ValueError):
            compile_show(bad)


def test_brightness_is_one_of_the_four_levels_of_the_badge():
    assert compile_show(show(still(4), brightness=25)).brightness == 25
    for wrong in (60, 0, "100", True):
        with pytest.raises(ValueError, match="brightness must be one of 25, 50, 75, 100"):
            compile_show(show(still(4), brightness=wrong))


def test_a_setting_that_is_on_or_off_takes_no_text():
    life = {"type": "life", "grid": ["0" * 44] * 11, "generations": 4}
    for key in ("stop_on_repeat", "wrap"):
        with pytest.raises(ValueError, match=f"{key} must be true or false"):
            compile_show(show(life | {key: "false"}))
    assert compile_show(show(life | {"wrap": False, "stop_on_repeat": None})).frames
