"""Breakout that plays itself. The bricks are the last picture of the block before, a text, or a wall.

The game is played with the paddle at the bottom; for a paddle on the left or right, the field is turned. Bricks that
are too close to the paddle move away from it first.

As in the real game, the place where a ball hits the paddle decides where it flies: from the middle straight up, from an
end far to that side. So the player aims by where the paddle stands, and can only do what the paddle has time for.
The game is planned with that, but shown with a player who does not know it in advance: the paddle follows the ball,
guesses wrong, hurries and corrects itself, and is just in time. It does so until the end, as if the ball could come back.

The ball moves in small steps, and the game does not know frames. Only when it is over, the steps are spread over the
block: so all bricks are gone exactly when the block ends. Wherever the ball turns round, there is a frame that shows it
there if possible. If the ball would have to be too fast, each hit breaks more, so the shorter the block, the larger the
smallest hits. If there is so little to break that the game would be over too soon, the paddle first plays the ball past
the bricks for a while.
"""

import itertools
import math
import random
from collections.abc import Callable
from typing import NamedTuple

from ..font import render_letters
from ..picture import Cell, Grid, Pixels, field_size, in_field, on_display
from ..seeds import rng as seeded
from .common import MIN_BLINK, blinking

BRICKS = ("previous", "text", "wall")
SIZES = (1.0, 1.5, 2.3, 3.0, 3.5, 4.2, 5.0, 6.0, 7.0, 10.0, 15.0, 19.0, 24.0, 50.0)  # bricks as far as this from the one that is hit break with it
ONE_BRICK = 2.3  # up to this size, a hit breaks one brick of a wall
HITS = {"small": 0, "medium": 1, "large": 4}  # how many sizes larger than necessary
ENDINGS = ("clears", "fails")
# Settings with a choice: name -> (default, choices)
OPTIONS = {
    "bricks": ("previous", BRICKS),
    "side": ("bottom", ("bottom", "left", "right")),
    "hits": ("medium", tuple(HITS)),
    "ending": ("clears", ENDINGS),
}
STEP = 0.5  # pixels that a ball moves in a step
SLOWEST, SPEED, FASTEST = 2.2, 3, 4  # steps per frame: at least, as it should be, and at most
LIMIT = 4000  # steps after which a game is given up
TRIES = 2  # games of each kind, until one is as long as it should be
PATIENCE = (0, 0.25, 0.5, 0.75, 1)  # the share of the game in which the paddle tries not to hit anything, if necessary
LEAVING = 4  # frames in which the ball and the paddle leave after the last brick
AHEAD = 4  # so many of the best shots are thought through
PADDLE = 0.8  # pixels that the paddle moves in a step, at most, in the plan
HURRY = 1.0  # the same as it is shown: the player starts late and takes detours
LOOKS = (4, 10)  # steps after which the player looks again where the ball is
# Where a ball can hit the paddle, from one end (-1) to the other (1). Not in the middle: it would fly up and down for ever.
PLACES = [k / 6 for k in range(-6, 7) if k]
FINE = [k / 30 for k in range(-30, 31) if abs(k) > 2]  # to aim at the last bricks


class _Ball:
    def __init__(self, x: float, y: float, dx: float, dy: float):
        self.x, self.y, self.dx, self.dy = x, y, dx, dy

    def copy(self) -> "_Ball":
        return _Ball(self.x, self.y, self.dx, self.dy)

    def cell(self) -> Cell:
        return math.floor(self.x), math.floor(self.y)

    def shoot(self, angle: float):
        self.dx, self.dy = STEP * math.sin(angle), -STEP * math.cos(angle)


class _Hit(NamedTuple):
    """The paddle hits the ball."""

    step: int
    paddle: float  # where its middle is
    ball: float


class _Game:
    """A field of w x h pixels with the paddle in its lowest row, h - 1."""

    def __init__(self, w: int, h: int, bricks: Pixels, radius: float, walls: bool, patience: float, rng: random.Random):
        self.w, self.h, self.radius, self.walls, self.patience, self.rng = w, h, radius, walls, patience, rng
        self.bricks = set(bricks)
        far = range(-math.floor(radius), math.floor(radius) + 1)
        self.reach = [(dx, dy) for dx in far for dy in far if dx * dx + dy * dy <= radius**2]
        self.broken: dict[Cell, int] = {}  # the step at which each brick broke
        self.size = 7 if w > h else min(3, (w - 1) // 2)  # of the paddle: small enough to miss a ball anywhere
        self.steepest = math.radians(62 if w > h else 45)  # else it only bounces from side to side in a long field
        self.paths: list[_Ball] = []  # the ball after each step
        self.hits: list[_Hit] = []
        self.ball = _Ball(w * rng.uniform(0.3, 0.7), h - 1.01, 0, 0)
        self._play_back(0)

    def _near(self, cell: Cell, bricks: Pixels) -> Pixels:
        x, y = cell
        return {(x + dx, y + dy) for dx, dy in self.reach} & bricks

    def _breaks(self, cell: Cell, bricks: Pixels) -> Pixels:
        """What breaks if this pixel is hit: those near it, or in a wall the whole brick."""
        if not self.walls:
            return self._near(cell, bricks)
        todo = [cell, *(self._near(cell, bricks) if self.radius > ONE_BRICK else ())]
        out = set(todo)
        while todo:
            x, y = todo.pop()
            more = {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & bricks - out
            out |= more
            todo += more
        return out

    def _move(self, ball: _Ball, bricks: Pixels) -> tuple[Cell | None, bool]:
        """One step of a ball: the brick that it hit, if any, and whether it has arrived at the paddle."""
        x, y = ball.x + ball.dx, ball.y + ball.dy
        if not 0 <= x < self.w:
            ball.dx, x = -ball.dx, ball.x
        if y < 0:
            ball.dy, y = -ball.dy, ball.y
        old, new = ball.cell(), (math.floor(x), math.floor(y))
        if new in bricks:
            sideways, upright = (new[0], old[1]), (old[0], new[1])
            turned = False
            if new[0] != old[0] and sideways in bricks:
                ball.dx, turned = -ball.dx, True
            if new[1] != old[1] and (upright in bricks or not turned):
                ball.dy, turned = -ball.dy, True
            if not turned:
                ball.dx = -ball.dx
            return new, False
        ball.x, ball.y = x, y
        return None, ball.dy > 0 and y >= self.h - 1

    def _flight(self, ball: _Ball, bricks: Pixels) -> tuple[int, float, Pixels]:
        """What happens until a ball is back at the paddle: the steps, the place, and the bricks that are left."""
        ball = ball.copy()
        for steps in range(1, 400):
            hit, back = self._move(ball, bricks)
            if hit:
                bricks = bricks - self._breaks(hit, bricks)
            if back or not bricks:
                return steps, ball.x, bricks
        return 400, ball.x, self.bricks

    def _shots(self, x: float, places: list[float], bricks: Pixels, paddle: float | None, time: int) -> list[tuple]:
        """What the paddle can do with a ball that comes down at x: for each place on it (place, where the middle of the
        paddle is then, steps, next x, bricks left). It cannot leave the field, and has to get there in time."""
        out = []
        for place in places:
            middle = x - place * (self.size / 2 - 0.5)
            in_time = paddle is None or abs(middle - paddle) <= PADDLE * time + 0.5
            if in_time and self.size / 2 <= middle <= self.w - self.size / 2:
                ball = _Ball(x, self.h - 1.01, 0, 0)
                ball.shoot(place * self.steepest)
                out.append((place, middle, *self._flight(ball, bricks)))
        return out

    def _play_back(self, now: int):
        """The paddle hits the ball with the place that sends it where it breaks much in little time, or little if there
        is time left. It thinks one shot ahead, so that the ball comes back where it can be used."""
        x, before, patient = self.ball.x, len(self.bricks), now < self.patience
        last = (self.hits[-1].paddle, now - self.hits[-1].step) if self.hits else (None, 0)

        def worth(shot: tuple) -> float:
            _, _, steps, _, left = shot
            return len(left) - before if patient else (before - len(left)) / (steps + 10)

        for places in (PLACES, FINE):
            shots = self._shots(x, places, self.bricks, *last)
            if shots and (patient or min(len(shot[4]) for shot in shots) < before):
                break
        if patient or not shots:
            values = [(worth(shot) * self.rng.uniform(0.6, 1), shot) for shot in shots]
        else:
            values = []
            for shot in sorted(shots, key=worth)[-AHEAD:]:
                _, middle, steps, at, left = shot
                after = self._shots(at, PLACES[::2], left, middle, steps) if left else []
                value = max(((before - len(n[4])) / (steps + n[2] + 20) for n in after), default=worth(shot) / (1 if not left else 2))
                values.append((value * self.rng.uniform(0.8, 1), shot))
        if values:
            place, middle = max(values, key=lambda v: v[0])[1][:2]
        else:
            place = 1 if x < self.size / 2 else -1 if x > self.w - self.size / 2 else 0.5
            middle = max(self.size / 2, min(self.w - self.size / 2, x - place * (self.size / 2 - 0.5)))
        self.hits.append(_Hit(now, middle, x))
        self.ball.y = self.h - 1.01
        self.ball.shoot(place * self.steepest)

    def play(self, limit: float, returns: int = 0) -> bool:
        """Play until all bricks are broken. False if that takes more steps than `limit`. In any case, the paddle gets
        to play the ball back `returns` times."""
        while self.bricks and len(self.paths) < limit or len(self.hits) <= returns:
            now = len(self.paths) + 1
            hit, back = self._move(self.ball, self.bricks)
            if hit:
                for cell in self._breaks(hit, self.bricks):
                    self.broken[cell] = now
                    self.bricks.discard(cell)
            if back:
                self._play_back(now)
            self.paths.append(self.ball.copy())
        return not self.bricks


class _Played(NamedTuple):
    """What a frame shows."""

    bricks: list[Cell]
    ball: Cell
    paddle: list[Cell]


def _played_by_hand(hits: list[_Hit], path: list[_Ball], size: int, w: int, rng: random.Random) -> list[float]:
    """Where the middle of the paddle is in each step: at every hit where it has to be, and in between where a player
    moves it. Every now and then they look where the ball is, and guess where it will come down. They get better at it
    the closer it is, and hurry more or less. After the last hit, nobody tells them that the ball will not come back."""
    low, high = size / 2, w - size / 2
    at = aim = hits[0].paddle
    out, look, pace, k = [at], rng.randint(*LOOKS) // 2, 0.0, 1
    for step in range(1, len(path) + 1):
        hit = hits[k] if k < len(hits) else None
        ball = path[step - 1]
        if step >= look:
            look = step + rng.randint(*LOOKS)
            sure = (step - hits[k - 1].step) / (hit.step - hits[k - 1].step) if hit else 0.4
            there = hit.paddle if hit else ball.x + 6 * ball.dx
            aim = ball.x + (there - ball.x) * sure + rng.gauss(0, size * (0.15 + 0.6 * (1 - sure)))
            aim = max(low, min(high, aim))
            if abs(aim - at) < 1:  # too nervous to stay there
                aim = at + rng.uniform(1, 2.5) * (1 if at - low < 1 else -1 if high - at < 1 else rng.choice((-1, 1)))
                aim = max(low, min(high, aim))
            pace = rng.uniform(0.3, HURRY) * min(1, 0.4 + size / 10)  # a small paddle has a small field
        at += max(-pace, min(pace, aim - at))
        if hit:  # now it is high time
            left = HURRY * (hit.step - step)
            at = max(hit.paddle - left, min(hit.paddle + left, at))
            if step == hit.step:
                k += 1
                look = step + rng.randint(*LOOKS) // 2
        out.append(at)
    return out


def _wall(w: int, h: int, upright: bool) -> Pixels:
    """Rows of bricks with gaps between them, every other row shifted by half a brick."""
    deep, rows, top = (3, 3, h // 3) if upright else (1, max(1, h // 4), 1)  # pixels of a brick, how many rows, and above
    return {(x, top + row * (deep + 1) + i) for row in range(rows) for i in range(deep) for x in range(w) if (x + row % 2 * 2) % 4 != 3}


def _bricks(c: dict, w: int, h: int, before: Pixels) -> Pixels:
    """The bricks on the display, as they are before the game."""
    if c["bricks"] == "text":
        letters, _ = render_letters(c["text"], "small", 1)
        cells = set().union(*letters)
        if cells:
            left, top = min(x for x, _ in cells), min(y for _, y in cells)
            wide, high = max(x for x, _ in cells) - left + 1, max(y for _, y in cells) - top + 1
            x0 = (w - wide) // 2
            y0 = 1 if c["side"] == "bottom" and h - high > 5 else (h - high) // 2
            return {(x - left + x0, y - top + y0) for x, y in cells if 0 <= x - left + x0 < w and 0 <= y - top + y0 < h}
    return set(before) if c["bricks"] == "previous" else set()


def _in_frames(hits: list[int], breaks: list[int], over: int, frames: int) -> list[int]:
    """The step that each frame shows, evenly from 0 to `over`, but moved a little so that there is a frame of every
    hit of the paddle, and of the moments in which bricks break unless the ball would have to jump for that: or else it
    would seem to turn round in the air."""
    shown, pace = {0: 0, frames - 1: over}, over / max(1, frames - 1)  # frame -> step

    def even(frame: int, step: int) -> bool:
        before, after = max(f for f in shown if f < frame), min(f for f in shown if f > frame)
        return all(0.6 * pace <= (b - a) / (g - f) <= 1.4 * pace for f, a, g, b in ((before, shown[before], frame, step), (frame, step, after, shown[after])))

    for step in hits + breaks:
        frame = round(step / max(pace, 0.01))
        if 0 < frame < frames - 1 and frame not in shown and (step in hits or even(frame, step)):
            shown[frame] = step
    out = [0]
    for (f0, s0), (f1, s1) in itertools.pairwise(sorted(shown.items())):
        out += [round(s0 + (s1 - s0) * (k - f0) / (f1 - f0)) for k in range(f0 + 1, f1 + 1)]
    return out


def _missed(game: _Game, target: float) -> int:
    """Which time the paddle misses the ball, if the game is lost: about in step `target`, and
    while there are bricks left."""
    last = len(game.hits) - (not game.bricks and game.hits[-1].step == len(game.paths))
    return min(range(1, max(2, last)), key=lambda i: abs(game.hits[i].step - target))


def _fitting(game_of: Callable[..., _Game], playing: int, fails: bool, larger: int | None) -> tuple[_Game, int]:
    """A game that fills the frames in which it is played, and the number of the paddle's hits until it ends.
    `game_of` makes one from the size of its hits, the patience of the paddle and the number of the try. `larger`: how
    many sizes more than necessary, or None for a wall."""
    biggest = len(SIZES) - 1  # breaks everything at once, so it is over in any case
    sizes = range(SIZES.index(ONE_BRICK) if larger is None else 0, biggest + 1)
    smallest = sizes[0] if fails else next(size for size in sizes if size == biggest or game_of(size).play(playing * FASTEST))
    wanted = min(smallest + (larger or 0), biggest)
    best = None
    for patience in PATIENCE:
        for size in dict.fromkeys((wanted, max(smallest, wanted - 1), min(wanted + 1, biggest), biggest if patience else wanted)):
            for attempt in range(TRIES):
                game = game_of(size, patience, attempt)
                if not game.play(LIMIT if size == biggest else playing * FASTEST, returns=int(fails)) and not fails:
                    continue
                end = _missed(game, playing * SPEED) if fails else len(game.hits)
                over = game.hits[end].step if fails else len(game.paths)
                wrong = max(SLOWEST * playing - over, over - FASTEST * playing, 0)  # over too soon, or too fast
                if best is None or wrong < best[0]:
                    best = wrong, game, end
                if wrong <= 0.1 * playing:
                    return game, end
    return best[1:]


def frames(c: dict, margin: int, before: Grid | None) -> list[Grid]:
    """`before`: the last picture of the block before, if its pixels are the bricks."""
    wide, high = field_size(margin)
    side, length = c["side"], c["length"]
    w, h = (wide, high) if side == "bottom" else (high, wide)

    def turned(cell: Cell) -> Cell:
        """From the game to the display, and back."""
        x, y = cell
        return (x, y) if side == "bottom" else (wide - 1 - y, x) if side == "left" else (y, x)

    def back(cell: Cell) -> Cell:
        x, y = cell
        return (x, y) if side == "bottom" else (y, wide - 1 - x) if side == "left" else (y, x)

    bricks = {back(cell) for cell in _bricks(c, wide, high, in_field(before, margin) if before else set())}
    walls = not bricks  # also if the picture before is dark
    if walls:
        bricks = _wall(w, h, side != "bottom")
    # Make room between the bricks and the paddle.
    room = 2 if side == "bottom" else 6
    up = max(0, min(max(y for _, y in bricks) - (h - 2 - room), min(y for _, y in bricks)))
    arriving = [{(x, y - k) for x, y in bricks} for k in range(1, up + 1)]
    bricks = {(x, y - up) for x, y in bricks if y - up <= h - 3}

    fails = c["ending"] == "fails"
    playing = length - up - (MIN_BLINK + 2 if fails else LEAVING)

    def game_of(size: int, patience: float = 0, attempt: int = 0) -> _Game:
        return _Game(w, h, bricks, SIZES[size], walls, patience * playing * SPEED, seeded(c["seed"], f"breakout {attempt}"))

    game, end = _fitting(game_of, playing, fails, None if walls else HITS[c["hits"]])
    over = game.hits[end].step if fails else len(game.paths)  # the step in which the game ends
    hits, size = game.hits[:end], game.size
    if fails:  # the paddle does not get there in time
        at = game.hits[end].ball
        sides = [x for gap in (1.5, 0.5) for x in (at - size / 2 - gap, at + size / 2 + gap) if size / 2 <= x <= w - size / 2]
        hits.append(_Hit(over, min(sides[:2], key=lambda x: abs(x - hits[-1].paddle)), at))
    speed = max(SLOWEST, over / max(1, playing - 1))
    waits = max(0, playing - 1 - math.ceil(over / speed))  # frames before the first ball is played

    flying, path = game.paths[over - 1].copy(), game.paths[:over]  # after the end, the ball flies on, off the display
    flying.dy = -abs(flying.dy)
    for _ in range(0 if fails else LEAVING):
        flying.x, flying.y = flying.x + flying.dx * 6, flying.y + flying.dy * 6
        path += [flying.copy()] * 3
    by_hand = _played_by_hand(hits, path, size, w, seeded(c["seed"], "breakout paddle"))

    def paddle(step: int, shrunk: int = 0) -> list[Cell]:
        left = max(0, min(w - size, round(by_hand[step] - size / 2)))
        return [(left + i, h - 1) for i in range(shrunk, size - shrunk)]

    def played(step: int) -> _Played:
        """In the moment in which a brick is hit, it is still there."""
        left = [cell for cell in bricks if game.broken.get(cell, step) >= step]
        x, y = game.paths[step - 1].cell() if step else (math.floor(hits[0].ball), h - 2)
        return _Played(left, (x, min(y, h - 2)), paddle(step))

    def drawn(cells) -> Grid:
        return on_display([turned((x, y)) for x, y in cells if 0 <= x < w and 0 <= y < h], margin)

    out = [drawn([*cells, *paddle(0, max(0, size // 2 - k))]) for k, cells in enumerate(arriving)]
    for step in [0] * waits + _in_frames([hit.step for hit in hits], sorted(set(game.broken.values())), over, playing - waits):
        now = played(step)
        out.append(drawn([*now.bricks, now.ball, *now.paddle]))
    if fails:
        last, ball = played(over), game.paths[over - 1]
        for k in (0, 1):
            out.append(drawn([*last.bricks, *last.paddle, *([(math.floor(ball.x), h - 1)] if k == 0 else [])]))
        bricks_left, loser = ([turned(cell) for cell in cells] for cells in (last.bricks, last.paddle))
        return out + blinking(bricks_left, loser, length - len(out), margin)
    for k in range(1, LEAVING + 1):  # the paddle shrinks while the ball leaves
        out.append(drawn([path[over + 3 * k - 1].cell(), *paddle(over + 3 * k, k - 1)] if k < LEAVING else []))
    return out
