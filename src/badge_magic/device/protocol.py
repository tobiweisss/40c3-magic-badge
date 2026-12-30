"""The badge's data format: the payload of messages that USB (usb.py) and Bluetooth (ble.py) send alike.

Verified on hardware: animation mode needs 48 px wide frames, of which the first 44 columns are visible.
"""

from dataclasses import dataclass
from datetime import datetime

from ..drawing.picture import H, W, Grid

FRAME_W = 48
MAX_BYTES = 8192
MAX_MESSAGES = 8
# Longer animations made the badge misbehave (blinking, no playback) in practice.
MAX_ANIMATION_FRAMES = 42
HEADER_BYTES = 64
PAD_TO = 64  # proven on hardware; 16-byte padding made uploads unreliable
FRAME_BYTES = FRAME_W // 8 * 11  # one animation frame in the bitmap

ANIMATION_MODE = 5  # the badge plays the frames of a message one after the other

# Percent -> header byte. The badge has one brightness for all messages.
BRIGHTNESS = {25: 0x30, 50: 0x20, 75: 0x10, 100: 0x00}

# Approximate animation fps per speed 1..8 for 48 px frames (lednamebadge docs).
ANIMATION_FPS = (1.2, 1.3, 2.0, 2.4, 2.8, 4.5, 7.5, 15.0)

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
    """One badge message: an animation. The badge's own scrolling, blinking and marquee are not used."""

    bitmap: bytes
    speed: int = 4  # 1..8

    @classmethod
    def animation(cls, frames: list[Grid], speed: int) -> "Message":
        return cls(grid_to_bitmap(frames_to_strip(frames)), speed)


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
        h[8 + i] = ((m.speed - 1) << 4) | ANIMATION_MODE
        n_cols = len(m.bitmap) // H
        h[16 + 2 * i], h[17 + 2 * i] = n_cols >> 8, n_cols & 0xFF
    now = datetime.now()
    h[38:44] = bytes([now.year % 100, now.month, now.day, now.hour, now.minute, now.second])
    buf = bytes(h) + b"".join(m.bitmap for m in messages)
    buf += bytes(payload_size(messages) - len(buf))
    if len(buf) > MAX_BYTES:
        raise ValueError(f"payload {len(buf)} B exceeds {MAX_BYTES} B")
    return buf
