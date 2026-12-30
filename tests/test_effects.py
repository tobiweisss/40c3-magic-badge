import itertools

import pytest
from badge_magic.glitches import GLITCHES
from badge_magic.looks import BORDERS, BORDER_PRESETS, INVERSIONS, RING
from badge_magic.picture import to_pixels
from badge_magic.settings import OUTLINES
from badge_magic.transitions import MATERIALS, _letters_of
from badge_magic import settings
from badge_magic import timeline as tl
from badge_magic.font import FONTS, render_letters
from badge_magic.picture import H, W
from badge_magic.show import compile_show

BLANK = [[0] * W for _ in range(H)]


def text(content="HELLO", **options):
    return {"type": "text", "text": content, "hold": 3} | options


def plan(*blocks, looks=None, **playback):
    return compile_show({"timeline": {"blocks": list(blocks), "looks": looks or {}}} | playback)


def lit(frame):
    return sum(map(sum, frame))


def frames_of(result, index):
    """The frames of block `index`."""
    seg = result.segments[index]
    return result.frames[seg["start"] : seg["start"] + seg["length"]]


def pause(show="previous", frames=2):
    return {"type": "hold", "show": show, "frames": frames}


def block(kind, **options):
    return {"type": kind} | options


def fall(material="sand", **options):
    return block("grains", material=material) | options


def rise(material="sand", **options):
    return fall(material, way="rises") | options


def whole(lane, **look):
    """Looks with one segment over the whole show."""
    return {lane: [look]}


def ring(frame):
    return [frame[y][x] for x, y in RING]


def differences(a, b):
    return sum(x != y for row, other in zip(a, b) for x, y in zip(row, other))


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


def test_a_pause_shows_the_previous_end_or_the_next_start():
    abc, xyz = plan(text("ABC")).frames[0], plan(text("XYZ")).frames[0]
    assert frames_of(plan(text("ABC"), pause(), text("XYZ")), 1) == [abc] * 2
    assert frames_of(plan(text("ABC"), pause("next"), text("XYZ")), 1) == [xyz] * 2
    assert frames_of(plan(text("ABC"), pause("next"), pause("next"), text("XYZ")), 1) == [xyz] * 2  # through another pause
    assert frames_of(plan(text("ABC"), text("XYZ"), pause("next")), 2) == [abc] * 2  # the show starts again
    with pytest.raises(ValueError, match="unknown show"):
        plan(text(), {"type": "hold", "show": "sparkles"})


@pytest.mark.parametrize("follower", [pause(), fall("snow"), block("wipe"), block("life", start="previous")])
def test_bindings_in_a_circle_are_reported(follower):
    result = plan(text("ABC"), pause("next"), follower)
    assert result.segments[1]["issue"] == "next" and result.segments[2]["issue"] == "previous"
    assert len(result.problems) == 2 and all("circle" in p for p in result.problems)
    alone = plan(pause())
    assert alone.segments[0]["issue"] == "previous" and alone.frames == [BLANK] * 2


def test_two_transitions_need_an_own_picture_between_them():
    assert "issue" in plan(text("A"), block("morph"), block("wipe"), text("B")).segments[2]
    fine = plan(text("A"), fall(), block("morph"), rise(), text("B"))
    assert not fine.problems and [s["needs"] for s in fine.segments] == [[], ["previous"], ["previous", "next"], ["next"], []]


def test_juggling_between_texts_and_in_place():
    result = plan(text("ABC", hold=1), block("juggle", frames=20), text("XYZ", hold=1))
    assert len(frames_of(result, 1)) == 20 and len({str(f) for f in result.frames}) > 18
    assert len(plan(text("ABC"), block("juggle")).frames) > 3  # from the text back into it


@pytest.mark.parametrize("kind", ["wipe", "dissolve", "juggle", "morph", "sand_slow", "snow"])
def test_transitions_lead_to_the_next_start(kind):
    change = rise(kind, frames=30) if kind in MATERIALS else block(kind, frames=30)
    result = plan(text("ABC"), change, text("XYZ", outline="solid"))
    assert differences(frames_of(result, 1)[-1], frames_of(result, 2)[0]) <= 12


# ---------------------------------------------------------------- looks
def test_a_look_segment_reaches_from_block_to_block():
    blocks = [text(hold=5), text(hold=5), text(hold=5), text(hold=5)]
    looks = {"border": [{"style": "solid", "from": {"block": 1}, "to": {"block": 2, "offset": -2}}]}
    framed = [all(ring(f)) for f in plan(*blocks, looks=looks).frames]
    assert framed == [False] * 5 + [True] * 8 + [False] * 7
    later = {"border": [{"style": "solid"}, {"style": "blink", "border_blink": 2, "from": {"block": 3}}]}
    framed = [all(ring(f)) for f in plan(*blocks, looks=later).frames]
    assert all(framed[:15]) and not all(framed[15:])  # a later segment wins


def test_a_look_segment_can_end_at_either_edge_of_a_block():
    blocks = [text(hold=5), text(hold=5), text(hold=5), text(hold=5)]
    def framed(start, end):
        looks = {"border": [{"style": "solid", "from": {"block": 1, "edge": start}, "to": {"block": 2, "edge": end}}]}
        return [all(ring(f)) for f in plan(*blocks, looks=looks).frames]
    assert framed("end", "end") == [False] * 10 + [True] * 5 + [False] * 5  # from the end of block 1
    assert framed("start", "start") == [False] * 5 + [True] * 5 + [False] * 10  # to the start of block 2
    assert framed("end", "start") == [False] * 20  # the same moment: nothing
    with pytest.raises(ValueError):
        plan(*blocks, looks={"border": [{"style": "solid", "from": {"block": 1, "edge": "middle"}}]})
    for where in ({"block": 4}, {"block": -1}, {"edge": "end"}):  # no such block
        with pytest.raises(ValueError, match="must name one of the 4 blocks"):
            plan(*blocks, looks={"border": [{"style": "solid", "to": where}]})


def test_looks_stay_in_place_during_transitions():
    blocks = [text("ABC"), fall("sand", frames=12), block("juggle"), rise("snow"), text("XYZ")]
    plain = plan(*blocks).frames
    framed = plan(*blocks, looks=whole("border", style="solid")).frames
    assert all(all(ring(f)) for f in framed)
    inverted = plan(*blocks, looks=whole("invert", style="solid")).frames
    assert inverted == [[[1 - v for v in row] for row in frame] for frame in plain]


@pytest.mark.parametrize("kind", ["sand", "wipe"])
def test_a_transition_can_take_the_looks_along(kind):
    change = fall() if kind == "sand" else block(kind)
    blocks = [text("ABC", hold=4), change | {"frames": 20, "take_looks": True}, text("XYZ", hold=4)]
    result = plan(*blocks, looks=whole("border", style="solid"))
    inside = frames_of(result, 1)
    if kind == "sand":  # the border falls with the sand
        assert not all(ring(inside[-1])) and lit(inside[-1]) >= lit(result.frames[0]) - 2
    else:  # both pictures have the border
        assert all(all(ring(f)) for f in inside)
    assert frames_of(result, 0) == frames_of(plan(*blocks[::2], looks=whole("border", style="solid")), 0)


def test_blinking_runs_across_blocks():
    one = plan(text(hold=24), looks=whole("blink", blink_every=6)).frames
    split = plan(text(hold=10), text(hold=14), looks=whole("blink", blink_every=6)).frames
    assert [lit(f) == 0 for f in one] == [lit(f) == 0 for f in split]
    assert sum(lit(f) == 0 for f in one) == 12


@pytest.mark.parametrize("style", BORDERS)
def test_borders_run_on_when_the_show_repeats(style):
    def segment(i):
        return {"style": style, "from": {"block": i}, "to": {"block": i}}

    split = plan(text(hold=10), text(hold=5), text(hold=22), looks={"border": [segment(0), segment(2)]}).frames
    once = plan(text(hold=32), text(hold=5), looks={"border": [segment(0)]}).frames
    assert split[15:] + split[:10] == once[:32]


@pytest.mark.parametrize("dash, gap", [(1, 1), (3, 5), (10, 10), (16, 37), (50, 50), (50, 1), (1, 50)])
def test_dashes_have_about_the_chosen_lengths(dash, gap):
    pixels = ring(plan(text(), looks=whole("border", style="dashes", border_dash=dash, border_gap=gap, border_speed=0)).frames[0])
    dashes = sum(a > b for a, b in zip(pixels, pixels[1:] + pixels[:1]))
    assert dashes == max(1, round(len(pixels) / (dash + gap)))
    assert abs(sum(pixels) / len(pixels) - dash / (dash + gap)) < 0.06


def test_dashes_move_in_the_chosen_direction_at_the_chosen_speed():
    def after_a_frame(**options):
        looks = whole("border", style="dashes", border_dash=20, border_gap=33, **options)
        a, b = (ring(f) for f in plan(text(hold=106), looks=looks).frames[:2])
        return next(d for d in range(-26, 27) if b == a[-d:] + a[:-d]) if a != b else 0

    assert [after_a_frame(border_speed=s) for s in (0, 1, 3)] == [0, 1, 3]
    assert after_a_frame(border_speed=2, border_direction="counterclockwise") == -2


@pytest.mark.parametrize("sides", [["top"], ["bottom", "top"], ["left", "right"], ["left", "bottom"], []])
def test_borders_can_leave_out_sides(sides):
    clip = {"type": "text", "text": "HELLO WORLD", "font": "large", "motion": "scroll_through", "step": 4}
    bare = plan(clip).frames
    solid = plan(clip, looks=whole("border", style="solid", border_sides=sides)).frames
    blinking = plan(clip, looks=whole("border", style="blink", border_blink=4, border_sides=sides)).frames
    on = {"top": lambda x, y: y == 0, "bottom": lambda x, y: y == H - 1, "left": lambda x, y: x == 0, "right": lambda x, y: x == W - 1}
    states = set()
    for frame, lit, blinks in zip(bare, solid, blinking, strict=True):
        line = [(x, y) for y in range(H) for x in range(W) if any(on[side](x, y) for side in sides)]
        states |= {blinks[y][x] for x, y in line}
        for y in range(H):
            for x in range(W):
                assert lit[y][x] == (1 if (x, y) in line else frame[y][x])  # the text runs on at the other sides
                assert (x, y) in line or blinks[y][x] == frame[y][x]
    assert states == ({0, 1} if sides else set())


@pytest.mark.parametrize("sides", [["top"], ["left", "bottom"], []])
def test_moving_dashes_can_leave_out_sides(sides):
    dashes = {"style": "dashes", "border_dash": 5, "border_gap": 3}
    bare, every, some = (plan(text(hold=20), looks=looks).frames for looks in (
        None, whole("border", **dashes), whole("border", **dashes, border_sides=sides)))  # fmt: skip
    on = {"top": lambda x, y: y == 0, "bottom": lambda x, y: y == H - 1, "left": lambda x, y: x == 0, "right": lambda x, y: x == W - 1}
    for frame, full, part in zip(bare, every, some, strict=True):
        for y in range(H):
            for x in range(W):
                assert part[y][x] == (full if any(on[side](x, y) for side in sides) else frame)[y][x]


def test_a_border_has_all_sides_by_default():
    every = ["left", "right", "top", "bottom"]
    assert plan(text(), looks=whole("border", style="solid")).frames == plan(text(), looks=whole("border", style="solid", border_sides=every)).frames
    for wrong in ("top", ["middle"], 3):
        with pytest.raises(ValueError):
            plan(text(), looks=whole("border", style="solid", border_sides=wrong))


@pytest.mark.parametrize("sides", [["top", "bottom"], ["left", "right"]])
@pytest.mark.parametrize("kind", ["rain", "sand", "wipe", "morph"])
def test_transitions_take_borders_with_some_sides_along(kind, sides):
    change = fall(kind, take_looks=True) if kind == "sand" else block(kind, take_looks=True)
    result = plan(text("ABC"), change, text("XYZ"), looks=whole("border", style="solid", border_sides=sides))
    assert not result.problems and len(frames_of(result, 1)) > 1


def test_the_border_presets_are_certain_dashes():
    for name, preset in BORDER_PRESETS.items():
        assert plan(text(), looks=whole("border", style=name)).frames == plan(text(), looks=whole("border", style="dashes", **preset)).frames
    assert plan(text(), looks=whole("border", style="ants", border_dash=9)).frames == plan(
        text(), looks=whole("border", style="dashes", border_dash=9)).frames  # fmt: skip


@pytest.mark.parametrize("lane, options, key", [(None, {"outline": "blink"}, "outline_blink"),
                                                ("border", {"style": "blink"}, "border_blink"),
                                                ("invert", {"style": "blink"}, "invert_blink"),
                                                ("invert", {"style": "wipe"}, "invert_sweep"),
                                                ("blink", {}, "blink_every")])  # fmt: skip
def test_blinking_and_sweeping_speeds(lane, options, key):
    def repeats_after(every):
        if lane:
            frames = plan(text(hold=48), looks=whole(lane, **options, **{key: every})).frames
        else:
            frames = plan(text(hold=48, **options, **{key: every})).frames
        return next(n for n in range(1, 49) if frames[n:] + frames[:n] == frames)

    assert [repeats_after(every) for every in (8, 12, 24)] == [8, 12, 24]


def test_the_last_picture_of_a_block_has_no_looks():
    result = plan(text(), looks=whole("border", style="solid") | whole("invert", style="solid"))
    assert result.segments[0]["last"] == ["".join(map(str, row)) for row in plan(text()).frames[0]]


@pytest.mark.parametrize("looks", [{"border": [{"style": "sparkles"}]}, {"invert": [{"style": "sparkles"}]},
                                   {"border": {"style": "solid"}}, {"glow": []},
                                   {"border": [{"style": "solid", "from": 3}]}])  # fmt: skip
def test_unknown_looks_are_refused(looks):
    with pytest.raises(ValueError):
        plan(text(), looks=looks)


# ---------------------------------------------------------------- texts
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


@pytest.mark.parametrize("motion", ["jump", "pixels"])
def test_jumping_texts_stay_in_their_playing_field(motion):
    frames = plan(text(motion=motion, hold=2, move=16, margin=2)).frames
    assert not any(any(f[y]) for f in frames for y in (H - 2, H - 1)) and any(frames[0][H - 3])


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
    wave = {"motion": "wave", "hold": 0, "move": 12, "font": "small"}
    for side, step in (("right", -1), ("left", 1)):
        frames = plan(text("H" * 10, wave_length=44, **wave, **{"from": side})).frames
        crests = [[x for x, v in enumerate(f[0]) if v] for f in frames]  # letters that touch the upper edge
        moves = [sum(b) / len(b) - sum(a) / len(a) for a, b in zip(crests, crests[1:]) if a and b]
        assert sum(m * step > 0 for m in moves) >= 8  # else it enters again on the other side
    tops = {h: min(y for f in plan(text(**wave, wave_height=h)).frames for y in range(H) if any(f[y])) for h in (1, 2, 3)}
    assert tops == {1: 2, 2: 1, 3: 0}


@pytest.mark.parametrize("strength", GLITCHES)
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


def test_waves_stay_in_their_playing_field():
    frames = plan(text(motion="wave", hold=0, move=24, margin=1)).frames
    assert not any(any(f[0]) or any(f[H - 1]) for f in frames) and any(any(f[1]) for f in frames)


@pytest.mark.parametrize("motion", settings.TEXT_MOTIONS)
@pytest.mark.parametrize("second", settings.SECOND_TEXTS)
def test_every_motion_works_with_two_texts(motion, second):
    for a, b in [("", ""), ("HI", ""), ("", "HI"), ("HELLO WORLD, HELLO", "I")]:
        for margin in (0, 1):
            clip = text(a, text2=b, second=second, motion=motion, hold=7, move=9, swap=2, outline="blink", margin=margin)
            frames = plan(clip, block("wipe")).frames
            assert frames and all(len(f) == H and all(len(row) == W for row in f) for f in frames)


# ---------------------------------------------------------------- everything together
@pytest.mark.parametrize("content", ["", " ", "I", "Hello World, what a long text"])
def test_every_combination_compiles(content):
    styles = itertools.cycle(itertools.product((None, *BORDERS), (None, *OUTLINES), (None, *INVERSIONS)))
    for motion, font, kind in itertools.product(settings.TEXT_MOTIONS, FONTS, settings.TRANSITIONS):
        border, outline, invert = next(styles)
        looks = (whole("border", style=border) if border else {}) | (whole("invert", style=invert) if invert else {})
        clip = text(content, motion=motion, font=font, hold=1, move=4, step=8, outline=outline)
        frames = plan(clip, block(kind, frames=3, take_looks=bool(border)), clip, looks=looks).frames
        assert all(len(f) == H and all(len(row) == W for row in f) for f in frames)
        assert {v for f in frames for row in f for v in row} <= {0, 1}


@pytest.mark.parametrize("key", ["font", "outline", "from", "motion", "second", *settings.TEXT_OPTIONS])
def test_unknown_options_are_refused(key):
    with pytest.raises(ValueError, match="unknown"):
        plan(text(motion="scroll_in") | {key: "sparkles"})


# ---------------------------------------------------------------- settings of transitions
OPTIONS = [(kind, key, value) for kind, options in settings.TRANSITION_OPTIONS.items()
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


@pytest.mark.parametrize("former", settings.FORMER_TYPES)
def test_older_shows_still_play(former):
    now = settings.FORMER_TYPES[former]
    old = plan(text("ABC"), block(former, seed=5, wind="left"), text("XYZ"))
    assert old == plan(text("ABC"), now | {"seed": 5, "wind": "left"}, text("XYZ")) and not old.problems
    assert old.segments[1]["needs"] == ["next" if former.startswith("rise") else "previous"]


def test_computing_a_show_again_gives_the_same_frames():
    """Transitions are remembered, so nothing may modify them."""
    blocks = [text("ABC"), fall(), block("juggle", frames=9), rise("snow", frames=9, take_looks=True), text("XYZ")]
    looks = whole("border", style="ants") | whole("invert", style="wipe")
    first = plan(*blocks, looks=looks)
    assert first == plan(*blocks, looks=looks)
    tl._remembered.cache_clear()
    assert first == plan(*blocks, looks=looks)
