"""Letter rain: the new letters fall from above into their places."""

import random

from ..picture import H, W, Grid, Pixels, hop, middle, shifted, to_grid, to_pixels


def _letters_of(picture: Pixels) -> list[list[Pixels]]:
    """The parts of a finished picture that look like letters, by line: first what spans the display (a border),
    then the lower line, then the upper one."""
    rest, wide, small = set(picture), [], []
    edge_pixels = {(x, y) for x, y in rest if x in (0, W - 1) or y in (0, H - 1)}
    if len(edge_pixels) > (W + H) / 2 and any(x in (0, W - 1) for x, _ in edge_pixels):  # a border, which may touch outlines
        wide.append(edge_pixels)
        rest -= edge_pixels
    while rest:
        piece, edge = set(), [rest.pop()]
        while edge:
            x, y = edge.pop()
            piece.add((x, y))
            near = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} & rest
            rest -= near
            edge += near
        xs = [x for x, _ in piece]
        side = len(piece) == H and set(xs) in ({0}, {W - 1})  # of a border
        (wide if side or max(xs) - min(xs) > W * 0.9 else small).append(piece)
    rows = sorted({y for piece in small for _, y in piece})
    gaps = [(a, b) for a, b in zip(rows, rows[1:]) if b > a + 1]
    lines = [small]
    if len(gaps) == 1 and gaps[0][0] - rows[0] >= 3 and rows[-1] - gaps[0][1] >= 3:  # not just the dot of an i
        lines = [[p for p in small if min(y for _, y in p) >= gaps[0][1]], [p for p in small if max(y for _, y in p) <= gaps[0][0]]]
    out = [wide]
    for line in lines:
        letters: list[Pixels] = []
        for piece in sorted(line, key=lambda p: min(x for x, _ in p)):  # what shares a column is one letter
            if letters and min(x for x, _ in piece) <= max(x for x, _ in letters[-1]):
                letters[-1] |= piece
            else:
                letters.append(set(piece))
        out.append(letters)
    return out


def _falling_order(picture: Pixels, by: str, start: str, rng: random.Random) -> list[tuple[Pixels, float]]:
    """Letters or grains and when they fall: 0 is first, 1 is last."""

    def place(x: float) -> float:
        if start == "random":
            return rng.random()
        return {"left": x / W, "right": 1 - x / W, "middle": abs(x - (W - 1) / 2) / (W / 2)}[start]

    if by == "letters":
        parts = [p for line in _letters_of(picture) for p in sorted(line, key=lambda p: place(middle(p)))]
        return [(p, i / max(1, len(parts) - 1)) for i, p in enumerate(parts)]
    late = {(x, y): 0.5 * place(x) + 0.3 * (H - 1 - y) / H + 0.2 * rng.random() for x, y in sorted(picture)}
    for x in {x for x, _ in late}:  # each column fills from the bottom
        column = sorted((p for p in late if p[0] == x), key=lambda p: -p[1])
        late |= dict(zip(column, sorted(late[p] for p in column)))
    first, last = min(late.values(), default=0), max(late.values(), default=0)
    return [({p}, (t - first) / (last - first or 1)) for p, t in late.items()]


def rain(a: Grid, b: Grid, n: int, rng: random.Random, by: str, start: str, bounces: int, old: str) -> list[Grid]:
    """n frames in which the letters or grains of `b` fall from above to their places.

    `old` is what happens to `a`: it "falls" out of the display, is "covered" bit by bit, or is "gone" at once.
    """
    before, last = to_pixels(a), n + 1  # at frame `last`, everything is in place
    shares = (1, 0.6, 0.4)[: 1 + bounces] if by == "letters" else (1,)  # duration of the fall and of each bounce
    fall = min(max(4, min(8, last / 3)), last / sum(shares))
    spread = last - fall * sum(shares)
    lead = min(fall * 0.6, spread) if old == "falls" and before else 0  # the old picture goes first
    spread -= lead
    parts = _falling_order(to_pixels(b), by, start, rng)
    leaving = _falling_order(before, by, start, rng) if old == "falls" else []
    lowest = [max(y for _, y in part) for part, _ in parts]
    above = {}  # column -> the parts that cover the old picture there
    if old == "covered" and parts:
        spans = [(min(x for x, _ in part), max(x for x, _ in part)) for part, _ in parts]
        for x in range(W):
            away = [max(0, lo - x, x - hi) for lo, hi in spans]
            above[x] = [i for i, d in enumerate(away) if d == min(away)]
    reached = [-1] * len(parts)  # the lowest row each part has come to

    def height(i: int, t: float) -> int:
        """Pixels above its place, t frames after the part began to fall."""
        if t < fall:
            return round((lowest[i] + 2) * (1 - (t / fall) ** 2))  # from above the display
        t -= fall
        for share, high in zip(shares[1:], (3, 1)):
            if t < fall * share:
                return hop(t, fall * share, high)
            t -= fall * share
        return 0

    out = []
    for t in range(1, last):
        picture: Pixels = set()
        for part, late in leaving:
            u = max(0, t - late * spread) / fall
            picture |= shifted(part, 0, round(H * u * u))
        for i, (part, late) in enumerate(parts):
            if (since := t - lead - late * spread) > 0:
                up = height(i, since)
                reached[i] = max(reached[i], lowest[i] - up)
                picture |= shifted(part, 0, -up)
        if above:
            picture |= {(x, y) for x, y in before if y > max(reached[i] if reached[i] < lowest[i] else H for i in above[x])}
        out.append(to_grid(picture))
    return out
