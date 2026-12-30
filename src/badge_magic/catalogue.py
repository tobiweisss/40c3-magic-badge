"""What the web app offers and the words it uses: the single source for its options, labels,
limits, defaults and stamps. The web app receives `info()` and keeps no copies.

The labels are keyed by the options of timeline.py, effects.py and font.py; tests check that
every option has a label, so the two cannot drift apart.
"""

import itertools

from .effects import BORDER_DIRECTIONS, BORDER_PRESETS, BORDER_SIDES, BORDERS, INVERSIONS, MATERIALS, OUTLINES
from .font import FONTS
from .games import ENDINGS, LOSERS
from .generators import GENERATOR_OPTIONS, GENERATORS
from .patterns import GOSPER_GUN, SCENES, lively_seed, random_grid
from .protocol import (
    ANIMATION_FPS, BRIGHTNESS, FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, W, animation_frames_that_fit,
)  # fmt: skip
from .timeline import (
    BLOCK_TYPES, CHANGES, CONTENT_TYPES, DEFAULT_TRANSITION_FRAMES, FORMER_TYPES, LANES, LOOK_DEFAULTS, MAX_BLOCKS,
    MAX_TEXT, RANGES, SECOND_TEXTS, TEXT_MOTIONS, TEXT_OPTIONS, TRANSITION_OPTIONS, TRANSITIONS, seed_from,
)  # fmt: skip

# type -> (name, description)
CONTENT_INFO = {
    "text": ("Text", "Stands still, scrolls, is typed, glitches, or its letters move."),
    "drawing": ("Drawing", "Your own frames, drawn pixel by pixel."),
    "life": ("Game of Life", "Cells live and die, from your picture or the one before."),
    "hold": ("Pause", "Holds the picture before, or shows the one after."),
    "pong": ("Pong", "A game of Pong that plays itself."),
    "snake": ("Snake", "A snake that hunts for food by itself."),
    "generator": ("Effect", "Matrix rain, fireworks, eyes, animals and more."),
}
# kind -> (name, description)
GENERATOR_INFO = {
    "matrix": ("Matrix rain", "Drops of light run down the display."),
    "starfield": ("Starfield", "Stars rush past: out of the middle or from one side."),
    "fireworks": ("Fireworks", "Rockets go up and burst into sparks that fall and go out."),
    "equalizer": ("Equalizer", "Bars jump to a beat, bass on the left."),
    "eyes": ("Eyes", "A pair of eyes that looks around and blinks: human, cute, a cat's, a robot's, hearts and more."),
    "nyan": ("Nyan cat", "The cat with the pastry body flies through the stars and leaves a rainbow behind."),
    "animals": ("Animals", "A cat, dog, bunny, duck, fish, bird or snail on its way."),
}
_AMOUNT_LABELS = {"few": "Few", "medium": "Medium", "many": "Many"}
# Labels of the settings in GENERATOR_OPTIONS: name -> (label, {choice: label})
GENERATOR_OPTION_LABELS = {
    "amount": ("Amount", _AMOUNT_LABELS),
    "tempo": ("Tempo", {"slow": "Slow", "medium": "Medium", "fast": "Fast"}),
    "trail": ("Trails", {"short": "Short", "medium": "Medium", "long": "Long"}),
    "motion": ("Stars fly", {"warp": "Out of the middle (warp)", "left": "To the left", "right": "To the right"}),
    "size": ("Bursts", {"small": "Small", "medium": "Medium", "large": "Large", "small_medium": "Small and medium",
                        "medium_large": "Medium and large", "mixed": "All sizes"}),
    "begin": ("Begins", {"running": "In full swing (loops smoothly)", "dark": "On a dark display"}),
    "bars": ("Bar width", {"1": "1 pixel", "2": "2 pixels", "3": "3 pixels", "4": "4 pixels"}),
    "peaks": ("Peak dots", {"on": "Shown", "off": "Hidden"}),
    "eyes": ("Kind", {"human": "Human", "cute": "Cute", "cat": "Cat", "robot": "Robot", "heart": "Hearts", "angry": "Angry", "sleepy": "Sleepy"}),
    "gaze": ("Look", {"around": "All around", "sideways": "Left and right", "ahead": "Straight ahead"}),
    "blinks": ("Blink", {"rarely": "Rarely", "sometimes": "Sometimes", "often": "Often"}),
    "animal": ("Animal", {"cat": "Cat", "dog": "Dog", "bunny": "Bunny", "duck": "Duck", "fish": "Fish", "bird": "Bird", "snail": "Snail"}),
    "path": ("Path", {"across": "Across the display", "stays": "Stays in the middle"}),
    "facing": ("Direction", {"right": "To the right", "left": "To the left"}),
    "scenery": ("Scenery", {"on": "Shown", "off": "Hidden"}),
}  # fmt: skip
# type -> (name, description)
TRANSITION_INFO = {
    "wipe": ("Wipe", "The new picture wipes over the old one: with a plain edge, an arrow, or Pac-Man."),
    "push": ("Push", "The old picture slides out, the new one slides in."),
    "dissolve": ("Dissolve", "Random pixels switch over."),
    "morph": ("Morph", "Lit pixels travel to their place in the new picture."),
    "juggle": ("Juggle", "The pixels hop to their places in the new picture."),
    "blinds": ("Blinds", "Horizontal or vertical stripes switch over."),
    "iris": ("Iris", "A circle, diamond or rectangle opens to the new picture, or closes on the old one."),
    "flash": ("Flash", "An inverted flash between the pictures."),
    "glitch": ("Glitch", "The picture breaks up and comes back as the new one."),
    "rain": ("Letter rain", "The letters of the new picture fall from above into their places."),
    "grains": ("Sand and snow", "The picture before collapses into a pile, or the next one rises from it."),
}
# What the block picker offers, by group: block types with the settings that make them this entry. There is one
# entry for all transitions; which one it is can be chosen afterwards.
PICKER = [
    ("Content", [("drawing", {}), ("text", {}),
                 *(("generator", {"effect": effect}) for effect in ("matrix", "fireworks", "starfield", "equalizer", "eyes")),
                 ("generator", {"effect": "nyan", "path": "stays"}), ("generator", {"effect": "animals"})]),
    ("Simulations", [("life", {}), ("pong", {}), ("snake", {}), ("grains", {})]),
    ("Between blocks", [("wipe", {}), ("hold", {})]),
]  # fmt: skip
ANY_TRANSITION = ("Transition", "Leads from the block before into the one after. Choose afterwards how: wipe, push, morph, juggle and more.")
GROUP_COLORS = {"Content": "#ffd60a", "Simulations": "#30d158", "Between blocks": "#64d2ff"}  # one for each group


def _group(kind: str) -> str:
    entry = "wipe" if kind in CHANGES else kind
    return next(title for title, entries in PICKER if entry in {k for k, _ in entries})


# Every block type: name, description, group and color.
BLOCK_INFO = {
    kind: {"name": name, "description": text, "group": _group(kind), "color": GROUP_COLORS[_group(kind)]}
    for kind, (name, text) in (CONTENT_INFO | TRANSITION_INFO).items()
}
_STRENGTHS = {"light": "Light", "medium": "Medium", "strong": "Strong"}
_SIDES = {"auto": "Automatic", "top": "Top", "bottom": "Bottom", "left": "Left", "right": "Right", "middle": "Middle",
          "random": "Everywhere (random)"}  # fmt: skip
# Labels of the settings in TRANSITION_OPTIONS: name -> (label, {choice: label})
TRANSITION_OPTION_LABELS = {
    "edge": ("Shape", {"straight": "Straight", "diagonal": "Diagonal", "jagged": "Jagged", "soft": "Soft (dissolving)",
                       "arrow": "Arrow", "chevron": "Chevron (inverted arrow)", "pacman": "Pac-Man, eating"}),
    "front": ("Its edge", {"hidden": "Invisible", "line": "Drawn as a line", "solid": "Drawn solid"}),
    "lanes": ("Pac-Men go", {"together": "All the same way", "alternating": "Up and down in turn"}),
    "clearance": ("Gap around it", {"0": "None", "1": "1 pixel", **{str(n): f"{n} pixels" for n in (2, 3, 4, 6, 8)}}),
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
    "way": ("What it does", {"falls": "Collapse", "rises": "Rise"}),
    "material": ("Made of", {"sand": "Sand (fast)", "sand_slow": "Sand (slow)", "snow": "Snow"}),
    "start": ("First to fall", _SIDES),
    "wind": ("Wind", {"none": "None", "left": "To the left", "right": "To the right"}),
    "stays": ("Puddle", {"little": "Small", "medium": "Medium", "all": "Everything stays"}),
}  # fmt: skip
_DRAWN = ("straight", "diagonal", "jagged", "arrow", "chevron")  # shapes of a wipe whose edge can be drawn
# When a setting of a transition does something, if not always: if all settings of one of the cases are as here.
OPTION_WHEN = {
    "wipe": {
        "front": [{"edge": edge} for edge in _DRAWN],
        "lanes": [{"edge": "pacman", "direction": direction} for direction in ("up", "down")],
        "clearance": [{"edge": "pacman"}, *({"edge": edge, "front": front} for edge in _DRAWN for front in ("line", "solid"))],
    },
    "grains": {"start": [{"material": "sand_slow"}, {"material": "snow"}], "stays": [{"material": "snow"}]},
    "rain": {"bounces": [{"by": "letters"}]},
}
# Rising sand and snow uses some settings the other way round.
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
TEXT_OPTION_LABELS = {"glitch_strength": ("Strength", _STRENGTHS)}
MOVES = ("run", "jump", "pixels", "wave")  # motions with a duration in frames
FONT_LABELS = {"normal": "Normal", "bold": "Bold", "large": "Large (capitals)", "small": "Small (capitals)"}
OUTLINE_LABELS = {"none": "None", "solid": "Solid", "ants": "Marching ants", "blink": "Blinking"}
SECOND_TEXT_LABELS = {"none": "None", "alternate": "Alternates with the first", "line": "Second line (small font)"}
BORDER_LABELS = {"solid": "Solid", "dashes": "Moving dashes", "blink": "Blinking"}
BORDER_PRESET_LABELS = {"ants": "Marching ants", "chase": "Chasing lines"}
BORDER_DIRECTION_LABELS = {"clockwise": "Clockwise", "counterclockwise": "Counterclockwise"}
BORDER_SIDE_LABELS = {"top": "Top", "bottom": "Bottom", "left": "Left", "right": "Right"}
INVERSION_LABELS = {"solid": "Always", "blink": "Blinking", "wipe": "Sweeping band"}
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
             "swap": 6, "margin": 0, "wave_height": "", "wave_length": 30, "wave_every": 12, "glitch_every": 10, "seed": 1}
            | {key: default for key, (default, _) in TEXT_OPTIONS.items()},
    "drawing": {},
    "life": {"start": "previous", "generations": 20, "wrap": True, "every": 1, "skip": 0, "stop_on_repeat": True,
             "backwards": False, "density": 0.25, "seed": ""},
    "hold": {"show": "previous", "frames": 6},
    "pong": {"length": 60, "every": 2, "paddle": 3, "net": True, "ending": "fails", "loser": "random", "seed": "", "margin": 0},
    "snake": {"length": 60, "every": 1, "start_length": 4, "ending": "fails", "seed": "", "margin": 0},
    "generator": {"effect": "matrix", "length": 40, "seed": "", "margin": 0,
                  **{k: default for options in GENERATOR_OPTIONS.values() for k, (default, _) in options.items()}},
} | {kind: _transition_defaults(kind) for kind in TRANSITIONS}  # fmt: skip
# When the frames of a block depend on its seed: if all settings of one of the cases are as here. (Game of Life
# is missing: its seed makes the start picture, see random_picture.)
RANDOM_WHEN = {
    "text": [{"motion": "pixels"}, {"motion": "glitch"}],
    "wipe": [{"edge": "soft"}],
    "rain": [{"by": "grains"}, {"start": "random"}],
    "generator": [{"effect": effect} for effect in GENERATORS if effect != "animals"] + [{"effect": "animals", "scenery": "on"}],
} | {kind: [{}] for kind in ("pong", "snake", "dissolve", "juggle", "glitch", "grains")}  # fmt: skip
# When a block takes the end of the block before, or the start of the block after (see needs() in timeline.py).
NEEDS_WHEN = {
    "previous": {kind: [{}] for kind in CHANGES}
    | {"grains": [{"way": "falls"}], "hold": [{"show": "previous"}], "life": [{"start": "previous"}]},
    "next": {kind: [{}] for kind in CHANGES} | {"grains": [{"way": "rises"}], "hold": [{"show": "next"}]},
}
# Settings of a new look segment, by lane (without from and to: the whole show).
_BORDER_KEYS = ("border_dash", "border_gap", "border_speed", "border_direction", "border_blink", "border_sides")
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


def picker_entry(kind: str, settings: dict) -> dict:
    """One entry of the block picker. The effects have names of their own; one entry stands for all transitions."""
    entry = {"type": kind, "settings": settings} | BLOCK_INFO[kind]
    if kind == "generator":
        entry["name"], entry["description"] = GENERATOR_INFO[settings["effect"]]
    elif kind in CHANGES:
        entry["name"], entry["description"] = ANY_TRANSITION
    return entry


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
        "changes": CHANGES,
        "picker": [[title, [picker_entry(*entry) for entry in entries]] for title, entries in PICKER],
        "formerTypes": FORMER_TYPES,
        "optionWhen": OPTION_WHEN,
        "needsWhen": NEEDS_WHEN,
        "randomWhen": RANDOM_WHEN,
        "transitionOptionLabels": TRANSITION_OPTION_LABELS,
        "riseOptionLabels": RISE_OPTION_LABELS,
        "blockInfo": BLOCK_INFO,
        "blockDefaults": BLOCK_DEFAULTS,
        "lanes": LANE_LABELS,
        "laneDefaults": LANE_DEFAULTS,
        "motions": MOTION_LABELS,
        "textOptionLabels": TEXT_OPTION_LABELS,
        "moves": MOVES,
        "fonts": FONT_LABELS,
        "outlines": OUTLINE_LABELS,
        "secondTexts": SECOND_TEXT_LABELS,
        "borders": BORDER_LABELS,
        "borderPresets": {k: {"name": BORDER_PRESET_LABELS[k], "settings": v} for k, v in BORDER_PRESETS.items()},
        "borderDirections": BORDER_DIRECTION_LABELS,
        "borderSides": BORDER_SIDE_LABELS,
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
    }


def random_picture(density: float, seed: str = "") -> dict:
    """A random start picture for the Game of Life and its seed: the one that was typed, or else a lively new one."""
    lo, hi = DENSITY
    density = max(lo, min(hi, float(density)))
    if not str(seed).strip():
        seed = lively_seed(density)
    grid = random_grid(density, seed_from(seed))
    return {"rows": ["".join(map(str, row)) for row in grid], "seed": str(seed).strip()}


def check() -> list[str]:
    """Options without labels or labels without options; empty if all is well."""
    pairs = [
        ("fonts", set(FONTS), set(FONT_LABELS)),
        ("outlines", {"none", *OUTLINES}, set(OUTLINE_LABELS)),
        ("borders", set(BORDERS), set(BORDER_LABELS)),
        ("border presets", set(BORDER_PRESETS), set(BORDER_PRESET_LABELS)),
        ("border sides", set(BORDER_SIDES), set(BORDER_SIDE_LABELS)),
        ("border directions", set(BORDER_DIRECTIONS), set(BORDER_DIRECTION_LABELS)),
        ("second texts", {"none", *SECOND_TEXTS}, set(SECOND_TEXT_LABELS)),
        ("inversions", set(INVERSIONS), set(INVERSION_LABELS)),
        ("motions", set(TEXT_MOTIONS), set(MOTION_LABELS)),
        ("transitions", set(TRANSITIONS), set(TRANSITION_INFO)),
        ("lanes", set(LANES), set(LANE_LABELS) & set(LANE_DEFAULTS)),
        ("picker", {*BLOCK_TYPES} - {*CHANGES} | {"wipe"}, {kind for _, entries in PICKER for kind, _ in entries}),
        ("picker effects", set(GENERATORS), {s["effect"] for _, entries in PICKER for kind, s in entries if kind == "generator"}),
        ("materials", set(MATERIALS), set(TRANSITION_OPTION_LABELS["material"][1])),
        ("life starts", {"previous", "own", *SCENES}, set(LIFE_START_LABELS)),
        ("pong endings", set(ENDINGS), set(GAME_ENDING_LABELS["pong"])),
        ("snake endings", set(ENDINGS), set(GAME_ENDING_LABELS["snake"])),
        ("losers", set(LOSERS), set(LOSER_LABELS)),
        ("group colors", {title for title, _ in PICKER}, set(GROUP_COLORS)),
        ("generators", set(GENERATORS), set(GENERATOR_INFO)),
        ("content types", set(CONTENT_TYPES), set(CONTENT_INFO)),
        ("text options", set(TEXT_OPTIONS), set(TEXT_OPTION_LABELS)),
        ("block types", set(BLOCK_TYPES), set(BLOCK_INFO)),
        ("block defaults", set(BLOCK_TYPES), set(BLOCK_DEFAULTS)),
    ]
    out = [f"{name}: {sorted(a ^ b)}" for name, a, b in pairs if a != b]
    out += [f"text option {key}" for key, (_, choices) in TEXT_OPTIONS.items() if set(choices) != set(TEXT_OPTION_LABELS[key][1])]
    for kind, options in GENERATOR_OPTIONS.items():
        for key, (_, choices) in options.items():
            if key not in GENERATOR_OPTION_LABELS or set(choices) - set(GENERATOR_OPTION_LABELS[key][1]):
                out.append(f"generator option {kind}.{key}")
    for way, (kind, options) in itertools.product(("falls", "rises"), TRANSITION_OPTIONS.items()):
        labels = {**TRANSITION_OPTION_LABELS, **(RISE_OPTION_LABELS if way == "rises" else {})}
        for key, (_, choices) in options.items():
            if key not in labels or set(choices) - set(labels[key][1]):
                out.append(f"transition option {kind}.{key}")
    return out
