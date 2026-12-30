"""Looks: what the look lanes draw over the finished frames (border, inversion, blink), and a text's outline.

A look lane is a list of look segments, each from an edge of a block to an edge of a block (see timeline.py).
Animated looks run on smoothly as long as consecutive frames have the same look, also across the loop.
"""

from typing import NamedTuple

from .picture import H, W, Grid, Pixels, blank
from .settings import RANGES, choice, number


# ---------------------------------------------------------------- styles


BORDERS = ("solid", "dashes", "blink")


# Names for certain moving dashes; settings of the look take precedence.
BORDER_PRESETS = {
    "ants": {"border_dash": 2, "border_gap": 2, "border_speed": 1},
    "chase": {"border_dash": 16, "border_gap": 37, "border_speed": 3.25},
}


BORDER_SIDES = ("top", "bottom", "left", "right")  # that solid and blinking borders can have


BORDER_DIRECTIONS = ("clockwise", "counterclockwise")


INVERSIONS = ("solid", "blink", "wipe")


# Settings of look segments: lengths in pixels, border_speed in pixels per frame, the rest in frames per blink or sweep.
LOOK_DEFAULTS = {"border_dash": 2, "border_gap": 2, "border_speed": 1, "border_direction": "clockwise", "border_blink": 8,
                 "border_sides": list(BORDER_SIDES),
                 "invert_blink": 8, "invert_sweep": 32, "blink_every": 8}  # fmt: skip


LANES = ("border", "invert", "blink")


EDGES = ("start", "end")  # where an end of a look segment is attached to its block


class Border(NamedTuple):
    """A line around the display. Settings that its style does not use are 0, so equal borders look the same."""

    style: str
    dash: int = 0  # lengths in pixels
    gap: int = 0
    speed: float = 0  # pixels per frame, clockwise; negative: counterclockwise
    blink: int = 0  # frames from one blink to the next
    sides: tuple[str, ...] = BORDER_SIDES  # in this order; the picture stays visible at the other ones


class Inversion(NamedTuple):
    style: str
    period: int = 0  # frames from one blink or sweep to the next


class Blink(NamedTuple):
    every: int  # frames from one blink to the next


Look = tuple[Border | None, Inversion | None, Blink | None]  # one per lane


Phase = tuple[int, int]  # a frame's number in a run of frames with the same style, and the length of this run


def border_style(seg: dict) -> Border | None:
    """The border a look segment draws."""
    style = choice(seg, "style", (*BORDERS, *BORDER_PRESETS))
    seg = LOOK_DEFAULTS | BORDER_PRESETS.get(style, {}) | seg
    if style == "dashes" or style in BORDER_PRESETS:
        direction = choice(seg, "border_direction", BORDER_DIRECTIONS)
        speed = number(seg, "border_speed", 1, *RANGES["border_speed"], integer=False)
        dash, gap = (number(seg, k, LOOK_DEFAULTS[k], *RANGES[k]) for k in ("border_dash", "border_gap"))
        return Border("dashes", dash, gap, -speed if direction == "counterclockwise" else speed, sides=_border_sides(seg))
    if style == "blink":
        return Border(style, blink=number(seg, "border_blink", 8, *RANGES["border_blink"]), sides=_border_sides(seg))
    return Border(style, sides=_border_sides(seg)) if style else None


def _border_sides(seg: dict) -> tuple[str, ...]:
    sides = seg["border_sides"]
    if not isinstance(sides, list) or any(side not in BORDER_SIDES for side in sides):
        raise ValueError(f"border_sides must be a list of {', '.join(BORDER_SIDES)}")
    return tuple(side for side in BORDER_SIDES if side in sides)


def inversion_style(seg: dict) -> Inversion | None:
    style = choice(seg, "style", INVERSIONS)
    period = {"blink": "invert_blink", "wipe": "invert_sweep"}.get(style)
    return Inversion(style, number(seg, period, LOOK_DEFAULTS[period], *RANGES[period]) if period else 0) if style else None


def blink_style(seg: dict) -> Blink:
    return Blink(number(seg, "blink_every", 8, *RANGES["blink_every"]))


LANE_STYLES = {"border": border_style, "invert": inversion_style, "blink": blink_style}


# ---------------------------------------------------------------- where the looks are


def _anchor(seg: dict, key: str, spans: list[tuple[int, int]], total: int) -> int:
    """The frame at which a segment begins ("from") or ends ("to", exclusive): an edge of a block, shifted."""
    where = seg.get(key)
    if where is None:
        return 0 if key == "from" else total
    if not isinstance(where, dict):
        raise ValueError(f"a look segment's {key} must be an object")
    i = number(where, "block", -1, -1, len(spans))
    if not 0 <= i < len(spans):  # the editor leaves such an end out when it opens the show
        raise ValueError(f"a look segment's {key} must name one of the {len(spans)} blocks")
    start, length = spans[i]
    edge = choice(where, "edge", EDGES) if "edge" in where else ("start" if key == "from" else "end")
    return max(0, min(total, (start if edge == "start" else start + length) + number(where, "offset", 0, *RANGES["offset"])))


def read_lanes(lanes) -> dict[str, list[tuple[dict, object]]]:
    """The segments of each lane with the look they draw, checked."""
    if not isinstance(lanes, dict) or set(lanes) - set(LANES):
        raise ValueError(f"looks must have the lanes {', '.join(LANES)}")
    out: dict[str, list[tuple[dict, object]]] = {}
    for lane in LANES:
        segments = lanes.get(lane) or []
        if not isinstance(segments, list) or not all(isinstance(seg, dict) for seg in segments):
            raise ValueError(f"the {lane} lane must be a list of segments")
        out[lane] = [(seg, LANE_STYLES[lane](seg)) for seg in segments]
    return out


def frame_looks(lanes: dict, spans: list[tuple[int, int]], total: int, taking: list[bool]) -> list[Look]:
    """The look of each frame: what the lanes draw there. `spans` are where the blocks are, (start, length);
    `taking` tells for each block whether it takes the looks along into its own pictures."""
    styles: dict[str, list] = {lane: [None] * total for lane in LANES}
    for lane, segments in lanes.items():
        for seg, style in segments:
            for f in range(_anchor(seg, "from", spans, total), _anchor(seg, "to", spans, total)):
                styles[lane][f] = style
    for (start, length), takes in zip(spans, taking):
        if takes:  # its pictures have the looks already
            for lane in ("border", "invert"):
                styles[lane][start : start + length] = [None] * length
    return list(zip(*(styles[lane] for lane in LANES)))


def phases(looks: list[Look]) -> list[tuple[Phase, Phase, Phase]]:
    """The phase of each lane in each frame."""
    return list(zip(*(_phases([look[k] for look in looks]) for k in range(len(LANES)))))


def _phases(styles: list) -> list[Phase]:
    """Animated looks run on smoothly as long as consecutive frames have the same style, also across the loop."""
    n = len(styles)
    # Start where the style changes, so a style that is used at the end and at the beginning runs on, too.
    first = next((i for i in range(n) if styles[i] != styles[i - 1]), 0)
    out: list[Phase] = [(0, 1)] * n
    i = 0
    while i < n:
        length = 1
        while i + length < n and styles[(first + i + length) % n] == styles[(first + i) % n]:
            length += 1
        for k in range(length):
            out[(first + i + k) % n] = k, length
        i += length
    return out


def dressed(picture: Grid, look: Look, phase: tuple[Phase, Phase, Phase]) -> Grid:
    """Draw the looks into a picture; `phase`: of each lane in this frame."""
    border, inversion, blink = look
    if border:
        picture = with_border(picture, border, *phase[0])
    if inversion:
        picture = inverted(picture, inversion, *phase[1])
    if blink:
        picture = blinked(picture, blink.every, *phase[2])
    return picture


# ---------------------------------------------------------------- drawing


def _dash(position: float, period: float, frame: int, frames: int, share: float = 0.5) -> bool:
    """A moving dashed line. It moves by about a pixel per frame, and by whole periods per loop, so it is seamless."""
    periods = max(1, round(frames / period))
    return (position / period - periods * frame / frames) % 1 < share


def _blink(frame: int, frames: int, every: int) -> bool:
    """Whether something that blinks about every `every` frames, but a whole number of times per loop, is on."""
    return _dash(0, every, frames - frame, frames)


RING = (
    [(x, 0) for x in range(W - 1)]
    + [(W - 1, y) for y in range(H - 1)]
    + [(x, H - 1) for x in range(W - 1, 0, -1)]
    + [(0, y) for y in range(H - 1, 0, -1)]
)  # the outermost pixels, clockwise


SIDE_PIXELS = {
    "top": {(x, 0) for x in range(W)},
    "bottom": {(x, H - 1) for x in range(W)},
    "left": {(0, y) for y in range(H)},
    "right": {(W - 1, y) for y in range(H)},
}


def outline(picture: Pixels, style: str, frame: int, frames: int, blink: int = 8) -> Pixels:
    """Replace the letters by a line around them."""
    if style == "blink" and not _blink(frame, frames, blink):
        return picture
    line = {(x + dx, y + dy) for x, y in picture for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - picture
    if style == "ants":
        return {(x, y) for x, y in line if _dash(x + y, 8, frame, frames, share=0.75)}
    return line


def _moving_dashes(border: Border, frame: int, frames: int) -> Pixels:
    """The lit part of the ring: a whole number of dashes, which move by whole periods per loop."""
    count = max(1, round(len(RING) / (border.dash + border.gap)))
    period, share = len(RING) / count, border.dash / (border.dash + border.gap)
    turns = max(1, round(abs(border.speed) * frames / period)) if border.speed else 0
    moved = (turns if border.speed > 0 else -turns) * frame / frames
    # The tiny offset keeps rounding errors from changing the length of a dash.
    return {p for i, p in enumerate(RING) if (i / period - moved + 1e-9) % 1 < share}


def with_border(grid: Grid, border: Border, frame: int, frames: int) -> Grid:
    """Draw a line around the display. The badge's own marquee would restart with every message of a split show."""
    line = set().union(*(SIDE_PIXELS[side] for side in border.sides))
    if border.style == "solid":
        lit = line
    elif border.style == "blink":
        lit = line if _blink(frame, frames, border.blink) else set()
    else:
        lit = _moving_dashes(border, frame, frames)
    out = [row[:] for row in grid]
    for x, y in line:
        out[y][x] = int((x, y) in lit)
    return out


def blinked(grid: Grid, every: int, frame: int, frames: int) -> Grid:
    """Dark about every `every` frames, a whole number of times per run of frames."""
    return blank() if _blink(frame, frames, every) else grid


def inverted(grid: Grid, inversion: Inversion, frame: int, frames: int) -> Grid:
    """Swap lit and dark pixels: always, now and then, or in a band that sweeps across the display."""
    if inversion.style == "blink" and not _blink(frame, frames, inversion.period):
        return grid
    left, right = 0, W
    if inversion.style == "wipe":
        right = 2 * W * (frame * max(1, round(frames / inversion.period)) / frames % 1)
        left = right - W
    return [[1 - v if left <= x < right else v for x, v in enumerate(row)] for row in grid]
