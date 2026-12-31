"""USB upload: the payload in 64-byte packets to the badge's HID interface (device/usb.py)."""

from unittest import mock

from badge_magic.device import usb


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
