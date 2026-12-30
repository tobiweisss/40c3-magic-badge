"""Clips that make their pictures by themselves: Matrix rain, a starfield, fireworks and an equalizer,
and the eyes and animals of creatures.py.

Every clip loops without a jump. Drops, stars and rockets appear at random moments on a circle of
`length` frames: what a particle shows only depends on its age, counted around that circle, so one
that is still on its way at the end of the clip carries on at its start. The bars of the equalizer
move with waves that fit a whole number of times into the clip.

Fireworks can also begin and end on a dark display: then no rocket goes past the end.

The same seed always makes the same pictures.
"""

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from .creatures import CREATURE_OPTIONS, CREATURES
from .protocol import H, W, Grid

Cell = tuple[int, int]

GENERATORS = ("matrix", "starfield", "fireworks", "equalizer", *CREATURES)
_AMOUNTS = ("few", "medium", "many")
_TEMPOS = ("slow", "medium", "fast")
# Sizes of the bursts of fireworks: each rocket takes one of them
_BURSTS = {"small": ("small",), "medium": ("medium",), "large": ("large",), "small_medium": ("small", "medium"),
           "medium_large": ("medium", "large"), "mixed": ("small", "medium", "large")}  # fmt: skip
# Settings by kind of generator: name -> (default, choices)
GENERATOR_OPTIONS = {
    "matrix": {"amount": ("medium", _AMOUNTS), "tempo": ("medium", _TEMPOS), "trail": ("medium", ("short", "medium", "long"))},
    "starfield": {"motion": ("warp", ("warp", "left", "right")), "amount": ("medium", _AMOUNTS), "tempo": ("medium", _TEMPOS)},
    "fireworks": {"amount": ("medium", _AMOUNTS), "tempo": ("medium", _TEMPOS), "size": ("medium", tuple(_BURSTS)),
                  "begin": ("running", ("running", "dark"))},
    "equalizer": {"bars": ("2", ("1", "2", "3", "4")), "tempo": ("medium", _TEMPOS), "peaks": ("on", ("on", "off"))},
    **CREATURE_OPTIONS,
}  # fmt: skip
_AMOUNT = {"few": 0.5, "medium": 1.0, "many": 2.0}
_TEMPO = {"slow": 0.5, "medium": 1.0, "fast": 2.0}


def options(c: dict, kind: str) -> dict[str, str]:
    """The settings of a generator clip, checked; missing ones have their default."""
    out = {}
    for key, (default, choices) in GENERATOR_OPTIONS[kind].items():
        value = str(c.get(key, default))
        if value not in choices:
            raise ValueError(f"unknown {key} {value!r}")
        out[key] = value
    return out


@dataclass
class _Particle:
    start: float  # the frame it appears in
    life: float  # frames until it is gone
    draw: Callable[[float, set[Cell]], None]  # adds its pixels at an age
    data: dict = field(default_factory=dict)


def _around(n: int, particles: list[_Particle], wrap: bool = True) -> list[set[Cell]]:
    """The pixels of each frame; a particle whose life goes past the end of the clip carries on at its start,
    or is cut off if `wrap` is off."""
    frames: list[set[Cell]] = [set() for _ in range(n)]
    for p in particles:
        for t in range(n):
            age = (t - p.start) % n if wrap else t - p.start
            while 0 <= age < p.life:
                p.draw(age, frames[t])
                age += n if wrap else p.life
    return frames


def _count(n: int, per_frame: float) -> int:
    return max(1, round(n * per_frame))


def _matrix(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
    trails = {"short": (2, 3), "medium": (3, 6), "long": (5, 9)}[o["trail"]]
    tempo = _TEMPO[o["tempo"]]
    particles = []
    for _ in range(_count(n, 0.45 * _AMOUNT[o["amount"]] * w / W)):
        x, speed, trail = rng.randrange(w), rng.choice((0.5, 0.75, 1.0)) * tempo, rng.randint(*trails)

        def draw(age, cells, x=x, speed=speed, trail=trail):
            head = int(age * speed) - 1
            cells.update((x, y) for y in range(head - trail + 1, head + 1) if 0 <= y < h)

        particles.append(_Particle(rng.uniform(0, n), (h + trail + 1) / speed, draw))
    return _around(n, particles)


def _starfield(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
    tempo, visible = _TEMPO[o["tempo"]], 9 * _AMOUNT[o["amount"]] * w / W
    particles = []
    if o["motion"] == "warp":
        cx, cy = (w - 1) / 2, (h - 1) / 2
        for _ in range(_count(n, visible / (12 / tempo))):
            # out of the middle to a point just beyond the edge, faster and faster
            edge = rng.uniform(0, 2 * (w + h))
            ex, ey = (edge, -1) if edge < w else (w, edge - w - 1) if edge < w + h else (2 * w + h - edge, h) if edge < 2 * w + h else (-1, 2 * (w + h) - edge)  # fmt: skip
            life = rng.uniform(8, 16) / tempo

            def draw(age, cells, ex=ex, ey=ey, life=life):
                for u in (age / life, age / life - 0.08) if age > 0.6 * life else (age / life,):  # a streak when fast
                    u = 0.12 + 0.88 * u * u
                    x, y = round(cx + (ex - cx) * u), round(cy + (ey - cy) * u)
                    if 0 <= x < w and 0 <= y < h:
                        cells.add((x, y))

            particles.append(_Particle(rng.uniform(0, n), life, draw))
    else:
        sign = -1 if o["motion"] == "left" else 1
        shown = 0.0  # frames in which stars are shown, together
        while shown < visible * n:
            y, speed = rng.randrange(h), rng.choice((0.25, 0.5, 1.0)) * tempo  # layers far away move slower
            life, start = (w + 2) / speed, 0.0
            if life > n:  # it would meet itself in the loop: it lights up on the way and goes out again
                life = rng.uniform(0.5, 0.9) * n
                start = rng.uniform(0, w + 2 - life * speed)

            def draw(age, cells, y=y, speed=speed, start=start):
                x = int(start + age * speed)
                for k in (0, 1) if speed >= 1 else (0,):  # fast ones draw a streak
                    xx = w - 1 - x + k if sign < 0 else x - k
                    if 0 <= xx < w:
                        cells.add((xx, y))

            particles.append(_Particle(rng.uniform(0, n), life, draw))
            shown += life
    return _around(n, particles)


def _fireworks(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
    tempo = _TEMPO[o["tempo"]]
    sizes = _BURSTS[o["size"]]
    gravity = 0.07 * tempo * tempo
    particles = []
    for _ in range(_count(n, _AMOUNT[o["amount"]] * tempo / 6)):
        x0, top = rng.randint(min(3, w - 1), max(0, w - 4)), rng.randint(min(1, h - 1), max(1, h // 3))
        rise = max(1.0, (h - 1 - top) / tempo)  # frames until it bursts
        size = rng.choice(sizes) if len(sizes) > 1 else sizes[0]
        sparks, (slow, fast) = {"small": (8, (0.4, 0.7)), "medium": (12, (0.6, 1.1)), "large": (18, (0.9, 1.5))}[size]
        burst = []
        for _ in range(sparks):
            angle, speed = rng.uniform(0, 2 * math.pi), rng.uniform(slow, fast) * tempo
            burst.append((math.cos(angle) * speed * 1.4, math.sin(angle) * speed, rng.uniform(5, 10) / tempo))

        def draw(age, cells, x0=x0, top=top, rise=rise, burst=burst):
            if age < rise:  # the rocket goes up
                cells.add((x0, round(h - 1 - (h - 1 - top) * age / rise)))
                return
            a = age - rise
            for vx, vy, dies in burst:  # sparks fly apart, fall, and go out one by one
                if a < dies:
                    x, y = round(x0 + vx * a), round(top + vy * a + gravity * a * a / 2)
                    if 0 <= x < w and 0 <= y < h:
                        cells.add((x, y))

        particles.append(_Particle(rng.uniform(0, n), rise + max(d for *_, d in burst), draw))
    if o["begin"] == "dark":
        for p in particles:  # all burnt out before the last frame, unless the clip is too short for that
            p.start = 1 + p.start / n * max(n - 2 - p.life, n / 3)
        first = min(particles, key=lambda p: p.start)
        first.start = 1.0  # do not wait for it
    return _around(n, particles, wrap=o["begin"] == "running")


def _equalizer(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
    width, tempo = int(o["bars"]), _TEMPO[o["tempo"]]
    count = (w + 1) // (width + 1)
    left = (w - (count * (width + 1) - 1)) // 2
    beats = max(1, round(n * tempo / 8))  # a whole number of beats, so the loop has no jump
    offset = rng.randrange(n)  # the beat does not always kick at the start

    def beat(t: int) -> float:
        return max(0.0, 1 - ((t + offset) * beats / n % 1) * 4)

    heights = []
    for i in range(count):
        low = 1 - i / max(1, count - 1)  # bass on the left: higher, and it kicks with the beat
        base = h * (0.25 + 0.25 * low)
        waves = [(h * rng.uniform(0.12, 0.25), max(1, round(n * tempo / rng.uniform(4, 10))), rng.uniform(0, 2 * math.pi)) for _ in range(2)]
        heights.append([max(0, min(h, round(base + h * 0.4 * low * beat(t) + sum(a * math.sin(2 * math.pi * f * t / n + p) for a, f, p in waves))))
                        for t in range(n)])  # fmt: skip
    peaks = [[0.0] * n for _ in range(count)]
    if o["peaks"] == "on":  # a dot that is pushed up by its bar and sinks slowly
        for i in range(count):
            p = 0.0
            for t in [*range(n)] * 3:  # around the loop until it settles
                p = max(float(heights[i][t]), p - 0.5)
                peaks[i][t] = p
    frames = []
    for t in range(n):
        cells = set()
        for i in range(count):
            x0 = left + i * (width + 1)
            top = h - heights[i][t]
            cells.update((x0 + k, y) for k in range(width) for y in range(top, h))
            peak = int(peaks[i][t])
            if peak >= heights[i][t] and 0 < peak < h:
                cells.update((x0 + k, h - 1 - peak) for k in range(width))
        frames.append(cells)
    return frames


_MAKE = {"matrix": _matrix, "starfield": _starfield, "fireworks": _fireworks, "equalizer": _equalizer, **CREATURES}


def generate(c: dict, length: int, inset: int) -> list[Grid]:
    """The frames of a generator clip, inside a playing field `inset` pixels from the edge of the display."""
    kind = c.get("effect", "matrix")
    if kind not in GENERATORS:
        raise ValueError(f"unknown effect {kind!r}")
    w, h = W - 2 * inset, H - 2 * inset
    rng = random.Random(f"{kind} {c.get('seed', '')}")
    frames = []
    for cells in _MAKE[kind](length, w, h, rng, options(c, kind)):
        grid = [[0] * W for _ in range(H)]
        for x, y in cells:
            grid[y + inset][x + inset] = 1
        frames.append(grid)
    return frames
