"""Look lanes: where looks are shown, borders, inversion and blinking (looks.py)."""

import pytest
from badge_magic.drawing.looks import BORDERS, BORDER_PRESETS
from badge_magic.drawing.picture import H, W
from show_helpers import (
    block, fall, frames_of, lit, plan, rise, ring, text, whole,
)  # fmt: skip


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
    text_block = {"type": "text", "text": "HELLO WORLD", "font": "large", "motion": "scroll_through", "step": 4}
    bare = plan(text_block).frames
    solid = plan(text_block, looks=whole("border", style="solid", border_sides=sides)).frames
    blinking = plan(text_block, looks=whole("border", style="blink", border_blink=4, border_sides=sides)).frames
    on = {"top": lambda x, y: y == 0, "bottom": lambda x, y: y == H - 1, "left": lambda x, y: x == 0, "right": lambda x, y: x == W - 1}
    states = set()
    for frame, bordered, blinks in zip(bare, solid, blinking, strict=True):
        line = [(x, y) for y in range(H) for x in range(W) if any(on[side](x, y) for side in sides)]
        states |= {blinks[y][x] for x, y in line}
        for y in range(H):
            for x in range(W):
                assert bordered[y][x] == (1 if (x, y) in line else frame[y][x])  # the text runs on at the other sides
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


@pytest.mark.parametrize("looks", [{"border": [{"style": "sparkles"}]}, {"invert": [{"style": "sparkles"}]},
                                   {"border": {"style": "solid"}}, {"glow": []},
                                   {"border": [{"style": "solid", "from": 3}]}])  # fmt: skip
def test_unknown_looks_are_refused(looks):
    with pytest.raises(ValueError):
        plan(text(), looks=looks)


def test_every_lane_is_declared_with_its_settings():
    from badge_magic.drawing import looks
    from badge_magic.show import settings

    assert tuple(looks.LANE_KINDS) == settings.LANES == tuple(settings.LOOK_SETTINGS)
    assert [lane for lane, kind in looks.LANE_KINDS.items() if kind.taken_along] == ["border", "invert"]  # blinking is not
    border, inversion, blink = looks.Border("solid"), looks.Inversion("solid"), looks.Blink(8)
    assert looks.taken_along((border, inversion, blink)) == (border, inversion, None)
