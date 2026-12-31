"""Getting a payload onto the badge: the single place for the upload policy.

`upload_to_badge` chooses the connection, waits for the badge, retries and reports progress;
the web app and the CLI only show its events. The badge is reached through a transport:

- USB: plugged in or not, no waiting, no retries needed.
- Bluetooth: the badge is only visible for a short time after its button is pressed. When the
  link drops it leaves Bluetooth mode, so every retry round waits for a fresh button press
  instead of reconnecting blindly.

Events are dicts that the web app receives as they are. All of them are made by the functions below:

    {"type": "waiting", "seconds": 30, "reason": None | str, "round": 1, "rounds": 3}
    {"type": "connecting", "via": "usb" | "ble", "address": str | None}
    {"type": "progress", "sent": 320, "total": 2048, "secondsLeft": 14}
    {"type": "done", "bytes": 2048}  the last one: the badge has the show
    {"type": "cancelled"}            the last one
    {"type": "error", "message": str}  the last one, with a message for people

upload_to_badge() sends the first three. It ends normally when it is done, raises UploadError with a
message for people, and raises asyncio.CancelledError when cancelled; its caller reports that.
"""

import asyncio
import logging
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from . import ble, usb

log = logging.getLogger("badge")

Event = dict[str, Any]
CONNECTIONS = ("auto", "usb", "ble")


class UploadError(Exception):
    """The upload failed; the message says what to do."""


# ---------------------------------------------------------------- events
def waiting(seconds: float, reason: str | None, round: int, rounds: int) -> Event:
    return {"type": "waiting", "seconds": seconds, "reason": reason, "round": round, "rounds": rounds}


def connecting(via: str, address: str | None) -> Event:
    return {"type": "connecting", "via": via, "address": address}


def progress(sent: int, total: int, seconds_left: int) -> Event:
    return {"type": "progress", "sent": sent, "total": total, "secondsLeft": seconds_left}


def done(size: int) -> Event:
    return {"type": "done", "bytes": size}


def cancelled() -> Event:
    return {"type": "cancelled"}


def failed(message: str) -> Event:
    return {"type": "error", "message": message}


class Transport(Protocol):
    via: str
    seconds_per_byte: float

    async def find(self, timeout: float, address: str | None) -> Any | None:
        """The badge, or None if it does not show up within `timeout` seconds."""

    async def send(self, device: Any, payload: bytes, progress: Callable[[int, int], None]) -> None:
        """Send the payload. Raises on failure; stops cleanly when the task is cancelled."""


class UsbTransport:
    via = "usb"
    seconds_per_byte = usb.PACKET_DELAY / usb.PACKET

    async def find(self, timeout: float = 0, address: str | None = None):
        """The badge connected by USB, or None (also if USB cannot be used at all)."""
        try:
            return await asyncio.to_thread(usb.find)
        except Exception as e:
            log.warning("USB search failed: %s", e)
            return None

    async def send(self, device, payload: bytes, progress) -> None:
        loop, stop = asyncio.get_running_loop(), threading.Event()

        def from_thread(sent: int, total: int):
            loop.call_soon_threadsafe(progress, sent, total)

        job = asyncio.create_task(asyncio.to_thread(usb.upload, payload, device, from_thread, stop))
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            stop.set()
            await asyncio.gather(job, return_exceptions=True)  # the badge is free again only when the thread ends
            raise


class BleTransport:
    via = "ble"
    seconds_per_byte = (ble.CHUNK_DELAY + 0.01) / ble.CHUNK  # pacing plus the time of a write

    async def find(self, timeout: float, address: str | None):
        return await ble.find_badge(timeout=timeout, address=address)

    async def send(self, device, payload: bytes, progress) -> None:
        await ble.upload(payload, device, progress)


async def find_badges(timeout: float = 6.0) -> dict:
    """Badges in reach: whether one is connected by USB, and those that are visible over Bluetooth."""
    result = {"usb": await UsbTransport().find() is not None, "bluetooth": [], "bluetoothError": None}
    try:
        return result | {"bluetooth": await ble.visible_badges(min(timeout, 20))}
    except Exception as e:
        log.warning("scan failed: %s", e)
        return result | {"bluetoothError": f"Bluetooth is not available ({e}). Is it switched on?"}


@dataclass
class Policy:
    wait_for_badge: float = 30  # seconds per Bluetooth round
    rounds: int = 3
    retry_pause: float = 3.0  # lets BlueZ tear down the dropped link; rescanning at once never found the badge


_lock = asyncio.Lock()


async def upload_to_badge(
    payload: bytes,
    connection: str = "auto",
    address: str | None = None,
    on_event: Callable[[Event], None] = lambda event: None,
    *,
    usb_transport: Transport | None = None,
    ble_transport: Transport | None = None,
    policy: Policy = Policy(),
) -> None:
    """Upload over USB if the badge is plugged in (unless connection is "ble"), else over Bluetooth."""
    if connection not in CONNECTIONS:
        raise UploadError(f"unknown connection {connection!r}")
    if _lock.locked():
        raise UploadError("Another upload is still running. Wait a moment and try again.")
    usb_t, ble_t = usb_transport or UsbTransport(), ble_transport or BleTransport()
    async with _lock:
        if connection != "ble":
            device = await usb_t.find(0, None)
            if device is not None:
                log.info("found the badge on USB")
                on_event(connecting(usb_t.via, None))
                try:
                    await usb_t.send(device, payload, _progress(on_event, usb_t))
                except asyncio.CancelledError:
                    log.info("upload cancelled")
                    raise
                except Exception as e:
                    log.warning("USB upload failed: %s", e)
                    raise UploadError(str(e)) from e
                log.info("uploaded %d bytes over USB", len(payload))
                return
            if connection == "usb":
                raise UploadError("No badge found on USB. Connect it with a USB data cable and try again.")
        await _bluetooth(payload, address, on_event, ble_t, policy)


def _progress(on_event: Callable[[Event], None], transport: Transport) -> Callable[[int, int], None]:
    def report(sent: int, total: int):
        on_event(progress(sent, total, math.ceil((total - sent) * transport.seconds_per_byte)))

    return report


async def _bluetooth(payload: bytes, address, on_event, transport: Transport, policy: Policy) -> None:
    reason = None
    for rnd in range(1, policy.rounds + 1):
        if reason:
            await asyncio.sleep(policy.retry_pause)
        on_event(waiting(policy.wait_for_badge, reason, rnd, policy.rounds))
        log.info("round %d: waiting up to %d s for the badge", rnd, policy.wait_for_badge)
        try:
            device = await transport.find(policy.wait_for_badge, address)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("scan failed")
            raise UploadError(f"Bluetooth scan failed: {e}. Is Bluetooth switched on?") from e
        if device is None:
            log.warning("round %d: badge not seen within %d s", rnd, policy.wait_for_badge)
            raise UploadError(
                f"The badge did not show up within {policy.wait_for_badge:g} s. Press its button "
                "until the Bluetooth symbol appears, then try again."
            )
        log.info("round %d: found %s, connecting", rnd, device.address)
        on_event(connecting(transport.via, device.address))
        try:
            await transport.send(device, payload, _progress(on_event, transport))
        except asyncio.CancelledError:
            log.info("upload cancelled")
            raise
        except Exception as e:
            log.warning("round %d: upload failed: %s", rnd, e)
            reason = "The badge dropped the connection. Press its button again to retry."
            continue
        log.info("uploaded %d bytes to %s", len(payload), device.address)
        return
    raise UploadError(
        f"The badge dropped the connection {policy.rounds} times. Move it closer to the "
        "computer, press its button and try again."
    )
