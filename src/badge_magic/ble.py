"""Bluetooth upload. The badge is only visible for a short time after its button is pressed.

Verified on hardware: writes must be paced ~120 ms per 16-byte chunk or the badge drops data.
"""

import asyncio
import logging

from bleak import BleakClient, BleakScanner

from .protocol import data_length

CHUNK = 16
CHUNK_DELAY = 0.12
SERVICE_UUID = "0000fee0-0000-1000-8000-00805f9b34fb"
CHAR_UUID = "0000fee1-0000-1000-8000-00805f9b34fb"

log = logging.getLogger("badge")


def is_badge(device, advertisement) -> bool:
    """Whether a Bluetooth device is a badge. Never match "LED_BLE…": those are other people's devices."""
    return (device.name or "").upper().startswith("LSLED") or SERVICE_UUID in advertisement.service_uuids


async def find_badge(timeout: float = 15, address: str | None = None):
    """Wait until the badge advertises (it only does so briefly after a button press)."""
    if address:
        return await BleakScanner.find_device_by_address(address, timeout=timeout)
    return await BleakScanner.find_device_by_filter(is_badge, timeout=timeout)


async def upload(payload: bytes, target, progress=None) -> None:
    """Upload once. A link that drops after all real data went out counts as success: the badge drops it as soon
    as it has everything. Trying again after a drop is up to the caller (see uploader.py)."""
    sent = [0]

    def track(done: int, total: int):
        sent[0] = done
        if progress:
            progress(done, total)

    try:
        await _upload_once(payload, target, track)
    except Exception as e:
        if sent[0] < data_length(payload):
            log.warning("upload failed after %d/%d bytes: %s", sent[0], len(payload), e)
            raise
        log.info("link dropped after all data was sent (%s); treating as success", e)


async def _upload_once(payload: bytes, target, progress=None) -> None:
    """Write payload in paced 16-byte chunks. target: BLEDevice or address."""
    async with BleakClient(target) as client:
        await asyncio.sleep(0.3)  # the official app also waits before writing
        for i in range(0, len(payload), CHUNK):
            padding_only = i >= data_length(payload)
            for attempt in range(3):
                try:
                    await client.write_gatt_char(CHAR_UUID, payload[i : i + CHUNK], response=True)
                    break
                except Exception as e:
                    if padding_only or attempt == 2:
                        raise RuntimeError(f"write failed at byte {i}/{len(payload)}: {e}") from e
                    await asyncio.sleep(0.2)
            if progress:
                progress(min(i + CHUNK, len(payload)), len(payload))
            await asyncio.sleep(CHUNK_DELAY)
        await asyncio.sleep(0.3)


async def visible_badges(timeout: float) -> list[dict]:
    """The badges that advertise now, strongest signal first. Raises if Bluetooth cannot be used."""
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    devices = [{"address": d.address, "name": d.name or ad.local_name, "rssi": ad.rssi} for d, ad in found.values() if is_badge(d, ad)]
    return sorted(devices, key=lambda d: -(d["rssi"] or -999))
