"""Text blocks: fonts, how letters move, two texts, waves (text.py)."""
import itertools

import pytest
from badge_magic.show.settings import BORDERS, INVERSIONS
from badge_magic.show.settings import OUTLINES
from badge_magic.show import settings
from badge_magic.drawing.font import FONTS, render_letters
from badge_magic.drawing.picture import H, W
from show_helpers import (
    BLANK, block, lit, plan, text, whole,
)  # fmt: skip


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
    text_block = text("HELLO", second="line", text2="WORLD")
    frame = plan(text_block).frames[0]
    assert any(frame[0]) and any(frame[4]) and not any(frame[5]) and any(frame[6]) and any(frame[10])
    assert plan(text_block | {"font": "large", "raise": 3, "outline": "solid"}).frames[0] == frame  # there is no room for these
    small = plan(text("HELLO", font="small")).frames[0]
    assert frame[:5] == small[3:8]
    typed = plan(text_block | {"motion": "typewriter"}).frames
    assert len(typed) == 13 and not any(map(any, typed[4][6:])) and any(map(any, typed[5][6:]))  # one line after the other


@pytest.mark.parametrize("motion", ["jump", "pixels"])
def test_jumping_texts_stay_in_their_playing_field(motion):
    frames = plan(text(motion=motion, hold=2, move=16, margin=2)).frames
    assert not any(any(f[y]) for f in frames for y in (H - 2, H - 1)) and any(frames[0][H - 3])


def columns(frame):
    return ["".join(str(row[x]) for row in frame).strip("0") for x in range(W)]


@pytest.mark.parametrize("font", FONTS)
def test_waves_repeat_without_a_jump(font):
    text_block = text("HELLO", font=font, motion="wave", hold=0, move=24, wave_every=12)
    frames = plan(text_block).frames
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


def test_waves_stay_in_their_playing_field():
    frames = plan(text(motion="wave", hold=0, move=24, margin=1)).frames
    assert not any(any(f[0]) or any(f[H - 1]) for f in frames) and any(any(f[1]) for f in frames)


@pytest.mark.parametrize("motion", settings.TEXT_MOTIONS)
@pytest.mark.parametrize("second", settings.SECOND_TEXTS)
def test_every_motion_works_with_two_texts(motion, second):
    for a, b in [("", ""), ("HI", ""), ("", "HI"), ("HELLO WORLD, HELLO", "I")]:
        for margin in (0, 1):
            text_block = text(a, text2=b, second=second, motion=motion, hold=7, move=9, swap=2, outline="blink", margin=margin)
            frames = plan(text_block, block("wipe")).frames
            assert frames and all(len(f) == H and all(len(row) == W for row in f) for f in frames)


# ---------------------------------------------------------------- everything together
@pytest.mark.parametrize("content", ["", " ", "I", "Hello World, what a long text"])
def test_every_combination_compiles(content):
    styles = itertools.cycle(itertools.product((None, *BORDERS), (None, *OUTLINES), (None, *INVERSIONS)))
    for motion, font, kind in itertools.product(settings.TEXT_MOTIONS, FONTS, settings.TRANSITIONS):
        border, outline, invert = next(styles)
        looks = (whole("border", style=border) if border else {}) | (whole("invert", style=invert) if invert else {})
        text_block = text(content, motion=motion, font=font, hold=1, move=4, step=8, outline=outline)
        frames = plan(text_block, block(kind, frames=3, take_looks=bool(border)), text_block, looks=looks).frames
        assert all(len(f) == H and all(len(row) == W for row in f) for f in frames)
        assert {v for f in frames for row in f for v in row} <= {0, 1}


@pytest.mark.parametrize("key", ["font", "outline", "from", "motion", "second", *settings.TEXT_OPTIONS])
def test_unknown_options_are_refused(key):
    with pytest.raises(ValueError, match="unknown"):
        plan(text(motion="scroll_in") | {key: "sparkles"})
