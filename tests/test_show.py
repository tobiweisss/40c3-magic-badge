import pytest
from badge_magic.protocol import MAX_ANIMATION_FRAMES, MAX_BYTES, MODES, data_length
from badge_magic.show import compile_show


def show(*clips, **settings):
    return {"timeline": {"clips": list(clips)}} | settings


def pause(frames, **options):
    return {"type": "hold", "frames": frames} | options


def ticker(text="Hello badge", **options):
    return {"type": "ticker", "text": text} | options


def kinds(compiled):
    return [(p.kind, p.length) if p.kind == "animation" else (p.kind, p.index) for p in compiled.parts]


@pytest.mark.parametrize("frames, lengths", [(42, [42]), (43, [22, 21]), (85, [29, 28, 28]), (123, [41, 41, 41])])
def test_long_shows_are_split_evenly(frames, lengths):
    compiled = compile_show(show(pause(frames)))
    assert [p.length for p in compiled.parts] == lengths and compiled.problems == []
    assert [p.start for p in compiled.parts] == [sum(lengths[:i]) for i in range(len(lengths))]


def test_size_is_exactly_the_payload():
    for compiled in (compile_show(show(pause(5))), compile_show(show(pause(60), ticker(), pause(3)))):
        payload = compiled.payload
        assert compiled.bytes == len(payload)
        assert data_length(payload) <= len(payload) < data_length(payload) + 64


def test_too_large_shows_report_problems_and_have_no_payload():
    compiled = compile_show(show(pause(124)))
    assert compiled.bytes > MAX_BYTES and "bytes" in compiled.problems[0]
    with pytest.raises(ValueError, match="bytes"):
        compiled.payload


def test_scrolling_texts_are_messages_of_their_own():
    compiled = compile_show(show(pause(50), ticker(direction="right", speed=6), pause(3)))
    assert kinds(compiled) == [("animation", 25), ("animation", 25), ("ticker", 1), ("animation", 3)]
    message = compiled.messages[2]
    assert (message.mode, message.speed) == (MODES["right"], 6)
    assert compiled.max_frames < (MAX_BYTES - 64) // 66  # the text takes memory away from frames


def test_manual_messages_start_where_set():
    clips = [pause(10), pause(10, new_message=True), pause(10)]
    assert [p.length for p in compile_show(show(*clips, messages="manual")).parts] == [10, 20]
    assert [p.length for p in compile_show(show(*clips)).parts] == [30]  # ignored in automatic mode


def test_manual_messages_may_not_be_too_long():
    compiled = compile_show(show(pause(MAX_ANIMATION_FRAMES + 1), messages="manual"))
    assert "at most 42" in compiled.problems[0]


def test_at_most_eight_messages():
    clips = [x for _ in range(5) for x in (pause(1), ticker("x"))]
    assert "holds 8" in compile_show(show(*clips)).problems[0]


def test_speed_blink_and_seconds():
    compiled = compile_show(show(pause(12), speed=8, blink=True))
    assert compiled.messages[0].speed == 8 and compiled.messages[0].blink
    assert compiled.seconds == pytest.approx(12 / 15.0)


def test_json_for_the_web_app():
    data = compile_show(show(pause(2), ticker("ab"))).to_json()
    assert set(data) == {"frames", "segments", "parts", "bytes", "maxFrames", "problems"}
    assert data["frames"][0][0] == "0" * 44
    assert data["parts"][0] == {"kind": "animation", "start": 0, "length": 2}
    assert data["parts"][1]["kind"] == "ticker" and data["parts"][1]["bytes"] % 11 == 0


def test_malformed_shows_raise():
    for bad in (None, {}, {"timeline": {"clips": []}}, show(pause(1), speed="fast")):
        with pytest.raises(ValueError):
            compile_show(bad)
