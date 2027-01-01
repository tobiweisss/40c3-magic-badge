"""Sorting: bars of different heights that a sorting algorithm puts in order, as a block of a timeline.

The algorithm is run once, and a state is kept after each comparison or move. As many of them are shown as the block
has frames, so every algorithm is done when the block ends: a slow one just does more per frame. The bars it works on
are drawn inverted. When all is in order, a mark runs across the bars once more, as in the well-known videos.
"""

import random
from collections.abc import Callable, Iterator

from .picture import Cell, Grid, field_size, on_display, sampled
from .seeds import rng as seeded

Marks = tuple[int, ...]  # the places an algorithm works on
Steps = Iterator[Marks]  # an algorithm sorts a list in place, and stops after each comparison or move


def _swap(a: list[int], i: int, j: int) -> Marks:
    a[i], a[j] = a[j], a[i]
    return i, j


def _bubble(a: list[int]) -> Steps:
    for end in range(len(a) - 1, 0, -1):
        moved = False
        for i in range(end):
            if a[i] > a[i + 1]:
                _swap(a, i, i + 1)
                moved = True
            yield i, i + 1
        if not moved:
            return


def _cocktail(a: list[int]) -> Steps:
    lo, hi, moved = 0, len(a) - 1, True
    while moved and lo < hi:
        moved = False
        for way in (range(lo, hi), range(hi - 1, lo - 1, -1)):
            for i in way:
                if a[i] > a[i + 1]:
                    _swap(a, i, i + 1)
                    moved = True
                yield i, i + 1
        lo, hi = lo + 1, hi - 1


def _gapped(a: list[int], gaps: list[int]) -> Steps:
    """Insertion sort of the elements that are `gap` places apart, for each gap in turn; the last one is 1."""
    for gap in gaps:
        for i in range(gap, len(a)):
            j = i
            yield (j,)
            while j >= gap and a[j - gap] > a[j]:
                yield _swap(a, j, j - gap)
                j -= gap


def _insertion(a: list[int]) -> Steps:
    return _gapped(a, [1])


def _shell(a: list[int]) -> Steps:
    return _gapped(a, [gap for gap in (23, 10, 4, 1) if gap < len(a)] or [1])


def _selection(a: list[int]) -> Steps:
    for i in range(len(a) - 1):
        least = i
        for j in range(i + 1, len(a)):
            if a[j] < a[least]:
                least = j
            yield i, j
        yield _swap(a, i, least)


def _quick(a: list[int]) -> Steps:
    todo = [(0, len(a) - 1)]
    while todo:
        lo, hi = todo.pop()
        if lo >= hi:
            continue
        pivot, i, j = a[(lo + hi) // 2], lo, hi
        while i <= j:
            while a[i] < pivot:
                yield i, j
                i += 1
            while a[j] > pivot:
                yield i, j
                j -= 1
            if i <= j:
                yield _swap(a, i, j)
                i, j = i + 1, j - 1
        todo += [(i, hi), (lo, j)]  # the left part first


def _merge(a: list[int]) -> Steps:
    size = 1
    while size < len(a):
        for lo in range(0, len(a), 2 * size):
            left, right = a[lo : lo + size], a[lo + size : lo + 2 * size]
            for k in range(lo, lo + len(left) + len(right)):
                # What is left of both parts stays visible behind the merged one, so no bar is missing or there twice.
                part = left if not right or left and left[0] <= right[0] else right
                a[k] = part.pop(0)
                a[k + 1 : k + 1 + len(left) + len(right)] = left + right
                yield (k,)
        size *= 2


def _heap(a: list[int]) -> Steps:
    def sift(root: int, end: int) -> Steps:
        while (child := 2 * root + 1) < end:
            if child + 1 < end and a[child] < a[child + 1]:
                child += 1
            if a[root] >= a[child]:
                yield root, child
                return
            yield _swap(a, root, child)
            root = child

    for root in range(len(a) // 2 - 1, -1, -1):
        yield from sift(root, len(a))
    for end in range(len(a) - 1, 0, -1):
        yield _swap(a, 0, end)
        yield from sift(0, end)


ALGORITHMS: dict[str, Callable[[list[int]], Steps]] = {
    "quick": _quick, "merge": _merge, "heap": _heap, "shell": _shell,
    "insertion": _insertion, "selection": _selection, "bubble": _bubble, "cocktail": _cocktail,
}  # fmt: skip
ORDERS = ("random", "nearly", "reversed")
ENDINGS = ("shuffles", "stays")
DRAWN = ("bars", "dots")
# Settings: name -> (default, choices), or for a whole number (default, (lowest, highest))
OPTIONS = {
    "algorithm": ("quick", tuple(ALGORITHMS)),
    "order": ("random", ORDERS),
    "bar_width": (1, (1, 4)),  # in pixels
    "drawn": ("bars", DRAWN),
    "ending": ("shuffles", ENDINGS),
}


def start(n: int, order: str, rng: random.Random) -> list[int]:
    """The numbers 0 .. n - 1 in the order in which they are before they get sorted."""
    a = list(range(n))
    if order == "reversed":
        return a[::-1]
    if order == "random":
        rng.shuffle(a)
        return a
    for _ in range(max(2, n // 5)):  # a few of them are some places off
        i = rng.randrange(n - 1)
        _swap(a, i, min(n - 1, i + rng.randint(1, max(2, n // 6))))
    return a


def sort(a: list[int], algorithm: str) -> list[tuple[list[int], Marks]]:
    """The states while `a` gets sorted: the numbers, and the places the algorithm works on. `a` stays as it is."""
    now = list(a)
    return [(list(a), ())] + [(list(now), marks) for marks in ALGORITHMS[algorithm](now)]


def frames(c: dict, margin: int) -> list[Grid]:
    w, h = field_size(margin)
    length, thick = c["length"], c["bar_width"]
    pitch = thick + (thick > 1)  # bars of one pixel stand side by side, others have a gap
    n = (w + pitch - thick) // pitch
    left = (w - (n * pitch - (pitch - thick))) // 2

    def height(number: float) -> int:
        return round(1 + number * (h - 1) / (n - 1))

    def drawn(numbers: list, marks: Marks = ()) -> Grid:
        cells: list[Cell] = []
        for i, number in enumerate(numbers):
            top = h - height(number)
            if c["drawn"] == "dots":
                lit = range(h) if i in marks else (top,)
            else:
                lit = range(top) if i in marks else range(top, h)
            cells += [(left + i * pitch + x, y) for x in range(thick) for y in lit]
        return on_display(cells, margin)

    first = start(n, c["order"], seeded(c["seed"], "sorting"))
    states = sort(first, c["algorithm"])
    done = states[-1][0]
    check = max(4, length // 8)
    back = max(4, length // 8) if c["ending"] == "shuffles" else 0
    out = [drawn(*state) for state in sampled(states, length - check - 1 - back)]
    wide = max(1, n // 12)  # of the mark that runs across the sorted bars
    out += [drawn(done, tuple(range(at, at + wide))) for at in (round(k * (n - 1) / (check - 1)) for k in range(check))]
    out.append(drawn(done))
    # Back to the order of the first frame, which comes next when the block loops.
    return out + [drawn([b + (a - b) * k / (back + 1) for a, b in zip(first, done)]) for k in range(1, back + 1)]
