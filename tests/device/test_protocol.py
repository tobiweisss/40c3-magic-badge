import pytest
from badge_magic.show.compile import compile_show
from badge_magic.device.protocol import FRAME_W, MAX_BYTES, H, Message, W, build_payload


def visible(payload: bytes, frames: int) -> list:
    """Decode an animation like the badge: 48 columns per frame, of which it shows the first 44."""
    bit = lambda x, y: payload[64 + x // 8 * H + y] >> (7 - x % 8) & 1  # noqa: E731
    return [[[bit(i * FRAME_W + x, y) for x in range(W)] for y in range(H)] for i in range(frames)]


def test_all_44_columns_are_visible():
    frame = [[int(x in (0, W - 1) or y in (0, H - 1)) for x in range(W)] for y in range(H)]
    other = [[(x + y) % 2 for x in range(W)] for y in range(H)]
    payload = build_payload([Message.animation([frame, other], 8)])
    assert visible(payload, 2) == [frame, other]
    assert payload[:4] == b"wang" and payload[8] == 0x75 and payload[16:18] == bytes([0, 12])
    assert len(payload) % 64 == 0 and len(payload) <= MAX_BYTES


@pytest.mark.parametrize("percent, code", [(25, 0x30), (50, 0x20), (75, 0x10), (100, 0x00)])
def test_brightness(percent, code):
    assert compile_show({"brightness": percent, "timeline": {"blocks": [{"type": "text"}]}}).payload[5] == code


@pytest.mark.parametrize(
    "messages, error",
    [([], "need 1..8 messages"), ([Message(bytes(H))] * 9, "need 1..8 messages"), ([Message(bytes(H), speed=0)], "speed must be 1..8"),
     ([Message(bytes(H), speed=9)], "speed must be 1..8"), ([Message(bytes(MAX_BYTES))], f"exceeds {MAX_BYTES} B")],
)  # fmt: skip
def test_payloads_the_badge_cannot_take_are_refused(messages, error):
    with pytest.raises(ValueError, match=error):
        build_payload(messages)
