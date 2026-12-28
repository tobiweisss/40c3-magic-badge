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


# ---------------------------------------------------------------- pauses and juggling
def clip_frames(result, index):
    start = next(s["start"] for s in result["segments"] if (s["kind"], s["index"]) == ("clip", index))
    return result["frames"][start : start + length(result, "clip", index)]


def pause(kind="cut", **options):
    return {"type": "hold", "frames": 2, "transition": {"type": kind}} | options


@pytest.mark.parametrize("kind", tl.RISES)
@pytest.mark.parametrize("border", [None, "solid"])
def test_juggling_turns_one_pile_into_the_next(kind, border):
    look, rise = {"border": border}, {"type": kind, "seed": 7}
    abc, xyz, rising = text("ABC") | look, text("XYZ") | look, text("XYZ", transition=rise) | look
    piles = [pause("sand_slow") | look, pause("juggle", show="next") | look]
    direct = plan(abc, *piles, rising)
    longer = plan(abc, *piles, pause() | look, rising)
    looped = plan(xyz, abc, *piles, loop=rise)
    for result, second_pause, after in ((direct, 2, ("transition", 3)), (longer, 2, ("transition", 4)), (looped, 3, ("loop", -1))):
        starts = {(s["kind"], s["index"]): s["start"] for s in result["segments"]}
        pile = result["frames"][starts[after]]  # where the text begins to rise
        assert clip_frames(result, second_pause) == [pile] * 2 and result["frames"][starts[after] - 1] == pile
        hops = result["frames"][starts["transition", second_pause] : starts["clip", second_pause]]
        assert len(hops) == 16 and len({str(f) for f in hops}) > 12


def test_a_pause_shows_the_previous_or_the_next_picture():
    abc, xyz = plan(text("ABC"))["frames"][0], plan(text("XYZ"))["frames"][0]
    assert clip_frames(plan(text("ABC"), pause(), text("XYZ")), 1) == [abc] * 2
    assert clip_frames(plan(text("ABC"), pause("wipe", show="next"), text("XYZ")), 1) == [xyz] * 2
    assert clip_frames(plan(text("ABC"), pause("wipe", show="next"), pause(), text("XYZ")), 1) == [xyz] * 2
    assert clip_frames(plan(text("ABC"), text("XYZ"), pause("juggle", show="next")), 2) == [abc] * 2  # starts again
    # What follows depends on the pause itself, or cannot be held: like "previous".
    for follower in ({"type": "life", "start": "previous"}, {"type": "ticker", "text": "HI"}, pause("snow")):
        assert clip_frames(plan(text("ABC"), pause(show="next"), follower), 1) == [abc] * 2
    assert plan(pause(show="next"))["frames"] == [BLANK] * 2
    with pytest.raises(ValueError, match="unknown show"):
        plan(text(), pause(show="sparkles"))


def test_juggling_between_texts_and_in_place():
    result = plan(text("ABC", hold=1), text("XYZ", hold=1, transition={"type": "juggle", "frames": 20}))
    assert length(result, "transition", 1) == 20 and len({str(f) for f in result["frames"]}) > 18
    result = plan(text("ABC"), pause("juggle"))
    assert clip_frames(result, 1) == [plan(text("ABC"))["frames"][0]] * 2


# ---------------------------------------------------------------- looks
@pytest.mark.parametrize("kind", ["wipe", "dissolve", "juggle", "morph", "rise_sand", "rise_sand_slow", "rise_snow"])
def test_transitions_lead_to_the_finished_picture(kind):
    """They build the next picture including its border and inversion, so nothing flips when they end."""
    trans = {"type": kind, "frames": 30}
    plain, fancy = text("ABC", border="solid"), text("XYZ", border="ants", invert="solid", outline="solid")
    result = plan(plain, fancy | {"transition": trans}, loop=trans)
    frames = result["frames"]
    for segment in result["segments"]:
        if segment["kind"] == "clip":
            continue
        end = segment["start"] + segment["length"]
        last, target = frames[end - 1], frames[end % len(frames)]
        if kind == "rise_sand":  # it is fast: one step before the end, all grains are there, but one row lower
            assert lit(last) == lit(target)
        else:
            assert sum(x != y for row, other in zip(last, target) for x, y in zip(row, other)) <= 12


def test_a_shared_look_stays_during_transitions():
    for look in ({"border": "solid"}, {"invert": "solid"}, {"border": "ants", "invert": "blink"}):
        for kind in ("snow", "rise_snow", "push"):
            change = {"type": kind, "frames": 9}
            inside = plan(text(border=look.get("border")), text("X", border=look.get("border"), transition=change))["frames"]
            if look == {"invert": "solid"}:  # like without inversion, but inverted
                got = plan(text(**look), text("X", transition=change, **look))["frames"]
                assert got == [[[1 - v for v in row] for row in frame] for frame in inside]
            elif look == {"border": "solid"}:
                assert all(all(frame[y][x] for x, y in fx.RING) for frame in inside)


@pytest.mark.parametrize("invert", [None, "solid"])
def test_a_pause_that_shows_the_next_clip_has_its_look(invert):
    clips = [text("ABC"), pause("snow"), pause("juggle", show="next", border="blink"),
             text("XYZ", border="solid", invert=invert, transition={"type": "rise_snow"})]  # fmt: skip
    result = plan(*clips)
    held = clip_frames(result, 2)[-1]
    assert held == result["frames"][result["segments"][5]["start"]]  # where the text begins to rise
    assert all(held[y][x] == (invert is None) for x, y in fx.RING)


@pytest.mark.parametrize("border", [None, "solid"])
@pytest.mark.parametrize("kind", ["rise_sand_slow", "rise_snow", "wipe", "morph"])
def test_a_pause_before_an_inverted_clip_need_not_be_inverted(kind, border):
    def show(**options):
        return plan(text("ABC"), pause("snow"), pause("juggle", show="next", **options),
                    text("XYZ", border=border, invert="solid", transition={"type": kind, "frames": 30}))  # fmt: skip

    result, default = show(inverted=False), show()
    assert default == show(inverted=True) != result
    frames, start = result["frames"], result["segments"][5]["start"]
    held, text_frame = clip_frames(result, 2)[-1], clip_frames(result, 3)[0]
    if kind.startswith("rise"):
        assert held == frames[start]  # the pile from which the inverted text rises
    else:
        assert held == plan(text("XYZ", border=border))["frames"][0]
    last = frames[start + length(result, "transition", 3) - 1]
    assert sum(x != y for row, other in zip(last, text_frame) for x, y in zip(row, other)) <= 12  # nothing flips


def test_blinking_goes_on_until_a_transition_begins():
    trans = {"type": "wipe", "frames": 5}
    for hold in range(4, 20):
        frames = plan(text(invert="blink", hold=hold), text(transition=trans), text(invert="blink", hold=6))["frames"]
        dark = lit(frames[hold - 1]) < W * H / 2
        assert (lit(frames[hold]) < W * H / 2) == dark  # no flash when the wipe begins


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


# ---------------------------------------------------------------- settings of transitions
OPTIONS = [(kind, key, value) for kind, options in tl.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


def change(kind, a, b, frames=20, **options):
    return tl.transition({"type": kind, "frames": frames} | options, a, b)


def picture(content):
    return plan(text(content))["frames"][0]


def middle(frame):
    columns = [x for row in frame for x, v in enumerate(row) if v]
    return sum(columns) / len(columns)


@pytest.mark.parametrize("kind, key, value", OPTIONS)
def test_every_setting_of_a_transition_has_an_effect(kind, key, value):
    a, b = picture("HELLO"), picture("BADGE")
    frames = change(kind, a, b, **{key: value})
    assert (frames == change(kind, a, b)) == (value == tl.TRANSITION_OPTIONS[kind][key][0])
    for n in (1, 2, 60):
        for before, after in itertools.product((a, b, BLANK), repeat=2):
            got = change(kind, before, after, n, **{key: value})
            assert 1 <= len(got) <= n and all(len(f) == H and {len(row) for row in f} == {W} for f in got)
            assert len(got) == n or "sand" in kind or BLANK in (before, after)


@pytest.mark.parametrize("kind", tl.TRANSITION_OPTIONS)
def test_unknown_settings_of_transitions_are_refused(kind):
    for key in tl.TRANSITION_OPTIONS[kind]:
        with pytest.raises(ValueError, match=key):
            change(kind, BLANK, BLANK, **{key: "magic"})


@pytest.mark.parametrize("kind", fx.FALLS)
def test_wind_blows_the_pile_to_one_side(kind):
    a = picture("HELLO")
    left, calm, right = (middle(change(kind, a, BLANK, wind=wind)[-1]) for wind in ("left", "none", "right"))
    assert left + 3 < calm < right - 3


@pytest.mark.parametrize("kind", ["sand_slow", "snow"])
def test_collapse_and_resurrection_start_at_the_chosen_side(kind):
    a = picture("HELLO")

    def still_there(frame, columns):
        return sum(frame[y][x] for y in range(6) for x in columns if a[y][x])

    falling = change(kind, a, BLANK, start="left")[8]
    assert still_there(falling, range(22)) < still_there(falling, range(22, W))
    rising = change(f"rise_{kind}", BLANK, a, start="left")[11]
    assert still_there(rising, range(22)) > still_there(rising, range(22, W))


def test_the_amount_of_snow_that_stays():
    a = picture("HELLO")
    little, medium, everything = (lit(change("snow", a, BLANK, stays=s)[-1]) for s in ("little", "medium", "all"))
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


def test_computing_a_show_again_gives_the_same_frames():
    """Transitions are remembered, so nothing may modify them."""
    change = {"type": "rise_snow", "frames": 9}
    clips = [text("ABC", border="ants"), pause("sand"), text("XYZ", border="blink", invert="wipe", transition=change)]
    first = plan(*clips, loop={"type": "juggle", "frames": 9})
    assert first == plan(*clips, loop={"type": "juggle", "frames": 9})
    tl._remembered.cache_clear()
    assert first == plan(*clips, loop={"type": "juggle", "frames": 9})
