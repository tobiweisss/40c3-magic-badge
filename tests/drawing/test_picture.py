import pytest
from badge_magic.drawing.picture import H, W, blank, field_size, from_rows, in_field, on_display, to_grid, to_pixels, to_rows


def test_rows_go_there_and_back():
    grid = blank()
    grid[2][5] = grid[10][43] = 1
    assert from_rows(to_rows(grid)) == grid
    assert to_pixels(grid) == {(5, 2), (43, 10)} and to_grid(to_pixels(grid)) == grid
    for wrong in (["0" * W] * (H - 1), ["0" * (W - 1)] * H, ["2" * W] * H, "0" * W * H):
        with pytest.raises(ValueError):
            from_rows(wrong)


def test_the_playing_field_is_the_display_minus_a_margin():
    assert field_size(0) == (W, H) and field_size(2) == (W - 4, H - 4)
    grid = blank()
    grid[0][0] = grid[1][1] = grid[5][20] = 1
    assert in_field(grid, 1) == {(0, 0), (19, 4)}  # the corner pixel lies in the margin
    shown = on_display({(0, 0), (19, 4), (-1, 0), (W - 1, 0)}, 1)  # outside the field, and off the display
    assert to_pixels(shown) == {(1, 1), (20, 5), (0, 1)}
