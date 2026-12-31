"""USB upload: the payload in 64-byte packets to the badge's HID interface (device/usb.py)."""

import threading
from unittest import mock

import pytest
from badge_magic.device import usb
from usb.core import USBError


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


PAYLOAD = bytes(range(64)) * 5


def upload(interface, endpoint, device, progress=None, stop=None):
    with (
        mock.patch("usb.util.find_descriptor", side_effect=[interface, endpoint]),
        mock.patch("usb.util.claim_interface"),
        mock.patch("usb.util.dispose_resources") as disposed,
        mock.patch("time.sleep"),
    ):
        try:
            usb.upload(PAYLOAD, device, progress, stop)
        finally:
            assert disposed.called  # the badge is free again, whatever happened


def badge(written=None):
    endpoint, device = mock.Mock(bEndpointAddress=1), mock.Mock()
    endpoint.write.side_effect = written or (lambda chunk, timeout: len(chunk))
    device.is_kernel_driver_active.return_value = False
    return mock.Mock(bInterfaceNumber=0), endpoint, device


def test_usb_errors_say_how_to_fix_them(monkeypatch):
    def denied(*args):
        raise USBError("Access denied (insufficient permissions)")

    monkeypatch.setattr(usb, "_upload", denied)
    with pytest.raises(RuntimeError, match="Access denied.*udev rule"):
        usb.upload(PAYLOAD, mock.Mock())


def test_a_badge_without_a_way_in_is_explained():
    interface, endpoint, device = badge()
    with pytest.raises(RuntimeError, match="no HID interface"), mock.patch("usb.util.find_descriptor", return_value=None):
        usb.upload(PAYLOAD, device)
    with pytest.raises(RuntimeError, match="no OUT endpoint"), mock.patch("usb.util.find_descriptor", side_effect=[interface, None]):
        usb.upload(PAYLOAD, device)


def test_a_short_write_stops_the_upload():
    interface, endpoint, device = badge(lambda chunk, timeout: 10)
    with pytest.raises(RuntimeError, match=f"stopped after 10 of {len(PAYLOAD)} bytes"):
        upload(interface, endpoint, device)
    device.attach_kernel_driver.assert_not_called()  # it was not detached


def test_stop_ends_the_upload_between_packets():
    interface, endpoint, device = badge()
    stop = threading.Event()
    with pytest.raises(usb.Cancelled):
        upload(interface, endpoint, device, lambda sent, total: stop.set(), stop)
    assert endpoint.write.call_count == 1


def test_without_kernel_drivers_nothing_is_detached():
    interface, endpoint, device = badge()
    device.is_kernel_driver_active.side_effect = NotImplementedError  # macOS and Windows
    upload(interface, endpoint, device)
    device.detach_kernel_driver.assert_not_called()
    assert endpoint.write.call_count == len(PAYLOAD) // usb.PACKET
