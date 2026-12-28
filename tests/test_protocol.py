from badge_magic.protocol import FRAME_W, MAX_BYTES, MODES, H, Message, W, build_payload, frames_to_strip, grid_to_bitmap


def visible(payload: bytes, frames: int) -> list:
    """Decode an animation like the badge: 48 columns per frame, of which it shows the first 44."""
    bit = lambda x, y: payload[64 + x // 8 * H + y] >> (7 - x % 8) & 1  # noqa: E731
    return [[[bit(i * FRAME_W + x, y) for x in range(W)] for y in range(H)] for i in range(frames)]


def test_all_44_columns_are_visible():
    frame = [[int(x in (0, W - 1) or y in (0, H - 1)) for x in range(W)] for y in range(H)]
    other = [[(x + y) % 2 for x in range(W)] for y in range(H)]
    payload = build_payload([Message(grid_to_bitmap(frames_to_strip([frame, other])), MODES["animation"], 8)])
    assert visible(payload, 2) == [frame, other]
    assert payload[:4] == b"wang" and payload[8] == 0x75 and payload[16:18] == bytes([0, 12])
    assert len(payload) % 64 == 0 and len(payload) <= MAX_BYTES
