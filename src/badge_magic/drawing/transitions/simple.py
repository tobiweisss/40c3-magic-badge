"""Wipe (with Pac-Man), push, morph, iris and flash."""

import math
import random

from ..picture import H, W, Grid, blank
from .common import ease, lit, mix


OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def _ways(direction: str) -> dict[tuple[int, int], tuple[int, int]]:
    """Of each pixel: how far along the direction of a wipe it lies, and where across it."""
    return {
        (x, y): {"left": (W - 1 - x, y), "right": (x, y), "up": (H - 1 - y, x), "down": (y, x)}[direction]
        for y in range(H) for x in range(W)
    }  # fmt: skip


def wipe(
    a: Grid, b: Grid, ts: list[float], direction: str, edge: str, front: str, clearance: int, rng: random.Random
) -> list[Grid]:
    """The new picture comes behind an edge that runs across the display. The edge can be drawn, as a line or as
    a solid shape, with `clearance` dark pixels on both sides."""
    size, breadth = (W, H) if direction in ("left", "right") else (H, W)
    behind, latest = {}, 0.0  # pixels that the edge goes until it reaches a pixel; how much later it arrives at most
    ways = _ways(direction)
    for y in range(H):
        for x in range(W):
            along, across = ways[x, y]
            late = 0.0
            if edge == "diagonal":
                late, latest = (across, H) if size == W else (across / 4, W / 4)
            elif edge == "jagged":
                depth = 2 if size == W else 1
                late, latest = abs(across % 4 - 2) * depth, 2 * depth
            elif edge == "soft":
                latest = size / 3
                late = rng.random() * latest
            elif edge in ("arrow", "chevron"):  # the tip leads in the middle, or the outer ends do
                slope = 2 if size == W else 1 / 3
                latest = (breadth - 1) / 2 * slope
                late = abs(across - (breadth - 1) / 2) * slope
                if edge == "chevron":
                    late = latest - late
            behind[x, y] = along + late
    if front == "hidden" or edge == "soft":
        when = {cell: way / (size + latest) for cell, way in behind.items()}
        return [mix(a, b, lambda x, y: when[x, y] < ease(t)) for t in ts]
    steep = size == W and edge != "straight" and edge != "diagonal"  # rows are far apart along the edge
    flat = front == "solid" and edge in ("arrow", "chevron", "jagged")  # filled up to a straight back
    if flat:
        thick = latest + (2 if edge == "arrow" else 3)
    else:
        thick = (4 if edge != "jagged" and steep else 2) if front == "line" else 4 if size == W else 3
    before = clearance * (2 if steep else 1)
    after = clearance if flat else before
    out = []
    for t in ts:
        reached = ease(t) * (before + size + latest * (not flat) + thick + after) - before
        frame = blank()
        for (x, y), way in behind.items():
            into = reached - way  # pixels that the edge has passed; negative ahead of it
            left = into - thick if not flat else reached - ways[x, y][0] - thick  # and that its back has passed
            if into <= -before:
                frame[y][x] = a[y][x]
            elif left >= after:
                frame[y][x] = b[y][x]
            else:
                frame[y][x] = int(into > 0 and left <= 0)
        out.append(frame)
    return out


def pacman(a: Grid, b: Grid, ts: list[float], direction: str, alternating: bool, clearance: int) -> list[Grid]:
    """Pac-Man eats the old picture and leaves the new one behind. Upwards and downwards there are four of them, side
    by side; `alternating` sends every other one the opposite way."""
    size = W if direction in ("left", "right") else H
    middle = (H - 1) // 2
    radius = middle if size == W else middle - 1  # side by side they need a gap
    reach = radius + 1.5 + clearance  # from its center to where nothing is seen of it any more
    ways = _ways(direction)
    if alternating and size == H:
        ways = {cell: (size - 1 - along if across // H % 2 else along, across) for cell, (along, across) in ways.items()}
    out = []
    for k, t in enumerate(ts):
        center = t * (size - 1 + 2 * reach) - reach
        mouth = (0.85, 0.4, 0.0, 0.4)[k % 4]  # how far it is open: pixels up and down per pixel ahead
        frame = blank()
        for (x, y), (along, across) in ways.items():
            u, v = along - center, across % H - middle
            away = math.hypot(u, v)
            if away <= radius + 0.4:
                eye, bite = abs(u - 0.5) <= 0.5 and v == 2 - radius, u > -0.5 and abs(v) < (u + 1) * mouth
                frame[y][x] = int(not eye and not bite)
            elif away > radius + 0.5 + clearance:  # the ring around it is dark
                frame[y][x] = (a if u > 0 else b)[y][x]
        out.append(frame)
    return out


def push(a: Grid, b: Grid, ts: list[float], direction: str) -> list[Grid]:
    out = []
    for t in ts:
        if direction in ("left", "right"):
            off = round(ease(t) * W)
            rows = [(ra + rb)[off : off + W] if direction == "left" else (rb + ra)[W - off : 2 * W - off]
                    for ra, rb in zip(a, b)]  # fmt: skip
        else:
            off = round(ease(t) * H)
            rows = (a + b)[off : off + H] if direction == "up" else (b + a)[H - off : 2 * H - off]
        out.append([row[:] for row in rows])
    return out


def morph(a: Grid, b: Grid, ts: list[float], path: str, one_by_one: bool) -> list[Grid]:
    """Lit pixels travel to their places in the new picture."""
    pa, pb = sorted(lit(a)), sorted(lit(b))
    m = max(len(pa), len(pb))
    pairs = [(pa[i * len(pa) // m], pb[i * len(pb) // m]) for i in range(m)]
    cx, cy, stretch = (W - 1) / 2, (H - 1) / 2, W / H
    out = []
    for t in ts:
        f = blank()
        for i, ((ax, ay), (bx, by)) in enumerate(pairs):
            # One by one, each pixel takes half of the time.
            e = ease(min(1, max(0, 2 * t - i / m))) if one_by_one else ease(t)
            x, y = ax + (bx - ax) * e, ay + (by - ay) * e
            if path == "arc":
                height = min((ay + by) / 2, 2 + math.hypot(bx - ax, by - ay) / 3)  # not above the display
                y -= 4 * height * e * (1 - e)
            elif path == "swirl":  # once around the middle, on an ellipse
                turn = 2 * math.pi * e
                dx, dy = x - cx, (y - cy) * stretch
                x = cx + dx * math.cos(turn) - dy * math.sin(turn)
                y = cy + (dx * math.sin(turn) + dy * math.cos(turn)) / stretch
            if 0 <= round(x) < W and 0 <= round(y) < H:
                f[round(y)][round(x)] = 1
        out.append(f)
    return out


def iris(a: Grid, b: Grid, ts: list[float], shape: str, closes: bool) -> list[Grid]:
    """A shape with the new picture opens, or one with the old picture closes."""
    cx, cy = (W - 1) / 2, (H - 1) / 2
    distance, largest = {
        "circle": (lambda dx, dy: math.hypot(dx, dy * 2), (math.hypot(cx, cy) + 1) * 1.2),
        "diamond": (lambda dx, dy: dx + 2 * dy, cx + 2 * cy),
        "rectangle": (lambda dx, dy: max(dx, dy * cx / cy), cx),
    }[shape]
    out = []
    for t in ts:
        size = (1 - ease(t) if closes else ease(t)) * largest
        out.append(mix(a, b, lambda x, y: (distance(abs(x - cx), abs(y - cy)) <= size) != closes))
    return out


def flash(a: Grid, b: Grid, n: int, flashes: str) -> list[Grid]:
    def inverse(g: Grid) -> Grid:
        return [[1 - v for v in row] for row in g]

    if flashes == "classic":
        sequence = [inverse(a), blank(), inverse(b)]
        return [sequence[i % 3] for i in range(n)]
    parts = 2 * min(int(flashes), (n + 1) // 2) - 1  # inverted, normal, inverted, ...
    out = []
    for i in range(n):
        picture = a if 2 * i + 1 < n else b
        out.append(picture if i * parts // n % 2 else inverse(picture))
    return out
