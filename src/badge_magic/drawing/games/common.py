"""What the games share: how a game ends, and the blinking loser."""


from ..picture import Grid, on_display


Cell = tuple[int, int]
ENDINGS = ("fails", "plays_on")
LOSERS = ("random", "left", "right")
MIN_BLINK = 4  # frames in which the loser blinks, at least


def blinking(still: list[Cell], loser: list[Cell], count: int, margin: int) -> list[Grid]:
    """`count` frames in which the loser blinks: first gone, then back, and so on."""
    return [on_display(still + ([] if k % 2 == 0 else loser), margin) for k in range(count)]
