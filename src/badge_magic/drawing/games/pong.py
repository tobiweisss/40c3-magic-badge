"""Pong that plays itself."""


from ..picture import H, W, Grid, on_display
from ..seeds import rng as seeded
from .common import MIN_BLINK, Cell, blinking


class _Pong:
    """Two paddles at the left and right edge (x = 0 and x = w-1) and a ball in between."""

    def __init__(self, w: int, h: int, paddle: int, seed, fail: tuple[str, int] | None, start: int | None = None,
                 aims: tuple[int, ...] | None = None):  # fmt: skip
        self.w, self.h, self.p = w, h, paddle
        self.rng = seeded(seed, "pong")
        self.fail = fail  # (side, number of the approach to that side that it misses)
        self.aims = aims  # where the paddles hit the ball, in turn; without, at random
        self.x, self.y = w // 2 if start is None else start, h // 2
        self.dx, self.dy = self.rng.choice((-1, 1)), self.rng.choice((-1, 1))
        self.top = {"left": (h - paddle) // 2, "right": (h - paddle) // 2}
        self.approaches = {"left": 0, "right": 0}
        self.target: int | None = None
        self.missed: str | None = None
        self.clean = True  # False if a miss had to go through the paddle, as it could not get out of the way in time
        self.contacts: list[tuple[str, int]] = []  # (side, step) of each hit
        self.steps = 0
        self._aim()

    def side(self) -> str:
        return "left" if self.dx < 0 else "right"

    def arrival(self) -> int:
        """Row at which the ball reaches the paddle it moves to."""
        x, y, dy = self.x, self.y, self.dy
        while True:
            ny = y + dy
            if not 0 <= ny < self.h:
                dy, ny = -dy, y - dy
            x += self.dx
            if x in (0, self.w - 1):
                return ny
            y = ny

    def _aim(self):
        """Where the paddle on the ball's side goes: to hit the ball at a random part of it, or just beside it."""
        side = self.side()
        self.approaches[side] += 1
        at, aim = self.arrival(), self.rng.randrange(self.p)  # draw in any case, so a miss changes nothing before it
        if self.aims:
            aim = self.aims[len(self.contacts) % len(self.aims)]
        if self.fail == (side, self.approaches[side]):
            below, above = at + 1, at - self.p  # the paddle ends just next to the ball
            # A long paddle in a small field may have no room beside the ball: then as far away as it can get.
            fits = [t for t in (below, above) if 0 <= t <= self.h - self.p] or [0 if 2 * at >= self.h else self.h - self.p]
            self.target = min(fits, key=lambda t: abs(t - self.top[side]))
        else:
            self.target = max(0, min(self.h - self.p, at - aim))

    def step(self):
        self.steps += 1
        side, other = self.side(), "right" if self.side() == "left" else "left"
        if not self.missed:
            # The paddle the ball flies to follows it loosely at half speed, and heads for the spot where it
            # hits the ball in time. The other paddle follows the ball even more slowly.
            left = self.x - 1 if side == "left" else self.w - 2 - self.x  # steps until the ball reaches it
            follow = max(0, min(self.h - self.p, self.y - self.p // 2))
            if left <= abs(self.target - self.top[side]) + 2:
                self._move(side, self.target)
            elif self.steps % 2 == 0:
                self._move(side, follow)
            if self.steps % 3 == 0:
                self._move(other, follow)
        ny = self.y + self.dy
        if not 0 <= ny < self.h:
            self.dy, ny = -self.dy, self.y - self.dy
        nx = self.x + self.dx
        if not self.missed and nx in (0, self.w - 1):
            if self.top[side] <= ny < self.top[side] + self.p and self.fail != (side, self.approaches[side]):
                part, middle = ny - self.top[side], (self.p - 1) / 2  # the ends of the paddle send the ball up or down
                self.dy = -1 if part < middle else 1 if part > middle else self.dy
                self.dx = -self.dx
                self.contacts.append((side, self.steps))
                self._aim()
                return
            self.missed = side
            self.clean = not self.top[side] <= ny < self.top[side] + self.p
        self.x, self.y = nx, ny

    def state(self) -> tuple:
        """Everything the next steps depend on, when the paddles aim in turn."""
        hits = len(self.contacts) % len(self.aims) if self.aims else 0
        return self.x, self.y, self.dx, self.dy, self.top["left"], self.top["right"], self.target, hits, self.steps % 6

    def _move(self, side: str, goal: int):
        """One pixel towards the goal."""
        self.top[side] += (goal > self.top[side]) - (goal < self.top[side])

    def gone(self) -> bool:
        return not 0 <= self.x < self.w

    def paddle(self, side: str) -> list[Cell]:
        x = 0 if side == "left" else self.w - 1
        return [(x, self.top[side] + k) for k in range(self.p)]

    def cells(self, net: bool, ball: bool = True) -> list[Cell]:
        shown = ball and not self.gone()
        # The net leaves a gap around the ball, so the ball does not vanish in it.
        middle = [(self.w // 2, y) for y in range(0, self.h, 2) if not (shown and abs(self.w // 2 - self.x) <= 1 and abs(y - self.y) <= 1)]
        return (middle if net else []) + self.paddle("left") + self.paddle("right") + ([(self.x, self.y)] if shown else [])


def frames(c: dict, length: int, every: int, margin: int, *, paddle: int, net: bool) -> list[Grid]:
    w, h, seed = W - 2 * margin, H - 2 * margin, c.get("seed", "")
    paddle = min(paddle, h - 2)
    if c.get("ending", "fails") == "plays_on":
        return _pong_loop(w, h, paddle, seed, length, every, margin, net)
    # Play without mistakes to find the last approach that a miss still fits into the block. Where the ball is
    # served shifts all hits, so try every column and take the one whose miss comes closest to the end.
    def fits(hit_step: int) -> bool:
        return (hit_step + 2 + every - 1) // every + 1 + MIN_BLINK <= length

    loser = c.get("loser", "random")
    sides = ("left", "right") if loser == "random" else (loser,)
    misses = []
    for start in sorted(range(1, w - 1), key=lambda x: abs(x - w // 2)):  # the middle first
        game = _Pong(w, h, paddle, seed, None, start)
        while game.steps < length * every:
            game.step()
        for side in sides:
            hits = [s for k, s in game.contacts if k == side]
            misses += [(s, -abs(start - w // 2), start, side, n) for n, s in enumerate(hits, 1) if fits(s)]
    # The latest miss for which the paddle gets out of the way in time.
    first = _Pong(w, h, paddle, seed, None)
    fallback = (0, 0, w // 2, loser if loser != "random" else first.side(), 1)  # too short: the first approach misses
    for *_, start, loser, approach in [*sorted(misses, reverse=True), fallback]:
        game = _Pong(w, h, paddle, seed, (loser, approach), start)
        frames = [on_display(game.cells(net), margin)]
        while not game.gone():
            for _ in range(every):
                game.step()
            frames.append(on_display(game.cells(net), margin))
        if game.clean:
            break
    still = [cell for cell in game.cells(net, ball=False) if cell not in game.paddle(loser)]
    return frames + blinking(still, game.paddle(loser), max(MIN_BLINK, length - len(frames)), margin)


def _pong_cycle(w: int, h: int, paddle: int, aims: tuple[int, ...], every: int, limit: int, net: bool = False) -> list[list[Cell]] | None:
    """The pictures of one cycle of a rally in which the paddles hit the ball by `aims` in turn: the state after
    the last picture is that of the first, so the cycle repeats without a jump. None if it is longer than `limit`."""
    game = _Pong(w, h, paddle, 0, None, aims=aims)
    seen: dict[tuple, int] = {}
    pictures: list[list[Cell]] = []
    while len(pictures) <= 2 * limit + 200:  # the first pictures may lead into the cycle
        state = game.state()
        if state in seen:
            cycle = pictures[seen[state] :]
            return cycle if len(cycle) <= limit else None
        seen[state] = len(pictures)
        pictures.append(game.cells(net))
        for _ in range(every):
            game.step()
    return None


def _pong_loop(w: int, h: int, paddle: int, seed, length: int, every: int, margin: int, net: bool) -> list[Grid]:
    """A rally that never ends: a cycle repeated as often as it fits into `length`, so the block loops seamlessly.
    The seed picks the pattern of hits; of the patterns tried, the one that fits `length` best."""
    rng = seeded(seed, "pong loop")
    tries = [tuple(rng.randrange(paddle) for _ in range(rng.choice((1, 2, 3, 4)))) for _ in range(24)]
    found: dict[str, tuple[int, list[list[Cell]]]] = {}
    for aims in tries:
        cycle = _pong_cycle(w, h, paddle, aims, every, max(length, 2 * (w - 2) // every + 1), net)
        if cycle:
            times = max(1, round(length / len(cycle)))
            found[str(sorted(cycle))] = abs(times * len(cycle) - length), cycle * times  # the same rally from any aims
    fitting = [rally for miss, rally in found.values() if miss == min(found.values())[0]] if found else []
    best = (0, rng.choice(fitting)) if fitting else None
    if best is None:  # not seen yet; a plain rally then
        game = _Pong(w, h, paddle, seed, None)
        pictures = []
        while len(pictures) < length:
            pictures.append(game.cells(net))
            for _ in range(every):
                game.step()
        best = 0, pictures
    return [on_display(picture, margin) for picture in best[1]]
