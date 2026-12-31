"""Helpers shared by the tests of Pong and Snake."""

from badge_magic.drawing.games.common import MIN_BLINK
from badge_magic.show.timeline import compile_timeline


SEEDS = range(6)


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [options]}})[0]


def column(frame, x):
    return [row[x] for row in frame]


def blinks_at_the_end(fs, count=MIN_BLINK):
    """The last frames alternate between two pictures."""
    end = fs[-count:]
    return all(a != b for a, b in zip(end, end[1:])) and all(a == b for a, b in zip(end, end[2:]))
