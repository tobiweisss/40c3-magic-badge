"""Matrix rain, a starfield and fireworks: particles that appear at random moments on a circle of `length` frames."""

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from ..picture import W
from .shapes import TEMPO as _TEMPO
from .shapes import Cell


AMOUNTS = ("few", "medium", "many")
# Sizes of the bursts of fireworks: each rocket takes one of them
BURSTS = {"small": ("small",), "medium": ("medium",), "large": ("large",), "small_medium": ("small", "medium"),
          "medium_large": ("medium", "large"), "mixed": ("small", "medium", "large")}  # fmt: skip
_AMOUNT = {"few": 0.5, "medium": 1.0, "many": 2.0}


@dataclass
class _Particle:
    start: float  # the frame it appears in
    life: float  # frames until it is gone
    draw: Callable[[float, set[Cell]], None]  # adds its pixels at an age
    data: dict = field(default_factory=dict)


def _around(n: int, particles: list[_Particle], wrap: bool = True) -> list[set[Cell]]:
    """The pixels of each frame; a particle whose life goes past the end of the block carries on at its start,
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


def matrix(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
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


def starfield(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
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


def fireworks(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
    tempo = _TEMPO[o["tempo"]]
    sizes = BURSTS[o["size"]]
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
        for p in particles:  # all burnt out before the last frame, unless the block is too short for that
            p.start = 1 + p.start / n * max(n - 2 - p.life, n / 3)
        first = min(particles, key=lambda p: p.start)
        first.start = 1.0  # do not wait for it
    return _around(n, particles, wrap=o["begin"] == "running")
