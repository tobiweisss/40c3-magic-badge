"""Badge wire format and BLE upload.

Verified on hardware: animation mode needs 48 px wide frames, of which the first 44
columns are visible, and BLE writes must be paced ~120 ms per 16-byte chunk or the badge drops data.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime

from bleak import BleakClient, BleakScanner

W, H = 44, 11
FRAME_W = 48
MAX_BYTES = 8192
MAX_MESSAGES = 8
# Longer animations made the badge misbehave (blinking, no playback) in practice.
MAX_ANIMATION_FRAMES = 42
CHUNK = 16
CHUNK_DELAY = 0.12
HEADER_BYTES = 64
PAD_TO = 64  # proven on hardware; 16-byte padding made uploads unreliable
FRAME_BYTES = FRAME_W // 8 * 11  # one animation frame in the bitmap

SERVICE_UUID = "0000fee0-0000-1000-8000-00805f9b34fb"
CHAR_UUID = "0000fee1-0000-1000-8000-00805f9b34fb"

MODES = {
    "left": 0, "right": 1, "up": 2, "down": 3, "fixed": 4,
    "animation": 5, "snowflake": 6, "picture": 7, "laser": 8,
}  # fmt: skip

# Percent -> header byte. The badge has one brightness for all messages.
BRIGHTNESS = {25: 0x30, 50: 0x20, 75: 0x10, 100: 0x00}

# Approximate animation fps per speed 1..8 for 48 px frames (lednamebadge docs).
ANIMATION_FPS = (1.2, 1.3, 2.0, 2.4, 2.8, 4.5, 7.5, 15.0)
# Columns per second of the badge's own scroll effects, timed on real badges: speeds 1, 3, 5, 7 (and roughly 8) by
# https://github.com/nghorbani/led-badge, 4 and 6 by https://github.com/dlehmann/ledbadge; 2 lies in between.
SCROLL_PPS = (5.2, 7.5, 10.6, 13, 19.3, 30, 45.7, 95)

Grid = list[list[int]]
log = logging.getLogger("badge")


def grid_to_bitmap(grid: Grid) -> bytes:
    """Arbitrary-width 11-row image -> 8 px column blocks, MSB = leftmost pixel."""
    width = len(grid[0])
    out = bytearray()
    for col in range((width + 7) // 8):
        for y in range(H):
            byte = 0
            for bit in range(8):
                x = col * 8 + bit
                if x < width and grid[y][x]:
                    byte |= 1 << (7 - bit)
            out.append(byte)
    return bytes(out)


def frames_to_strip(frames: list[Grid]) -> Grid:
    """44 px frames -> one strip of 48 px frames; the badge does not show the last 4 columns."""
    strip = [[0] * (len(frames) * FRAME_W) for _ in range(H)]
    for i, frame in enumerate(frames):
        for y in range(H):
            for x in range(W):
                strip[y][i * FRAME_W + x] = frame[y][x]
    return strip


def bitmap_bytes(width: int) -> int:
    """Size of an image of this width in the bitmap (8 px column blocks)."""
    return -(-width // 8) * H


def payload_size(messages: list["Message"]) -> int:
    """Exact size of build_payload(messages), padding included."""
    data = HEADER_BYTES + sum(len(m.bitmap) for m in messages)
    return data + -data % PAD_TO


def animation_frames_that_fit(other_bytes: int = 0) -> int:
    """Animation frames that fit into the memory next to `other_bytes` of other bitmaps."""
    return (MAX_BYTES - HEADER_BYTES - other_bytes) // FRAME_BYTES


def data_length(payload: bytes) -> int:
    """Header + announced bitmap bytes; what follows is padding the badge may not wait for."""
    cols = sum((payload[16 + 2 * i] << 8) | payload[17 + 2 * i] for i in range(MAX_MESSAGES))
    return HEADER_BYTES + cols * H


@dataclass
class Message:
    bitmap: bytes
    mode: int = MODES["left"]
    speed: int = 4  # 1..8
    blink: bool = False
    marquee: bool = False

    @classmethod
    def animation(cls, frames: list[Grid], speed: int, blink: bool = False) -> "Message":
        return cls(grid_to_bitmap(frames_to_strip(frames)), MODES["animation"], speed, blink)


def build_payload(messages: list[Message], brightness: int = 100) -> bytes:
    if not 1 <= len(messages) <= MAX_MESSAGES:
        raise ValueError(f"need 1..{MAX_MESSAGES} messages")
    h = bytearray(HEADER_BYTES)
    h[0:4] = b"wang"
    if brightness not in BRIGHTNESS:
        raise ValueError(f"brightness must be one of {', '.join(map(str, BRIGHTNESS))}")
    h[5] = BRIGHTNESS[brightness]
    for i, m in enumerate(messages):
        if not 1 <= m.speed <= 8:
            raise ValueError("speed must be 1..8")
        h[6] |= m.blink << i
        h[7] |= m.marquee << i
        h[8 + i] = ((m.speed - 1) << 4) | m.mode
        n_cols = len(m.bitmap) // H
        h[16 + 2 * i], h[17 + 2 * i] = n_cols >> 8, n_cols & 0xFF
    now = datetime.now()
    h[38:44] = bytes([now.year % 100, now.month, now.day, now.hour, now.minute, now.second])
    buf = bytes(h) + b"".join(m.bitmap for m in messages)
    buf += bytes(payload_size(messages) - len(buf))
    if len(buf) > MAX_BYTES:
        raise ValueError(f"payload {len(buf)} B exceeds {MAX_BYTES} B")
    return buf


def is_badge(device, advertisement) -> bool:
    """Whether a Bluetooth device is a badge. Never match "LED_BLE…": those are other people's devices."""
    return (device.name or "").upper().startswith("LSLED") or SERVICE_UUID in advertisement.service_uuids


async def find_badge(timeout: float = 15, address: str | None = None):
    """Wait until the badge advertises (it only does so briefly after a button press)."""
    if address:
        return await BleakScanner.find_device_by_address(address, timeout=timeout)
    return await BleakScanner.find_device_by_filter(is_badge, timeout=timeout)


async def upload(payload: bytes, target, progress=None, attempts: int = 2) -> None:
    """Upload, reconnecting and restarting from byte 0 if the link drops."""
    for attempt in range(attempts):
        sent = [0]

        def track(done: int, total: int):
            sent[0] = done
            if progress:
                progress(done, total)

        try:
            return await _upload_once(payload, target, track)
        except Exception as e:
            if sent[0] >= data_length(payload):
                # All real data went out; the badge drops the link once it has it all.
                log.info("link dropped after all data was sent (%s); treating as success", e)
                return
            log.warning("upload attempt %d failed after %d/%d bytes: %s", attempt + 1, sent[0], len(payload), e)
            if attempt == attempts - 1:
                raise
            await asyncio.sleep(1.0)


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
