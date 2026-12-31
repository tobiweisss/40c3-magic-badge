"""An equalizer: bars that move with waves fitting a whole number of times into the block."""

import math
import random

from .shapes import TEMPO as _TEMPO
from .shapes import Cell


def make(n: int, w: int, h: int, rng: random.Random, o: dict) -> list[set[Cell]]:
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
