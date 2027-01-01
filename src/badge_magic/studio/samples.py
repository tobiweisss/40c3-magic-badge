"""Ready-made shows to start from, and small previews of what the block picker offers."""

from functools import lru_cache

from .catalogue import BLOCK_DEFAULTS, PICKER, random_picture
from ..drawing.patterns import GOSPER_GUN, SCENES
from ..drawing.picture import H, W, Grid, from_rows, to_rows
from ..show.compile import compile_show
from ..show.showfile import complete
from ..show.settings import CHANGES, SIMULATION_OPTIONS


def _text(text: str, **settings) -> dict:
    return {"type": "text", "text": text, "font": "large", "hold": 10} | settings


def _grains(way: str, material: str, **settings) -> dict:
    return {"type": "grains", "way": way, "material": material, "frames": 14, "seed": "1"} | settings


def _look(first: int, last: int, **settings) -> dict:
    return {"from": {"block": first, "edge": "start"}, "to": {"block": last, "edge": "end"}} | settings


def scene_block(name: str) -> dict:
    """Gliders in formation, for one loop (see patterns.SCENES)."""
    return {"type": "life", "start": name, "generations": SCENES[name][1]}


def gun_block() -> dict:
    """The glider gun, from the moment the first gliders have left the display, for one loop."""
    grid = ["".join("1" if (x - 1, y) in GOSPER_GUN else "0" for x in range(W)) for y in range(H)]
    return {"type": "life", "start": "own", "grid": grid, "generations": 30, "wrap": False, "skip": 120}


def _life() -> list[dict]:
    picture = random_picture(0.25)  # another one each time
    return [{"type": "life", "start": "own", "grid": picture["rows"], "seed": picture["seed"], "generations": 40}]


JUGGLE = {"type": "juggle", "frames": 16, "seed": "1"}
# (name, description, speed, blocks or a function that makes them, looks)
READY_MADE = [
    ("Name tag", "A greeting that glitches into your name, with marching ants around it.", 6,
     [_text("Hello", font="bold", hold=12), {"type": "glitch", "frames": 8, "seed": "1"}, _text("Name", font="bold", hold=24),
      {"type": "wipe", "frames": 6}],
     {"border": [_look(2, 2, style="ants")]}),
    ("Collapse and rise", "A word turns to sand, is juggled, and rises as another one.", 7,
     [_text("Hello"), _grains("falls", "sand_slow"), JUGGLE, _grains("rises", "snow"),
      _text("Badge"), _grains("falls", "snow"), JUGGLE, _grains("rises", "sand_slow")], {}),
    ("Party", "Equalizer, a flash, and fireworks.", 7,
     [{"type": "generator", "effect": "equalizer", "length": 40, "seed": "1"}, {"type": "flash", "frames": 3},
      _text("PARTY", hold=16), {"type": "iris", "frames": 6}, {"type": "generator", "effect": "fireworks", "length": 48, "seed": "1"}],
     {"invert": [_look(2, 2, style="blink", invert_blink=4)]}),
    ("Arcade", "A lost game of Pong, a game of Snake, and game over.", 7,
     [{"type": "pong", "length": 50, "every": 2, "seed": "1"}, {"type": "snake", "length": 50, "every": 1, "seed": "1"},
      _text("Game", second="line", text2="over", hold=16)], {}),
    ("Game of Life", "Starts from a random picture, another one each time.", 5, _life, {}),
    ("Glider gun", "The famous pattern that never stops firing gliders.", 3, [gun_block()], {}),
    ("Glider squadron", "Gliders in formation that never collide.", 7, [scene_block("squadron")], {}),
    ("Crossing gliders", "Two streams of gliders cross without touching.", 7, [scene_block("crossing")], {}),
    ("Opposing gliders", "Streams of gliders fly past each other.", 7, [scene_block("opposing")], {}),
]  # fmt: skip


def _rows(frames: list[Grid]) -> list[list[str]]:
    return [to_rows(f) for f in frames]


def ready_made() -> list[dict]:
    out = []
    for name, description, speed, blocks, looks in READY_MADE:
        blocks = [BLOCK_DEFAULTS[b["type"]] | b for b in (blocks() if callable(blocks) else blocks)]
        show = complete({"speed": speed, "messages": "auto", "timeline": {"blocks": blocks, "looks": looks}})
        out.append({"name": name, "description": description, "show": show, "frames": _rows(compile_show(show).frames)})
    return out


# ---------------------------------------------------------------- previews for the block picker
_FACE = ["", "", "..............####.........####", "..............####.........####", "", "",
         "............##...............##", ".............##.............##", "..............###.........###",
         "................###########", ""]  # fmt: skip
FACE = ["".join("1" if c == "#" else "0" for c in row.ljust(W, ".")) for row in _FACE]
# One entry of the picker stands for all transitions: some of them in turn, there and back
PREVIEW_TRANSITIONS = [
    {"type": "wipe", "edge": "arrow", "front": "solid", "frames": 9}, {"type": "morph", "frames": 7}, {"type": "iris", "frames": 6},
    {"type": "wipe", "edge": "pacman", "frames": 16, "direction": "right"}, {"type": "push", "frames": 6}, {"type": "glitch", "frames": 8, "seed": "1"},
]  # fmt: skip
# Settings that show at a glance what a block can do.
PREVIEW_SETTINGS = {"text": {"motion": "jump", "hold": 4}, "snake": {"length": 40}, "pong": {"length": 40}, "hold": {"frames": 1},
                    **{kind: {"length": 48} for kind in SIMULATION_OPTIONS}}


def _frames(*blocks: dict) -> list[Grid]:
    return compile_show({"timeline": {"blocks": list(blocks)}}).frames


def previews(before=None, after=None) -> list[list[list[str]]]:
    """Frames of every entry of the picker between two pictures; without them, or if they are blank or
    the same, between two words."""
    before, after = (tuple(p) if p and any(map(any, from_rows(p))) else None for p in (before, after))
    return _previews(before, after if after != before else None)


@lru_cache(maxsize=8)
def _previews(before: tuple[str, ...] | None, after: tuple[str, ...] | None) -> list[list[list[str]]]:
    first = list(before) if before else _rows(_frames(_text("Hello", hold=1)))[0]
    second = list(after) if after else _rows(_frames(_text("Badge", hold=1)))[0]
    a, b = {"type": "drawing", "frames": [first] * 2}, {"type": "drawing", "frames": [second] * 2}
    out = []
    for _, entries in PICKER:
        for kind, settings in entries:
            block = BLOCK_DEFAULTS[kind] | {"type": kind} | settings | PREVIEW_SETTINGS.get(kind, {})
            if "seed" in block:
                block["seed"] = "1"
            if kind == "drawing":
                frames = _frames(block | {"frames": [FACE]})
            elif kind == "grains":  # both ways
                frames = _frames(a, block | {"material": "sand_slow"}, JUGGLE | {"frames": 8}, block | {"way": "rises", "material": "sand_slow"}, b)
            elif kind in CHANGES:
                frames = _frames(*(x for i, change in enumerate(PREVIEW_TRANSITIONS) for x in ((a, b)[i % 2], change)))
            else:
                frames = _frames(a, block, b)[2:-2]
            out.append(_rows(frames))
    return out
