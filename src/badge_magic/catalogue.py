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
    ANIMATION_FPS, BRIGHTNESS, FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, MODES, SCROLL_PPS, W,
    animation_frames_that_fit,
)  # fmt: skip
from .timeline import (
    CLIP_TYPES, DEFAULT_TRANSITION_FRAMES, GAMES, LOOK_DEFAULTS, MAX_CLIPS, MAX_TEXT, MAX_TICKER_TEXT, RANGES,
    SECOND_TEXTS, TEXT_MOTIONS, TEXT_OPTIONS, TRANSITION_OPTIONS, TRANSITIONS,
)  # fmt: skip

CLIP_INFO = {
    "text": {"icon": "Aa", "name": "Text", "color": "#5e9eff"},
    "drawing": {"icon": "✎", "name": "Drawing", "color": "#ff9f0a"},
    "life": {"icon": "✦", "name": "Game of Life", "color": "#30d158"},
    "hold": {"icon": "⏸", "name": "Pause", "color": "#8e8e93"},
    "ticker": {"icon": "⇠", "name": "Scrolling text", "color": "#64d2ff"},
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
# The menu for adding a clip: (heading, clip types)
CLIP_GROUPS = [["", ["text", "drawing", "hold", "ticker", "generator"]], ["Games", ["life", *GAMES]]]
# type -> (icon, name, description)
TRANSITION_INFO = {
    "cut": ("✂", "Cut", "Switch instantly."),
    "wipe": ("▶", "Wipe", "The new picture wipes over the old one."),
    "push": ("⇥", "Push", "The old picture slides out, the new one slides in."),
    "dissolve": ("▒", "Dissolve", "Random pixels switch over."),
    "morph": ("⤳", "Morph", "Lit pixels travel to their place in the new picture."),
    "juggle": ("🤹", "Juggle", "The pixels hop to their places in the new picture."),
    "life": ("✦", "Life", "The old picture evolves as Game of Life, then cuts."),
    "blinds": ("☰", "Blinds", "Horizontal stripes switch over."),
    "iris": ("◎", "Iris", "A circle opens to the new picture."),
    "flash": ("✸", "Flash", "An inverted flash between the pictures."),
    "glitch": ("⚡", "Glitch", "The picture breaks up and comes back as the new one."),
    "rain": ("☂", "Letter rain", "The letters of the new picture fall from above into their places."),
    "sand": ("⏳", "Sand (fast)", "The old picture falls down at once, like sand."),
    "sand_slow": ("⏳", "Sand (slow)", "The old picture trickles down grain by grain and piles up."),
    "snow": ("❄", "Snow", "The old picture melts like snow and leaves a puddle."),
    "rise_sand": ("⏫", "Sand (fast)", "The new picture shoots up from a pile."),
    "rise_sand_slow": ("⏫", "Sand (slow)", "The new picture rises from a pile, grain by grain."),
    "rise_snow": ("❅", "Snow", "The new picture freezes out of a puddle."),
}
TRANSITION_GROUPS = [
    ["", ["cut", "wipe", "push", "dissolve", "morph", "juggle", "life", "blinds", "iris", "flash", "glitch", "rain"]],
    ["Collapse", list(FALLS)],
    ["Resurrection", [f"rise_{kind}" for kind in FALLS]],
]
_STRENGTHS = {"light": "Light", "medium": "Medium", "strong": "Strong"}
_SIDES = {"top": "Top", "bottom": "Bottom", "left": "Left", "right": "Right", "middle": "Middle",
          "random": "Everywhere (random)"}  # fmt: skip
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
    "change": ("Change", {"torn": "Torn into rows of both", "flicker": "Flickers back and forth", "once": "Once, in the middle"}),
    "strength": ("Strength", _STRENGTHS),
    "by": ("What falls", {"letters": "Whole letters", "grains": "Single grains"}),
    "old": ("Old picture", {"falls": "Falls out of the display", "covered": "Is replaced bit by bit", "gone": "Is gone at once"}),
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
    "wave": "Wave", "glitch": "Glitch",
}  # fmt: skip
# Labels of the settings in TEXT_OPTIONS: name -> (label, {choice: label})
TEXT_OPTION_LABELS = {
    "glitch_strength": ("Strength", _STRENGTHS),
}
MOVES = ("run", "jump", "pixels", "wave")  # motions with a duration in frames
FONT_LABELS = {"normal": "Normal", "bold": "Bold", "large": "Large (capitals)", "small": "Small (capitals)"}
OUTLINE_LABELS = {"none": "None", "solid": "Solid", "ants": "Marching ants", "blink": "Blinking"}
SECOND_TEXT_LABELS = {"none": "None", "alternate": "Alternates with the first", "line": "Second line (small font)"}
BORDER_LABELS = {"none": "None", "solid": "Solid", "dashes": "Moving dashes", "blink": "Blinking"}
BORDER_PRESET_LABELS = {"ants": "Marching ants", "chase": "Chasing lines"}
BORDER_DIRECTION_LABELS = {"clockwise": "↻ Clockwise", "counterclockwise": "↺ Counterclockwise"}
INVERSION_LABELS = {"none": "None", "solid": "Whole clip", "blink": "Blinking", "wipe": "Sweeping band"}
LIFE_START_LABELS = {
    "previous": "Last picture of the previous clip", "own": "Own picture (draw, stamp or random)",
    "squadron": "Gliders: squadron", "crossing": "Gliders: crossing streams", "opposing": "Gliders: opposing streams",
}  # fmt: skip
GAME_ENDING_LABELS = {
    "pong": {"fails": "A paddle misses the ball", "plays_on": "Keeps playing"},
    "snake": {"fails": "The snake crashes", "plays_on": "Keeps playing"},
}
LOSER_LABELS = {"random": "Whichever fits best", "left": "Left paddle", "right": "Right paddle"}
PAUSE_SHOW_LABELS = {"previous": "How the previous clip ended", "next": "How the next clip begins"}

# Settings of a new clip in the editor (without id, transition and look).
CLIP_DEFAULTS = {
    "text": {"text": "Hello", "font": "normal", "gap": "", "raise": 0, "outline": "none", "motion": "still",
             "from": "right", "step": 3, "hold": 8, "move": 24, "outline_blink": 8, "second": "none", "text2": "",
             "swap": 6, "wave_height": "", "wave_length": 30, "wave_every": 12, "glitch_every": 10, "seed": 1}
            | {key: default for key, (default, _) in TEXT_OPTIONS.items()},
    "drawing": {},
    "life": {"start": "previous", "generations": 20, "wrap": True, "every": 1, "skip": 0, "stop_on_repeat": True,
             "backwards": False, "density": 0.25, "seed": ""},
    "ticker": {"text": "Hello badge!", "font": "normal", "gap": "", "raise": 0, "direction": "left", "speed": 4,
               "custom": False},
    "hold": {"show": "previous", "frames": 6, "follow_border": True, "follow_invert": True},
    "pong": {"length": 60, "every": 2, "paddle": 3, "net": True, "ending": "fails", "loser": "random", "seed": ""},
    "snake": {"length": 60, "every": 1, "start_length": 4, "ending": "fails", "seed": ""},
    "generator": {"effect": "matrix", "length": 40, "seed": "",
                  **{k: default for options in GENERATOR_OPTIONS.values() for k, (default, _) in options.items()}},
}  # fmt: skip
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
        "maxClips": MAX_CLIPS,
        "maxText": MAX_TEXT,
        "maxTickerText": MAX_TICKER_TEXT,
        "ranges": {k: list(v) for k, v in RANGES.items()} | {"density": list(DENSITY)},
        "modes": MODES,
        "animationFps": ANIMATION_FPS,
        "scrollPps": SCROLL_PPS,
        "brightness": sorted(BRIGHTNESS),
        "transitions": TRANSITIONS,
        "transitionFrames": DEFAULT_TRANSITION_FRAMES,
        "transitionOptions": TRANSITION_OPTIONS,
        "transitionInfo": TRANSITION_INFO,
        "transitionGroups": TRANSITION_GROUPS,
        "transitionOptionLabels": TRANSITION_OPTION_LABELS,
        "riseOptionLabels": RISE_OPTION_LABELS,
        "clipInfo": CLIP_INFO,
        "clipGroups": CLIP_GROUPS,
        "clipDefaults": CLIP_DEFAULTS,
        "lookDefaults": {"border": "none", "invert": "none"} | LOOK_DEFAULTS,
        "motions": MOTION_LABELS,
        "textOptionLabels": TEXT_OPTION_LABELS,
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


def _transition(kind: str, **settings) -> dict:
    return {"type": kind, "direction": "left", "frames": DEFAULT_TRANSITION_FRAMES.get(kind, 4),
            "seed": random.randrange(10**9)} | settings  # fmt: skip


def template(name: str) -> dict:
    """A ready-made sequence: {"clips", "loop", "speed"}. The web app adds it at the end of the show."""
    if name == "sand":
        def text(t, **extra):
            return {"type": "text", "text": t, "font": "large", "hold": 10} | extra

        def pause(kind, shows):
            return CLIP_DEFAULTS["hold"] | {"type": "hold", "show": shows, "frames": 2, "transition": _transition(kind)}

        clips = [text("Hello"), pause("sand_slow", "previous"), pause("juggle", "next"),
                 text("Badge", transition=_transition("rise_snow")), pause("snow", "previous"), pause("juggle", "next")]  # fmt: skip
        return {"clips": clips, "loop": _transition("rise_sand_slow"), "speed": 7}
    if name == "life":
        return {"clips": [{"type": "life", "start": "own", "grid": random_picture(0.25), "generations": 40}], "loop": None, "speed": 5}
    if name in SCENES:
        return {"clips": [{"type": "life", "start": name, "generations": SCENES[name][1]}], "loop": None, "speed": 7}
    if name == "gun":
        grid = ["".join("1" if (x - 1, y) in GOSPER_GUN else "0" for x in range(W)) for y in range(H)]
        clip = {"type": "life", "start": "own", "grid": grid, "generations": 30, "wrap": False, "skip": 120}
        return {"clips": [clip], "loop": None, "speed": 3}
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
        ("transition groups", set(TRANSITIONS), {k for _, kinds in TRANSITION_GROUPS for k in kinds}),
        ("life starts", {"previous", "own", *SCENES}, set(LIFE_START_LABELS)),
        ("pong endings", set(ENDINGS), set(GAME_ENDING_LABELS["pong"])),
        ("snake endings", set(ENDINGS), set(GAME_ENDING_LABELS["snake"])),
        ("losers", set(LOSERS), set(LOSER_LABELS)),
        ("generators", set(GENERATORS), set(GENERATOR_INFO)),
        ("clip types", set(CLIP_TYPES), set(CLIP_INFO)),
        ("clip groups", set(CLIP_TYPES), {t for _, types in CLIP_GROUPS for t in types}),
        ("clip defaults", set(CLIP_TYPES), set(CLIP_DEFAULTS) | {"drawing"}),
    ]
    out = [f"{name}: {sorted(a ^ b)}" for name, a, b in pairs if a != b]
    out += [f"text option {key}" for key, (_, choices) in TEXT_OPTIONS.items() if set(choices) != set(TEXT_OPTION_LABELS[key][1])]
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
