"""The settings of every kind of block and of a show, and parsing a show from JSON.

Each kind of block declares its settings once (SETTINGS): a number in a named range, a choice, an
on/off switch, a text, a seed or pictures. A setting knows the value that a missing one means
(`default`) and, if that is different, the value a new block starts with in the editor (`new`).

`parse_show` and `parse_block` check a show before it is compiled and return it with every setting
of its blocks present and of the right type; settings a block does not have are dropped. The same rules
hold everywhere: a missing setting or an empty text means the default, numbers are clamped into their
range, an unknown choice or a text where on/off is wanted is an error that names the block.
Parsing is idempotent: a parsed show parses to itself.
"""

from dataclasses import dataclass

from .showfile import migrate
from ..device.protocol import BRIGHTNESS
from ..drawing.font import FONTS
from ..drawing.games.common import ENDINGS, LOSERS
from ..drawing.effects import GENERATOR_OPTIONS, GENERATORS
from ..drawing.glitches import GLITCHES
from ..drawing.patterns import SCENES
from ..drawing.picture import H, W, from_rows
from ..drawing.transitions import MATERIALS

MAX_BLOCKS = 60
MAX_TOTAL_FRAMES = 400  # generous editing limit; the badge itself plays fewer
MAX_TEXT = 200
# Number settings: name -> (lowest, highest). The web app offers the same ranges.
RANGES = {
    "gap": (0, 8), "raise": (-3, 3), "step": (1, 8), "hold": (0, 200), "move": (4, 120), "frames": (1, 200),
    "generations": (1, MAX_TOTAL_FRAMES), "every": (1, 8), "skip": (0, 2000), "speed": (1, 8),
    "transition_frames": (1, 60), "swap": (1, 100), "outline_blink": (2, 60), "border_dash": (1, 50),
    "border_gap": (1, 50), "border_speed": (0, 8), "border_blink": (2, 60), "invert_blink": (2, 60),
    "invert_sweep": (8, 120),
    "wave_height": (1, 5), "wave_length": (8, 120), "wave_every": (4, 60), "glitch_every": (4, 100),
    "length": (20, MAX_TOTAL_FRAMES), "paddle": (2, 5), "start_length": (2, 20), "margin": (0, 3),
    "offset": (-MAX_TOTAL_FRAMES, MAX_TOTAL_FRAMES), "blink_every": (2, 60),
    "density": (0.05, 0.8),  # share of living cells of a random start picture
}  # fmt: skip

GAMES = ("pong", "snake")
MADE = (*GAMES, "generator")  # blocks that make their frames by themselves from a few settings
CONTENT_TYPES = ("text", "drawing", "life", "hold", *MADE)
SIDES = ("left", "right")  # where a text comes from
OUTLINES = ("solid", "ants", "blink")  # of the letters of a text (see looks.outline)
SECOND_TEXTS = ("alternate", "line")
TEXT_MOTIONS = ("still", "scroll_in", "scroll_through", "typewriter", "run", "jump", "pixels", "wave", "glitch")
# Settings of text motions with a choice: name -> (default, choices)
TEXT_OPTIONS = {
    "glitch_strength": ("medium", tuple(GLITCHES)),
}
WAYS = ("falls", "rises")  # of sand and snow: the previous picture collapses, or the next one rises
# from the previous into the next
CHANGES = ("wipe", "push", "dissolve", "morph", "juggle", "blinds", "iris", "flash", "glitch", "rain")
TRANSITIONS = (*CHANGES, "grains")
BLOCK_TYPES = (*CONTENT_TYPES, *TRANSITIONS)
DIRECTIONS = ("left", "right", "up", "down")
LIFE_STARTS = ("own", "previous", *SCENES)
DEFAULT_TRANSITION_FRAMES = {"wipe": 5, "push": 5, "dissolve": 5, "morph": 6, "juggle": 16, "blinds": 4,
                             "iris": 5, "flash": 2, "glitch": 8, "rain": 16, "grains": 14}  # fmt: skip
# Further settings by type of transition: name -> (default, choices)
TRANSITION_OPTIONS = {
    "wipe": {
        "edge": ("straight", ("straight", "diagonal", "jagged", "soft", "arrow", "chevron", "pacman")),
        "front": ("hidden", ("hidden", "line", "solid")),  # how the edge itself is drawn
        "lanes": ("together", ("together", "alternating")),  # the ways of the four Pac-Men that go up or down
        "clearance": ("1", ("0", "1", "2", "3", "4", "6", "8")),  # dark pixels between the shape and the pictures
    },
    "morph": {"path": ("straight", ("straight", "arc", "swirl")), "timing": ("together", ("together", "one_by_one"))},
    "juggle": {
        "height": ("medium", ("low", "medium", "high")),
        "air": ("medium", ("few", "medium", "many")),
        "order": ("top", ("top", "left", "right", "middle", "random")),
        "path": ("mixed", ("mixed", "near", "across")),
        "bounces": ("0", ("0", "1", "2")),
    },
    "blinds": {"stripes": ("horizontal", ("horizontal", "vertical")), "width": ("3", ("2", "3", "4", "5", "8"))},
    "iris": {"motion": ("open", ("open", "close")), "shape": ("circle", ("circle", "diamond", "rectangle"))},
    "flash": {"flashes": ("classic", ("classic", "1", "2", "3", "4", "5"))},
    "glitch": {"change": ("torn", ("torn", "flicker", "once")), "strength": ("medium", tuple(GLITCHES))},
    "rain": {
        "by": ("letters", ("letters", "grains")),
        "start": ("left", ("left", "right", "middle", "random")),
        "bounces": ("1", ("0", "1", "2")),
        "old": ("falls", ("falls", "covered", "gone")),
    },
    "grains": {
        "way": ("falls", WAYS),
        "material": ("sand", tuple(MATERIALS)),
        "start": ("auto", ("auto", "top", "bottom", "left", "right", "random")),  # what falls first, or appears first
        "wind": ("none", ("none", "left", "right")),
        "stays": ("medium", ("little", "medium", "all")),
    },
}
MESSAGES = ("auto", "manual")  # how a show is split into badge messages

# ---------------------------------------------------------------- reading single values
SAME = object()  # a new block in the editor starts with the default
OMIT = object()  # the editor does not write the setting into a new block


def _missing(v) -> bool:
    return v is None or v == ""


def only_known(d: dict, known, what: str = "setting") -> None:
    """Raises for a key of d that is not known: a typo in a file is named instead of being ignored."""
    unknown = [key for key in d if key not in known]
    if unknown:
        raise ValueError(f"unknown {what} {unknown[0]!r}")


def number(d: dict, key: str, default, lo, hi, integer: bool = True):
    """A number clamped into lo..hi; missing or empty: the default."""
    v = d.get(key)
    if _missing(v):
        return default
    try:
        v = int(v) if integer else float(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{key} must be a number") from None
    return max(lo, min(hi, v))


def choice(d: dict, key: str, choices: tuple[str, ...], default: str | None = None) -> str | None:
    """One of the choices; missing or empty: the default. Without a default the setting is optional, and
    "none" means it is off (None)."""
    v = d.get(key)
    if _missing(v) or default is None and v == "none":
        return default
    if str(v) not in choices:
        raise ValueError(f"unknown {key} {v!r}")
    return str(v)


def flag(d: dict, key: str, default: bool) -> bool:
    """A setting that is on or off. A text such as "false" is an error, not a non-empty text that counts as on."""
    v = d.get(key)
    if v is None:
        return default
    if not isinstance(v, bool):
        raise ValueError(f"{key} must be true or false")
    return v


# ---------------------------------------------------------------- kinds of settings
@dataclass(frozen=True)
class Number:
    default: int | float | None  # None: automatic, which the editor writes as ""
    range: str  # the name of its range in RANGES
    new: object = SAME
    integer: bool = True

    def parse(self, d: dict, key: str):
        return number(d, key, self.default, *RANGES[self.range], integer=self.integer)

    def first(self):
        return "" if self.default is None else self.default


@dataclass(frozen=True)
class Choice:
    choices: tuple[str, ...]
    default: str | None  # None: optional, off unless chosen; the editor writes "none"
    new: object = SAME

    def parse(self, d: dict, key: str):
        return choice(d, key, self.choices, self.default)

    def first(self):
        return "none" if self.default is None else self.default


@dataclass(frozen=True)
class Flag:
    default: bool
    new: object = SAME

    def parse(self, d: dict, key: str):
        return flag(d, key, self.default)

    def first(self):
        return self.default


@dataclass(frozen=True)
class Text:
    default: str = ""
    new: object = SAME

    def parse(self, d: dict, key: str):
        v = d.get(key)
        return self.default if v is None else str(v)[:MAX_TEXT]

    def first(self):
        return self.default


@dataclass(frozen=True)
class Seed:
    """A number or text; see seeds.py. It is kept as it is: what the user typed."""

    new: object = ""

    def parse(self, d: dict, key: str):
        v = d.get(key)
        return "" if v is None else v

    def first(self):
        return ""


@dataclass(frozen=True)
class Picture:
    """One picture as rows of '0'/'1'; missing: a dark one."""

    new: object = OMIT

    def parse(self, d: dict, key: str):
        rows = d.get(key)
        if rows is None:
            return ["0" * W] * H
        from_rows(rows)  # raises unless it is a picture
        return list(rows)

    def first(self):
        return ["0" * W] * H


@dataclass(frozen=True)
class Pictures:
    """Frames as rows of '0'/'1', at most MAX_TOTAL_FRAMES; missing or none: a dark one."""

    new: object = OMIT

    def parse(self, d: dict, key: str):
        frames = d.get(key) or []
        if not isinstance(frames, list):
            raise ValueError(f"{key} must be a list")
        frames = frames[:MAX_TOTAL_FRAMES] or [["0" * W] * H]
        for rows in frames:
            from_rows(rows)
        return [list(rows) for rows in frames]

    def first(self):
        return [["0" * W] * H]


@dataclass(frozen=True)
class Sides:
    """Sides of the display, as a list; missing: all of them. Checked, they are in the order of BORDER_SIDES."""

    new: object = SAME

    def parse(self, d: dict, key: str):
        sides = d.get(key)
        if sides is None:
            return BORDER_SIDES
        if not isinstance(sides, (list, tuple)) or any(side not in BORDER_SIDES for side in sides):
            raise ValueError(f"{key} must be a list of {', '.join(BORDER_SIDES)}")
        return tuple(side for side in BORDER_SIDES if side in sides)

    def first(self):
        return list(BORDER_SIDES)


def _options(known: dict[str, tuple[str, tuple[str, ...]]]) -> dict[str, Choice]:
    return {key: Choice(choices, default) for key, (default, choices) in known.items()}


# ---------------------------------------------------------------- the settings of every kind of block
_ALL = {"new_message": Flag(False, new=OMIT)}  # with "messages": "manual", a new badge message starts here
_FIELD = {"margin": Number(0, "margin")}  # the playing field: the display minus this margin
IN_FIELD = ("grains", "juggle")  # the transitions that play in a playing field

SETTINGS: dict[str, dict] = {
    "text": {
        "text": Text("", new="Hello"), "font": Choice(tuple(FONTS), "normal"), "gap": Number(None, "gap"),
        "raise": Number(0, "raise"), "outline": Choice(OUTLINES, None), "motion": Choice(TEXT_MOTIONS, "still"),
        "from": Choice(SIDES, "right"), "step": Number(3, "step"), "hold": Number(6, "hold", new=8),
        "move": Number(24, "move"), "outline_blink": Number(8, "outline_blink"), "second": Choice(SECOND_TEXTS, None),
        "text2": Text(""), "swap": Number(6, "swap"), **_FIELD, "wave_height": Number(None, "wave_height"),
        "wave_length": Number(30, "wave_length"), "wave_every": Number(12, "wave_every"),
        "glitch_every": Number(10, "glitch_every"), "seed": Seed(new=1), **_options(TEXT_OPTIONS),
    },
    "drawing": {"frames": Pictures()},
    "life": {
        "start": Choice(LIFE_STARTS, "own", new="previous"), "generations": Number(20, "generations"),
        "wrap": Flag(True), "every": Number(1, "every"), "skip": Number(0, "skip"), "stop_on_repeat": Flag(True),
        "backwards": Flag(False), "grid": Picture(),
        # What the editor makes a random start picture from (see catalogue.random_picture).
        "density": Number(0.25, "density", integer=False), "seed": Seed(),
    },
    "hold": {"show": Choice(("previous", "next"), "previous"), "frames": Number(4, "frames", new=6)},
    "pong": {
        "length": Number(60, "length"), "every": Number(1, "every", new=2), "paddle": Number(3, "paddle"),
        "net": Flag(True), "ending": Choice(ENDINGS, "fails"), "loser": Choice(LOSERS, "random"), "seed": Seed(), **_FIELD,
    },
    "snake": {
        "length": Number(60, "length"), "every": Number(1, "every"), "start_length": Number(4, "start_length"),
        "ending": Choice(ENDINGS, "fails"), "seed": Seed(), **_FIELD,
    },
    # and the settings of its effect: GENERATOR_OPTIONS
    "generator": {"effect": Choice(GENERATORS, "matrix"), "length": Number(40, "length"), "seed": Seed(), **_FIELD},
} | {
    kind: {
        "frames": Number(DEFAULT_TRANSITION_FRAMES[kind], "transition_frames"), "direction": Choice(DIRECTIONS, "left"),
        "seed": Seed(new=1), **(_FIELD if kind in IN_FIELD else {}), "take_looks": Flag(False),
        **_options(TRANSITION_OPTIONS.get(kind, {})),
    }
    for kind in TRANSITIONS
}  # fmt: skip
EFFECT_SETTINGS = {effect: _options(options) for effect, options in GENERATOR_OPTIONS.items()}
# Numbers that are chosen automatically unless they are set; the editor writes "" for them.
AUTO_NUMBERS = sorted({key for known in SETTINGS.values() for key, s in known.items() if isinstance(s, Number) and s.default is None})


def settings_of(b: dict) -> dict:
    """The settings of a block, by its type (and the effect of a generator)."""
    known = SETTINGS[b["type"]]
    if b["type"] == "generator":
        known = known | EFFECT_SETTINGS[known["effect"].parse(b, "effect")]
    return _ALL | known


def editor_defaults() -> dict[str, dict]:
    """Settings of a new block in the editor, by type (without id). A generator's are without the settings of
    its effect: the editor adds those of the chosen effect (see effect_defaults)."""
    return {kind: {key: s.first() if s.new is SAME else s.new for key, s in (_ALL | known).items() if s.new is not OMIT}
            for kind, known in SETTINGS.items()}  # fmt: skip


def effect_defaults() -> dict[str, dict]:
    """The settings of each generator effect for a new block of it, by effect."""
    return {effect: {key: s.first() for key, s in known.items()} for effect, known in EFFECT_SETTINGS.items()}


# ---------------------------------------------------------------- the settings of look segments
BORDERS = ("solid", "dashes", "blink")
# Names for certain moving dashes: their settings are the defaults of a segment with this style.
BORDER_PRESETS = {
    "ants": {"border_dash": 2, "border_gap": 2, "border_speed": 1},
    "chase": {"border_dash": 16, "border_gap": 37, "border_speed": 3.25},
}
BORDER_SIDES = ("top", "bottom", "left", "right")  # that solid and blinking borders can have
BORDER_DIRECTIONS = ("clockwise", "counterclockwise")
INVERSIONS = ("solid", "blink", "wipe")
LANES = ("border", "invert", "blink")
EDGES = ("start", "end")  # where an end of a look segment is attached to its block

# Lengths in pixels, border_speed in pixels per frame, the rest in frames per blink or sweep. The style of a
# border or inversion is optional: without one the segment draws nothing; a new one in the editor gets one.
LOOK_SETTINGS: dict[str, dict] = {
    "border": {
        "style": Choice((*BORDERS, *BORDER_PRESETS), None, new="ants"), "border_dash": Number(2, "border_dash"),
        "border_gap": Number(2, "border_gap"), "border_speed": Number(1, "border_speed", integer=False),
        "border_direction": Choice(BORDER_DIRECTIONS, "clockwise"), "border_blink": Number(8, "border_blink"),
        "border_sides": Sides(),
    },
    "invert": {"style": Choice(INVERSIONS, None, new="solid"), "invert_blink": Number(8, "invert_blink"), "invert_sweep": Number(32, "invert_sweep")},
    "blink": {"blink_every": Number(8, "blink_every")},
}  # fmt: skip


def _anchor(seg: dict, key: str, blocks: int) -> dict | None:
    """Where an end of a look segment is attached: {"block", "edge", "offset"}, or None: the start or end of the show."""
    where = seg.get(key)
    if where is None:
        return None
    if not isinstance(where, dict):
        raise ValueError(f"a look segment's {key} must be an object")
    only_known(where, ("block", "edge", "offset", "keep"), f"entry of {key}")  # keep: the editor's, for dragging
    i = number(where, "block", -1, -1, blocks)
    if not 0 <= i < blocks:  # the editor leaves such an end out when it opens the show
        raise ValueError(f"a look segment's {key} must name one of the {blocks} blocks")
    edge = choice(where, "edge", EDGES) if "edge" in where else ("start" if key == "from" else "end")
    return {"block": i, "edge": edge, "offset": number(where, "offset", 0, *RANGES["offset"])}


def parse_look(lane: str, seg, blocks: int) -> dict:
    """A look segment with all its settings, checked, and its ends. `blocks`: how many the show has."""
    if not isinstance(seg, dict):
        raise ValueError(f"the {lane} lane must be a list of segments")
    known = LOOK_SETTINGS[lane]
    only_known(seg, (*known, "from", "to"))
    if lane == "border":  # a preset's settings are the defaults of its style
        seg = BORDER_PRESETS.get(known["style"].parse(seg, "style"), {}) | seg
    return {key: s.parse(seg, key) for key, s in known.items()} | {key: _anchor(seg, key, blocks) for key in ("from", "to")}


def parse_looks(looks, blocks: int) -> dict[str, list[dict]]:
    """The segments of every lane, checked."""
    looks = looks or {}
    if not isinstance(looks, dict) or set(looks) - set(LANES):
        raise ValueError(f"looks must have the lanes {', '.join(LANES)}")
    out = {}
    for lane in LANES:
        segments = looks.get(lane) or []
        if not isinstance(segments, list):
            raise ValueError(f"the {lane} lane must be a list of segments")
        out[lane] = [parse_look(lane, seg, blocks) for seg in segments]
    return out


def look_defaults() -> dict[str, dict]:
    """Settings of a new look segment in the editor, by lane (without its ends: the whole show)."""
    return {lane: {key: s.first() if s.new is SAME else s.new for key, s in known.items()} for lane, known in LOOK_SETTINGS.items()}


# ---------------------------------------------------------------- parsing
def parse_block(b, number: int | None = None) -> dict:
    """A block with all its settings, checked (see the module's docstring). `number` (from 1) names it in errors."""
    where = f"block {number}: " if number else ""
    if not isinstance(b, dict) or b.get("type") not in BLOCK_TYPES:
        raise ValueError(f"{where}unknown type")
    try:
        known = settings_of(b)
        only_known(b, (*known, "type"))
        return {"type": b["type"]} | {key: s.parse(b, key) for key, s in known.items()}
    except ValueError as e:
        raise ValueError(f"{where}{e}") from None


def parse_blocks(blocks, empty: bool = False) -> list[dict]:
    if not isinstance(blocks, list) or not (0 if empty else 1) <= len(blocks) <= MAX_BLOCKS:
        raise ValueError(f"a timeline needs 1..{MAX_BLOCKS} blocks")
    return [parse_block(b, i) for i, b in enumerate(blocks, 1)]


def parse_show(show, empty: bool = False) -> dict:
    """A show with its playback settings, blocks and looks checked. With `empty`, it may have no blocks (the
    editor saves such a show; it cannot be played)."""
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        raise ValueError("a show needs a timeline")
    only_known(show, ("speed", "brightness", "messages", "timeline"), "show setting")
    only_known(show["timeline"], ("blocks", "looks"), "part of the timeline")
    brightness = show.get("brightness", 100)
    if brightness not in BRIGHTNESS or isinstance(brightness, bool):
        raise ValueError(f"brightness must be one of {', '.join(map(str, BRIGHTNESS))}")
    timeline = show["timeline"]
    blocks = parse_blocks(timeline.get("blocks"), empty)
    return {
        "speed": number(show, "speed", 4, *RANGES["speed"]),
        "brightness": brightness,
        "messages": choice(show, "messages", MESSAGES, "auto"),
        "timeline": {"blocks": blocks, "looks": parse_looks(timeline.get("looks"), len(blocks))},
    }


# ---------------------------------------------------------------- show files
_PLAYBACK = {"speed": 4, "brightness": 100, "messages": "auto"}  # what parse_show reads when they are missing


def _filled(d: dict, known: dict, given: dict | None = None) -> dict:
    """d with every setting it leaves out written as the value a missing setting means."""
    return d | {key: (given or {}).get(key, s.first()) for key, s in known.items() if key not in d}


def complete(show) -> dict:
    """A show with every setting it leaves out written with the value that a missing setting means. It makes the
    same frames as the show itself, and it plays the same wherever it is opened: the editor fills in nothing on its
    own. Broken parts are left as they are, for parse_show to name."""
    if not isinstance(show, dict) or not isinstance(show.get("timeline"), dict):
        return show
    timeline = show["timeline"]
    blocks = timeline.get("blocks")
    if isinstance(blocks, list):
        out = []
        for b in blocks:
            try:
                out.append(_filled(b, settings_of(b)) if isinstance(b, dict) and b.get("type") in BLOCK_TYPES else b)
            except ValueError:  # e.g. an unknown effect: its settings are not known
                out.append(b)
        timeline = timeline | {"blocks": out}
    looks = timeline.get("looks")
    if isinstance(looks, dict):
        filled = {}
        for lane, segments in looks.items():
            if lane not in LOOK_SETTINGS or not isinstance(segments, list):
                filled[lane] = segments
                continue
            filled[lane] = []
            for seg in segments:
                preset = BORDER_PRESETS.get(seg.get("style"), {}) if lane == "border" and isinstance(seg, dict) else {}
                filled[lane].append(_filled(seg, LOOK_SETTINGS[lane], preset) if isinstance(seg, dict) else seg)
        timeline = timeline | {"looks": filled}
    return _filled(show, {}) | {key: show.get(key, value) for key, value in _PLAYBACK.items()} | {"timeline": timeline}


def open_file(data) -> dict:
    """A show file (see showfile.py) as one of this version, {"version", "ledColor", "show"}, with the show
    completed (see complete()) and checked. ledColor is None if the file has none."""
    file = migrate(data)
    only_known(file, ("version", "ledColor", "show"), "entry of the file")
    show = complete(file["show"])
    parse_show(show, empty=True)  # what is wrong is named now, not after the editor opened it
    color = file.get("ledColor")
    return {"version": file["version"], "ledColor": color if isinstance(color, str) else None, "show": show}

