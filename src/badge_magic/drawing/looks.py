"""Looks: what the look lanes draw over the finished frames (border, inversion, blink), and a text's outline.

A look lane is a list of look segments, each from an edge of a block to an edge of a block (see timeline.py).
Animated looks run on smoothly as long as consecutive frames have the same look, also across the loop.

Each lane is declared once, in LANE_KINDS: the look its segments draw, how it is drawn, and whether a transition
that takes the looks along puts it into its pictures. The styles of each lane are named here too (BORDERS, INVERSIONS…);
the settings of the segments are declared in settings.LOOK_SETTINGS.
"""

from collections.abc import Callable
from typing import NamedTuple

from .picture import H, W, Grid, Pixels, blank


# ---------------------------------------------------------------- the look names; settings.LOOK_SETTINGS builds the settings from them
BORDERS = ("solid", "dashes", "blink")
# Names for certain moving dashes: their settings are the defaults of a segment with this style.
BORDER_PRESETS = {
    "ants": {"border_dash": 2, "border_gap": 2, "border_speed": 1},
    "chase": {"border_dash": 16, "border_gap": 37, "border_speed": 3.25},
}
BORDER_SIDES = ("top", "bottom", "left", "right")  # that solid and blinking borders can have
BORDER_DIRECTIONS = ("clockwise", "counterclockwise")
INVERSIONS = ("solid", "blink", "wipe")
LANES = ("border", "invert", "blink")


# ---------------------------------------------------------------- styles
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


Look = tuple  # the style of each lane in a frame, in the order of LANES; None: the lane draws nothing there


Phase = tuple[int, int]  # a frame's number in a run of frames with the same style, and the length of this run


# The styles take look segments as settings.parse_looks() returns them.
def border_style(seg: dict) -> Border | None:
    """The border a look segment draws."""
    style, sides = seg["style"], seg["border_sides"]
    if style == "dashes" or style in BORDER_PRESETS:
        speed = seg["border_speed"]
        return Border("dashes", seg["border_dash"], seg["border_gap"], -speed if seg["border_direction"] == "counterclockwise" else speed, sides=sides)
    if style == "blink":
        return Border(style, blink=seg["border_blink"], sides=sides)
    return Border(style, sides=sides) if style else None


def inversion_style(seg: dict) -> Inversion | None:
    style = seg["style"]
    period = {"blink": "invert_blink", "wipe": "invert_sweep"}.get(style)
    return Inversion(style, seg[period] if period else 0) if style else None


def blink_style(seg: dict) -> Blink:
    return Blink(seg["blink_every"])




# ---------------------------------------------------------------- where the looks are


def _anchor(seg: dict, key: str, spans: list[tuple[int, int]], total: int) -> int:
    """The frame at which a segment begins ("from") or ends ("to", exclusive): an edge of a block, shifted."""
    where = seg[key]
    if where is None:
        return 0 if key == "from" else total
    start, length = spans[where["block"]]
    return max(0, min(total, (start if where["edge"] == "start" else start + length) + where["offset"]))


def read_lanes(lanes: dict) -> dict[str, list[tuple[dict, object]]]:
    """The segments of each lane (as settings.parse_looks() returns them) with the look they draw."""
    return {lane: [(seg, LANE_KINDS[lane].style(seg)) for seg in lanes[lane]] for lane in LANES}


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
            for lane in LANES:
                if LANE_KINDS[lane].taken_along:
                    styles[lane][start : start + length] = [None] * length
    return list(zip(*(styles[lane] for lane in LANES)))


def taken_along(look: Look) -> Look:
    """What a transition that takes the looks along puts into its pictures of a frame with this look."""
    return tuple(style if LANE_KINDS[lane].taken_along else None for lane, style in zip(LANES, look))


def phases(looks: list[Look]) -> list[tuple[Phase, ...]]:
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


def dressed(picture: Grid, look: Look, phase: tuple[Phase, ...]) -> Grid:
    """Draw the looks into a picture, lane by lane in the order of LANES; `phase`: of each lane in this frame."""
    for lane, style, (frame, frames) in zip(LANES, look, phase):
        if style:
            picture = LANE_KINDS[lane].draw(picture, style, frame, frames)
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


# ---------------------------------------------------------------- the lanes
class Lane(NamedTuple):
    style: Callable[[dict], object]  # the look a segment draws, from its settings; None: nothing
    draw: Callable[[Grid, object, int, int], Grid]  # (picture, its look, frame, frames of the run of this look)
    taken_along: bool  # a transition that takes the looks along puts it into its pictures


LANE_KINDS = {
    "border": Lane(border_style, with_border, taken_along=True),
    "invert": Lane(inversion_style, inverted, taken_along=True),
    "blink": Lane(blink_style, lambda grid, blink, frame, frames: blinked(grid, blink.every, frame, frames), taken_along=False),
}
assert tuple(LANE_KINDS) == LANES, "every lane is declared, in the order in which it is drawn"

