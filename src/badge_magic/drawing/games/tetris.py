"""Tetris that plays itself, on a badge that is held upright: the board is as wide as the display is high, and the
pieces fall along the display. A block of a piece is one pixel, or a square of 2 x 2 pixels.

The board's lowest row is 0; it is only turned when it is drawn. First the game is planned: a list of drops, each with
where its piece comes to rest and the board before and after. Then it is shown: the pieces land at even intervals, and
several can be in the air at the same time, one behind the other. So each falls slowly enough to be followed, although
there are only a few frames per piece.

There are three kinds of games. "plays_on" never ends: the player leaves the outermost column free, and now and then a
long bar takes four rows away; the last frame leads into the first. "clears" is won: it starts with an empty board, and
the pieces fit together so well that it is empty again in the end. "fails" is lost, half by bad luck and half by mistakes:
pieces that fit badly come more often, and the player puts some of them in a place that is not the best, more often the
higher the pile gets. On a wide board they keep the outermost column free for a long bar for too long. How many pieces it
takes depends on the size of the board: about 75 small ones or 20 large ones.

The panel at the top shows the piece that comes next, in a frame.
"""

import itertools
import random
from collections import Counter
from collections.abc import Iterable, Iterator
from typing import NamedTuple

from ..picture import Cell, Grid, Pixels, field_size, on_display
from ..seeds import rng as seeded
from .common import MIN_BLINK, blinking

SHAPES = {"I": "####", "O": "## ##", "T": "### .#.", "S": ".## ##.", "Z": "##. .##", "J": "### ..#", "L": "### #.."}
FILLED = {"some": 0.05, "half": 0.35}  # the part of the board that stays filled in an endless game
ENDINGS = ("plays_on", "clears", "fails")
PANELS = {"rounded": 5, "frame": 6, "box": 8, "none": 0}  # how the next piece is shown, and the pixels that takes at the top of the board
# Settings: name -> (default, choices), or for a whole number (default, (lowest, highest))
OPTIONS = {
    "pieces": (11, (3, 44)),  # how many fall in all
    "ending": ("clears", ENDINGS),
    "block_size": (1, (1, 2)),  # in pixels
    "at_once": (3, (1, 6)),  # pieces in the air
    "panel": ("rounded", tuple(PANELS)),
    "inverted": (False, (False, True)),  # the panel
    "filled": ("some", tuple(FILLED)),
    "falls": ("left", ("left", "right")),
}
BLINK = (False, True, False)  # whether full rows are lit in the frames before they go
AFTER = {"clears": len(BLINK) + 3, "fails": MIN_BLINK}  # frames after the last piece has landed

Shape = tuple[Cell, ...]


def _turns(rows: str) -> list[Shape]:
    """A piece in each of its different positions, each with its lower left corner at (0, 0)."""
    cells = [(x, y) for y, row in enumerate(rows.split()) for x, c in enumerate(row) if c == "#"]
    out: list[Shape] = []
    for _ in range(4):
        left, low = min(x for x, _ in cells), min(y for _, y in cells)
        shape = tuple(sorted((x - left, y - low) for x, y in cells))
        if shape not in out:
            out.append(shape)
        cells = [(y, -x) for x, y in cells]
    return out


PIECES = {name: _turns(rows) for name, rows in SHAPES.items()}


def name_of(shape: Shape) -> str:
    return next(name for name, turns in PIECES.items() if shape in turns)


def _at(shape: Shape, x: int, y: int) -> Pixels:
    return {(x + a, y + b) for a, b in shape}


def _size(shape: Shape) -> tuple[int, int]:
    return max(x for x, _ in shape) + 1, max(y for _, y in shape) + 1


def landing(board: Pixels, shape: Shape, x: int) -> int:
    """The row in which a piece comes to rest that falls in column x from above."""
    tops: dict[int, int] = {}
    for a, b in board:
        tops[a] = max(tops.get(a, 0), b + 1)
    return max(0, *(tops.get(x + a, 0) - b for a, b in shape))


def full_rows(board: Pixels, w: int) -> list[int]:
    count: dict[int, int] = {}
    for _, y in board:
        count[y] = count.get(y, 0) + 1
    return [y for y, n in count.items() if n == w]


def without(board: Pixels, rows: list[int]) -> Pixels:
    """The board after these rows are gone: what is above them comes down."""
    return {(x, y - sum(row < y for row in rows)) for x, y in board if y not in rows}


class Drop(NamedTuple):
    """A piece that falls: how it appears (at most a quarter turn from how it lands), how it lands, where (the lower left corner), and the board then."""

    first: Shape
    shape: Shape
    x: int
    y: int
    before: Pixels
    after: Pixels  # without the rows that are full then


def drop(board: Pixels, w: int, name: str, shape: Shape, x: int) -> Drop:
    y = landing(board, shape, x)
    full = board | _at(shape, x, y)
    turns = PIECES[name]
    first = turns[1] if len(turns) == 4 and shape == turns[2] else turns[0]
    return Drop(first if _size(first)[0] <= w else shape, shape, x, y, board, without(full, full_rows(full, w)))


def _tops(board: Pixels, w: int) -> list[int]:
    """How high each column is filled."""
    tops = [0] * w
    for x, y in board:
        tops[x] = max(tops[x], y + 1)
    return tops


class _Player:
    """Plays like a person. A lucky one gets pieces as they come and makes no mistakes."""

    def __init__(self, w: int, high: int, rng: random.Random):
        self.w, self.high, self.rng = w, high, rng
        self.free = rng.choice((0, w - 1)) if w >= 8 else None  # the column that is kept free for a long bar
        self.gives_up = rng.uniform(0.45, 0.75) * high  # so high is the pile when they use it after all

    def places(self, board: Pixels, name: str, lucky: bool = False) -> list[tuple[float, Shape, int]]:
        """Where a piece can go and fits below the top, the best place first: low, even, without holes, and when it gets serious in the middle."""
        before, out = _tops(board, self.w), []
        pile, count = max(before), Counter(y for _, y in board)
        free = self.free if pile < self.gives_up and not lucky else None
        for shape in PIECES[name]:
            wide, tall = _size(shape)
            for x in range(self.w - wide + 1):
                y = max(before[x + a] - b for a, b in shape)
                if y + tall > self.high:
                    continue
                filled = Counter(y + b for _, b in shape)
                rows = [row for row, n in filled.items() if count[row] + n == self.w]
                if rows:
                    tops = _tops(without(board | _at(shape, x, y), rows), self.w)
                else:
                    tops = list(before)
                    for a, b in shape:
                        tops[x + a] = max(tops[x + a], y + b + 1)
                holes, others = sum(tops) - (len(board) + 4 - len(rows) * self.w), [top for i, top in enumerate(tops) if i != free]
                uneven = sum(abs(a - b) for a, b in itertools.pairwise(others))
                worth = 0.8 * len(rows) - 0.9 * holes - 0.3 * uneven - 0.5 * (y + tall)
                if free is not None and len(rows) < 4:
                    worth -= 3 * sum(x + a == free for a, _ in shape)
                if not lucky:
                    worth -= 0.5 * abs(x + wide / 2 - self.w / 2) * pile / self.high
                out.append((worth, shape, x))
        return sorted(out, key=lambda place: -place[0])

    def choose(self, board: Pixels, before: str | None, lucky: bool) -> tuple[str, Shape, int] | None:
        """The next piece (name, shape, column), or None if none fits. It is the worse one of two, and sometimes put in the
        wrong place."""
        names = [name for name in PIECES if name != before]
        self.rng.shuffle(names)
        fitting = ((places, name) for name in names if (places := self.places(board, name, lucky)))
        options = list(itertools.islice(fitting, 1 if lucky else 2))
        if not options:
            return None
        places, name = min(options, key=lambda option: option[0][0][0])
        mistakes = [place for place in places[1:] if places[0][0] - place[0] < 4]  # none that nobody would make
        wrong = not lucky and mistakes and self.rng.random() < 0.1 + 0.4 * max(_tops(board, self.w)) / self.high
        return name, *(self.rng.choice(mistakes) if wrong else places[0])[1:]


def _tiled(w: int, h: int, rng: random.Random, names: Iterable[str] = PIECES) -> list[tuple[str, Shape, int, int]] | None:
    """Pieces (name, shape, column, row) that fill w x h without a gap; None if that takes too long to find."""
    free, out, tries = {(x, y) for x in range(w) for y in range(h)}, [], [0]

    def fill() -> bool:
        if not free:
            return True
        tries[0] += 1
        if tries[0] > 3000:
            return False
        x, y = min(free, key=lambda cell: (cell[1], cell[0]))  # the lowest gap, from the left
        options = [(name, shape) for name in names for shape in PIECES[name]]
        rng.shuffle(options)
        for name, shape in options:
            left = x - min(a for a, b in shape if b == 0)
            cells = _at(shape, left, y)
            if cells <= free:
                free.difference_update(cells)
                out.append((name, shape, left, y))
                if fill():
                    return True
                out.pop()
                free.update(cells)
        return False

    return out if fill() else None


def _in_order(w: int, tiles: list[tuple[str, Shape, int, int]], rng: random.Random) -> list[tuple[str, Shape, int]] | None:
    """The pieces in an order in which each can fall into its place from above; None if there is none. Rows are only
    completed when nothing else is left to do, so the pile grows before it goes."""
    todo, out, filled = list(tiles), [], {}
    while todo:
        def blocked(tile) -> bool:  # another one that is still missing belongs below it
            cells = _at(*tile[1:])
            return any(a == x and b < y for other in todo if other is not tile for a, b in _at(*other[1:]) for x, y in cells)

        def completes(tile) -> int:
            rows = [y for _, y in _at(*tile[1:])]
            return sum(filled.get(y, 0) + rows.count(y) == w for y in set(rows))

        free = [tile for tile in todo if not blocked(tile)]
        if not free:
            return None
        fewest = min(map(completes, free))
        free = [tile for tile in free if completes(tile) == fewest]
        low = min(tile[3] for tile in free)
        tile = rng.choice([tile for tile in free if tile[3] <= low + 1])
        for _, y in _at(*tile[1:]):
            filled[y] = filled.get(y, 0) + 1
        todo.remove(tile)
        out.append(tile[:3])
    return out


def perfect(w: int, h: int, rng: random.Random) -> list[tuple[str, Shape, int]]:
    """Pieces (name, shape, column) that fill h rows completely if they fall one after the other."""
    for _ in range(40):
        tiles = _tiled(w, h, rng)
        order = tiles and _in_order(w, tiles, rng)
        if order:
            return order
    bar = PIECES["I"][1]  # not seen yet: upright bars side by side always fit
    return [("I", bar, x) for _ in range(h // 4) for x in range(w)]


# ---------------------------------------------------------------- planning
def _fours(w: int, pieces: int) -> list[int]:
    """How many rows are filled, in parts of at most 8: four rows take as many pieces as the board has columns."""
    fours = max(1, round(pieces / w))
    return [8] * (fours // 2) + [4] * (fours % 2)


def _won(w: int, pieces: int, rng: random.Random) -> list[Drop]:
    """From an empty board to an empty board."""
    board, out = set(), []
    for height in _fours(w, pieces):
        for piece in perfect(w, height, rng):
            out.append(drop(board, w, *piece))
            board = out[-1].after
    return out


def _stacked(w: int, tiles: list[tuple[str, Shape, int, int]], rows: int, deep: int, rng: random.Random) -> Iterator[tuple[str, Shape, int]]:
    """The pieces of an endless game. `tiles` fill so many rows next to the free column, again and again. The long bars
    come when `deep` rows more are filled than they take away."""
    early = [rng.uniform(0, 3) for _ in tiles]  # a piece comes a little earlier or later than its place says
    layer, tops, bars, free = [0] * len(tiles), [0] * (w - 1), 0, rng.choice((0, w - 1))
    while True:
        def fits(k: int) -> bool:  # nothing is missing below it
            low: dict[int, int] = {}
            for x, y in _at(*tiles[k][1:]):
                low[x] = min(low.get(x, y), y)
            return all(y + layer[k] * rows == tops[x] for x, y in low.items())

        k = min(filter(fits, range(len(tiles))), key=lambda k: tiles[k][3] + layer[k] * rows + early[k])
        name, shape, x, y = tiles[k]
        for a, b in _at(shape, x, y + layer[k] * rows):
            tops[a] = max(tops[a], b + 1)
        layer[k] += 1
        yield name, shape, x + (free == 0)
        if min(tops) >= 4 * (bars + 1) + deep:
            bars += 1
            yield "I", PIECES["I"][1], free


def _endless(w: int, high: int, pieces: int, filled: float, rng: random.Random) -> list[Drop]:
    """Drops that lead back to the board on which they started."""
    while True:
        tiles, rows = [], 0
        for height in _fours(w, pieces):
            part = next(filter(None, (_tiled(w - 1, height, rng, [name for name in PIECES if name != "I"]) for _ in range(20))), None)
            tiles += [(name, shape, x, y + rows) for name, shape, x, y in part or [("I", PIECES["I"][1], x, y) for y in range(0, height, 4) for x in range(w - 1)]]
            rows += height
        count = len(tiles) + rows // 4
        game, board, out = _stacked(w, tiles, rows, min(round(filled * high), max(0, high - 9)), rng), set(), []
        for _ in range(count * 8):
            out.append(drop(board, w, *next(game)))
            board = out[-1].after
            if len(out) >= 5 * count and board == out[-count].before:
                return out[-count:]


def _unlucky(w: int, high: int, lucky: int, rng: random.Random) -> list[Drop]:
    """A game until the first piece touches the top of the board. The first pieces are `lucky`."""
    player, board, out, name = _Player(w, high, rng), set(), [], None
    while not out or out[-1].y + _size(out[-1].shape)[1] < high:
        chosen = player.choose(board, name, len(out) < lucky)
        if not chosen:  # all columns end right below the top
            break
        name, shape, x = chosen
        out.append(drop(board, w, name, shape, x))
        board = out[-1].after
    return out


def _lost(w: int, high: int, pieces: int, seed) -> list[Drop]:
    """About so many pieces until the top is reached, or as many as it takes at least."""
    def game(lucky: int) -> list[Drop]:
        return _unlucky(w, high, lucky, seeded(seed, "tetris lost"))

    out, lucky = game(0), 0
    for _ in range(5):
        if len(out) >= pieces:
            break
        lucky += pieces - len(out)
        out = min(out, game(lucky), key=lambda g: abs(len(g) - pieces))
    return out


# ---------------------------------------------------------------- showing
def _way(d: Drop, y: int, w: int, high: int) -> tuple[Shape, int]:
    """How a piece is turned in row y, and its column: it appears in the middle, just below the top of the
    board, and is turned and above its column before it gets to the pile."""
    start = high - 1 - _size(d.first)[1]
    share = (start - y) / max(1, min(0.6 * (start - d.y), start - 1 - max((top for _, top in d.before), default=0)))
    now = d.first if share <= 0.4 or y + _size(d.shape)[1] > high else d.shape
    middle = (w - _size(now)[0]) // 2
    return now, max(0, min(w - _size(now)[0], round(middle + (d.x - middle) * min(1, share))))


def most_in_the_air(high: int) -> int:
    """How many pieces fit one behind the other: the longest takes four rows, and needs room to move."""
    return max(1, high // 6)


class Moment(NamedTuple):
    """What a frame shows."""

    board: Pixels
    lit: Pixels  # of the board: full rows blink before they go
    pieces: dict[int, tuple[Shape, int, int]]  # those in the air: number of the drop -> shape, column and row
    next: int  # the number of the first drop that has not appeared yet

    def cells(self, high: int) -> Pixels:
        """What is lit of the board."""
        return {(x, y) for x, y in self.lit.union(*(_at(*piece) for piece in self.pieces.values())) if y < high}


def in_the_air(drops: list[Drop], lands: list[int], w: int, high: int, speed: float, frames: range) -> list[Moment]:
    """The game in these frames. `lands`: the frame in which each piece lands; before, it falls about `speed` rows per
    frame, evenly from one row below the top of the board. It appears there when it is time, and when there is room."""
    out, ready = [], set()  # pieces that had to get into their place early, and stay so
    since: dict[int, int] = {}  # the frame in which each piece appeared
    for frame in frames:
        down = sum(land <= frame for land in lands)
        if not down:
            board = going = drops[0].before
        else:
            d, age = drops[down - 1], frame - lands[down - 1]
            full = d.before | _at(d.shape, d.x, d.y)
            rows, left = full_rows(full, w), (lands[down] - lands[down - 1] if down < len(drops) else len(BLINK) + 2)
            blinks = BLINK if left > len(BLINK) + 1 else BLINK[:1] if left > 2 else ()
            board = full if age == 0 or rows and age <= len(blinks) else d.after
            going = board  # what is lit of it
            if rows and 1 <= age <= len(blinks) and not blinks[age - 1]:
                going = {cell for cell in full if cell[1] not in rows}
        air: Pixels = set()
        pieces = {}
        for i in range(down, len(drops)):
            d, left = drops[i], lands[i] - frame
            start = max(d.y, high - 1 - _size(d.first)[1])
            room = max(high - 1, d.y + _size(d.shape)[1])  # the row below the top stays free, unless it comes to rest there
            if i in since:
                y = d.y + max(1, round((start - d.y) * left / (lands[i] - since[i])))
            elif left > 1 and d.y + round(speed * (left - 1)) >= start:  # it can wait for the next frame
                break
            else:
                y = start
            shape, x = (d.shape, d.x) if i in ready else _way(d, y, w, high)
            piece = _at(shape, x, y)
            if i not in since and piece & air:  # there is no room for it yet
                break
            if piece & (board | air):  # something is in the way
                ready.add(i)
                highest = room - _size(d.shape)[1]
                shape, x, y = d.shape, d.x, min(y, highest) if i in since else highest
                piece = _at(shape, x, y)
            if piece & board:  # it is where the rows are that have to go: they go at once
                board = going = drops[down - 1].after
            while any((a + dx, b + dy) in air for a, b in piece for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, -1), (0, 1))):
                # It would touch the one before, and look like one piece with it.
                y += 1
                piece = _at(shape, x, y)
            if y + _size(shape)[1] > room:
                if i not in since:
                    break
                shape, x, y = out[-1].pieces[i]  # it waits
                piece = _at(shape, x, y)
            since.setdefault(i, frame)
            air |= piece
            pieces[i] = (shape, x, y)
        out.append(Moment(board, going, pieces, max(pieces, default=down - 1) + 1))
    return out


def _panel(kind: str, inverted: bool, wide: int, shape: Shape) -> Pixels:
    """The top of the board with the next piece in the middle: in a frame, or inverted, dark in an area as large as that."""
    flat, top = PIECES[name_of(shape)][0], PANELS[kind] - 1
    sides = wide >= 8  # else the piece needs the room
    left, low = ((wide - 8) // 2 if sides else 0, 2) if kind == "box" else (0, 0)
    right = wide - 1 - left
    piece = _at(flat, (wide - _size(flat)[0]) // 2, low + 2)
    line = {(x, 0) for x in range(wide)}  # between the board and a box
    corners = {(0, 0), (right, 0)} if kind == "rounded" else set()
    if inverted:
        area = {(x, y) for x in range(left, right + 1) for y in range(low, top + 1)} - corners - piece
        return area | line if kind == "box" else area
    if kind == "rounded":  # open at the top, at the edge of the display
        out = line - corners | {(1, 1), (right - 1, 1)} | {(x, y) for x in (0, right) for y in range(1, top + 1)} if sides else line
    else:
        out = line | {(x, y) for x in range(left, right + 1) for y in (low, top)}
        if sides:
            out |= {(x, y) for x in (left, right) for y in range(low, top + 1)}
    return out | piece


def frames(c: dict, margin: int) -> list[Grid]:
    long, wide = field_size(margin)  # the board stands on its side
    length, pieces, ending, rng = c["length"], c["pieces"], c["ending"], seeded(c["seed"], "tetris")
    size = c["block_size"] if wide >= 6 else 1
    depth = PANELS[c["panel"]]
    w, high = wide // size, (long - depth) // size
    at_once = min(c["at_once"], most_in_the_air(high))

    def turned(pixels) -> list[Cell]:
        return [(y, x) if c["falls"] == "left" else (long - 1 - y, wide - 1 - x) for x, y in pixels]

    floor = (long - depth) % size  # a pixel that is left over lies below the board, so that the panel is right above it

    def drawn(cells: Pixels) -> list[Cell]:
        return turned((x * size + a, floor + y * size + b) for x, y in cells for a in range(size) for b in range(size))

    def above(now: Moment) -> list[Cell]:
        """The panel. After the last piece comes the first one: the block may loop."""
        if not depth:
            return []
        return turned((x, long - depth + y) for x, y in _panel(c["panel"], c["inverted"], wide, drops[now.next % len(drops)].shape))

    def shown(now: Moment) -> Grid:
        return on_display(drawn(now.cells(high)) + above(now), margin)

    if ending == "plays_on":
        drops = _endless(w, high, pieces, FILLED[c["filled"]], rng)
        n = len(drops)
        lands = [(2 * i * length + n) // (2 * n) - 3 * length for i in range(5 * n)]
        # Two rounds before are played, too, and left out again: pieces of them are still in the air, and make others wait.
        moments = in_the_air(drops * 5, lands, w, high, (high - 3) * n / (at_once * length), range(-2 * length, length))
        return [shown(now) for now in moments[2 * length :]]

    drops = _won(w, pieces, rng) if ending == "clears" else _lost(w, high, pieces, c["seed"])
    last = length - AFTER[ending] - 1  # the frame in which the last piece lands
    interval = last / (len(drops) - 1 + at_once)  # the first piece falls for so many intervals
    lands = [round((at_once + i) * interval) for i in range(len(drops))]
    playing = length if ending == "clears" else length - AFTER[ending]
    moments = in_the_air(drops, lands, w, high, (high - 3) / (at_once * interval), range(playing))
    out, last = [shown(now) for now in moments], moments[-1]
    return out + blinking(above(last), drawn(last.cells(high)), AFTER[ending], margin) if ending == "fails" else out
