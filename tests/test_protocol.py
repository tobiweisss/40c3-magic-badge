from unittest import mock

import pytest
from badge_magic import usb
from badge_magic.show import compile_show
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


@pytest.mark.parametrize("percent, code", [(25, 0x30), (50, 0x20), (75, 0x10), (100, 0x00)])
def test_brightness(percent, code):
    assert compile_show({"brightness": percent, "timeline": {"blocks": [{"type": "text"}]}}).payload[5] == code


def test_usb_upload():
    endpoint, device = mock.Mock(bEndpointAddress=1), mock.Mock()
    endpoint.write.side_effect = lambda chunk, timeout: len(chunk)
    device.is_kernel_driver_active.return_value = True
    payload, done = bytes(range(64)) * 5, []
    with (
        mock.patch("usb.util.find_descriptor", side_effect=[mock.Mock(bInterfaceNumber=0), endpoint]),
        mock.patch("usb.util.claim_interface"),
        mock.patch("usb.util.dispose_resources"),
        mock.patch("time.sleep"),
    ):
        usb.upload(payload, device, lambda sent, total: done.append(sent))
    assert b"".join(c.args[0] for c in endpoint.write.call_args_list) == payload
    assert done == [64, 128, 192, 256, 320]
    device.attach_kernel_driver.assert_called_once_with(0)
