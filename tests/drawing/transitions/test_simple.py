"""Wipes in every shape (straight, diagonal, jagged, soft, arrow, chevron, Pac-Man) and flashes (drawing/transitions/simple.py)."""

import itertools

import pytest
from badge_magic.show import settings
from badge_magic.show import timeline as tl
from badge_magic.drawing.picture import H, W
from show_helpers import change, lit
from show_helpers import picture as text_picture

DARK, FULL = [[0] * W for _ in range(H)], [[1] * W for _ in range(H)]
SHAPES, FRONTS, _, CLEARANCES = (choices for _, choices in settings.TRANSITION_OPTIONS["wipe"].values())


def picture(text):
    return tl.compile_timeline({"timeline": {"blocks": [{"type": "text", "text": text, "font": "large"}]}})[0][0]


def wipe(a, b, frames=20, direction="right", **options):
    return tl.transition({"type": "wipe", "frames": frames, "direction": direction, "seed": 1} | options, a, b)


def mirrored(g):
    return [row[::-1] for row in g]


def differences(a, b):
    return sum(u != v for ra, rb in zip(a, b) for u, v in zip(ra, rb))


@pytest.mark.parametrize(("edge", "front"), list(itertools.product(SHAPES, FRONTS)))
def test_every_shape_leads_from_the_old_picture_to_the_new_one(edge, front):
    a, b = picture("HELLO"), picture("BADGE")
    for direction in settings.DIRECTIONS:
        fs = wipe(a, b, 60, direction, edge=edge, front=front)
        assert len(fs) == 60
        across = H if direction in ("left", "right") else W
        assert differences(fs[0], a) <= 3 * across and differences(fs[-1], b) <= 3 * across  # no jump at either end
        assert differences(fs[30], a) and differences(fs[30], b)


@pytest.mark.parametrize(("edge", "front"), list(itertools.product([s for s in SHAPES if s != "soft"], FRONTS)))
def test_every_shape_faces_its_direction(edge, front):
    a, b = picture("HELLO"), picture("BADGE")
    right = wipe(a, b, edge=edge, front=front)
    left = wipe(mirrored(a), mirrored(b), direction="left", edge=edge, front=front)
    assert [mirrored(f) for f in left] == right
    down = wipe(a, b, direction="down", edge=edge, front=front)
    up = wipe(a[::-1], b[::-1], direction="up", edge=edge, front=front)
    assert [f[::-1] for f in up] == down


@pytest.mark.parametrize("edge", [s for s in SHAPES if s != "pacman"])
def test_an_invisible_edge_shows_nothing_but_the_two_pictures(edge):
    a, b = picture("HELLO"), picture("BADGE")
    assert wipe(a, b, edge=edge) == wipe(a, b, edge=edge, front="hidden")
    for f in wipe(a, b, edge=edge):
        assert all(f[y][x] in (a[y][x], b[y][x]) for y in range(H) for x in range(W))
    assert not any(map(any, sum(wipe(DARK, DARK, edge=edge), [])))


def reach(frame):
    """How far the new picture has come in each row, from the left."""
    return [sum(row) for row in frame]


def test_an_arrow_points_ahead_and_a_chevron_back():
    arrow, chevron = (reach(wipe(DARK, FULL, edge=edge)[9]) for edge in ("arrow", "chevron"))
    middle = H // 2
    assert arrow[: middle + 1] == sorted(set(arrow[: middle + 1])) and arrow == arrow[::-1]
    assert chevron[: middle + 1] == sorted(set(chevron[: middle + 1]), reverse=True) and chevron == chevron[::-1]


@pytest.mark.parametrize("front", ["line", "solid"])
@pytest.mark.parametrize("edge", ["straight", "diagonal", "jagged", "arrow", "chevron"])
def test_a_drawn_edge_can_be_seen_and_leaves_again(edge, front):
    counts = [sum(map(sum, f)) for f in wipe(DARK, DARK, 60, edge=edge, front=front)]
    assert max(counts) >= 2 * H and counts[-1] <= 12
    on_full = wipe(FULL, FULL, 60, edge=edge, front=front)
    assert max(sum(map(sum, f)) for f in on_full[20:40]) < W * H  # dark pixels set it apart


@pytest.mark.parametrize(("direction", "count"), [("right", 1), ("left", 1), ("up", 4), ("down", 4)])
def test_pac_man_opens_and_closes_his_mouth(direction, count):
    half, wide, half_again, closed = (sum(map(sum, f)) for f in wipe(DARK, DARK, 40, direction, edge="pacman")[19:23])
    assert 25 * count < wide < min(half, half_again) and max(half, half_again) < closed


def test_pac_man_eats_the_old_picture():
    eaten = [sum(not any(column) for column in zip(*f)) for f in wipe(FULL, DARK, 40, edge="pacman")]
    assert eaten[0] == 0 and eaten[-1] > 0.75 * W
    assert all(b >= a - 2 for a, b in zip(eaten, eaten[1:]))  # more and more, but for the gap in front of his mouth
    for f in wipe(DARK, FULL, 40, edge="pacman"):  # the new picture comes behind him only
        new = [x for x in range(W) if all(column[x] for column in f)]
        assert all(all(f[y][x] for y in range(H)) for x in range(max(new, default=0) - 8))


@pytest.mark.parametrize(("direction", "first"), [("up", True), ("down", False)])
def test_pac_men_can_go_up_and_down_in_turn(direction, first):
    lanes = range(0, W, H)
    ups, downs = (wipe(DARK, FULL, 16, d, edge="pacman") for d in ("up", "down"))
    for k, f in enumerate(wipe(DARK, FULL, 16, direction, edge="pacman", lanes="alternating")):
        for i, x in enumerate(lanes):
            like = ups if (i % 2 == 0) == first else downs
            assert [row[x : x + H] for row in f] == [row[x : x + H] for row in like[k]]


@pytest.mark.parametrize(("edge", "front"), [("arrow", "solid"), ("chevron", "solid"), ("chevron", "line"), ("straight", "line"), ("pacman", "hidden")])
@pytest.mark.parametrize("direction", settings.DIRECTIONS)
def test_the_gap_around_a_shape(edge, front, direction):
    """In a picture that is lit everywhere, only the gap is dark; without one, only what belongs to Pac-Man."""
    dark = []
    for clearance in CLEARANCES:
        fs = wipe(FULL, FULL, 60, direction, edge=edge, front=front, clearance=clearance)
        dark.append(max(W * H - sum(map(sum, f)) for f in fs))
        across = H if direction in ("left", "right") else W
        assert differences(fs[0], FULL) <= 3 * across and differences(fs[-1], FULL) <= 3 * across
    assert dark == sorted(dark) and dark[-1] > dark[1] > dark[0]
    if edge != "pacman":
        assert dark[0] == 0


def test_a_solid_chevron_is_filled():
    """From its notched front to its straight back, every row is one lit stretch; as a line it is hollow."""
    f = wipe(DARK, DARK, 20, edge="chevron", front="solid")[9]
    spans = [[x for x, v in enumerate(row) if v] for row in f]
    assert all(s == list(range(s[0], s[-1] + 1)) for s in spans)
    assert len({s[0] for s in spans}) == 1 and len(spans[0]) > len(spans[H // 2]) >= 3
    line = wipe(DARK, DARK, 20, edge="chevron", front="line")[9]
    assert sum(map(sum, line)) < 0.6 * sum(map(sum, f))


@pytest.mark.parametrize("flashes", range(1, 6))
def test_number_of_flashes(flashes):
    bright = [lit(f) > W * H / 2 for f in change("flash", text_picture("A"), text_picture("B"), 12, flashes=flashes)]
    assert sum(now and not before for before, now in zip([False, *bright], bright)) == flashes


@pytest.mark.parametrize("direction", ["up", "down"])
def test_push_up_and_down_slides_both_pictures_whole(direction):
    a, b = text_picture("A"), text_picture("B")
    both = a + b if direction == "up" else b + a
    offsets = []
    for frame in change("push", a, b, 12, direction=direction):
        offsets.append(next(k for k in range(H + 1) if both[k : k + H] == frame))  # a window onto the two pictures
    assert offsets == sorted(offsets, reverse=direction == "down") and offsets[-1] == (H if direction == "up" else 0)
