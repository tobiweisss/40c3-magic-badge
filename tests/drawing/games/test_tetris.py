"""Tetris: how pieces land and rows go, and the three kinds of games (drawing/games/tetris.py)."""

import random
from itertools import pairwise

import pytest
from badge_magic.drawing.games import tetris
from badge_magic.drawing.picture import H, W, to_pixels
from .helpers import SEEDS, blinks_at_the_end, frames


def test_the_seven_pieces_and_their_turns():
    assert {name: len(shapes) for name, shapes in tetris.PIECES.items()} == {"I": 2, "O": 1, "T": 4, "S": 2, "Z": 2, "J": 4, "L": 4}
    assert all(len(shape) == 4 and min(x for x, _ in shape) == min(y for _, y in shape) == 0 for shapes in tetris.PIECES.values() for shape in shapes)


def test_a_piece_lands_on_what_is_below_it():
    bar = next(s for s in tetris.PIECES["I"] if tetris._size(s) == (4, 1))
    assert tetris.landing(set(), bar, 0) == 0
    assert tetris.landing({(2, 0), (2, 1)}, bar, 0) == 2 and tetris.landing({(4, 0)}, bar, 0) == 0


def test_full_rows_go_and_the_rest_comes_down():
    board = {(x, y) for x in range(5) for y in (0, 2)} | {(1, 1), (3, 3)}
    assert sorted(tetris.full_rows(board, 5)) == [0, 2]
    assert tetris.without(board, [0, 2]) == {(1, 0), (3, 1)}


BOARDS = [(11, 44), (11, 39), (11, 36), (5, 19), (4, 18), (3, 17), (5, 33)]  # small and large blocks, with and without the panel and margins


def drops(ending, pieces, seed, w=11, high=44, filled=0.05):
    if ending == "clears":
        return tetris._won(w, pieces, random.Random(seed))
    if ending == "fails":
        return tetris._lost(w, high, pieces, seed)
    return tetris._endless(w, high, pieces, filled, random.Random(seed))


@pytest.mark.parametrize("ending", tetris.ENDINGS)
@pytest.mark.parametrize("w, high", BOARDS[1:])
@pytest.mark.parametrize("pieces", [3, 11, 20, 44])
def test_every_piece_falls_into_its_place_by_the_rules(ending, w, high, pieces):
    for seed in range(3):
        game = drops(ending, pieces, seed, w, high)
        board = game[0].before
        for d in game:
            piece = tetris._at(d.shape, d.x, d.y)
            assert d.before == board and not piece & board and all(0 <= x < w for x, _ in piece)
            assert d.y == 0 or any((x, y - 1) in board for x, y in piece)  # it rests on something
            assert not any((x, above) in board for x, y in piece for above in range(y, 60))  # and nothing was in its way
            assert d.after == tetris.without(board | piece, tetris.full_rows(board | piece, w))
            board = d.after


@pytest.mark.parametrize("w, high", BOARDS)
def test_a_game_that_is_won_starts_and_ends_with_an_empty_board(w, high):
    for seed in SEEDS:
        for pieces in (3, 11, 24, 44):
            game = drops("clears", pieces, seed, w, high)
            assert not game[0].before and not game[-1].after
            assert len(game) % w == 0 and (abs(len(game) - pieces) <= w / 2 or len(game) == w)  # the nearest possible number


@pytest.mark.parametrize("w, high", BOARDS)
def test_an_endless_game_leads_back_to_where_it_started(w, high):
    for seed in SEEDS:
        for filled in tetris.FILLED.values():
            game = drops("plays_on", 11, seed, w, high, filled)
            assert game[0].before and game[0].before == game[-1].after
            assert max(y for d in game for _, y in d.before) < high - 1
            assert any(len(tetris.full_rows(d.before | tetris._at(d.shape, d.x, d.y), w)) == 4 for d in game)


def test_an_endless_game_loops_without_a_jump():
    """Two rounds are the same as one round twice, also for the pieces in the air."""
    game = drops("plays_on", 11, 1)
    lands = [6 * k for k in range(44)]
    shown = [now.cells(44) for now in tetris.in_the_air(game * 4, lands, 11, 44, 44 / 18, range(0, 198))]
    assert shown[66:132] == shown[132:198]


def test_a_pile_that_stays_high_is_higher():
    low, high = (min(len(d.before) for d in drops("plays_on", 11, 1, filled=filled)) for filled in tetris.FILLED.values())
    assert high > low + 80


@pytest.mark.parametrize("w, high", BOARDS)
def test_a_lost_game_fills_the_board_but_not_densely(w, high):
    for seed in range(4):
        game = drops("fails", 11, seed, w, high)
        last = game[-1]
        assert not game[0].before and last.y + tetris._size(last.shape)[1] == high  # it is over when the first piece
        assert all(d.y + tetris._size(d.shape)[1] < high for d in game[:-1])  # touches the top
        assert 0.4 * w * high < len(last.before) < 0.8 * w * high  # neither a thin tower nor a wall


@pytest.mark.parametrize("w, high", [(11, 38), (5, 19)])
def test_a_game_is_lost_by_some_mistakes_but_not_only(w, high, monkeypatch):
    right, real = [], tetris._Player.choose

    def watched(player, board, before, lucky):
        name, shape, x = real(player, board, before, lucky)
        right.append((shape, x) == player.places(board, name, lucky)[0][1:])
        return name, shape, x

    monkeypatch.setattr(tetris._Player, "choose", watched)
    games = [drops("fails", 11, seed, w, high) for seed in range(8)]
    assert 0.1 < 1 - sum(right) / len(right) < 0.4
    names = ["".join(tetris.name_of(d.shape) for d in game) for game in games]
    assert all(len(set(game)) >= 5 for game in names)  # of the seven pieces
    assert not any(a + a in game for game in names for k in range(len(game)) for a in [game[k : k + 4]] if len(a) == 4)  # nothing repeats


def test_a_game_is_over_if_no_piece_fits_any_more():
    full = {(x, y) for x in range(3) for y in range(16) if (x + y) % 3}
    board = full | {(x, 15) for x in range(3)}
    assert tetris._Player(3, 17, random.Random(1)).choose(board, "I", False) is None


def test_a_lost_game_takes_about_as_many_pieces_as_asked():
    for seed in range(4):
        assert all(abs(len(drops("fails", pieces, seed, 5, 19)) - pieces) <= 8 for pieces in (36, 44))
        # As the hint in the editor says it: about 20 and 75
        assert 12 <= len(drops("fails", 3, seed, 5, 19)) <= 36 and 60 <= len(drops("fails", 3, seed, 11, 38)) <= 95


@pytest.mark.parametrize("at_once", [1, 2, 3, 6])
@pytest.mark.parametrize("ending", tetris.ENDINGS)
@pytest.mark.parametrize("w, high", BOARDS[1:4])
def test_pieces_in_the_air_keep_apart_and_never_turn_back(at_once, ending, w, high):
    at_once = min(at_once, tetris.most_in_the_air(high))
    for seed in range(4):
        game = drops(ending, 16, seed, w, high)
        interval = 60 / (len(game) + at_once)
        lands = [round((at_once + i) * interval) for i in range(len(game))]
        flights: list[list] = [[] for _ in game]
        for frame, air in enumerate(tetris.in_the_air(game, lands, w, high, (high - 3) / (at_once * interval), range(60))):
            for a, b in pairwise(sorted(air.pieces)):
                one, other = (tetris._at(*air.pieces[i]) for i in (a, b))
                assert not any((x + dx, y + dy) in other for x, y in one for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))
            for i, piece in air.pieces.items():
                assert not tetris._at(*piece) & air.board
                flights[i].append(piece)
                assert piece[2] + tetris._size(piece[0])[1] <= high
        for d, flight in zip(game[:-1], flights):  # the last piece of a lost game may not have room to fall
            if interval >= 2:
                assert flight and flight[0][2] + tetris._size(flight[0][0])[1] == high - 1  # it begins one row below the top
            assert all(b[2] <= a[2] + (at_once > 3) for a, b in pairwise(flight))  # never up, or hardly if it is crowded
            shapes = [shape for shape, _, _ in flight]
            assert sum(a != b for a, b in pairwise(shapes)) <= 1 and set(shapes) <= {d.first, d.shape}


def test_a_piece_turns_by_a_quarter_at_most():
    for name, turns in tetris.PIECES.items():
        for k, shape in enumerate(turns):
            first = turns.index(tetris.drop(set(), 11, name, shape, 0).first)
            assert (k - first) % len(turns) in (0, 1, len(turns) - 1)


def test_the_board_is_empty_at_the_start_and_at_the_end():
    for size in (1, 2):
        for seed in SEEDS:
            fs = frames(type="tetris", seed=seed, block_size=size, panel="none")
            assert len(to_pixels(fs[0])) <= 16 and not to_pixels(fs[-1]) and any(map(to_pixels, fs[1:-5]))


def test_the_pieces_reach_the_top_when_it_fails():
    for falls, top in (("left", W - 1), ("right", 0)):
        for size in (1, 2):
            for seed in range(3):
                fs = frames(type="tetris", seed=seed, ending="fails", falls=falls, block_size=size, panel="none")
                assert blinks_at_the_end(fs)
                assert any(x == top for f in fs[-2:] for x, _ in to_pixels(f))


@pytest.mark.parametrize("ending", tetris.ENDINGS)
@pytest.mark.parametrize("inverted", [False, True])
@pytest.mark.parametrize("panel", ["rounded", "frame", "box"])
def test_the_panel_shows_the_piece_that_comes_next(panel, inverted, ending):
    shown, deep = set(), tetris.PANELS[panel]
    for f in frames(type="tetris", seed=2, ending=ending, panel=panel, inverted=inverted):
        lit = frozenset((y, x - (W - deep)) for x, y in to_pixels(f) if x >= W - deep)  # as it is seen upright
        shown.add(lit)
        low = 4 if panel == "box" else 2
        place = {(x, y) for x in range(3, 8) for y in (low, low + 1)}
        piece = place - lit if inverted else place & lit
        around = {(x + dx, y + dy) for x, y in piece for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - piece
        assert len(piece) == 4 and (around <= lit if inverted else not around & lit)  # with room around it
        assert {(x, 0) for x in range(1, H - 1)} <= lit  # apart from the board
        assert ((0, 0) in lit) == (panel != "rounded")
    assert 4 <= len(shown) <= 7  # only the piece changes


@pytest.mark.parametrize("inverted", [False, True])
@pytest.mark.parametrize("panel", ["rounded", "frame", "box"])
def test_the_panel_fits_in_every_field(panel, inverted):
    for margin in range(4):
        wide, deep = H - 2 * margin, tetris.PANELS[panel]
        pictures = {frozenset(tetris._panel(panel, inverted, wide, turns[-1])) for turns in tetris.PIECES.values()}
        assert len(pictures) == 7 and all(0 <= x < wide and 0 <= y < deep for p in pictures for x, y in p)


@pytest.mark.parametrize("inverted", [False, True])
@pytest.mark.parametrize("panel", tetris.PANELS)
def test_a_lost_game_ends_right_below_the_panel(panel, inverted):
    for size in (1, 2):
        deep = tetris.PANELS[panel]
        line = W - 1 - deep
        for seed in range(3):
            last = to_pixels(frames(type="tetris", seed=seed, ending="fails", block_size=size, panel=panel, inverted=inverted)[-1])
            assert any((line, y) in last for y in range(H))


@pytest.mark.parametrize("panel", ["rounded", "frame", "box"])
def test_the_inverted_panel_is_as_large_as_the_frame(panel):
    """It is lit in all rows and columns where the frame is, and only what is around the piece changes."""
    for margin in range(2):
        for turns in tetris.PIECES.values():
            framed, inverted = (tetris._panel(panel, on, H - 2 * margin, turns[0]) for on in (False, True))
            piece = framed - inverted
            assert len(piece) == 4 and framed - piece <= inverted
            assert all({cell[axis] for cell in framed} == {cell[axis] for cell in inverted} for axis in (0, 1))


def test_the_next_piece_is_the_one_that_appears_then():
    game = drops("clears", 22, 1, high=17)
    moments = tetris.in_the_air(game, [round(8 + 2.5 * i) for i in range(22)], 11, 17, 2.3, range(66))
    for a, b in pairwise(moments):
        assert not set(a.pieces) & set(range(a.next, 99))
        assert b.next == a.next or a.next in b.pieces


def test_large_blocks_are_squares():
    for f in frames(type="tetris", seed=1, block_size=2, panel="none"):
        lit = to_pixels(f)
        assert all({(x // 2 * 2 + a, y // 2 * 2 + b) for a in (0, 1) for b in (0, 1)} <= lit for x, y in lit)


def test_falling_to_the_other_side_turns_the_board():
    left, right = (frames(type="tetris", seed=1, falls=falls) for falls in ("left", "right"))
    assert all({(W - 1 - x, H - 1 - y) for x, y in to_pixels(a)} == to_pixels(b) for a, b in zip(left, right, strict=True))
