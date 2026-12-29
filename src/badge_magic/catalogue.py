"""What the web app offers and the words it uses: the single source for its options, labels,
limits, defaults, stamps and templates. The web app receives `info()` and keeps no copies.

The labels are keyed by the options of timeline.py, effects.py and font.py; tests check that
every option has a label, so the two cannot drift apart.
"""

import random

from .effects import BORDER_DIRECTIONS, BORDER_PRESETS, BORDERS, FALLS, INVERSIONS, OUTLINES
from .font import FONTS
from .games import ENDINGS, LOSERS
from .generators import GENERATOR_OPTIONS, GENERATORS
from .patterns import GOSPER_GUN, SCENES, random_grid
from .protocol import (
    ANIMATION_FPS, BRIGHTNESS, FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, W, animation_frames_that_fit,
)  # fmt: skip
from .timeline import (
    BLOCK_TYPES, CHANGES, CONTENT_TYPES, DEFAULT_TRANSITION_FRAMES, LANES, LOOK_DEFAULTS, MAX_BLOCKS, MAX_TEXT, RANGES,
    RISES, SECOND_TEXTS, TEXT_MOTIONS, TRANSITION_OPTIONS, TRANSITIONS,
)  # fmt: skip

CONTENT_INFO = {
    "text": {"icon": "Aa", "name": "Text", "color": "#5e9eff"},
    "drawing": {"icon": "✎", "name": "Drawing", "color": "#ff9f0a"},
    "life": {"icon": "✦", "name": "Game of Life", "color": "#30d158"},
    "hold": {"icon": "⏸", "name": "Pause", "color": "#8e8e93"},
    "pong": {"icon": "🏓", "name": "Pong", "color": "#ff375f"},
    "snake": {"icon": "🐍", "name": "Snake", "color": "#bf5af2"},
    "generator": {"icon": "❋", "name": "Effect", "color": "#ffd60a"},
}
# kind -> (icon, name, description)
GENERATOR_INFO = {
    "matrix": ("⣿", "Matrix rain", "Drops of light run down the display."),
    "starfield": ("✧", "Starfield", "Stars rush past: out of the middle or from one side."),
    "fireworks": ("🎆", "Fireworks", "Rockets go up and burst into sparks that fall and go out."),
    "equalizer": ("▆", "Equalizer", "Bars jump to a beat, bass on the left."),
}
_AMOUNT_LABELS = {"few": "Few", "medium": "Medium", "many": "Many"}
# Labels of the settings in GENERATOR_OPTIONS: name -> (label, {choice: label})
GENERATOR_OPTION_LABELS = {
    "amount": ("Amount", _AMOUNT_LABELS),
    "tempo": ("Tempo", {"slow": "Slow", "medium": "Medium", "fast": "Fast"}),
    "trail": ("Trails", {"short": "Short", "medium": "Medium", "long": "Long"}),
    "motion": ("Stars fly", {"warp": "Out of the middle (warp)", "left": "To the left", "right": "To the right"}),
    "size": ("Bursts", {"small": "Small", "medium": "Medium", "large": "Large"}),
    "bars": ("Bar width", {"1": "1 pixel", "2": "2 pixels", "3": "3 pixels", "4": "4 pixels"}),
    "peaks": ("Peak dots", {"on": "Shown", "off": "Hidden"}),
}
# type -> (icon, name, description)
TRANSITION_INFO = {
    "wipe": ("▶", "Wipe", "The new picture wipes over the old one."),
    "push": ("⇥", "Push", "The old picture slides out, the new one slides in."),
    "dissolve": ("▒", "Dissolve", "Random pixels switch over."),
    "morph": ("⤳", "Morph", "Lit pixels travel to their place in the new picture."),
    "juggle": ("🤹", "Juggle", "The pixels hop to their places in the new picture."),
    "blinds": ("☰", "Blinds", "Horizontal stripes switch over."),
    "iris": ("◎", "Iris", "A circle opens to the new picture."),
    "flash": ("✸", "Flash", "An inverted flash between the pictures."),
    "sand": ("⏳", "Sand (fast)", "The old picture falls down at once, like sand."),
    "sand_slow": ("⏳", "Sand (slow)", "The old picture trickles down grain by grain and piles up."),
    "snow": ("❄", "Snow", "The old picture melts like snow and leaves a puddle."),
    "rise_sand": ("⏫", "Sand (fast)", "The new picture shoots up from a pile."),
    "rise_sand_slow": ("⏫", "Sand (slow)", "The new picture rises from a pile, grain by grain."),
    "rise_snow": ("❅", "Snow", "The new picture freezes out of a puddle."),
}
TRANSITION_GROUPS = [
    ["Transition", list(CHANGES)],
    ["Collapse", list(FALLS)],
    ["Rise", list(RISES)],
]
_GROUP_COLORS = {"Transition": "#64d2ff", "Collapse": "#d4a373", "Rise": "#ac8e68"}
# Every block type: icon, name, color, description (transitions only) and group ("Content" or a transition group).
BLOCK_INFO = {kind: info | {"group": "Content"} for kind, info in CONTENT_INFO.items()} | {
    kind: {"icon": icon, "name": name, "description": text, "color": _GROUP_COLORS[group], "group": group}
    for group, kinds in TRANSITION_GROUPS
    for kind in kinds
    for icon, name, text in [TRANSITION_INFO[kind]]
}
_SIDES = {"top": "Top", "bottom": "Bottom", "left": "Left", "right": "Right", "random": "Everywhere (random)"}
# Labels of the settings in TRANSITION_OPTIONS: name -> (label, {choice: label})
TRANSITION_OPTION_LABELS = {
    "edge": ("Edge", {"straight": "Straight", "diagonal": "Diagonal", "jagged": "Jagged", "soft": "Soft (dissolving)"}),
    "path": ("Path", {"straight": "Straight", "arc": "Arc", "swirl": "Swirl", "mixed": "Mixed",
                      "near": "To a place nearby", "across": "Across to the other side"}),
    "timing": ("Start", {"together": "Together", "one_by_one": "One after the other"}),
    "height": ("Hop height", {"low": "Low", "medium": "Medium", "high": "High (up to the top)"}),
    "air": ("In the air", {"few": "Few pixels", "medium": "Medium", "many": "Many pixels"}),
    "order": ("First to hop", {"top": "Top of the pile", "left": "Left", "right": "Right", "middle": "Middle", "random": "Random"}),
    "bounces": ("Bounces", {"0": "None", "1": "Once", "2": "Twice"}),
    "stripes": ("Stripes", {"horizontal": "Horizontal", "vertical": "Vertical"}),
    "width": ("Stripe width", {"2": "2 pixels", "3": "3 pixels", "4": "4 pixels", "5": "5 pixels", "8": "8 pixels"}),
    "motion": ("Motion", {"open": "Opens to the new picture", "close": "Closes on the old picture"}),
    "shape": ("Shape", {"circle": "Circle", "diamond": "Diamond", "rectangle": "Rectangle"}),
    "flashes": ("Flashes", {"classic": "Classic", "1": "1", "2": "2", "3": "3", "4": "4", "5": "5"}),
    "start": ("First to fall", _SIDES),
    "wind": ("Wind", {"none": "None", "left": "To the left", "right": "To the right"}),
    "stays": ("Puddle", {"little": "Small", "medium": "Medium", "all": "Everything stays"}),
}  # fmt: skip
# Rising transitions use some settings the other way round.
RISE_OPTION_LABELS = {
    "start": ("First to rise", _SIDES),
    "wind": ("Pile", {"none": "Where it fell", "left": "Blown to the left", "right": "Blown to the right"}),
}
MOTION_LABELS = {
    "still": "Still", "scroll_in": "Scroll in and stop", "scroll_through": "Scroll through", "typewriter": "Typewriter",
    "run": "Letters run in and out", "jump": "Letters jump", "pixels": "Pixels jump",
}  # fmt: skip
MOVES = ("run", "jump", "pixels")  # motions with a duration in frames
FONT_LABELS = {"normal": "Normal", "bold": "Bold", "large": "Large (capitals)", "small": "Small (capitals)"}
OUTLINE_LABELS = {"none": "None", "solid": "Solid", "ants": "Marching ants", "blink": "Blinking"}
SECOND_TEXT_LABELS = {"none": "None", "alternate": "Alternates with the first", "line": "Second line (small font)"}
BORDER_LABELS = {"none": "None", "solid": "Solid", "dashes": "Moving dashes", "blink": "Blinking"}
BORDER_PRESET_LABELS = {"ants": "Marching ants", "chase": "Chasing lines"}
BORDER_DIRECTION_LABELS = {"clockwise": "↻ Clockwise", "counterclockwise": "↺ Counterclockwise"}
INVERSION_LABELS = {"none": "None", "solid": "Always", "blink": "Blinking", "wipe": "Sweeping band"}
LANE_LABELS = {"border": "Border", "invert": "Inversion", "blink": "Blink"}
LIFE_START_LABELS = {
    "previous": "End of the previous block", "own": "Own picture (draw, stamp or random)",
    "squadron": "Gliders: squadron", "crossing": "Gliders: crossing streams", "opposing": "Gliders: opposing streams",
}  # fmt: skip
GAME_ENDING_LABELS = {
    "pong": {"fails": "A paddle misses the ball", "plays_on": "Keeps playing"},
    "snake": {"fails": "The snake crashes", "plays_on": "Keeps playing"},
}
LOSER_LABELS = {"random": "Whichever fits best", "left": "Left paddle", "right": "Right paddle"}
PAUSE_SHOW_LABELS = {"previous": "End of the previous block", "next": "Start of the next block"}


def _transition_defaults(kind: str) -> dict:
    options = {key: default for key, (default, _) in TRANSITION_OPTIONS.get(kind, {}).items()}
    return {"frames": DEFAULT_TRANSITION_FRAMES[kind], "direction": "left", "seed": 1, "margin": 0, "take_looks": False} | options


# Settings of a new block in the editor (without id).
BLOCK_DEFAULTS = {
    "text": {"text": "Hello", "font": "normal", "gap": "", "raise": 0, "outline": "none", "motion": "still",
             "from": "right", "step": 3, "hold": 8, "move": 24, "outline_blink": 8, "second": "none", "text2": "",
             "swap": 6, "margin": 0},
    "drawing": {},
    "life": {"start": "previous", "generations": 20, "wrap": True, "every": 1, "skip": 0, "stop_on_repeat": True,
             "backwards": False, "density": 0.25, "seed": ""},
    "hold": {"show": "previous", "frames": 6},
    "pong": {"length": 60, "every": 2, "paddle": 3, "net": True, "ending": "fails", "loser": "random", "seed": "", "margin": 0},
    "snake": {"length": 60, "every": 1, "start_length": 4, "ending": "fails", "seed": "", "margin": 0},
    "generator": {"effect": "matrix", "length": 40, "seed": "", "margin": 0,
                  **{k: default for options in GENERATOR_OPTIONS.values() for k, (default, _) in options.items()}},
} | {kind: _transition_defaults(kind) for kind in TRANSITIONS}  # fmt: skip
# Settings of a new look segment, by lane (without from and to: the whole show).
_BORDER_KEYS = ("border_dash", "border_gap", "border_speed", "border_direction", "border_blink")
LANE_DEFAULTS = {
    "border": {"style": "ants"} | {k: LOOK_DEFAULTS[k] for k in _BORDER_KEYS},
    "invert": {"style": "solid", "invert_blink": LOOK_DEFAULTS["invert_blink"], "invert_sweep": LOOK_DEFAULTS["invert_sweep"]},
    "blink": {"blink_every": LOOK_DEFAULTS["blink_every"]},
}
DENSITY = (0.05, 0.8)  # share of living cells offered for random pictures


def _gun_rows() -> list[str]:
    w, h = max(x for x, _ in GOSPER_GUN) + 1, max(y for _, y in GOSPER_GUN) + 1
    return ["".join("#" if (x, y) in GOSPER_GUN else "." for x in range(w)) for y in range(h)]


# Patterns to place in the pixel editor; '#' is a living cell.
STAMPS = [
    {"name": "Glider", "rows": [".#.", "..#", "###"]},
    {"name": "Spaceship", "rows": [".#..#", "#....", "#...#", "####."]},
    {"name": "Blinker", "rows": ["###"]},
    {"name": "Toad", "rows": [".###", "###."]},
    {"name": "Beacon", "rows": ["##..", "##..", "..##", "..##"]},
    {"name": "Pentadecathlon", "rows": ["..#....#..", "##.####.##", "..#....#.."]},
    {"name": "R-pentomino", "rows": [".##", "##.", ".#."]},
    {"name": "Acorn", "rows": [".#.....", "...#...", "##..###"]},
    {"name": "Diehard", "rows": ["......#.", "##......", ".#...###"]},
    {"name": "Beehive", "rows": [".##.", "#..#", ".##."]},
    {"name": "Glider gun", "rows": _gun_rows()},
]
TEMPLATES = ("sand", "life", "gun", *SCENES)


def info() -> dict:
    """Everything the web app needs to know about the badge and the editor."""
    return {
        "width": W,
        "height": H,
        "frameWidth": FRAME_W,
        "maxBytes": MAX_BYTES,
        "maxMessages": MAX_MESSAGES,
        "maxAnimationFrames": MAX_ANIMATION_FRAMES,
        "maxShowFrames": animation_frames_that_fit(),
        "maxBlocks": MAX_BLOCKS,
        "maxText": MAX_TEXT,
        "ranges": {k: list(v) for k, v in RANGES.items()} | {"density": list(DENSITY)},
        "animationFps": ANIMATION_FPS,
        "brightness": sorted(BRIGHTNESS),
        "transitions": TRANSITIONS,
        "transitionOptions": TRANSITION_OPTIONS,
        "transitionGroups": TRANSITION_GROUPS,
        "transitionOptionLabels": TRANSITION_OPTION_LABELS,
        "riseOptionLabels": RISE_OPTION_LABELS,
        "blockInfo": BLOCK_INFO,
        "blockDefaults": BLOCK_DEFAULTS,
        "lanes": LANE_LABELS,
        "laneDefaults": LANE_DEFAULTS,
        "motions": MOTION_LABELS,
        "moves": MOVES,
        "fonts": FONT_LABELS,
        "outlines": OUTLINE_LABELS,
        "secondTexts": SECOND_TEXT_LABELS,
        "borders": BORDER_LABELS,
        "borderPresets": {k: {"name": BORDER_PRESET_LABELS[k], "settings": v} for k, v in BORDER_PRESETS.items()},
        "borderDirections": BORDER_DIRECTION_LABELS,
        "inversions": INVERSION_LABELS,
        "lifeStarts": LIFE_START_LABELS,
        "sceneFrames": {name: frames for name, (_, frames) in SCENES.items()},
        "pauseShows": PAUSE_SHOW_LABELS,
        "gameEndings": GAME_ENDING_LABELS,
        "losers": LOSER_LABELS,
        "generators": GENERATOR_INFO,
        "generatorOptions": GENERATOR_OPTIONS,
        "generatorOptionLabels": GENERATOR_OPTION_LABELS,
        "stamps": STAMPS,
        "templates": TEMPLATES,
    }


def seed_from(text) -> int:
    """A seed from what was typed: a number as it is, other text hashed."""
    s = str(text).strip()
    if s.lstrip("-").isdigit():
        return int(s) % 2**32
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) % 2**32
    return h


def random_picture(density: float, seed: str = "") -> list[str]:
    """A random start picture for the Game of Life: for a typed seed always the same, else a lively one."""
    lo, hi = DENSITY
    density = max(lo, min(hi, float(density)))
    grid = random_grid(density, seed_from(seed) if str(seed).strip() else None)
    return ["".join(map(str, row)) for row in grid]


def _block(kind: str, **settings) -> dict:
    seed = {"seed": random.randrange(10**9)} if kind in TRANSITIONS else {}
    return {"type": kind} | BLOCK_DEFAULTS[kind] | seed | settings


def template(name: str) -> dict:
    """A ready-made sequence: {"blocks", "speed"}. The web app adds it at the end of the show."""
    if name == "sand":
        def text(t):
            return _block("text", text=t, font="large", hold=10)

        blocks = [text("Hello"), _block("sand_slow"), _block("juggle"), _block("rise_snow"),
                  text("Badge"), _block("snow"), _block("juggle"), _block("rise_sand_slow")]  # fmt: skip
        return {"blocks": blocks, "speed": 7}
    if name == "life":
        return {"blocks": [_block("life", start="own", grid=random_picture(0.25), generations=40)], "speed": 5}
    if name in SCENES:
        return {"blocks": [_block("life", start=name, generations=SCENES[name][1])], "speed": 7}
    if name == "gun":
        grid = ["".join("1" if (x - 1, y) in GOSPER_GUN else "0" for x in range(W)) for y in range(H)]
        return {"blocks": [_block("life", start="own", grid=grid, generations=30, wrap=False, skip=120)], "speed": 3}
    raise ValueError(f"unknown template {name!r}")


def check() -> list[str]:
    """Options without labels or labels without options; empty if all is well."""
    pairs = [
        ("fonts", set(FONTS), set(FONT_LABELS)),
        ("outlines", {"none", *OUTLINES}, set(OUTLINE_LABELS)),
        ("borders", {"none", *BORDERS}, set(BORDER_LABELS)),
        ("border presets", set(BORDER_PRESETS), set(BORDER_PRESET_LABELS)),
        ("border directions", set(BORDER_DIRECTIONS), set(BORDER_DIRECTION_LABELS)),
        ("second texts", {"none", *SECOND_TEXTS}, set(SECOND_TEXT_LABELS)),
        ("inversions", {"none", *INVERSIONS}, set(INVERSION_LABELS)),
        ("motions", set(TEXT_MOTIONS), set(MOTION_LABELS)),
        ("transitions", set(TRANSITIONS), set(TRANSITION_INFO)),
        ("lanes", set(LANES), set(LANE_LABELS) & set(LANE_DEFAULTS)),
        ("transition groups", set(TRANSITIONS), {k for _, kinds in TRANSITION_GROUPS for k in kinds}),
        ("life starts", {"previous", "own", *SCENES}, set(LIFE_START_LABELS)),
        ("pong endings", set(ENDINGS), set(GAME_ENDING_LABELS["pong"])),
        ("snake endings", set(ENDINGS), set(GAME_ENDING_LABELS["snake"])),
        ("losers", set(LOSERS), set(LOSER_LABELS)),
        ("generators", set(GENERATORS), set(GENERATOR_INFO)),
        ("content types", set(CONTENT_TYPES), set(CONTENT_INFO)),
        ("block types", set(BLOCK_TYPES), set(BLOCK_INFO)),
        ("block defaults", set(BLOCK_TYPES), set(BLOCK_DEFAULTS)),
    ]
    out = [f"{name}: {sorted(a ^ b)}" for name, a, b in pairs if a != b]
    for kind, options in GENERATOR_OPTIONS.items():
        for key, (_, choices) in options.items():
            if key not in GENERATOR_OPTION_LABELS or set(choices) - set(GENERATOR_OPTION_LABELS[key][1]):
                out.append(f"generator option {kind}.{key}")
    for kind, options in TRANSITION_OPTIONS.items():
        labels = {**TRANSITION_OPTION_LABELS, **(RISE_OPTION_LABELS if kind.startswith("rise_") else {})}
        for key, (_, choices) in options.items():
            if key not in labels or set(choices) - set(labels[key][1]):
                out.append(f"transition option {kind}.{key}")
    return out
