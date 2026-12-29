import itertools

import pytest
from badge_magic import effects as fx
from badge_magic import timeline as tl
from badge_magic.font import FONTS, render_letters
from badge_magic.protocol import H, W
from badge_magic.show import compile_show

BLANK = [[0] * W for _ in range(H)]


def text(content="HELLO", **options):
    return {"type": "text", "text": content, "hold": 3} | options


def plan(*clips, loop=None, **settings):
    return compile_show({"timeline": {"clips": list(clips), "loop": loop}} | settings)


def lit(frame):
    return sum(map(sum, frame))


def length(result, kind, index):
    return next(s["length"] for s in result.segments if (s["kind"], s["index"]) == (kind, index))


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


# ---------------------------------------------------------------- text
@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("motion", ["scroll_in", "scroll_through", "run"])
def test_texts_enter_and_leave_on_the_right_side(motion, side):
    frames = plan(text(motion=motion, hold=2, move=20, outline="solid", **{"from": side})).frames
    still = plan(text(outline="solid")).frames[0]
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
    frames = plan(text(motion=motion, font=font, hold=2, move=16)).frames
    assert len(frames) == 18 and frames[0] == frames[1] and any(frames[0][H - 1])
    assert len({str(f) for f in frames[2:]}) > 8


def test_automatic_gap_makes_room_for_outlines():
    def width(**options):
        frame = plan(text("ABC", outline="solid", **options)).frames[0]
        return max(x for row in frame for x, v in enumerate(row) if v) - min(x for r in frame for x, v in enumerate(r) if v)

    assert width() == width(gap="") == width(gap=3) > width(gap=1)


# ---------------------------------------------------------------- collapse and resurrection
@pytest.mark.parametrize("kind", fx.FALLS)
def test_collapse_ends_on_the_ground(kind):
    frames = plan(text(hold=1), {"type": "hold", "frames": 2, "transition": {"type": kind, "frames": 20}}).frames
    assert frames[-1] == frames[-2] == frames[-3]  # the pause keeps the pile
    assert not any(map(any, frames[-1][:5])) and any(frames[-1][H - 1])
    if kind != "snow":  # sand keeps every grain
        assert lit(frames[-1]) == lit(frames[0])


@pytest.mark.parametrize("kind", fx.FALLS)
def test_resurrection_is_a_collapse_backwards(kind):
    rise = {"type": f"rise_{kind}", "frames": 20, "seed": 3}
    empty = {"type": "drawing", "frames": [["0" * W] * H]}
    up = plan(empty, text(hold=1, transition=rise)).frames[1:-1]
    down = plan(text(hold=1), {"type": "hold", "transition": {"type": kind, "frames": 20, "seed": 3}})
    n = length(down, "transition", 1)
    assert up == down.frames[1 : n + 1][::-1]


# ---------------------------------------------------------------- pauses and juggling
def clip_frames(result, index):
    start = next(s["start"] for s in result.segments if (s["kind"], s["index"]) == ("clip", index))
    return result.frames[start : start + length(result, "clip", index)]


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
        starts = {(s["kind"], s["index"]): s["start"] for s in result.segments}
        pile = result.frames[starts[after]]  # where the text begins to rise
        assert clip_frames(result, second_pause) == [pile] * 2 and result.frames[starts[after] - 1] == pile
        hops = result.frames[starts["transition", second_pause] : starts["clip", second_pause]]
        assert len(hops) == 16 and len({str(f) for f in hops}) > 12


def test_a_pause_shows_the_previous_or_the_next_picture():
    abc, xyz = plan(text("ABC")).frames[0], plan(text("XYZ")).frames[0]
    assert clip_frames(plan(text("ABC"), pause(), text("XYZ")), 1) == [abc] * 2
    assert clip_frames(plan(text("ABC"), pause("wipe", show="next"), text("XYZ")), 1) == [xyz] * 2
    assert clip_frames(plan(text("ABC"), pause("wipe", show="next"), pause(), text("XYZ")), 1) == [xyz] * 2
    assert clip_frames(plan(text("ABC"), text("XYZ"), pause("juggle", show="next")), 2) == [abc] * 2  # starts again
    # What follows depends on the pause itself, or cannot be held: like "previous".
    for follower in ({"type": "life", "start": "previous"}, {"type": "ticker", "text": "HI"}, pause("snow")):
        assert clip_frames(plan(text("ABC"), pause(show="next"), follower), 1) == [abc] * 2
    assert plan(pause(show="next")).frames == [BLANK] * 2
    with pytest.raises(ValueError, match="unknown show"):
        plan(text(), pause(show="sparkles"))


def test_juggling_between_texts_and_in_place():
    result = plan(text("ABC", hold=1), text("XYZ", hold=1, transition={"type": "juggle", "frames": 20}))
    assert length(result, "transition", 1) == 20 and len({str(f) for f in result.frames}) > 18
    result = plan(text("ABC"), pause("juggle"))
    assert clip_frames(result, 1) == [plan(text("ABC")).frames[0]] * 2


# ---------------------------------------------------------------- looks
@pytest.mark.parametrize("kind", ["wipe", "dissolve", "juggle", "morph", "rise_sand", "rise_sand_slow", "rise_snow"])
def test_transitions_lead_to_the_finished_picture(kind):
    """They build the next picture including its border and inversion, so nothing flips when they end."""
    trans = {"type": kind, "frames": 30}
    plain, fancy = text("ABC", border="solid"), text("XYZ", border="ants", invert="solid", outline="solid")
    result = plan(plain, fancy | {"transition": trans}, loop=trans)
    frames = result.frames
    for segment in result.segments:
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
            inside = plan(text(border=look.get("border")), text("X", border=look.get("border"), transition=change)).frames
            if look == {"invert": "solid"}:  # like without inversion, but inverted
                got = plan(text(**look), text("X", transition=change, **look)).frames
                assert got == [[[1 - v for v in row] for row in frame] for frame in inside]
            elif look == {"border": "solid"}:
                assert all(all(frame[y][x] for x, y in fx.RING) for frame in inside)


@pytest.mark.parametrize("invert", [None, "solid"])
def test_a_pause_that_shows_the_next_clip_has_its_look(invert):
    clips = [text("ABC"), pause("snow"), pause("juggle", show="next", border="blink"),
             text("XYZ", border="solid", invert=invert, transition={"type": "rise_snow"})]  # fmt: skip
    result = plan(*clips)
    held = clip_frames(result, 2)[-1]
    assert held == result.frames[result.segments[5]["start"]]  # where the text begins to rise
    assert all(held[y][x] == (invert is None) for x, y in fx.RING)


@pytest.mark.parametrize("border", [None, "solid"])
@pytest.mark.parametrize("kind", ["rise_sand_slow", "rise_snow", "wipe", "morph"])
def test_a_pause_before_an_inverted_clip_need_not_be_inverted(kind, border):
    def show(**options):
        return plan(text("ABC"), pause("snow"), pause("juggle", show="next", **options),
                    text("XYZ", border=border, invert="solid", transition={"type": kind, "frames": 30}))  # fmt: skip

    result, default = show(inverted=False), show()
    assert default == show(inverted=True) != result
    frames, start = result.frames, result.segments[5]["start"]
    held, text_frame = clip_frames(result, 2)[-1], clip_frames(result, 3)[0]
    if kind.startswith("rise"):
        assert held == frames[start]  # the pile from which the inverted text rises
    else:
        assert held == plan(text("XYZ", border=border)).frames[0]
    last = frames[start + length(result, "transition", 3) - 1]
    assert sum(x != y for row, other in zip(last, text_frame) for x, y in zip(row, other)) <= 12  # nothing flips


@pytest.mark.parametrize("motion", ["still", "jump", "pixels"])
def test_two_texts_take_turns(motion):
    options = {"motion": motion, "hold": 12, "move": 12}
    both = plan(text("ABC", second="alternate", text2="WXYZ", swap=5, **options)).frames
    a, b = (plan(text(content, **options)).frames for content in ("ABC", "WXYZ"))
    assert both == [(b if i // 5 % 2 else a)[i] for i in range(len(a))]


def test_texts_take_turns_while_they_stand():
    first, second = (plan(text(content)).frames[0] for content in ("ABC", "WXYZ"))
    pair = {"second": "alternate", "text2": "WXYZ", "swap": 3, "hold": 6, "move": 20}
    assert plan(text("ABC", motion="scroll_in", **pair)).frames[-7:] == [first] * 3 + [second] * 3 + [first]
    assert plan(text("ABC", motion="typewriter", **pair)).frames[3:] == [first] * 3 + [second] * 3
    run = plan(text("ABC", motion="run", **pair)).frames
    assert run[10:16] == [first] * 3 + [second] * 3
    assert run[16:] == plan(text("WXYZ", motion="run", hold=6, move=20)).frames[16:]  # the one that stood there last


def test_a_longer_second_text_scrolls_through_completely():
    frames = plan(text("I", motion="scroll_through", step=1, second="alternate", text2="A LONG TEXT", swap=1)).frames
    assert frames[0] == BLANK and frames[-1] == BLANK and lit(frames[1]) + lit(frames[2]) > 0


def test_two_lines_use_the_whole_height():
    clip = text("HELLO", second="line", text2="WORLD")
    frame = plan(clip).frames[0]
    assert any(frame[0]) and any(frame[4]) and not any(frame[5]) and any(frame[6]) and any(frame[10])
    assert plan(clip | {"font": "large", "raise": 3, "outline": "solid"}).frames[0] == frame  # there is no room for these
    small = plan(text("HELLO", font="small")).frames[0]
    assert frame[:5] == small[3:8]
    typed = plan(clip | {"motion": "typewriter"}).frames
    assert len(typed) == 13 and not any(map(any, typed[4][6:])) and any(map(any, typed[5][6:]))  # one line after the other


def columns(frame):
    return ["".join(str(row[x]) for row in frame).strip("0") for x in range(W)]


@pytest.mark.parametrize("font", FONTS)
def test_waves_repeat_without_a_jump(font):
    clip = text("HELLO", font=font, motion="wave", hold=0, move=24, wave_every=12)
    frames = plan(clip).frames
    assert len(frames) == 24 and frames[:12] == frames[12:] and len({str(f) for f in frames[:12]}) > 4
    still = plan(text("HELLO", font=font)).frames[0]
    assert all(columns(f) == columns(still) for f in frames)  # letters stay whole and do not leave the display


def test_waves_swell_from_standing_letters():
    still = plan(text()).frames[0]
    frames = plan(text(motion="wave", hold=3, move=24)).frames
    assert len(frames) == 27 and frames[:4] == [still] * 4 and still not in frames[6:22]


def test_waves_run_to_the_chosen_side_as_high_as_chosen():
    settings = {"motion": "wave", "hold": 0, "move": 12, "font": "small"}
    for side, step in (("right", -1), ("left", 1)):
        frames = plan(text("H" * 10, wave_length=44, **settings, **{"from": side})).frames
        crests = [[x for x, v in enumerate(f[0]) if v] for f in frames]  # letters that touch the upper edge
        moves = [sum(b) / len(b) - sum(a) / len(a) for a, b in zip(crests, crests[1:]) if a and b]
        assert sum(m * step > 0 for m in moves) >= 8  # else it enters again on the other side
    tops = {h: min(y for f in plan(text(**settings, wave_height=h)).frames for y in range(H) if any(f[y])) for h in (1, 2, 3)}
    assert tops == {1: 2, 2: 1, 3: 0}


@pytest.mark.parametrize("strength", fx.GLITCHES)
def test_glitches_are_short_and_leave_the_ends_clear(strength):
    still = plan(text()).frames[0]
    for seed in range(20):
        frames = plan(text(motion="glitch", hold=60, glitch_strength=strength, seed=seed)).frames
        disturbed = [f != still for f in frames]
        assert len(frames) == 60 and not disturbed[0] and not disturbed[-1] and 6 <= sum(disturbed) <= 24
    assert plan(text(motion="glitch", hold=1)).frames == [still]


def test_strong_glitches_disturb_more_than_light_ones():
    still = plan(text()).frames[0]

    def changed(strength):
        frames = plan(text(motion="glitch", hold=200, glitch_strength=strength)).frames
        return sum(a != b for f in frames for r, s in zip(f, still) for a, b in zip(r, s))

    assert changed("light") < changed("medium") < changed("strong")


def test_texts_change_during_a_glitch():
    first, second = (plan(text(content)).frames[0] for content in ("ABC", "WXYZ"))
    frames = plan(text("ABC", motion="glitch", second="alternate", text2="WXYZ", swap=20, hold=40, glitch_every=100)).frames
    assert frames[0] == first and frames[-1] == second and frames[19] != first and frames[20] != second


@pytest.mark.parametrize("options", [{"motion": "pixels"}, {"motion": "glitch", "hold": 30}])
def test_the_seed_changes_what_is_random(options):
    runs = [plan(text(move=20, seed=seed, **options)).frames for seed in (1, 1, 2)]
    assert runs[0] == runs[1] != runs[2]
    assert plan(text(move=20, **options)).frames == runs[0]


@pytest.mark.parametrize("motion", tl.TEXT_MOTIONS)
@pytest.mark.parametrize("second", tl.SECOND_TEXTS)
def test_every_motion_works_with_two_texts(motion, second):
    for a, b in [("", ""), ("HI", ""), ("", "HI"), ("HELLO WORLD, HELLO", "I")]:
        for border in (None, "solid"):
            clip = text(a, text2=b, second=second, motion=motion, hold=7, move=9, swap=2, outline="blink", border=border)
            frames = plan(clip, loop={"type": "wipe"}).frames
            assert frames and all(len(f) == H and all(len(row) == W for row in f) for f in frames)


def test_blinking_goes_on_until_a_transition_begins():
    trans = {"type": "wipe", "frames": 5}
    for hold in range(4, 20):
        frames = plan(text(invert="blink", hold=hold), text(transition=trans), text(invert="blink", hold=6)).frames
        dark = lit(frames[hold - 1]) < W * H / 2
        assert (lit(frames[hold]) < W * H / 2) == dark  # no flash when the wipe begins


@pytest.mark.parametrize("style", fx.BORDERS)
def test_borders_run_on_when_the_show_repeats(style):
    split = plan(text(border=style, hold=10), text(hold=5), text(border=style, hold=22)).frames
    whole = plan(text(border=style, hold=32), text(hold=5)).frames
    assert split[15:] + split[:10] == whole[:32]


@pytest.mark.parametrize("kind", ["wipe", "rise_snow"])
def test_a_pause_that_shows_the_next_clip_can_have_its_own_look(kind):
    def held(**options):
        clips = [text("ABC"), pause("cut", show="next", frames=2, **options),
                 text("XYZ", border="solid", transition={"type": kind, "frames": 20})]  # fmt: skip
        return plan(*clips).frames[3]

    inside = [row[1:-1] for row in held()[1:-1]]
    assert held(border="blink", invert="solid") == held() and all(ring(held()))  # like the next clip by default
    assert not any(ring(held(follow_border=False))[:-1]) or kind == "rise_snow"  # its pile lies on the ground
    dashed = held(follow_border=False, border="dashes")
    assert ring(dashed) == ring(plan(text(hold=2, border="dashes")).frames[0])
    turned = held(follow_invert=False, invert="solid")
    assert lit(turned) > W * H / 2
    if kind == "wipe":
        assert not any(ring(turned)) and [[1 - v for v in row[1:-1]] for row in turned[1:-1]] == inside


def test_not_inverted_is_an_own_inversion():
    for border, kind in itertools.product((None, "solid"), ("wipe", "rise_sand")):
        old, new = (plan(text("ABC"), pause("juggle", show="next", **options),
                         text("XYZ", border=border, invert="solid", transition={"type": kind})).frames
                    for options in ({"inverted": False}, {"follow_invert": False}))  # fmt: skip
        assert old == new


def test_a_pause_that_shows_the_previous_clip_can_have_its_look():
    look, follow = {"border": "dashes", "invert": "solid"}, {"follow_border": True, "follow_invert": True}
    first = text("ABC", **look)
    both = [plan(first, pause(**options), pause("sand", **options), text("XYZ")).frames for options in (look, follow)]
    assert both[0] == both[1]
    assert plan(first, pause(border="solid")).frames[-1] == plan(text("ABC", border="solid")).frames[0]  # its own
    mixed = plan(first, pause(border="solid", follow_invert=True)).frames[-1]
    assert mixed == plan(text("ABC", border="solid", invert="solid")).frames[0]
    assert plan(pause(**follow), first).frames[0] == BLANK  # nothing comes before
    ticker = {"type": "ticker", "text": "HI", "border": "dashes", "invert": "solid"}
    assert lit(plan(ticker, pause(**follow)).frames[0]) < W * H / 2  # scrolling texts are never inverted


def test_pauses_find_their_look_through_other_pauses():
    follow, look = {"follow_border": True, "follow_invert": True}, {"border": "solid", "invert": "solid"}
    end = plan(text("XYZ", **look)).frames[0]
    pauses = [pause(show="next", **follow), pause(**follow), pause(show="next", **follow)]
    assert plan(text("ABC"), *pauses, text("XYZ", transition={"type": "cut"}, **look)).frames[3:] == [end] * 9
    assert plan(*pauses).frames == [BLANK] * 6  # nothing to find


def ring(frame):
    return [frame[y][x] for x, y in fx.RING]


@pytest.mark.parametrize("dash, gap", [(1, 1), (3, 5), (10, 10), (16, 37), (50, 50), (50, 1), (1, 50)])
def test_dashes_have_about_the_chosen_lengths(dash, gap):
    pixels = ring(plan(text(border="dashes", border_dash=dash, border_gap=gap, border_speed=0)).frames[0])
    dashes = sum(a > b for a, b in zip(pixels, pixels[1:] + pixels[:1]))
    assert dashes == max(1, round(len(pixels) / (dash + gap)))
    assert abs(sum(pixels) / len(pixels) - dash / (dash + gap)) < 0.06


def test_dashes_move_in_the_chosen_direction_at_the_chosen_speed():
    def after_a_frame(**options):
        a, b = (ring(f) for f in plan(text(hold=106, border="dashes", border_dash=20, border_gap=33, **options)).frames[:2])
        return next(d for d in range(-26, 27) if b == a[-d:] + a[:-d]) if a != b else 0

    assert [after_a_frame(border_speed=s) for s in (0, 1, 3)] == [0, 1, 3]
    assert after_a_frame(border_speed=2, border_direction="counterclockwise") == -2


def test_the_former_borders_are_certain_dashes():
    for name, settings in fx.BORDER_PRESETS.items():
        assert plan(text(border=name)).frames == plan(text(border="dashes", **settings)).frames
    assert plan(text(border="ants", border_dash=9)).frames == plan(text(border="dashes", border_dash=9)).frames


def test_a_border_stays_during_a_transition_only_with_the_same_settings():
    def between(speed):
        change = {"type": "wipe", "frames": 5}
        clips = text(hold=20, border="dashes"), text(hold=20, border="dashes", border_speed=speed, transition=change)
        return tl.compile_with_tickers({"timeline": {"clips": list(clips)}})[0][20:25]

    whole = plan(text(hold=45, border="dashes")).frames[20:25]
    assert [ring(f) for f in between(1)] == [ring(f) for f in whole] != [ring(f) for f in between(3)]


@pytest.mark.parametrize("options, key", [({"outline": "blink"}, "outline_blink"), ({"border": "blink"}, "border_blink"),
                                          ({"invert": "blink"}, "invert_blink"), ({"invert": "wipe"}, "invert_sweep")])  # fmt: skip
def test_blinking_and_sweeping_speeds(options, key):
    def repeats_after(every):
        frames = plan(text(hold=48, **options, **{key: every})).frames
        return next(n for n in range(1, 49) if frames[n:] + frames[:n] == frames)

    assert [repeats_after(every) for every in (8, 12, 24)] == [8, 12, 24]


def test_scrolling_texts_with_a_border_use_the_badge_marquee():
    ticker = {"type": "ticker", "text": "HI"}
    assert [m.marquee for m in compile_show({"timeline": {"clips": [ticker | {"border": "chase"}, ticker]}}).messages] == [True, False]


def test_collapse_stays_inside_the_border():
    result = plan(text(hold=1, border="solid"), {"type": "hold", "border": "solid", "transition": {"type": "sand", "frames": 30}})
    pile = result.frames[-1]
    assert lit(pile) - len(fx.RING) == lit(plan(text()).frames[0]) and any(pile[H - 2][1:-1])
    last = result.segments[0]["last"]  # what the editor continues from: without the border
    assert last == ["".join(map(str, row)) for row in plan(text()).frames[0]]


# ---------------------------------------------------------------- everything together
@pytest.mark.parametrize("content", ["", " ", "I", "Hello World, what a long text"])
def test_every_combination_compiles(content):
    styles = itertools.cycle(itertools.product((None, *fx.BORDERS), (None, *fx.OUTLINES), (None, *fx.INVERSIONS)))
    for motion, font, kind in itertools.product(tl.TEXT_MOTIONS, FONTS, tl.TRANSITIONS):
        border, outline, invert = next(styles)
        clip = text(content, motion=motion, font=font, hold=1, move=4, step=8, border=border, outline=outline, invert=invert)
        change = {"type": kind, "frames": 3}
        frames = plan(clip, clip | {"transition": change}, loop=change).frames
        assert all(len(f) == H and all(len(row) == W for row in f) for f in frames)
        assert {v for f in frames for row in f for v in row} <= {0, 1}


@pytest.mark.parametrize("key", ["font", "outline", "border", "invert", "from", "motion", "second", *tl.TEXT_OPTIONS])
def test_unknown_options_are_refused(key):
    with pytest.raises(ValueError, match="unknown"):
        plan(text(motion="scroll_in") | {key: "sparkles"})


# ---------------------------------------------------------------- settings of transitions
OPTIONS = [(kind, key, value) for kind, options in tl.TRANSITION_OPTIONS.items()
           for key, (_, choices) in options.items() for value in choices]  # fmt: skip


def change(kind, a, b, frames=20, **options):
    return tl.transition({"type": kind, "frames": frames} | options, a, b)


def picture(content):
    return plan(text(content)).frames[0]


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


def parts_of(frame):
    return [len(line) for line in fx._letters_of(fx.to_pixels(frame))]


@pytest.mark.parametrize("font", FONTS)
def test_letters_are_found_in_pictures(font):
    assert parts_of(plan(text("Hi jÄ!", font=font)).frames[0]) == [0, 5]
    for border in ("solid", "dashes") if font != "large" else ():  # its outline lies on the border
        assert parts_of(plan(text("HELLO", font=font, outline="solid", border=border)).frames[0]) == [1, 5]


def test_letters_are_found_in_two_lines():
    assert parts_of(plan(text("HELLO", second="line", text2="YOU")).frames[0]) == [0, 3, 5]
    assert parts_of(BLANK) == [0, 0]


@pytest.mark.parametrize("by, start, old", list(itertools.product(*(tl.TRANSITION_OPTIONS["rain"][k][1] for k in ("by", "start", "old")))))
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


def test_a_glitch_leads_from_one_picture_to_the_other():
    a, b = picture("HELLO"), picture("BADGE")

    def differing(frame, other):
        return sum(x != y for row, o in zip(frame, other) for x, y in zip(row, o))

    for way, seed in itertools.product(("torn", "flicker", "once"), range(10)):
        frames = change("glitch", a, b, 40, change=way, seed=seed, strength="light")
        assert all(differing(f, a) < differing(f, b) for f in frames[:3])
        assert all(differing(f, b) < differing(f, a) for f in frames[-3:])
        assert frames == change("glitch", a, b, 40, change=way, seed=seed, strength="light")
        assert frames != change("glitch", a, b, 40, change=way, seed=seed + 1, strength="light")
        nearer = [differing(f, b) < differing(f, a) for f in frames]
        assert way != "once" or nearer == [False] * 20 + [True] * 20
        assert way != "flicker" or sum(x != y for x, y in zip(nearer, nearer[1:])) > 1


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
