"""Transitions: collapse and rise, juggling, letter rain, and what every setting does (drawing/transitions/)."""
import itertools

import pytest
from badge_magic.drawing.picture import to_pixels
from badge_magic.drawing.transitions import MATERIALS
from badge_magic.drawing.transitions.rain import _letters_of
from badge_magic.show import settings
from badge_magic.drawing.font import FONTS
from badge_magic.drawing.picture import H, W
from show_helpers import (
    BLANK, block, change, differences, fall, frames_of, lit, pause, picture, plan, rise, text, whole,
)  # fmt: skip


# ---------------------------------------------------------------- collapse and rise
@pytest.mark.parametrize("kind", MATERIALS)
def test_collapse_ends_on_the_ground(kind):
    result = plan(text(hold=1), fall(kind, frames=20), pause())
    frames = result.frames
    assert frames[-1] == frames[-2] == frames[-3]  # the pause keeps the pile
    assert not any(map(any, frames[-1][:5])) and any(frames[-1][H - 1])
    if kind != "snow":  # sand keeps every grain
        assert lit(frames[-1]) == lit(frames[0])


@pytest.mark.parametrize("kind", MATERIALS)
def test_a_rise_is_a_collapse_backwards(kind):
    up = plan(text(hold=1), rise(kind, frames=20, seed=3))  # rises into the text, which follows again
    down = plan(text(hold=1), fall(kind, frames=20, seed=3))
    assert frames_of(up, 1) == frames_of(down, 1)[::-1]


@pytest.mark.parametrize("margin", [0, 2])
def test_a_collapse_stays_in_its_playing_field(margin):
    result = plan(text(hold=1), fall("sand", frames=30, margin=margin))
    pile = result.frames[-1]
    assert any(pile[H - 1 - margin]) and not any(map(any, pile[H - margin :]))
    assert not any(row[x] for row in pile for x in [*range(margin), *range(W - margin, W)])
    assert lit(pile) == lit(frames_of(result, 1)[0])  # sand keeps every grain of the field


# ---------------------------------------------------------------- bindings
@pytest.mark.parametrize("kind", MATERIALS)
@pytest.mark.parametrize("margin", [0, 1])
def test_juggling_turns_one_pile_into_the_next(kind, margin):
    field = {"margin": margin}
    piles = [fall("sand_slow", **field), block("juggle", **field)]
    direct = plan(text("ABC"), *piles, rise(kind, seed=7, **field), text("XYZ"))
    paused = plan(text("ABC"), *piles, pause("next"), rise(kind, seed=7, **field), text("XYZ"))
    looped = plan(text("XYZ"), text("ABC"), *piles, rise(kind, seed=7, **field))  # rises into the first block
    for result, down, up in ((direct, 1, 3), (paused, 1, 4), (looped, 2, 4)):
        pile = frames_of(result, up)[0]  # where the text begins to rise
        hops = frames_of(result, down + 1)
        assert len(hops) == 16 and len({str(f) for f in hops}) > 12 and differences(hops[-1], pile) <= 12
        assert differences(hops[0], frames_of(result, down)[-1]) <= 12
        assert not result.problems
    assert frames_of(paused, 3) == [frames_of(paused, 4)[0]] * 2


@pytest.mark.parametrize("kind", ["wipe", "dissolve", "juggle", "morph", "sand_slow", "snow"])
def test_transitions_lead_to_the_next_start(kind):
    change = rise(kind, frames=30) if kind in MATERIALS else block(kind, frames=30)
    result = plan(text("ABC"), change, text("XYZ", outline="solid"))
    assert differences(frames_of(result, 1)[-1], frames_of(result, 2)[0]) <= 12


# ---------------------------------------------------------------- settings of transitions
OPTIONS = [(kind, key, value) for kind, options in settings.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


def middle(frame):
    columns = [x for row in frame for x, v in enumerate(row) if v]
    return sum(columns) / len(columns)


@pytest.mark.parametrize("kind, key, value", OPTIONS)
def test_every_setting_of_a_transition_has_an_effect(kind, key, value):
    a, b = picture("HELLO"), picture("BADGE")
    others = {"material": "snow"} if key in ("start", "stays") and kind == "grains" else {}  # it has all settings
    others |= {"edge": "pacman", "direction": "up"} if key in ("lanes", "clearance") else {}
    default = settings.TRANSITION_OPTIONS[kind][key][0]
    frames = change(kind, a, b, **others | {key: value})
    assert (frames == change(kind, a, b, **others)) == (value == default or (default, value) == ("auto", "top"))
    for n in (1, 2, 60):
        for before, after in itertools.product((a, b, BLANK), repeat=2):
            got = change(kind, before, after, n, **others | {key: value})
            assert 1 <= len(got) <= n and all(len(f) == H and {len(row) for row in f} == {W} for f in got)
            assert len(got) == n or kind == "grains" or BLANK in (before, after)


def parts_of(frame):
    return [len(line) for line in _letters_of(to_pixels(frame))]


@pytest.mark.parametrize("font", FONTS)
def test_letters_are_found_in_pictures(font):
    assert parts_of(plan(text("Hi jÄ!", font=font)).frames[0]) == [0, 5]
    for border in ("solid", "dashes") if font != "large" else ():  # its outline lies on the border
        taken = plan(text("HELLO", font=font, outline="solid"), looks=whole("border", style=border)).frames[0]
        assert parts_of(taken) == [1, 5]  # as a transition gets it that takes the looks along


def test_letters_are_found_in_two_lines():
    assert parts_of(plan(text("HELLO", second="line", text2="YOU")).frames[0]) == [0, 3, 5]
    assert parts_of(BLANK) == [0, 0]


@pytest.mark.parametrize("by, start, old", list(itertools.product(*(settings.TRANSITION_OPTIONS["rain"][k][1] for k in ("by", "start", "old")))))
def test_rain_fills_the_new_picture(by, start, old):
    a, b = picture("HELLO"), picture("BADGE")
    for before in (a, BLANK):
        frames = change("rain", before, b, 30, by=by, start=start, old=old, bounces="0")
        assert len(frames) == 30
        assert sum(x != y for row, other in zip(frames[-1], b) for x, y in zip(row, other)) <= 40  # the last ones are landing
        missing = [sum(y > x for row, other in zip(f, b) for x, y in zip(row, other)) for f in frames]
        assert missing[0] > missing[-1]
    first = change("rain", a, b, 30, by=by, start=start, old=old)[0]
    assert (first == BLANK) == (old == "gone")


def test_rain_begins_at_the_chosen_side():
    for by in ("letters", "grains"):
        first = {}
        for side in ("left", "right", "middle"):
            frames = change("rain", BLANK, picture("HELLO HI"), 40, by=by, start=side)
            first[side] = middle([[int(any(f[y][x] for f in frames[:7])) for x in range(W)] for y in range(H)])
        assert first["left"] < W / 3 < first["middle"] < W * 2 / 3 < first["right"]


def test_the_lower_line_falls_first():
    whole = plan(text("HELLO", second="line", text2="WORLD")).frames[0]
    frames = change("rain", BLANK, whole, 40, bounces="0") + [whole]
    done = [next(i for i, f in enumerate(frames) if f[rows] == whole[rows]) for rows in (slice(6, H), slice(0, 5))]
    assert done[0] < done[1]


def test_a_covered_picture_leaves_nothing_behind():
    full = [[1] * W for _ in range(H)]
    for by in ("letters", "grains"):
        frames = change("rain", full, picture("HELLO"), 40, by=by, old="covered", bounces="0")
        left = [lit(f) for f in frames]
        assert left[0] > W * H * 0.8 and left[-1] < lit(picture("HELLO")) + W * H / 8  # the last one is landing


@pytest.mark.parametrize("kind", settings.TRANSITION_OPTIONS)
def test_unknown_settings_of_transitions_are_refused(kind):
    for key in settings.TRANSITION_OPTIONS[kind]:
        with pytest.raises(ValueError, match=key):
            change(kind, BLANK, BLANK, **{key: "magic"})


@pytest.mark.parametrize("kind", MATERIALS)
def test_wind_blows_the_pile_to_one_side(kind):
    a = picture("HELLO")
    left, calm, right = (middle(change("grains", a, BLANK, material=kind, wind=wind)[-1]) for wind in ("left", "none", "right"))
    assert left + 3 < calm < right - 3


@pytest.mark.parametrize("kind", ["sand_slow", "snow"])
def test_collapse_and_resurrection_start_at_the_chosen_side(kind):
    a = picture("HELLO")

    def still_there(frame, columns):
        return sum(frame[y][x] for y in range(6) for x in columns if a[y][x])

    falling = change("grains", a, BLANK, material=kind, start="left")[8]
    assert still_there(falling, range(22)) < still_there(falling, range(22, W))
    rising = change("grains", BLANK, a, way="rises", material=kind, start="left")[11]
    assert still_there(rising, range(22)) > still_there(rising, range(22, W))


def test_the_amount_of_snow_that_stays():
    a = picture("HELLO")
    little, medium, everything = (lit(change("grains", a, BLANK, material="snow", stays=s)[-1]) for s in ("little", "medium", "all"))
    assert little < medium < everything == lit(a)


@pytest.mark.parametrize("path", ["mixed", "near", "across"])
def test_juggling_a_small_pile_into_a_big_one_follows_the_order(path):
    """The small pile is a part of the big one, so no pixel has to leave its place."""
    layer = [int(4 <= x < 40) for x in range(W)]
    small, big = BLANK[:-1] + [layer], BLANK[:-4] + [layer] * 4

    def grown(order):  # the lower layers of the new pile after half of the time
        return middle(change("juggle", small, big, 24, order=order, path=path, height="low")[11][-3:-1])

    if path == "across":  # they land on the other side
        assert grown("left") > 21.5 > grown("right")
    else:
        assert grown("left") < 21.5 < grown("right")


@pytest.mark.parametrize("flashes", range(1, 6))
def test_number_of_flashes(flashes):
    bright = [lit(f) > W * H / 2 for f in change("flash", picture("A"), picture("B"), 12, flashes=flashes)]
    assert sum(now and not before for before, now in zip([False, *bright], bright)) == flashes
