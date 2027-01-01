"""What the web app offers and the words it uses: the single source for its options, labels,
limits, defaults and stamps. The web app receives `info()` and keeps no copies.

The labels are keyed by the options of settings.py, looks.py and font.py; tests check that
every option has a label, so the two cannot drift apart.
"""

import itertools

from ..drawing.font import FONTS
from ..drawing.games.common import ENDINGS, LOSERS
from ..drawing.effects import GENERATOR_OPTIONS, GENERATORS
from ..drawing.patterns import GOSPER_GUN, SCENES, random_start
from ..drawing.picture import to_rows
from ..show import showfile
from ..show.kinds import KINDS
from ..drawing.looks import BORDER_DIRECTIONS, BORDER_PRESETS, BORDER_SIDES, BORDERS, INVERSIONS, LANES
from ..show.settings import look_defaults
from ..device.protocol import (
    ANIMATION_FPS, BRIGHTNESS, FRAME_W, H, MAX_ANIMATION_FRAMES, MAX_BYTES, MAX_MESSAGES, W, animation_frames_that_fit,
)  # fmt: skip
from ..show.settings import (
    BLOCK_TYPES, CHANGES, OUTLINES, LIFE_STARTS, MAX_BLOCKS, MAX_TEXT, RANGES, SECOND_TEXTS, TEXT_MOTIONS,
    SIMULATION_OPTIONS, TEXT_OPTIONS, TRANSITION_OPTIONS, TRANSITIONS, AUTO_NUMBERS, editor_defaults, effect_defaults,
)  # fmt: skip
from ..drawing.transitions import MATERIALS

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
# What the block picker offers, by group: block types with the settings that make them this entry. There is one
# entry for all transitions; which one it is can be chosen afterwards.
PICKER = [
    ("Content", [("drawing", {}), ("text", {}),
                 *(("generator", {"effect": effect}) for effect in ("matrix", "fireworks", "starfield", "equalizer", "eyes")),
                 ("generator", {"effect": "nyan", "path": "stays"}), ("generator", {"effect": "animals"})]),
    ("Simulations", [("life", {}), ("pong", {}), ("snake", {}), ("breakout", {}), ("tetris", {}), ("dino", {}),
                     ("sorting", {}), ("maze", {}), ("grains", {})]),
    ("Between blocks", [("wipe", {}), ("hold", {})]),
]  # fmt: skip
ANY_TRANSITION = ("Transition", "Leads from the block before into the one after. Choose afterwards how: wipe, push, morph, juggle and more.")
GROUP_COLORS = {"Content": "#ffd60a", "Simulations": "#30d158", "Between blocks": "#64d2ff"}  # one for each group


def _group(kind: str) -> str:
    entry = "wipe" if kind in CHANGES else kind
    return next(title for title, entries in PICKER if entry in {k for k, _ in entries})


# Every block type: name, description, group and color.
BLOCK_INFO = {
    kind: {"name": k.name, "description": k.description, "group": _group(kind), "color": GROUP_COLORS[_group(kind)]}
    for kind, k in KINDS.items()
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
# When a setting of a transition or simulation does something, if not always: if all settings of one of the cases are as here.
OPTION_WHEN = {
    "wipe": {
        "front": [{"edge": edge} for edge in _DRAWN],
        "lanes": [{"edge": "pacman", "direction": direction} for direction in ("up", "down")],
        "clearance": [{"edge": "pacman"}, *({"edge": edge, "front": front} for edge in _DRAWN for front in ("line", "solid"))],
    },
    "grains": {"start": [{"material": "sand_slow"}, {"material": "snow"}], "stays": [{"material": "snow"}]},
    "rain": {"bounces": [{"by": "letters"}]},
    "breakout": {
        "text": [{"bricks": "text"}],
        "hits": [{"bricks": "previous"}, {"bricks": "text"}],  # a wall breaks brick by brick
    },
    "tetris": {
        "filled": [{"ending": "plays_on"}],
        "inverted": [{"panel": panel} for panel in ("rounded", "frame", "box")],
        "pieces": [{"ending": "plays_on"}, {"ending": "clears"}, {"block_size": 2}],  # else it takes more than can be set
    },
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
_TEMPO_LABELS = {"slow": "Slow", "medium": "Medium", "fast": "Fast"}
_MAZE_PLACES = {
    "left": "Left side", "right": "Right side", "top": "Top side", "bottom": "Bottom side", "top_left": "Top left corner",
    "bottom_left": "Bottom left corner", "top_right": "Top right corner", "bottom_right": "Bottom right corner", "middle": "Middle",
}  # fmt: skip
# Labels of the settings in SIMULATION_OPTIONS, by type: name -> (label, {choice: label}), or for a whole number (label, unit),
# or for a switch (label, "")
SIMULATION_OPTION_LABELS = {
    "breakout": {
        "bricks": ("Bricks", {"previous": "End of the previous block", "text": "A text", "wall": "A wall"}),
        "side": ("Paddle", {"bottom": "At the bottom", "left": "On the left", "right": "On the right"}),
        "hits": ("Each hit breaks", {"small": "A few pixels", "medium": "Some pixels", "large": "Many pixels"}),
        "ending": ("At the end", {"clears": "Everything is broken", "fails": "The paddle misses the ball"}),
    },
    "tetris": {
        "pieces": ("Pieces", "in all"),
        "block_size": ("Block size", "pixels"),
        "filled": ("Pile", {"some": "Stays low", "half": "Stays high"}),
        "at_once": ("In the air", "pieces at once"),
        "panel": ("Next piece", {"rounded": "In a rounded frame", "frame": "In a square frame", "box": "In a small box", "none": "Not shown"}),
        "inverted": ("Invert the next piece", ""),
        "falls": ("Pieces fall", {"left": "To the left", "right": "To the right"}),
        "ending": ("Game", {"plays_on": "Endless loop", "clears": "Won: ends empty", "fails": "Lost: fills up"}),
    },
    "dino": {
        "obstacles": ("Obstacles", {"cacti": "Cacti", "mixed": "Cacti and birds"}),
        "amount": ("Amount", _AMOUNT_LABELS),
        "tempo": ("Tempo", _TEMPO_LABELS),
        "scenery": ("Cloud", {"on": "Shown", "off": "Hidden"}),
        "ending": ("At the end", {"plays_on": "Keeps running", "fails": "Runs into a cactus"}),
    },
    "sorting": {
        "algorithm": ("Algorithm", {
            "quick": "Quicksort", "merge": "Merge sort", "heap": "Heapsort", "shell": "Shellsort", "insertion": "Insertion sort",
            "selection": "Selection sort", "bubble": "Bubble sort", "cocktail": "Cocktail sort (both ways)",
        }),
        "order": ("Order at first", {"random": "Random", "nearly": "Nearly sorted", "reversed": "Reversed"}),
        "bar_width": ("Bar width", "pixels"),
        "drawn": ("Drawn as", {"bars": "Bars", "dots": "Dots"}),
        "ending": ("At the end", {"shuffles": "Goes back to the first order", "stays": "Stays sorted"}),
    },
    "maze": {
        "way_width": ("Way width", "pixels"),
        "lit": ("Lit are", {"ways": "The ways", "walls": "The walls"}),
        "pause": ("Pause", "frames before the search"),
        "enter": ("Start", _MAZE_PLACES),
        "leave": ("Exit", _MAZE_PLACES),
        "build": ("It is built by", {"digger": "One digger", "everywhere": "Digging everywhere", "walls": "Walls that divide it",
                                     "finished": "Nobody, it is there"}),
        "solver": ("The way is found by", {"searches": "Searching, with wrong turns", "floods": "Flooding it", "knows": "Somebody who knows it"}),
    },
}  # fmt: skip
_TETRIS_HINT = "Hold the badge upright to see it the usual way. Of blocks of 2 pixels, there is room for 3 pieces in the air at most."
# What is good to know about a simulation; by ending, if it has several.
SIMULATION_HINTS = {
    "breakout": {
        "clears": "The last pixel breaks just before the block ends, so in a short block each hit breaks more. Letters in the small font leave "
                  "the ball the most room. If there is nothing to break, it gets a wall.",
        "fails": "The paddle misses the ball shortly before the end, then it blinks until the block is over.",
    },
    "tetris": {
        "plays_on": f"{_TETRIS_HINT} It loops without a jump, so the rows must come out even: blocks of 1 pixel take 11, 22, 33 or 44 "
                    "pieces, blocks of 2 pixels 5, 10, 15 and so on. The nearest number is played.",
        "clears": f"{_TETRIS_HINT} The board can only be empty again after 11, 22, 33 or 44 pieces, with blocks of 2 pixels after 5, 10, 15 "
                  "and so on. The nearest number is played.",
        "fails": f"{_TETRIS_HINT} Some bad luck and some mistakes, until the pile is at the top. That takes at least about 20 "
                 "pieces with blocks of 2 pixels, and about 75 with 1 pixel. If they fall too fast, make the block longer, or let more of them be in "
                 "the air at once.",
    },
    "dino": {
        "plays_on": "It loops without a jump: the last frame leads smoothly into the first.",
        "fails": "It runs into the last cactus shortly before the end, then it blinks until the block is over.",
    },
    "sorting": {
        "shuffles": "All is sorted shortly before the end, however long the block is: a longer block shows more of the steps. Then the bars move "
                    "back, so it loops without a jump.",
        "stays": "All is sorted at the end, however long the block is: a longer block shows more of the steps.",
    },
    "maze": "The wider the ways, the easier it is to see. Lit ways leave room for one more row. It is built and solved within the block: a longer "
            "block is a slower one. On a side, the seed decides the exact place. If start and exit are the same place, the exit moves as far "
            "away as possible.",
}  # fmt: skip
LOSER_LABELS = {"random": "Whichever fits best", "left": "Left paddle", "right": "Right paddle"}
PAUSE_SHOW_LABELS = {"previous": "End of the previous block", "next": "Start of the next block"}


BLOCK_DEFAULTS = editor_defaults()  # settings of a new block in the editor (without id)
# When the frames of a block depend on its seed, and when it takes the end of the block before or the start of
# the block after: cases, by type (see kinds.py). Game of Life is missing from the first: its seed makes the start
# picture, see random_picture.
RANDOM_WHEN = {kind: list(k.random) for kind, k in KINDS.items() if k.random}
NEEDS_WHEN = {side: {kind: list(getattr(k, side)) for kind, k in KINDS.items() if getattr(k, side)} for side in ("previous", "next")}
OWN_SEED = [kind for kind, k in KINDS.items() if k.own_seed]  # a new block of these kinds gets a seed of its own
LANE_DEFAULTS = look_defaults()  # settings of a new look segment, by lane (without its ends: the whole show)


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
        "ranges": {k: list(v) for k, v in RANGES.items()},  # of every number setting
        "autoNumbers": AUTO_NUMBERS,
        "animationFps": ANIMATION_FPS,
        "brightness": sorted(BRIGHTNESS),
        "transitions": TRANSITIONS,
        "transitionOptions": TRANSITION_OPTIONS,
        "changes": CHANGES,
        "picker": [[title, [picker_entry(*entry) for entry in entries]] for title, entries in PICKER],
        "fileVersion": showfile.VERSION,  # the format version of the show files the editor writes
        "optionWhen": OPTION_WHEN,
        "needsWhen": NEEDS_WHEN,
        "randomWhen": RANDOM_WHEN,
        "ownSeed": OWN_SEED,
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
        "simulationOptions": SIMULATION_OPTIONS,
        "simulationOptionLabels": SIMULATION_OPTION_LABELS,
        "simulationHints": SIMULATION_HINTS,
        "generators": GENERATOR_INFO,
        "generatorOptions": GENERATOR_OPTIONS,
        "effectDefaults": effect_defaults(),  # the settings a new generator block of each effect gets
        "generatorOptionLabels": GENERATOR_OPTION_LABELS,
        "stamps": STAMPS,
    }


def random_picture(density: float, seed: str = "") -> dict:
    """A random start picture for the Game of Life and its seed: the one that was typed, or else a lively new one."""
    lo, hi = RANGES["density"]
    density = max(lo, min(hi, float(density)))
    grid, seed = random_start(density, seed)
    return {"rows": to_rows(grid), "seed": str(seed).strip()}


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
        ("lanes", set(LANES), set(LANE_LABELS) & set(LANE_DEFAULTS)),
        ("picker", {*BLOCK_TYPES} - {*CHANGES} | {"wipe"}, {kind for _, entries in PICKER for kind, _ in entries}),
        ("picker effects", set(GENERATORS), {s["effect"] for _, entries in PICKER for kind, s in entries if kind == "generator"}),
        ("materials", set(MATERIALS), set(TRANSITION_OPTION_LABELS["material"][1])),
        ("life starts", set(LIFE_STARTS), set(LIFE_START_LABELS)),
        ("pong endings", set(ENDINGS), set(GAME_ENDING_LABELS["pong"])),
        ("snake endings", set(ENDINGS), set(GAME_ENDING_LABELS["snake"])),
        ("simulations", set(SIMULATION_OPTIONS), set(SIMULATION_OPTION_LABELS) & set(SIMULATION_HINTS)),
        ("losers", set(LOSERS), set(LOSER_LABELS)),
        ("group colors", {title for title, _ in PICKER}, set(GROUP_COLORS)),
        ("generators", set(GENERATORS), set(GENERATOR_INFO)),
        ("text options", set(TEXT_OPTIONS), set(TEXT_OPTION_LABELS)),
        ("block types", set(BLOCK_TYPES), set(BLOCK_INFO)),
        ("block defaults", set(BLOCK_TYPES), set(BLOCK_DEFAULTS)),
    ]
    out = [f"{name}: {sorted(a ^ b)}" for name, a, b in pairs if a != b]
    out += [f"text option {key}" for key, (_, choices) in TEXT_OPTIONS.items() if set(choices) != set(TEXT_OPTION_LABELS[key][1])]
    for kind, options in SIMULATION_OPTIONS.items():
        labels, hints = SIMULATION_OPTION_LABELS[kind], SIMULATION_HINTS[kind]
        out += [f"simulation option {kind}.{key}" for key in options.keys() ^ labels.keys()]
        out += [f"simulation option {kind}.{key}" for key in options.keys() & labels.keys() if isinstance(options[key][0], int) != isinstance(labels[key][1], str)
                or isinstance(options[key][0], str) and set(options[key][1]) != set(labels[key][1])]
        if "ending" in options and set(hints) != set(options["ending"][1]):
            out.append(f"simulation hints {kind}")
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
