import itertools

import pytest
from badge_magic import effects as fx
from badge_magic import timeline as tl
from badge_magic.font import FONTS, render_letters
from badge_magic.protocol import H, W

BLANK = [[0] * W for _ in range(H)]


def text(content="HELLO", **options):
    return {"type": "text", "text": content, "hold": 3} | options


def plan(*clips, loop=None, **settings):
    return tl.plan_show({"timeline": {"clips": list(clips), "loop": loop}} | settings)


def lit(frame):
    return sum(map(sum, frame))


def length(result, kind, index):
    return next(s["length"] for s in result["segments"] if (s["kind"], s["index"]) == (kind, index))


# ---------------------------------------------------------------- fonts
def test_every_font_has_the_same_characters():
    letters = {ch.upper() for ch in FONTS["normal"]}
    for name, font in FONTS.items():
        assert {ch.upper() for ch in font} >= letters - {"♥", "ß", "SS"}, name
        for ch, (top, rows) in font.items():
            assert len({len(row) for row in rows}) == 1 and 0 <= top <= H - len(rows), (name, ch)


@pytest.mark.parametrize("font", FONTS)
def test_letters_do_not_touch(font):
    letters, _ = render_letters("HELLO WORLD MMM", font)
    for a, b in zip(letters, letters[1:]):
        assert max(x for x, _ in a) + 1 < min(x for x, _ in b)


def test_old_bold_projects_keep_their_font():
    assert plan(text(bold=True))["frames"] == plan(text(font="bold"))["frames"] != plan(text())["frames"]


# ---------------------------------------------------------------- text
@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("motion", ["scroll_in", "scroll_through", "run"])
def test_texts_enter_and_leave_on_the_right_side(motion, side):
    frames = plan(text(motion=motion, hold=2, move=20, outline="solid", **{"from": side}))["frames"]
    still = plan(text(outline="solid"))["frames"][0]
    assert frames[0] == BLANK
    first = next(f for f in frames if lit(f))
    columns = [x for row in first for x, v in enumerate(row) if v]
    assert max(columns) < W / 2 if side == "left" else min(columns) > W / 2
    if motion == "scroll_in":
        assert frames[-3:] == [still] * 3
    else:
        assert lit(frames[-1]) < lit(still) / 2
    if motion == "run":
        assert len(frames) == 22 and frames[10:12] == [still] * 2 and frames[-1] == BLANK


@pytest.mark.parametrize("motion", ["jump", "pixels"])
@pytest.mark.parametrize("font", FONTS)
def test_jumping_starts_from_the_ground(motion, font):
    frames = plan(text(motion=motion, font=font, hold=2, move=16))["frames"]
    assert len(frames) == 18 and frames[0] == frames[1] and any(frames[0][H - 1])
    assert len({str(f) for f in frames[2:]}) > 8


def test_automatic_gap_makes_room_for_outlines():
    def width(**options):
        frame = plan(text("ABC", outline="solid", **options))["frames"][0]
        return max(x for row in frame for x, v in enumerate(row) if v) - min(x for r in frame for x, v in enumerate(r) if v)

    assert width() == width(gap="") == width(gap=3) > width(gap=1)


# ---------------------------------------------------------------- collapse and resurrection
@pytest.mark.parametrize("kind", fx.FALLS)
def test_collapse_ends_on_the_ground(kind):
    frames = plan(text(hold=1), {"type": "hold", "frames": 2, "transition": {"type": kind, "frames": 20}})["frames"]
    assert frames[-1] == frames[-2] == frames[-3]  # the pause keeps the pile
    assert not any(map(any, frames[-1][:5])) and any(frames[-1][H - 1])
    if kind != "snow":  # sand keeps every grain
        assert lit(frames[-1]) == lit(frames[0])


@pytest.mark.parametrize("kind", fx.FALLS)
def test_resurrection_is_a_collapse_backwards(kind):
    rise = {"type": f"rise_{kind}", "frames": 20, "seed": 3}
    empty = {"type": "drawing", "frames": [["0" * W] * H]}
    up = plan(empty, text(hold=1, transition=rise))["frames"][1:-1]
    down = plan(text(hold=1), {"type": "hold", "transition": {"type": kind, "frames": 20, "seed": 3}})
    n = length(down, "transition", 1)
    assert up == down["frames"][1 : n + 1][::-1]


# ---------------------------------------------------------------- juggling
def clip_frames(result, index):
    start = next(s["start"] for s in result["segments"] if (s["kind"], s["index"]) == ("clip", index))
    return result["frames"][start : start + length(result, "clip", index)]


def juggle(**options):
    return {"type": "juggle", "frames": 24, "transition": {"type": "sand_slow"}} | options


@pytest.mark.parametrize("kind", tl.RISES)
@pytest.mark.parametrize("border", [None, "solid"])
def test_juggling_turns_one_pile_into_the_next(kind, border):
    look, rise = {"border": border}, {"type": kind, "seed": 7}
    pause = {"type": "hold", "frames": 2} | look
    direct = plan(text("ABC") | look, juggle(**look), text("XYZ", transition=rise) | look)
    paused = plan(text("ABC") | look, juggle(**look), pause, text("XYZ", transition=rise) | look)
    looped = plan(text("XYZ") | look, text("ABC") | look, juggle(**look), loop=rise)
    for result, index in ((direct, 1), (paused, 1), (looped, 2)):
        frames = clip_frames(result, index)
        after = next(s for s in result["segments"] if s["kind"] in ("transition", "loop") and s["start"] > 20)
        assert len(frames) == 24 and len({str(f) for f in frames}) > 18
        assert frames[-1] == result["frames"][after["start"]]  # where the next text begins to rise


def test_juggling_in_place():
    result = plan(text("ABC"), juggle())
    pile = result["frames"][result["segments"][2]["start"] - 1]
    frames = clip_frames(result, 1)
    assert frames[-1] == pile and {lit(f) for f in frames} <= {lit(pile), lit(pile) - 1, lit(pile) - 2}
    assert plan(juggle(frames=3))["frames"] == [BLANK] * 3


# ---------------------------------------------------------------- looks
def test_transitions_keep_the_look_of_the_clip_before():
    cut = {"type": "dissolve", "frames": 4}
    frames = plan(text(border="solid"), text(transition=cut, invert="solid"), loop=cut)["frames"]
    border = [all(frame[y][x] for x, y in fx.RING) for frame in frames]
    assert border == [True] * 7 + [True] * 3 + [True] * 4  # border: 3 + 4, then inverted: 3 + 4
    assert lit(frames[8]) > W * H / 2 > lit(frames[0])


@pytest.mark.parametrize("style", fx.BORDERS)
def test_borders_run_on_when_the_show_repeats(style):
    split = plan(text(border=style, hold=10), text(hold=5), text(border=style, hold=22))["frames"]
    whole = plan(text(border=style, hold=32), text(hold=5))["frames"]
    assert split[15:] + split[:10] == whole[:32]


def test_old_marquee_becomes_a_border():
    ticker = {"type": "ticker", "text": "HI"}
    assert plan(text(), marquee=True)["frames"] == plan(text(border="ants"))["frames"]
    assert [m.marquee for m in tl.show_messages({"marquee": True, "timeline": {"clips": [ticker]}})] == [True]
    assert [m.marquee for m in tl.show_messages({"timeline": {"clips": [ticker | {"border": "chase"}, ticker]}})] == [True, False]


def test_collapse_stays_inside_the_border():
    result = plan(text(hold=1, border="solid"), {"type": "hold", "border": "solid", "transition": {"type": "sand", "frames": 30}})
    pile = result["frames"][-1]
    assert lit(pile) - len(fx.RING) == lit(plan(text())["frames"][0]) and any(pile[H - 2][1:-1])
    last = result["segments"][0]["last"]  # what the editor continues from: without the border
    assert last == ["".join(map(str, row)) for row in plan(text())["frames"][0]]


# ---------------------------------------------------------------- everything together
@pytest.mark.parametrize("content", ["", " ", "I", "Hello World, what a long text"])
def test_every_combination_compiles(content):
    styles = itertools.cycle(itertools.product((None, *fx.BORDERS), (None, *fx.OUTLINES), (None, *fx.INVERSIONS)))
    for motion, font, kind in itertools.product(tl.TEXT_MOTIONS, FONTS, tl.TRANSITIONS):
        border, outline, invert = next(styles)
        clip = text(content, motion=motion, font=font, hold=1, move=4, step=8, border=border, outline=outline, invert=invert)
        change = {"type": kind, "frames": 3}
        frames = plan(clip, clip | {"transition": change}, loop=change)["frames"]
        assert all(len(f) == H and all(len(row) == W for row in f) for f in frames)
        assert {v for f in frames for row in f for v in row} <= {0, 1}


@pytest.mark.parametrize("key", ["font", "outline", "border", "invert", "from", "motion"])
def test_unknown_options_are_refused(key):
    with pytest.raises(ValueError, match="unknown"):
        plan(text(motion="scroll_in") | {key: "sparkles"})
