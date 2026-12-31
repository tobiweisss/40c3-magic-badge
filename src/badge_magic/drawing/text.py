"""The frames of a text block: its letters, laid out in a font, and how they move.

Pictures are sets of lit pixels (x, y) here, which may lie outside the display while something moves in or out.
Functions that need randomness take a seeded generator, so the same show always gives the same frames.
"""

import math
import random

from . import glitches
from .font import render_letters
from .looks import outline
from .picture import H, W, Grid, Pixels, hop, join, middle, shifted, to_grid
from .seeds import rng as seeded


# ---------------------------------------------------------------- layout


def _letters(c: dict, text: str, room: int | None = None) -> tuple[list[Pixels], int]:
    """Lit pixels of each letter and the width of the text. An automatic gap makes outlined letters fit into `room`."""
    if c["gap"] is not None:
        letters, width = render_letters(text, c["font"], c["gap"])
    else:
        for gap in (3, 2, 1) if c["outline"] else (1,):
            letters, width = render_letters(text, c["font"], gap)
            if room is None or width <= room:
                break
    return [shifted(letter, 0, -c["raise"]) for letter in letters], width


def _centered(c: dict, text: str, room: int | None) -> tuple[list[Pixels], int, int]:
    """The letters in the middle of the display, and the text's first column and the one after its last."""
    letters, width = _letters(c, text, room)
    left = (W - width) // 2
    return [shifted(letter, left) for letter in letters], left, left + width


def _two_lines(c: dict, texts: list[str], room: int | None) -> tuple[list[Pixels], int, int]:
    """Two centered lines of the small font. They fill the display exactly, with one row between them."""
    c = {**c, "font": "small", "raise": 0}
    (upper, *a), (lower, *b) = (_centered(c, text, room) for text in texts)
    return [shifted(p, 0, -3) for p in upper] + [shifted(p, 0, 3) for p in lower], min(a[0], b[0]), max(a[1], b[1])


def frames(c: dict, margin: int) -> list[Grid]:
    """The frames of a text block as settings.parse_block() returns it, in a playing field `margin` pixels in from
    the edge (for the motions that keep the letters on the ground)."""
    motion, second, style = c["motion"], c["second"], c["outline"]
    texts = [c["text"], c["text2"]]
    room = None if motion == "scroll_through" else W - 2
    if second == "line":
        c, style = {**c, "outline": None}, None  # no room for an outline
        arranged = [_two_lines(c, texts, room)]
        if motion != "typewriter":
            arranged[0][0].sort(key=lambda letter: min(letter))  # both lines move together
    else:
        arranged = [_centered(c, text, room) for text in (texts if second else texts[:1])]
    letters = [a[0] for a in arranged]  # of each text that takes turns
    left, right = min(a[1] for a in arranged), max(a[2] for a in arranged)
    whole = [join(ls) for ls in letters]
    around = 1 if style else 0
    inset = 0 if second == "line" else margin + around

    step, hold, move, swap = c["step"], c["hold"], c["move"], c["swap"]
    from_right = c["from"] != "left"
    start = W - left + around if from_right else -(right + around)  # just outside the display
    towards = -step if from_right else step

    def turn(frame: int) -> int:
        """Which text is shown in a frame, if they take turns from frame 0 on."""
        return frame // swap % len(letters)

    def standing(n: int) -> list[Pixels]:
        return [whole[turn(i)] for i in range(n)]

    if motion in ("still", "glitch") or not letters[0]:
        pictures = standing(max(1, hold))
    elif motion == "scroll_in":
        pictures = [shifted(whole[0], dx) for dx in range(start, 0, towards)] + standing(hold + 1)
    elif motion == "scroll_through":
        end = -(right + around) if from_right else W - left + around
        pictures = [shifted(whole[turn(i)], dx) for i, dx in enumerate(range(start, end + towards // step, towards))]
    elif motion == "typewriter":
        pictures = [join(letters[0][: i + 1]) for i in range(len(letters[0]))] + standing(hold)
    elif motion == "run":
        runs = [run(ls, hold, move, from_right) for ls in letters]
        leaving = move // 2 + hold
        pictures = runs[0][: move // 2] + standing(hold) + runs[turn(max(0, hold - 1))][leaving:]
    else:
        def moved(ls: list[Pixels]) -> list[Pixels]:
            if not ls:
                return [set()] * (hold + move)
            if motion == "jump":
                return jump(ls, hold, move, inset)
            if motion == "wave":
                return wave(ls, hold, move, inset, c["wave_height"], c["wave_length"], c["wave_every"], from_right)
            return pixels(ls, hold, move, inset, seeded(c["seed"]))

        both = [moved(ls) for ls in letters]
        pictures = [both[turn(i)][i] for i in range(hold + move)]
    if style:
        pictures = [outline(p, style, i, len(pictures), c["outline_blink"]) for i, p in enumerate(pictures)]
    if motion == "glitch":
        changes = [i for i in range(1, len(pictures)) if turn(i) != turn(i - 1)]
        pictures = glitches.glitch(pictures, c["glitch_every"], c["glitch_strength"], seeded(c["seed"]), changes)
    return [to_grid(p) for p in pictures]


def picture(c: dict) -> Grid:
    """The text of a text block as one picture as wide as the text, e.g. to stamp it into a drawing."""
    letters, width = _letters({**c, "outline": None}, c["text"])
    lit = join(letters)
    return [[int((x, y) in lit) for x in range(max(1, width))] for y in range(H)]


# ---------------------------------------------------------------- moving letters


def run(letters: list[Pixels], hold: int, move: int, from_right: bool) -> list[Pixels]:
    """The letters run in one after the other, stay, and run out on the other side."""
    order = letters if from_right else letters[::-1]  # the one that goes furthest starts
    sign = -1 if from_right else 1
    entering = move // 2
    leaving = move - entering

    def progress(step: int, steps: int, number: int) -> float:
        duration = max(3, steps // 2) if len(order) > 1 else steps
        start = (steps - duration) * number / max(1, len(order) - 1)
        return min(1.0, max(0.0, (step - start) / duration))

    def distance(letter: Pixels, incoming: bool) -> int:
        xs = [x for x, _ in letter]
        return W + 1 - min(xs) if incoming == from_right else max(xs) + 2  # with room for an outline

    came_in = [
        join(shifted(p, round(-sign * distance(p, True) * (1 - progress(t, entering, i)))) for i, p in enumerate(order))
        for t in range(entering)
    ]
    goes_out = [
        join(shifted(p, round(sign * distance(p, False) * progress(t, leaving, i))) for i, p in enumerate(order))
        for t in range(1, leaving + 1)
    ]
    return came_in + [join(letters)] * hold + goes_out


def _on_ground(letters: list[Pixels], inset: int) -> list[Pixels]:
    """Move the text down to make room for hops."""
    low = max(y for letter in letters for _, y in letter)
    return [shifted(letter, 0, H - 1 - inset - low) for letter in letters]


def jump(letters: list[Pixels], hold: int, move: int, inset: int) -> list[Pixels]:
    """The letters stand on the ground and jump one after the other, like a wave."""
    letters = _on_ground(letters, inset)
    room = max(2, min(y for letter in letters for _, y in letter) - inset)  # high letters leave the display a little
    duration = max(3, min(8, move // 2))
    delay = (move - duration) / max(1, len(letters) - 1)
    pictures = [
        join(shifted(p, 0, -hop(t - i * delay, duration, room)) for i, p in enumerate(letters)) for t in range(move)
    ]
    return [join(letters)] * hold + pictures


def pixels(letters: list[Pixels], hold: int, move: int, inset: int, rng: random.Random) -> list[Pixels]:
    """The text stands on the ground; single pixels jump out of it and fall back."""
    text = join(_on_ground(letters, inset))
    hops = []
    for x, y in sorted(text):
        duration = min(move, rng.randint(4, 7))
        hops.append((x, y, rng.uniform(0, move - duration), duration, rng.randint(2, 5)))
    pictures = [{(x, y - hop(t - start, n, height)) for x, y, start, n, height in hops} for t in range(move)]
    return [text] * hold + pictures


def wave(letters: list[Pixels], hold: int, move: int, inset: int, height: int | None, length: int, every: int, left: bool) -> list[Pixels]:
    """The letters stand still, then bob up and down in a wave that runs to the left or right.

    A wave is `length` pixels long and passes about every `every` frames. Without `height`, it is as high as
    fits. The wave repeats without a jump; if the letters stand still before, it swells and calms down.
    """
    if height is None:
        ys = [y for letter in letters for _, y in letter]
        height = max(1, min(3, min(ys) - inset, H - 1 - inset - max(ys)))
    waves = max(1, round(move / every))
    swell = max(1, min(move / 3, every / 2)) if hold else 0

    def lift(letter: Pixels, t: int) -> int:
        turn = waves * t % move / move + (middle(letter) if left else -middle(letter)) / length
        strength = min(1, t / swell, (move - t) / swell) if swell else 1
        return round(height * strength * math.sin(2 * math.pi * turn))

    return [join(letters)] * hold + [join(shifted(p, 0, -lift(p, t)) for p in letters) for t in range(move)]
