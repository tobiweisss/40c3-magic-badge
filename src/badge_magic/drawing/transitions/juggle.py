"""Juggle: the pixels hop to their new places."""

import random

from ..picture import H, W, Grid, Pixels, hop, in_field, on_display


def _lowest_first(targets: list) -> list:
    """Reorder the places where pixels land one after the other, so that each column fills from the bottom."""
    columns: dict[int, list] = {}
    for x, y in targets:
        columns.setdefault(x, []).append((x, y))
    for column in columns.values():
        column.sort(key=lambda p: p[1])  # the last one is taken first
    return [columns[x].pop() for x, _ in targets]


def _hopping_change(
    before: Pixels, after: Pixels, n: int, w: int, rng: random.Random,
    height: str = "medium", air: str = "medium", order: str = "top", path: str = "mixed", bounces: int = 0,
) -> list[Pixels]:  # fmt: skip
    """n frames between two pictures: pixels jump from where there are too many to where some are missing."""
    steps = n + 1
    # The longer a jump takes, the more pixels are in the air at the same time.
    duration = {"few": max(3, steps // 8), "medium": max(5, min(10, steps // 4)), "many": max(5, steps * 3 // 4)}[air]
    shares = (1, 0.6, 0.4)[: 1 + bounces]  # duration of the jump and of each bounce after it
    duration = min(duration, steps / sum(shares))
    busy = duration * sum(shares)
    common = before & after
    leaves = {
        "top": lambda p: p[1], "left": lambda p: p[0], "right": lambda p: -p[0],
        "middle": lambda p: abs(p[0] - (w - 1) / 2), "random": lambda p: 0,
    }[order]  # fmt: skip
    surplus = sorted(before - after, key=lambda p: (leaves(p), rng.random()))
    missing = sorted(after - before, key=lambda p: (-p[1], rng.random()))  # the new pile grows from the bottom
    if order != "top":
        missing = _lowest_first(sorted(missing, key=lambda p: (leaves(p), rng.random())))
    # If the piles differ in size, some pixels split up or merge on the way.
    count = max(len(surplus), len(missing))
    sources = [surplus[i * len(surplus) // count] for i in range(count)] if surplus else missing
    targets = [missing[i * len(missing) // count] for i in range(count)] if missing else surplus
    if path != "mixed" and before and after:
        # Give each source a target in about the same column, or in the mirrored one. If one of the pictures
        # contains the other, there is nothing to leave or to fill: pixels split off or merge then.
        first = surplus or sorted(before, key=lambda p: (leaves(p), rng.random()))
        last = missing or sorted(after)
        sources = [first[i * len(first) // count] for i in range(count)]
        ends = sorted((last[i * len(last) // count] for i in range(count)), key=lambda p: -p[0] if path == "across" else p[0])
        nearest = dict(zip(sorted(range(count), key=lambda i: (sources[i][0], i)), ends))
        targets = _lowest_first([nearest[i] for i in range(count)])
    jumps = []  # start, from, to, height
    left: dict[tuple[int, int], float] = {}
    landed: dict[tuple[int, int], float] = {}
    for i, (source, target) in enumerate(zip(sources, targets)):
        start = (steps - busy) * i / max(1, count - 1)
        share = rng.uniform(0.5, 1)  # 1: up to the top edge
        share = {"low": 0.4 * share, "medium": share, "high": 0.8 + 0.2 * share}[height]
        jumps.append((start, source, target, share * (source[1] + target[1]) / 2))
        left.setdefault(source, start)
        landed.setdefault(target, start + duration)

    # Pixels of the surface that stay in place hop, too, while nothing lies on them.
    hops = []
    highest = {"low": 2, "medium": 5, "high": H}[height]
    for x in range(w):
        column = [y for px, y in common if px == x]
        if not column:
            continue
        begin = max((left[p] for p in surplus if p[0] == x), default=0)
        end = min((landed[p] for p in missing if p[0] == x), default=steps)
        start = begin + rng.uniform(0, 12)
        while start + 6 <= end:
            hops.append((x, min(column), start, rng.randint(2, max(2, min(highest, min(column))))))
            start += rng.uniform(8, 20)

    pictures = []
    for t in range(1, steps):
        picture = common | {p for p in surplus if t <= left[p]} | {p for p in missing if t >= landed[p]}
        for x, y, start, high in hops:
            lift = hop(t - start, 6, high)
            if lift:
                picture = picture - {(x, y)} | {(x, y - lift)}
        for start, _, (x, y), high in jumps if bounces else ():
            start += duration
            for share, lower in zip(shares[1:], (0.4, 0.15)):
                lift = hop(t - start, duration * share, max(1, round(high * lower)))
                if lift and (x, y - 1) not in picture:  # nothing has landed on it yet
                    picture = picture - {(x, y)} | {(x, max(0, y - lift))}
                start += duration * share
        for start, (x0, y0), (x1, y1), high in jumps:
            u = (t - start) / duration
            if 0 < u < 1:
                y = y0 + (y1 - y0) * u - 4 * high * u * (1 - u)
                picture = picture | {(round(x0 + (x1 - x0) * u), max(0, round(y)))}
        pictures.append(picture)
    return pictures


def juggle(a: Grid, b: Grid, n: int, rng: random.Random, margin: int = 0, **options) -> list[Grid]:
    """n frames in which the pixels of `a` hop to their places in `b`; those that have a place already hop there."""
    pictures = _hopping_change(in_field(a, margin), in_field(b, margin), n, W - 2 * margin, rng, **options)
    return [on_display(p, margin) for p in pictures]
