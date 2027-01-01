"""A maze that builds itself and is solved, as a block of a timeline.

A maze is made of rooms in columns and rows. It is computed on a grid of cells that has the rooms at odd places, and
between them cells that are a wall or the way from one room to the next. Only when it is drawn, the cells get their size
in pixels: a wall is always one pixel thick, the ways are one to three pixels wide.

Either the walls are lit, or the other way round the ways. Lit ways need no wall around the maze, so there is room for
one more row, and they grow out of the dark when they are dug. Whoever looks for the way out leaves a trail without gaps,
one pixel thick, or two in ways of two pixels: lit between lit walls, dark in lit ways. Everything else stays as it is
meanwhile. In the end the maze crumbles and the way through it is left.

Building, solving and crumbling get fixed shares of the block, so a longer block is a slower one. Between building and
solving, the finished maze can be seen for a while.
"""

import random
from typing import NamedTuple

from .picture import Cell, Grid, field_size, on_display, sampled
from .seeds import rng as seeded

BUILDS = ("digger", "everywhere", "walls", "finished")
SOLVERS = ("searches", "floods", "knows")
PLACES = ("left", "right", "top", "bottom", "top_left", "bottom_left", "top_right", "bottom_right", "middle")
# Settings: name -> (default, choices), or for a whole number (default, (lowest, highest))
OPTIONS = {
    "way_width": (3, (1, 3)),  # in pixels
    "lit": ("ways", ("ways", "walls")),
    "pause": (6, (0, 100)),  # frames between building and solving
    "enter": ("left", PLACES),
    "leave": ("right", PLACES),
    "build": ("digger", BUILDS),
    "solver": ("searches", SOLVERS),
}

Cells = set[Cell]
_SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _links(cols: int, rows: int) -> list[tuple[Cell, Cell]]:
    """Every pair of rooms next to each other."""
    return [((x, y), (x + dx, y + dy)) for x in range(cols) for y in range(rows) for dx, dy in ((1, 0), (0, 1)) if x + dx < cols and y + dy < rows]


def _cell(room: Cell) -> Cell:
    return 2 * room[0] + 1, 2 * room[1] + 1


def _between(a: Cell, b: Cell) -> Cell:
    """The cell between two rooms next to each other: a wall, or the way from one to the other."""
    return a[0] + b[0] + 1, a[1] + b[1] + 1


def _around(cells) -> Cells:
    """These cells and all next to them, also diagonally."""
    return {(x + dx, y + dy) for x, y in cells for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


# ---------------------------------------------------------------- building
def _digger(cols: int, rows: int, rng: random.Random) -> list[Cell]:
    """The cells that are dug, in order: one digger goes on until it is stuck, then goes back to where it can turn off."""
    at = (rng.randrange(cols), rng.randrange(rows))
    way, seen, dug = [at], {at}, [_cell(at)]
    while way:
        x, y = way[-1]
        free = [(x + dx, y + dy) for dx, dy in _SIDES if 0 <= x + dx < cols and 0 <= y + dy < rows and (x + dx, y + dy) not in seen]
        if not free:
            way.pop()
            continue
        room = rng.choice(free)
        dug += [_between(way[-1], room), _cell(room)]
        seen.add(room)
        way.append(room)
    return dug


def _everywhere(cols: int, rows: int, rng: random.Random) -> list[Cell]:
    """The cells that are dug, in order: between any two rooms that are not connected yet, until all are."""
    group = {(x, y): (x, y) for x in range(cols) for y in range(rows)}

    def root(room: Cell) -> Cell:
        while group[room] != room:
            room = group[room]
        return room

    links, dug, seen = _links(cols, rows), [], set()
    rng.shuffle(links)
    for a, b in links:
        if root(a) == root(b):
            continue
        group[root(a)] = root(b)
        new = [cell for cell in (_cell(a), _between(a, b), _cell(b)) if cell not in seen]
        seen.update(new)
        dug += new
    return dug


def _dividing(cols: int, rows: int, rng: random.Random) -> list[Cell]:
    """The inner walls in order: a wall with a gap divides the space, then each part is divided."""
    walls, todo = [], [(0, 0, cols, rows)]
    while todo:
        x, y, w, h = todo.pop(0)
        if w < 2 or h < 2:
            continue
        if w > h or w == h and rng.random() < 0.5:
            at, gap = rng.randrange(1, w), rng.randrange(h)
            walls += [(2 * (x + at), 2 * y + 1 + k) for k in range(2 * h - 1) if k != 2 * gap]
            todo += [(x, y, at, h), (x + at, y, w - at, h)]
        else:
            at, gap = rng.randrange(1, h), rng.randrange(w)
            walls += [(2 * x + 1 + k, 2 * (y + at)) for k in range(2 * w - 1) if k != 2 * gap]
            todo += [(x, y, w, at), (x, y + at, w, h - at)]
    return walls


class Building(NamedTuple):
    """A maze that is not finished yet."""

    walls: Cells  # that show already: those around what is dug
    dug: Cells
    digger: Cells  # where it is


def build(cols: int, rows: int, how: str, rng: random.Random) -> tuple[list[Building], Cells]:
    """The maze while it is built, and the walls of the finished one (without a way in or out)."""
    every = {(x, y) for x in range(2 * cols + 1) for y in range(2 * rows + 1)}
    border = {(x, y) for x, y in every if x in (0, 2 * cols) or y in (0, 2 * rows)}
    if how == "walls":
        walls, states = set(border), [Building(set(border), every - border, set())]
        for cell in _dividing(cols, rows, rng):
            walls.add(cell)
            states.append(Building(set(walls), every - walls, set()))
        return states, walls
    dug: Cells = set()
    states = []
    for cell in (_everywhere if how == "everywhere" else _digger)(cols, rows, rng):
        dug.add(cell)
        if how == "everywhere" or cell[0] % 2 and cell[1] % 2:  # the digger is only shown in rooms
            states.append(Building(border | _around(dug) - dug, set(dug), set() if how == "everywhere" else {cell}))
    walls = every - dug
    finished = Building(walls, dug, set())
    return [finished] if how == "finished" else [*states, finished], walls


def doors(cols: int, rows: int, enter: str, leave: str, rng: random.Random) -> list[list[Cell]]:
    """Where the way begins and where it ends: a room, and before it the door in the border unless it is in the middle."""
    def rooms(place: str) -> list[Cell]:
        xs = [0] if "left" in place else [cols - 1] if "right" in place else [cols // 2] if place == "middle" else range(cols)
        ys = [0] if "top" in place else [rows - 1] if "bottom" in place else [rows // 2] if place == "middle" else range(rows)
        return [(x, y) for x in xs for y in ys]

    def door(room: Cell, place: str) -> list[Cell]:
        (x, y), sides = _cell(room), {"left": (0, None), "right": (2 * cols, None), "top": (None, 0), "bottom": (None, 2 * rows)}
        side = next((sides[name] for name in ("left", "right", "top", "bottom") if name in place), None)
        return [(x if side[0] is None else side[0], y if side[1] is None else side[1]), (x, y)] if side else [(x, y)]

    only = rooms(leave) if len(rooms(leave)) == 1 else []  # the exit has to be there, so the start goes elsewhere if it can
    first = rng.choice([room for room in rooms(enter) if room not in only] or rooms(enter))
    others = [room for room in rooms(leave) if room != first]
    if not others:  # both at the same place: then the way out is as far away as possible
        last = max(((x, y) for x in (0, cols - 1) for y in range(rows)), key=lambda room: abs(room[0] - first[0]) + abs(room[1] - first[1]))
        return [door(first, enter), door(last, "left" if last[0] == 0 else "right")]
    return [door(first, enter), door(rng.choice(others), leave)]


# ---------------------------------------------------------------- finding the way
def _next(cell: Cell, walls: Cells, size: Cell) -> list[Cell]:
    """The free cells next to one."""
    x, y = cell
    return [(x + dx, y + dy) for dx, dy in _SIDES if 0 <= x + dx < size[0] and 0 <= y + dy < size[1] and (x + dx, y + dy) not in walls]


def way_through(walls: Cells, enter: Cell, leave: Cell, size: Cell) -> tuple[list[Cell], list[list[Cell]]]:
    """The way through the maze, and all cells that can be reached from the entrance, by the number of steps."""
    came, reached = {enter: enter}, [[enter]]
    while leave not in came:
        reached.append([])
        for cell in reached[-2]:
            for nxt in _next(cell, walls, size):
                if nxt not in came:
                    came[nxt] = cell
                    reached[-1].append(nxt)
    way = [leave]
    while way[-1] != enter:
        way.append(came[way[-1]])
    return way[::-1], reached


def _search(walls: Cells, enter: Cell, leave: Cell, size: Cell, rng: random.Random) -> list[list[Cell]]:
    """The way that somebody has gone after each step, who tries every way and turns back at dead ends."""
    way, seen, states = [enter], {enter}, [[enter]]
    while way[-1] != leave:
        free = [cell for cell in _next(way[-1], walls, size) if cell not in seen]
        if free:
            way.append(rng.choice(free))
            seen.add(way[-1])
        else:
            way.pop()
        states.append(list(way))
    return states


# ---------------------------------------------------------------- drawing
class _Plan:
    """Where the cells of a maze are in the playing field."""

    def __init__(self, w: int, h: int, wide: int, lit: str):
        edge = 1 if lit == "walls" else -1  # lit ways go up to the edge of the field: the wall around them lies outside
        while wide > 1 and (h - edge) // (wide + 1) < 2:  # a maze needs two rows at least
            wide -= 1
        self.w, self.h, self.wide, self.pitch = w, h, wide, wide + 1
        self.cols, self.rows = (w - edge) // self.pitch, (h - edge) // self.pitch
        self.size = 2 * self.cols + 1, 2 * self.rows + 1  # in cells
        self.left, self.top = ((n - 1 - count * self.pitch) // 2 for n, count in ((w, self.cols), (h, self.rows)))

    def _inside(self, pixels) -> Cells:
        return {(x, y) for x, y in pixels if 0 <= x < self.w and 0 <= y < self.h}

    def pixels(self, cells) -> Cells:
        """The pixels of some cells, each filled completely."""
        def span(i: int, start: int) -> range:
            first = start + i // 2 * self.pitch + i % 2
            return range(first, first + (self.wide if i % 2 else 1))

        return self._inside((x, y) for a, b in cells for x in span(a, self.left) for y in span(b, self.top))

    def line(self, cells, doors: list[list[Cell]]) -> Cells:
        """A line along a way, without gaps. It goes on from a door to the edge of the field."""
        cells, out = set(cells), set()

        def middle(i: int, start: int) -> int:
            return start + i // 2 * self.pitch + (1 + (self.wide - 1) // 2 if i % 2 else 0)

        for x, y in cells:
            x0, y0 = middle(x, self.left), middle(y, self.top)
            for nxt in {(x, y), (x + 1, y), (x, y + 1)} & cells:
                x1, y1 = middle(nxt[0], self.left), middle(nxt[1], self.top)
                out |= {(a, b) for a in range(x0, x1 + 1) for b in range(y0, y1 + 1)}
        if self.wide == 2:  # a thin line would touch one of the walls and not the other one
            out = self.pixels(cells)
        for door, *room in doors:
            if room and door in cells:
                dx, dy = door[0] - room[0][0], door[1] - room[0][1]
                ends = self.pixels([door]) if self.wide == 2 else {(middle(door[0], self.left), middle(door[1], self.top))}
                out |= {(x + k * dx, y + k * dy) for x, y in ends for k in range(4)}
        return self._inside(out)


def frames(c: dict, margin: int) -> list[Grid]:
    plan = _Plan(*field_size(margin), c["way_width"], c["lit"])
    length, rng, inverted = c["length"], seeded(c["seed"], "maze"), c["lit"] == "ways"
    ends = doors(plan.cols, plan.rows, c["enter"], c["leave"], rng)
    enter, leave = ends[0][0], ends[1][0]
    states, walls = build(plan.cols, plan.rows, c["build"], rng)
    walls = walls - {enter, leave}
    way, reached = way_through(walls, enter, leave, plan.size)
    crumble, rest = max(3, length // 10), max(3, length // 10)
    pause = min(c["pause"], (length - crumble - rest) // 2)
    building = round(0.4 * (length - crumble - rest - pause)) if len(states) > 1 else 2
    solving = length - crumble - rest - building - pause

    # The cells that are reached after each step.
    if c["solver"] == "floods":
        gone = [[cell for cells in reached[: last + 1] for cell in cells] for last in range(len(reached))]
    elif c["solver"] == "searches":
        gone = _search(walls, enter, leave, plan.size, rng)
    else:
        gone = [way[:last] for last in range(1, len(way) + 1)]
    free = {(x, y) for x in range(plan.size[0]) for y in range(plan.size[1])} - walls
    maze = plan.pixels(free if inverted else walls)

    def solved(trail: list[Cell]) -> Cells:
        mark = [leave] if len(ends[1]) == 1 else []  # an exit in the middle has no door that shows where it is
        line = plan.line([*trail, *mark], ends)
        return maze - line if inverted else maze | line

    def built(state: Building) -> Cells:
        if inverted:
            return plan.pixels(state.dug)
        return plan.pixels(state.walls - {enter, leave}) | plan.line(state.digger, [])

    out = [built(state) for state in sampled(states, building)]
    out += [solved([])] * pause + [solved(trail) for trail in sampled(gone, solving)]
    last = plan.pixels(way) if inverted else plan.line(way, ends)
    falling = sorted((maze if inverted else maze | plan.line(gone[-1], ends)) - last)
    rng.shuffle(falling)
    for k in range(crumble):
        done = (k + 1) / (crumble + 1)
        # A dark trail lights up from its start, so that the whole way is lit in the end.
        trail = plan.line(way[round(done * len(way)) :], []) if inverted else set()
        out.append({*falling[round(done * len(falling)) :], *last} - trail)
    return [on_display(cells, margin) for cells in out + [last] * rest]
