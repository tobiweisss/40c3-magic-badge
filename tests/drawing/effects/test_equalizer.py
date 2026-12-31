"""The equalizer (drawing/effects/equalizer.py)."""

from badge_magic.drawing.picture import H, W
from badge_magic.show.timeline import compile_timeline


def frames(**options):
    return compile_timeline({"timeline": {"blocks": [{"type": "generator"} | options]}})[0]


def test_the_equalizer_has_bars_from_the_bottom_up():
    for f in frames(effect="equalizer", peaks="off", seed=2):
        for x in range(W):
            column = [f[y][x] for y in range(H)]
            top = column.index(1) if 1 in column else H
            assert all(column[top:])
