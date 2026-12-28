"""USB upload. The badge takes the same payload as over BLE, in 64-byte packets, without a button press."""

import contextlib
import threading
import time

import libusb_package
import usb.core
import usb.util

VENDOR, PRODUCT = 0x0416, 0x5020
PACKET = 64
PACKET_DELAY = 0.1  # same pace as FOSSASIA's uploader


class Cancelled(Exception):
    """The upload was stopped on request."""


def find():
    """The badge connected by USB, or None."""
    return usb.core.find(idVendor=VENDOR, idProduct=PRODUCT, backend=libusb_package.get_libusb1_backend())


def upload(payload: bytes, device, progress=None, stop: threading.Event | None = None) -> None:
    """Send the payload. Blocks for up to 13 s; `stop` ends it early with Cancelled."""
    try:
        _upload(payload, device, progress, stop)
    except (usb.core.USBError, NotImplementedError) as e:
        raise RuntimeError(
            f"The badge is connected by USB but cannot be used: {e}. "
            "On Linux, install the udev rule described in the README and plug the badge in again."
        ) from e


def _upload(payload: bytes, device, progress, stop: threading.Event | None) -> None:
    config = device.get_active_configuration()
    interface = usb.util.find_descriptor(config, bInterfaceClass=3)  # HID; there may be a serial port, too
    if interface is None:
        raise RuntimeError("The badge offers no HID interface.")
    number = interface.bInterfaceNumber
    endpoint = usb.util.find_descriptor(
        interface,
        custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT,
    )
    if endpoint is None:
        raise RuntimeError("The badge's HID interface has no OUT endpoint.")
    try:
        detached = device.is_kernel_driver_active(number)
    except NotImplementedError:  # only Linux has kernel drivers to detach
        detached = False
    if detached:
        device.detach_kernel_driver(number)
    try:
        usb.util.claim_interface(device, number)
        for i in range(0, len(payload), PACKET):
            if stop and stop.is_set():
                raise Cancelled
            written = endpoint.write(payload[i : i + PACKET], timeout=2000)
            if written != PACKET:
                raise RuntimeError(f"The transfer stopped after {i + written} of {len(payload)} bytes.")
            if progress:
                progress(i + PACKET, len(payload))
            time.sleep(PACKET_DELAY)
    finally:
        usb.util.dispose_resources(device)
        if detached:
            with contextlib.suppress(usb.core.USBError):  # the badge may already have restarted
                device.attach_kernel_driver(number)
