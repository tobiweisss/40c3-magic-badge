"""Snake that plays itself."""

import random
from collections import deque

from ..picture import H, W, Grid, on_display
from ..seeds import rng as seeded
from .common import MIN_BLINK, Cell, blinking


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

    def cells(self, frames: bool = True) -> list[Cell]:
        return (list(self.body) if frames else []) + ([self.food] if self.food else [])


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


def frames(c: dict, length: int, every: int, margin: int, *, start_length: int) -> list[Grid]:
    w, h, seed = W - 2 * margin, H - 2 * margin, c.get("seed", "")
    fails = c.get("ending", "fails") != "plays_on"

    def play(give_up: tuple[int, tuple[int, int]] | None) -> list[Grid]:
        """Frames of the game. At step give_up[0], the snake turns to give_up[1] and goes straight on until it crashes."""
        rng = seeded(seed, "snake")
        game = _Snake(w, h, start_length, rng)
        frames, steps = [on_display(game.cells(), margin)], 0
        while len(frames) < length or give_up is not None and not game.crashed:
            for _ in range(every):
                game.step(None if give_up is None or steps < give_up[0] else give_up[1] if steps == give_up[0] else game.heading)
                steps += 1
                if game.crashed:
                    break
            frames.append(on_display(game.cells(), margin))
            if game.crashed:
                rest = length - len(frames)  # usually at least MIN_BLINK; less if the crash came a step late
                blink = blinking(game.cells(frames=False), list(game.body), rest if give_up is not None and rest >= 2 else MIN_BLINK, margin)
                frames += blink
                if give_up is not None:
                    return frames
                game = _Snake(w, h, start_length, rng)  # stuck by itself: a new game
                frames.append(on_display(game.cells(), margin))
        return frames[:length]

    if not fails:
        return play(None)
    # Find the moment and the direction for a crash as late as the block allows: going straight on, or turning
    # towards a wall or its own body. Turning back is no choice: that is not a mistake but a reverse gear.
    def fits(crash: int) -> bool:
        return (crash + every - 1) // every + 1 + MIN_BLINK <= length

    rng = seeded(seed, "snake")
    game = _Snake(w, h, start_length, rng)
    heading = game.heading  # too short a block: crash as soon as possible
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
