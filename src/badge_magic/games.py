"""Games that play themselves: Pong and Snake, as clips of a timeline.

Both are simulated step by step and shown every `every` steps. With "ending": "fails" the player
makes a mistake near the end of the clip: in Pong a paddle misses the ball, in Snake the snake
runs into a wall or itself. Afterwards the loser blinks until the clip is over. If the clip is too
short for this, it gets longer. A Pong rally that goes on ("plays_on") loops without a jump: its
length is rounded to whole cycles of the rally.

The same seed always plays the same game.
"""

import random
from collections import deque

from .protocol import H, W, Grid

Cell = tuple[int, int]

ENDINGS = ("fails", "plays_on")
LOSERS = ("random", "left", "right")
MIN_BLINK = 4  # frames in which the loser blinks, at least


def _canvas(cells: list[Cell], inset: int) -> Grid:
    grid = [[0] * W for _ in range(H)]
    for x, y in cells:
        if 0 <= x < W - 2 * inset and 0 <= y < H - 2 * inset:
            grid[y + inset][x + inset] = 1
    return grid


def _blinking(still: list[Cell], loser: list[Cell], count: int, inset: int) -> list[Grid]:
    """`count` frames in which the loser blinks: first gone, then back, and so on."""
    return [_canvas(still + ([] if k % 2 == 0 else loser), inset) for k in range(count)]


# ---------------------------------------------------------------- pong
class _Pong:
    """Two paddles at the left and right edge (x = 0 and x = w-1) and a ball in between."""

    def __init__(self, w: int, h: int, paddle: int, seed, fail: tuple[str, int] | None, start: int | None = None,
                 aims: tuple[int, ...] | None = None):  # fmt: skip
        self.w, self.h, self.p = w, h, paddle
        self.rng = random.Random(f"pong {seed}")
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


def pong(c: dict, length: int, every: int, inset: int, *, paddle: int, net: bool) -> list[Grid]:
    w, h, seed = W - 2 * inset, H - 2 * inset, c.get("seed", "")
    paddle = min(paddle, h - 2)
    if c.get("ending", "fails") == "plays_on":
        return _pong_loop(w, h, paddle, seed, length, every, inset, net)
    # Play without mistakes to find the last approach that a miss still fits into the clip. Where the ball is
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
        frames = [_canvas(game.cells(net), inset)]
        while not game.gone():
            for _ in range(every):
                game.step()
            frames.append(_canvas(game.cells(net), inset))
        if game.clean:
            break
    still = [cell for cell in game.cells(net, ball=False) if cell not in game.paddle(loser)]
    return frames + _blinking(still, game.paddle(loser), max(MIN_BLINK, length - len(frames)), inset)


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


def _pong_loop(w: int, h: int, paddle: int, seed, length: int, every: int, inset: int, net: bool) -> list[Grid]:
    """A rally that never ends: a cycle repeated as often as it fits into `length`, so the clip loops seamlessly.
    The seed picks the pattern of hits; of the patterns tried, the one that fits `length` best."""
    rng = random.Random(f"pong loop {seed}")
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
    return [_canvas(picture, inset) for picture in best[1]]


# ---------------------------------------------------------------- snake
_MOVES = ((1, 0), (0, 1), (-1, 0), (0, -1))


class _Snake:
    def __init__(self, w: int, h: int, start_length: int, rng: random.Random):
        self.w, self.h, self.rng = w, h, rng
        # neighbours of each cell as (cell, 1 + direction), cells numbered row by row
        self.links = [[((y + dy) * w + x + dx, d) for d, (dx, dy) in enumerate(_MOVES, 1) if 0 <= x + dx < w and 0 <= y + dy < h]
                      for y in range(h) for x in range(w)]  # fmt: skip
        n = max(2, min(start_length, w // 2))
        head = (w // 2 + n // 2, h // 2)
        self.body = deque((head[0] - k, head[1]) for k in range(n))  # head first
        self.heading = (1, 0)
        self.crashed = False
        self.food = self._place_food()

    def _place_food(self) -> Cell | None:
        taken = set(self.body)
        free = [(x, y) for y in range(self.h) for x in range(self.w) if (x, y) not in taken]
        return self.rng.choice(free) if free else None

    def inside(self, cell: Cell) -> bool:
        return 0 <= cell[0] < self.w and 0 <= cell[1] < self.h

    def _path(self, body: deque, goal: Cell) -> list[Cell] | None:
        """Shortest way from the head to `goal`; the tail moves on, so it is free."""
        w = self.w
        before = bytearray(w * self.h)  # 1 + the direction it was reached in; 5 for blocked and the start
        for x, y in body:
            before[y * w + x] = 5
        tail, head = body[-1], body[0]
        before[tail[1] * w + tail[0]] = 0
        start, end = head[1] * w + head[0], goal[1] * w + goal[0]
        todo, k = [start], 0
        while k < len(todo):
            cell = todo[k]
            k += 1
            if cell == end:
                path = []
                while cell != start:
                    path.append((cell % w, cell // w))
                    dx, dy = _MOVES[before[cell] - 1]
                    cell -= dy * w + dx
                return path[::-1]
            for nxt, d in self.links[cell]:
                if not before[nxt]:
                    before[nxt] = d
                    todo.append(nxt)
        return None

    def _distances(self, goal: Cell) -> list[int]:
        """Steps from each cell to `goal` around the body; -1 where it cannot be reached. The tail moves on, so it is free."""
        w = self.w
        dist = [-1] * (w * self.h)
        for x, y in list(self.body)[:-1]:
            dist[y * w + x] = -2
        start = goal[1] * w + goal[0]
        dist[start], todo, k = 0, [start], 0
        while k < len(todo):
            cell = todo[k]
            k += 1
            for nxt, _ in self.links[cell]:
                if dist[nxt] == -1:
                    dist[nxt] = dist[cell] + 1
                    todo.append(nxt)
        return dist

    def _towards(self, goal: Cell) -> tuple[tuple[int, int], list[Cell]] | None:
        """A first move on a shortest way to `goal`, and that way. Of the equally short ones, the seed picks: mostly
        straight on, sometimes a turn, so the snake does not always go in the same L-shapes."""
        dist, (hx, hy), w = self._distances(goal), self.body[0], self.w
        options = [(dist[(hy + dy) * w + hx + dx], (dx, dy)) for dx, dy in _MOVES if self.inside((hx + dx, hy + dy))]
        options = [(d, m) for d, m in options if d >= 0]
        if not options:
            return None
        shortest = min(d for d, _ in options)
        moves = [m for d, m in options if d == shortest]
        move = self.heading if self.heading in moves and self.rng.random() < 0.6 else self.rng.choice(moves)
        path = [(hx + move[0], hy + move[1])]
        while path[-1] != goal:  # on downhill to the goal
            x, y = path[-1]
            path.append(next((x + dx, y + dy) for dx, dy in _MOVES if self.inside((x + dx, y + dy)) and dist[(y + dy) * w + x + dx] == dist[y * w + x] - 1))
        return move, path

    def _room(self, cell: Cell, body: deque) -> int:
        """Free cells that can be reached from `cell`."""
        blocked, seen, todo = set(body), {cell}, [cell]
        while todo:
            x, y = todo.pop()
            for dx, dy in _MOVES:
                nxt = (x + dx, y + dy)
                if self.inside(nxt) and nxt not in blocked and nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
        return len(seen)

    def choose(self) -> tuple[int, int]:
        """Go for the food if the tail can still be reached afterwards, else follow the tail, else take the most room."""
        head = self.body[0]
        way = self._towards(self.food) if self.food else None
        if way:
            move, path = way
            body = deque(self.body)
            for k, cell in enumerate(path):
                body.appendleft(cell)
                if k < len(path) - 1:
                    body.pop()
            if len(body) <= 2 or self._path(body, body[-1]):
                return move
        way = self._towards(self.body[-1]) if len(self.body) > 2 else None
        if way:
            return way[0]
        rest = deque(list(self.body)[:-1])
        moves = [(dx, dy) for dx, dy in _MOVES if self.inside((head[0] + dx, head[1] + dy)) and (head[0] + dx, head[1] + dy) not in rest]
        if not moves:
            return self.heading
        return max(moves, key=lambda m: self._room((head[0] + m[0], head[1] + m[1]), rest))

    def step(self, heading: tuple[int, int] | None = None):
        self.heading = heading or self.choose()
        head = (self.body[0][0] + self.heading[0], self.body[0][1] + self.heading[1])
        eats = head == self.food
        if not self.inside(head) or head in (set(self.body) if eats else set(list(self.body)[:-1])):
            self.crashed = True
            return
        self.body.appendleft(head)
        if eats:
            self.food = self._place_food()
        else:
            self.body.pop()

    def cells(self, snake: bool = True) -> list[Cell]:
        return (list(self.body) if snake else []) + ([self.food] if self.food else [])


def _straight(game: _Snake, heading: tuple[int, int]) -> int:
    """Steps until the snake crashes when it turns to `heading` and then only goes straight on.

    A body cell is free once the tail has passed it; the food on the way makes the tail wait one step.
    Food that appears later is not foreseen, so a crash can come a step later than this says."""
    n, body = len(game.body), list(game.body)
    index = {cell: i for i, cell in enumerate(body)}
    (x, y), grown = body[0], 0
    for k in range(1, game.w + game.h + 1):
        x, y = x + heading[0], y + heading[1]
        if not game.inside((x, y)):
            return k
        i = index.get((x, y))
        if i is not None and i < n - k + grown:  # still there when the head arrives
            return k
        grown += (x, y) == game.food
    return game.w + game.h


def snake(c: dict, length: int, every: int, inset: int, *, start_length: int) -> list[Grid]:
    w, h, seed = W - 2 * inset, H - 2 * inset, c.get("seed", "")
    fails = c.get("ending", "fails") != "plays_on"

    def play(give_up: tuple[int, tuple[int, int]] | None) -> list[Grid]:
        """Frames of the game. At step give_up[0], the snake turns to give_up[1] and goes straight on until it crashes."""
        rng = random.Random(f"snake {seed}")
        game = _Snake(w, h, start_length, rng)
        frames, steps = [_canvas(game.cells(), inset)], 0
        while len(frames) < length or give_up is not None and not game.crashed:
            for _ in range(every):
                game.step(None if give_up is None or steps < give_up[0] else give_up[1] if steps == give_up[0] else game.heading)
                steps += 1
                if game.crashed:
                    break
            frames.append(_canvas(game.cells(), inset))
            if game.crashed:
                rest = length - len(frames)  # usually at least MIN_BLINK; less if the crash came a step late
                blink = _blinking(game.cells(snake=False), list(game.body), rest if give_up is not None and rest >= 2 else MIN_BLINK, inset)
                frames += blink
                if give_up is not None:
                    return frames
                game = _Snake(w, h, start_length, rng)  # stuck by itself: a new game
                frames.append(_canvas(game.cells(), inset))
        return frames[:length]

    if not fails:
        return play(None)
    # Find the moment and the direction for a crash as late as the clip allows: going straight on, or turning
    # towards a wall or its own body. Turning back is no choice: that is not a mistake but a reverse gear.
    def fits(crash: int) -> bool:
        return (crash + every - 1) // every + 1 + MIN_BLINK <= length

    rng = random.Random(f"snake {seed}")
    game = _Snake(w, h, start_length, rng)
    heading = game.heading  # too short a clip: crash as soon as possible
    first = min(_MOVES, key=lambda m: _straight(game, m) if m != (-heading[0], -heading[1]) else W * H)
    best, give_up = -1, (0, first)
    for step in range(length * every):
        if game.crashed:
            break
        back = (-game.heading[0], -game.heading[1])
        for heading in _MOVES:
            crash = step + _straight(game, heading) if heading != back else -1
            if best < crash and fits(crash):
                best, give_up = crash, (step, heading)
        game.step()
    return play(give_up)
